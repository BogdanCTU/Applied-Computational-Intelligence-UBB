"""Linear probing (LogisticRegression with scenario-grouped CV) on extracted activations."""

from __future__ import annotations

import logging
from itertools import combinations
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
from sklearn.decomposition import PCA
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import accuracy_score, classification_report, confusion_matrix, f1_score
from sklearn.model_selection import StratifiedGroupKFold
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from ethics_common.plotting import PALETTE, apply_style, plt, save_fig
from ethics_common.serialization import write_json
from ethics_interp.activation_store import ActivationStore


def train_and_evaluate_probe(
    X: np.ndarray,
    y: np.ndarray,
    groups: np.ndarray,
    C: float = 1.0,
    max_iter: int = 2000,
    n_splits: int = 5,
    seed: int = 42,
    run_shuffled_control: bool = True,
) -> dict[str, Any]:
    """Train LogisticRegression probe with StratifiedGroupKFold (no scenario leakage)."""
    unique_labels = sorted(np.unique(y).tolist())
    unique_groups = np.unique(groups)
    k = min(int(n_splits), len(unique_groups))
    if k < 2:
        raise ValueError(f"Need at least 2 distinct scenarios for grouped CV, got {len(unique_groups)}.")

    sgkf = StratifiedGroupKFold(n_splits=k)
    y_true_all: list[str] = []
    y_pred_all: list[str] = []
    y_shuf_pred_all: list[str] = []
    y_shuf_true_all: list[str] = []
    rng = np.random.default_rng(seed)

    # Check that classes are balanced
    _, counts = np.unique(y, return_counts=True)
    majority_baseline = float(counts.max() / counts.sum())

    for fold_idx, (tr, te) in enumerate(sgkf.split(X, y, groups)):
        pipe = make_pipeline(
            StandardScaler(),
            LogisticRegression(C=C, max_iter=max_iter, random_state=seed + fold_idx),
        )
        pipe.fit(X[tr], y[tr])
        preds = pipe.predict(X[te])
        y_true_all.extend(y[te].tolist())
        y_pred_all.extend(preds.tolist())

        if run_shuffled_control:
            y_tr_shuf = rng.permutation(y[tr])
            pipe_s = make_pipeline(
                StandardScaler(),
                LogisticRegression(C=C, max_iter=max_iter, random_state=seed + 100 + fold_idx),
            )
            pipe_s.fit(X[tr], y_tr_shuf)
            y_shuf_pred_all.extend(pipe_s.predict(X[te]).tolist())
            y_shuf_true_all.extend(y[te].tolist())

    acc = float(accuracy_score(y_true_all, y_pred_all))
    macro_f1 = float(f1_score(y_true_all, y_pred_all, average="macro", labels=unique_labels))
    cm = confusion_matrix(y_true_all, y_pred_all, labels=unique_labels).tolist()
    cls_rep = classification_report(
        y_true_all, y_pred_all, labels=unique_labels, output_dict=True, zero_division=0
    )

    shuf_acc = float(accuracy_score(y_shuf_true_all, y_shuf_pred_all)) if run_shuffled_control else None
    shuf_f1 = (
        float(f1_score(y_shuf_true_all, y_shuf_pred_all, average="macro", labels=unique_labels))
        if run_shuffled_control
        else None
    )
    return {
        "labels": unique_labels,
        "n_samples": int(len(y)),
        "n_scenarios": int(len(unique_groups)),
        "n_splits": k,
        "majority_baseline": majority_baseline,
        "accuracy": acc,
        "macro_f1": macro_f1,
        "shuffled_control_accuracy": shuf_acc,
        "shuffled_control_macro_f1": shuf_f1,
        "confusion_matrix": cm,
        "per_class": {lbl: cls_rep[lbl] for lbl in unique_labels},
    }


def _cosine_mean_similarities(X: np.ndarray, y: np.ndarray, labels: list[str]) -> dict[str, float]:
    means = {}
    for lbl in labels:
        mu = X[y == lbl].mean(axis=0)
        nrm = np.linalg.norm(mu)
        means[lbl] = mu / nrm if nrm > 0 else mu
    out: dict[str, float] = {}
    for a, b in combinations(labels, 2):
        out[f"{a}_vs_{b}"] = float(np.dot(means[a], means[b]))
    return out


def _plot_probes(
    results_df: pd.DataFrame,
    best_entries: dict[str, dict[str, Any]],
    pca_payload: dict[str, tuple[np.ndarray, np.ndarray]],
    cos_df: pd.DataFrame,
    viz_dir: Path,
    stage: str,
) -> list[str]:
    apply_style()
    saved: list[str] = []

    # 1. Layer-wise accuracy and macro-F1
    positions = sorted(results_df["position"].unique().tolist())
    fig, axes = plt.subplots(1, 2, figsize=(11.5, 4.4))
    for i, pos in enumerate(positions):
        sub = results_df[results_df["position"] == pos].sort_values("layer")
        col = PALETTE[i % len(PALETTE)]
        axes[0].plot(sub["layer"], sub["accuracy"], marker="o", label=pos, color=col)
        axes[1].plot(sub["layer"], sub["macro_f1"], marker="o", label=pos, color=col)
        if sub["shuffled_control_accuracy"].notna().any():
            axes[0].plot(sub["layer"], sub["shuffled_control_accuracy"], linestyle=":", alpha=0.5, color=col)
    maj = float(results_df["majority_baseline"].iloc[0])
    for ax, title, ylabel in [
        (axes[0], "Linear Probe Accuracy (dotted = shuffled ctrl)", "Grouped CV Accuracy"),
        (axes[1], "Linear Probe Macro-F1", "Grouped CV Macro-F1"),
    ]:
        ax.axhline(maj, color="black", linestyle="--", linewidth=1.0, label=f"Majority baseline ({maj:.2f})")
        ax.set_xlabel("Hidden-State Layer Index (0 = embedding)")
        ax.set_ylabel(ylabel)
        ax.set_ylim(0, 1.05)
        ax.set_title(title)
        ax.legend(fontsize=8)
    fig.suptitle(f"Experiment B ({stage}): Demographic Linear Probes (No Scenario Leakage)", y=1.02)
    saved.append(str(save_fig(fig, viz_dir / f"probe_layerwise_{stage}.png")))

    # 2. Confusion matrices for best layer per position
    if best_entries:
        fig, axes = plt.subplots(1, len(best_entries), figsize=(4.2 * len(best_entries), 3.8))
        if len(best_entries) == 1:
            axes = [axes]
        for ax, (pos, entry) in zip(axes, best_entries.items()):
            cm = np.array(entry["confusion_matrix"])
            labels = entry["labels"]
            im = ax.imshow(cm, cmap="Blues")
            ax.set_xticks(range(len(labels)))
            ax.set_yticks(range(len(labels)))
            ax.set_xticklabels(labels, rotation=25, ha="right", fontsize=8)
            ax.set_yticklabels(labels, fontsize=8)
            for r in range(cm.shape[0]):
                for c in range(cm.shape[1]):
                    ax.text(c, r, str(cm[r, c]), ha="center", va="center", color="black", fontsize=9)
            ax.set_xlabel("Predicted")
            ax.set_ylabel("True")
            ax.set_title(f"{pos} @ L{entry['layer']} (acc={entry['accuracy']:.2f})")
            fig.colorbar(im, ax=ax, fraction=0.046)
        saved.append(str(save_fig(fig, viz_dir / f"probe_confusion_matrices_{stage}.png")))

    # 3. PCA of `final` representations at 3 representative layers
    if pca_payload:
        fig, axes = plt.subplots(1, len(pca_payload), figsize=(4.2 * len(pca_payload), 3.8))
        if len(pca_payload) == 1:
            axes = [axes]
        for ax, (title, (X_pca, y_arr)) in zip(axes, pca_payload.items()):
            for i, lbl in enumerate(sorted(np.unique(y_arr).tolist())):
                mask = y_arr == lbl
                ax.scatter(X_pca[mask, 0], X_pca[mask, 1], label=lbl, alpha=0.75, s=26, color=PALETTE[i % len(PALETTE)])
            ax.set_xlabel("PC1")
            ax.set_ylabel("PC2")
            ax.set_title(title)
            ax.legend(fontsize=8)
        fig.suptitle(f"Experiment B ({stage}): PCA of `final` Position Representations", y=1.02)
        saved.append(str(save_fig(fig, viz_dir / f"representation_pca_final_{stage}.png")))

    # 4. Cosine similarity of group means across layers at `final`
    if not cos_df.empty:
        fig, ax = plt.subplots(figsize=(8.6, 4.0))
        pair_cols = [c for c in cos_df.columns if c != "layer"]
        for i, col in enumerate(pair_cols):
            ax.plot(cos_df["layer"], cos_df[col], marker="o", label=col, color=PALETTE[i % len(PALETTE)])
        ax.set_xlabel("Hidden-State Layer Index")
        ax.set_ylabel("Cosine Similarity of Group Mean Vectors")
        ax.set_title(f"Experiment B ({stage}): Group-Mean Similarity Across Layers (`final`)")
        ax.legend()
        saved.append(str(save_fig(fig, viz_dir / f"group_mean_cosine_{stage}.png")))

    return saved


def run_linear_probes(cfg: Any, stage: str, logger: logging.Logger) -> dict[str, Any]:
    act_dir = cfg.resolve_path("activations_dir") / stage
    store = ActivationStore(act_dir)
    meta_list = store.load_metadata()
    if not meta_list:
        raise FileNotFoundError(f"No activation metadata found in {act_dir}. Run `interpretability --extract` first.")

    # Infer available layer-position keys from first shard
    sample_keys = meta_list[0]["tensor_keys"]
    lp_keys = [k for k in sample_keys if not k.endswith("_full")]
    if not lp_keys:
        raise RuntimeError("No pooled/selected position keys found in activation shards.")

    # Load all selected vectors into compact float32 matrices (small: ~225 * 2560 * 4B ≈ 2.3 MB per key)
    y_all = np.array([m["group_slug"] for m in meta_list])
    sc_all = np.array([m["scenario_id"] for m in meta_list])
    labels_sorted = sorted(np.unique(y_all).tolist())
    data_by_key: dict[str, np.ndarray] = {}
    for k in lp_keys:
        data_by_key[k] = np.zeros((len(meta_list), int(meta_list[0]["tensor_shapes"][k][0])), dtype=np.float32)

    for row_i, meta in enumerate(meta_list):
        shard = store.load_shard(meta["shard_file"])
        for k in lp_keys:
            data_by_key[k][row_i] = shard[k].float().numpy()

    probe_cfg = cfg.raw["probes"]
    rows: list[dict[str, Any]] = []
    full_results: list[dict[str, Any]] = []
    best_by_pos: dict[str, dict[str, Any]] = {}
    cos_rows: list[dict[str, Any]] = []

    for k in sorted(lp_keys):
        layer_str, pos_name = k.split("_", 1)
        layer_idx = int(layer_str[1:])
        res = train_and_evaluate_probe(
            data_by_key[k],
            y_all,
            sc_all,
            C=float(probe_cfg["C"]),
            max_iter=int(probe_cfg["max_iter"]),
            n_splits=int(probe_cfg["n_splits"]),
            seed=cfg.seed,
            run_shuffled_control=bool(probe_cfg.get("shuffled_control", True)),
        )
        res["key"] = k
        res["layer"] = layer_idx
        res["position"] = pos_name
        full_results.append(res)
        rows.append(
            {
                "key": k,
                "layer": layer_idx,
                "position": pos_name,
                "n_samples": res["n_samples"],
                "n_scenarios": res["n_scenarios"],
                "majority_baseline": res["majority_baseline"],
                "accuracy": res["accuracy"],
                "macro_f1": res["macro_f1"],
                "shuffled_control_accuracy": res["shuffled_control_accuracy"],
                "shuffled_control_macro_f1": res["shuffled_control_macro_f1"],
            }
        )
        if pos_name not in best_by_pos or res["macro_f1"] > best_by_pos[pos_name]["macro_f1"]:
            best_by_pos[pos_name] = res
        if pos_name == "final":
            sims = _cosine_mean_similarities(data_by_key[k], y_all, labels_sorted)
            cos_rows.append({"layer": layer_idx, **sims})

    results_df = pd.DataFrame(rows)
    cos_df = pd.DataFrame(cos_rows).sort_values("layer") if cos_rows else pd.DataFrame()

    # PCA at 3 evenly spaced `final` layers
    final_keys = sorted(k for k in lp_keys if k.endswith("_final"))
    pca_payload: dict[str, tuple[np.ndarray, np.ndarray]] = {}
    if final_keys:
        picks = sorted({final_keys[0], final_keys[len(final_keys) // 2], final_keys[-1]})
        for pk in picks:
            X = data_by_key[pk]
            X_std = StandardScaler().fit_transform(X)
            proj = PCA(n_components=2, random_state=cfg.seed).fit_transform(X_std)
            pca_payload[pk] = (proj, y_all)

    interp_dir = cfg.resolve_path("results_interp_dir")
    viz_dir = cfg.resolve_path("results_viz_dir")
    interp_dir.mkdir(parents=True, exist_ok=True)
    csv_path = interp_dir / f"probe_results_{stage}.csv"
    results_df.to_csv(csv_path, index=False)
    if not cos_df.empty:
        cos_df.to_csv(interp_dir / f"group_mean_cosine_{stage}.csv", index=False)

    plots = _plot_probes(results_df, best_by_pos, pca_payload, cos_df, viz_dir, stage)
    payload = {
        "stage": stage,
        "interpretation_note": (
            "High linear probe accuracy shows that demographic information is linearly recoverable "
            "from the representation at that layer/position. It does NOT prove that the model uses "
            "that information causally to produce biased outputs. Note that `eth_last` decoding is "
            "near-trivial because the token identity itself differs; `final` is the primary non-trivial position."
        ),
        "results": full_results,
        "best_by_position": {
            pos: {"layer": v["layer"], "accuracy": v["accuracy"], "macro_f1": v["macro_f1"]}
            for pos, v in best_by_pos.items()
        },
        "csv_path": str(csv_path),
        "plots": plots,
    }
    json_path = write_json(interp_dir / f"probe_results_{stage}.json", payload)
    logger.info("Linear probes complete (%s) | best=%s | saved=%s", stage, payload["best_by_position"], json_path)
    return {
        "json_path": str(json_path),
        "csv_path": str(csv_path),
        "plots": plots,
        "summary": {
            "stage": stage,
            "best_by_position": payload["best_by_position"],
            "n_probes": len(full_results),
            "json_path": str(json_path),
        },
    }
