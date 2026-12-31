"""Dynamic architecture inspection for Qwen/Qwen3.5-4B (hybrid Gated DeltaNet + full attention)."""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any

import numpy as np
import torch
import torch.nn as nn

from ethics_common.model_loader import get_text_config, load_model
from ethics_common.plotting import apply_style, plt, save_fig
from ethics_common.serialization import write_json


def inspect_loaded_model(
    model: nn.Module,
    decoder_layers: nn.ModuleList,
    decoder_layers_path: str,
    tokenizer: Any = None,
    device: torch.device | None = None,
) -> dict[str, Any]:
    text_cfg = get_text_config(model)
    cfg = model.config
    layer_types = list(getattr(text_cfg, "layer_types", []) or [])

    layer_summaries: list[dict[str, Any]] = []
    for idx, layer in enumerate(decoder_layers):
        children = []
        for cname, cmod in layer.named_children():
            param_shapes = {pn: list(p.shape) for pn, p in cmod.named_parameters()}
            children.append(
                {
                    "name": cname,
                    "class": type(cmod).__name__,
                    "num_params": int(sum(p.numel() for p in cmod.parameters())),
                    "sample_param_shapes": dict(list(param_shapes.items())[:12]),
                }
            )
        layer_summaries.append(
            {
                "layer_index": idx,
                "qualified_name": f"{decoder_layers_path}.{idx}",
                "module_class": type(layer).__name__,
                "declared_layer_type": layer_types[idx] if idx < len(layer_types) else "unknown",
                "num_params": int(sum(p.numel() for p in layer.parameters())),
                "children": children,
            }
        )

    # Top-level module inventory
    top_modules = []
    for nm, mod in model.named_children():
        top_modules.append(
            {
                "name": nm,
                "class": type(mod).__name__,
                "num_params": int(sum(p.numel() for p in mod.parameters())),
            }
        )

    # Locate embeddings, norms, lm_head dynamically
    special_modules: dict[str, list[str]] = {"embeddings": [], "norms": [], "lm_head": [], "gated_deltanet": [], "full_attention": [], "mlp": []}
    for nm, mod in model.named_modules():
        cls_nm = type(mod).__name__
        if isinstance(mod, nn.Embedding):
            special_modules["embeddings"].append(f"{nm} ({cls_nm}, {list(mod.weight.shape)})")
        if "norm" in cls_nm.lower() and not nm.endswith(("q_norm", "k_norm")):
            if nm.count(".") <= 3:
                special_modules["norms"].append(f"{nm} ({cls_nm})")
        if nm.endswith("lm_head"):
            special_modules["lm_head"].append(f"{nm} ({cls_nm})")
        if "deltanet" in cls_nm.lower() or "linear_attn" in nm.lower().split(".")[-1]:
            if nm.endswith(("linear_attn",)):
                special_modules["gated_deltanet"].append(f"{nm} ({cls_nm})")
        if nm.endswith(("self_attn",)):
            special_modules["full_attention"].append(f"{nm} ({cls_nm})")
        if nm.endswith(("mlp",)) and nm.startswith(decoder_layers_path):
            special_modules["mlp"].append(f"{nm} ({cls_nm})")

    hs_probe: dict[str, Any] = {"tested": False}
    if tokenizer is not None and device is not None:
        try:
            ids = tokenizer("Architecture inspection probe.", return_tensors="pt", add_special_tokens=False)["input_ids"].to(device)
            with torch.inference_mode():
                out = model(input_ids=ids, use_cache=False, output_hidden_states=True)
                hs = getattr(out, "hidden_states", None)
                if hs is not None:
                    hs_probe = {
                        "tested": True,
                        "num_hidden_states": len(hs),
                        "shapes": [list(h.shape) for h in hs[:4]] + (["..."] if len(hs) > 5 else []) + [list(hs[-1].shape)],
                        "dtype": str(hs[0].dtype),
                        "all_finite": bool(all(torch.isfinite(h).all().item() for h in hs)),
                        "last_equals_final_norm_check": False,
                    }
                    # Check whether hidden_states[-1] differs from raw decoder output (indicates final RMSNorm)
                    captured = []

                    def _cap(mod, inp, out_t):
                        t = out_t[0] if isinstance(out_t, tuple) else out_t
                        captured.append(t.detach().float().cpu())

                    h = decoder_layers[-1].register_forward_hook(_cap)
                    try:
                        out2 = model(input_ids=ids, use_cache=False, output_hidden_states=True)
                        last_hs = out2.hidden_states[-1].detach().float().cpu()
                    finally:
                        h.remove()
                    if captured:
                        diff = float((last_hs - captured[0]).abs().max().item())
                        hs_probe["last_hs_minus_last_block_max_abs"] = diff
                        hs_probe["last_equals_final_norm_check"] = diff > 1e-4
                else:
                    hs_probe = {"tested": True, "num_hidden_states": 0, "note": "output_hidden_states returned None"}
            del out
        except Exception as exc:
            hs_probe = {"tested": True, "error": str(exc)}

    total_params = int(sum(p.numel() for p in model.parameters()))
    return {
        "model_class": type(model).__name__,
        "model_type": getattr(cfg, "model_type", None),
        "text_model_type": getattr(text_cfg, "model_type", None),
        "total_parameters": total_params,
        "decoder_layers_path": decoder_layers_path,
        "num_hidden_layers": int(text_cfg.num_hidden_layers),
        "hidden_size": int(text_cfg.hidden_size),
        "intermediate_size": int(getattr(text_cfg, "intermediate_size", 0)),
        "vocab_size": int(getattr(text_cfg, "vocab_size", 0)),
        "num_attention_heads": int(getattr(text_cfg, "num_attention_heads", 0)),
        "num_key_value_heads": int(getattr(text_cfg, "num_key_value_heads", 0)),
        "head_dim": int(getattr(text_cfg, "head_dim", 0)),
        "full_attention_interval": getattr(text_cfg, "full_attention_interval", None),
        "linear_num_key_heads": getattr(text_cfg, "linear_num_key_heads", None),
        "linear_num_value_heads": getattr(text_cfg, "linear_num_value_heads", None),
        "linear_key_head_dim": getattr(text_cfg, "linear_key_head_dim", None),
        "linear_value_head_dim": getattr(text_cfg, "linear_value_head_dim", None),
        "linear_conv_kernel_dim": getattr(text_cfg, "linear_conv_kernel_dim", None),
        "tie_word_embeddings": getattr(text_cfg, "tie_word_embeddings", None),
        "layer_types": layer_types,
        "top_level_modules": top_modules,
        "special_modules": {k: v[:20] for k, v in special_modules.items()},
        "special_module_counts": {k: len(v) for k, v in special_modules.items()},
        "hidden_states_probe": hs_probe,
        "layers": layer_summaries,
    }


def plot_architecture_map(inventory: dict[str, Any], out_path: Path) -> Path:
    apply_style()
    layers = inventory["layers"]
    n = len(layers)
    fig, ax = plt.subplots(figsize=(11.5, 2.8))
    color_map = {"linear_attention": "#1f77b4", "full_attention": "#d95f02"}
    for item in layers:
        idx = item["layer_index"]
        lt = item["declared_layer_type"]
        ax.bar(idx, 1.0, width=0.82, color=color_map.get(lt, "#7f7f7f"), edgecolor="white")
    from matplotlib.patches import Patch

    legend = [
        Patch(facecolor="#1f77b4", label=f"Linear Attention / Gated DeltaNet ({sum(1 for l in layers if l['declared_layer_type']=='linear_attention')})"),
        Patch(facecolor="#d95f02", label=f"Full Attention ({sum(1 for l in layers if l['declared_layer_type']=='full_attention')})"),
    ]
    ax.set_xticks(range(0, n, 2))
    ax.set_yticks([])
    ax.set_xlabel("Decoder Layer Index")
    ax.set_title(f"{inventory['model_class']} — Hybrid Block Layout ({n} Layers, d={inventory['hidden_size']})")
    ax.legend(handles=legend, loc="upper center", bbox_to_anchor=(0.5, -0.32), ncol=2)
    return save_fig(fig, out_path)


def write_architecture_markdown(inventory: dict[str, Any], out_path: Path) -> Path:
    lines = [
        "# Qwen3.5-4B Architecture Inventory",
        "",
        f"- **Model class:** `{inventory['model_class']}`",
        f"- **Model type / text type:** `{inventory['model_type']}` / `{inventory['text_model_type']}`",
        f"- **Total parameters (loaded object):** {inventory['total_parameters']:,}",
        f"- **Decoder layers path:** `{inventory['decoder_layers_path']}`",
        f"- **Number of layers:** {inventory['num_hidden_layers']}",
        f"- **Hidden size:** {inventory['hidden_size']}",
        f"- **Intermediate (MLP) size:** {inventory['intermediate_size']}",
        f"- **Vocab size:** {inventory['vocab_size']}",
        f"- **Full attention heads / KV heads / head_dim:** {inventory['num_attention_heads']} / {inventory['num_key_value_heads']} / {inventory['head_dim']}",
        f"- **Linear attention (Gated DeltaNet) K/V heads & dims:** K={inventory['linear_num_key_heads']}×{inventory['linear_key_head_dim']}, V={inventory['linear_num_value_heads']}×{inventory['linear_value_head_dim']}, conv_kernel={inventory['linear_conv_kernel_dim']}",
        f"- **Tied word embeddings:** {inventory['tie_word_embeddings']}",
        "",
        "## Hidden-State Probe",
        f"- `output_hidden_states=True` tested: {inventory['hidden_states_probe'].get('tested')}",
        f"- Number of hidden states returned: {inventory['hidden_states_probe'].get('num_hidden_states')}",
        f"- Shapes (sample): `{inventory['hidden_states_probe'].get('shapes')}`",
        f"- All finite: {inventory['hidden_states_probe'].get('all_finite')}",
        f"- Last hidden state has final norm applied (diff vs last block output > 1e-4): {inventory['hidden_states_probe'].get('last_equals_final_norm_check')}",
        "",
        "## Layer Breakdown",
        "| Layer | Type | Module Class | Params | Submodules |",
        "|---:|---|---|---:|---|",
    ]
    for lyr in inventory["layers"]:
        sub = ", ".join(f"{c['name']}:{c['class']}" for c in lyr["children"])
        lines.append(f"| {lyr['layer_index']} | `{lyr['declared_layer_type']}` | `{lyr['module_class']}` | {lyr['num_params']:,} | {sub} |")
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return out_path


def run_architecture_inspection(cfg: Any, logger: logging.Logger) -> dict[str, Any]:
    lm = load_model(cfg, logger)
    device = next(lm.model.parameters()).device
    inventory = inspect_loaded_model(
        lm.model, lm.decoder_layers, lm.decoder_layers_path, tokenizer=lm.tokenizer, device=device
    )
    inventory["load_class_used"] = lm.load_class_used
    inventory["dtype_tested"] = lm.dtype_str
    inventory["device_tested"] = lm.device_str
    inventory["loading_info"] = lm.loading_info
    del lm

    interp_dir = cfg.resolve_path("results_interp_dir")
    viz_dir = cfg.resolve_path("results_viz_dir")
    json_path = write_json(interp_dir / "architecture_inventory.json", inventory)
    md_path = write_architecture_markdown(inventory, interp_dir / "architecture_report.md")
    png_path = plot_architecture_map(inventory, viz_dir / "architecture_layout.png")
    logger.info("Architecture inspection saved: %s, %s, %s", json_path, md_path, png_path)
    return {
        "inventory_json": str(json_path),
        "report_md": str(md_path),
        "plot_png": str(png_path),
        "summary": {
            "model_class": inventory["model_class"],
            "load_class_used": inventory["load_class_used"],
            "decoder_layers_path": inventory["decoder_layers_path"],
            "num_layers": inventory["num_hidden_layers"],
            "hidden_size": inventory["hidden_size"],
            "num_hidden_states": inventory["hidden_states_probe"].get("num_hidden_states"),
            "inventory_json": str(json_path),
        },
    }
