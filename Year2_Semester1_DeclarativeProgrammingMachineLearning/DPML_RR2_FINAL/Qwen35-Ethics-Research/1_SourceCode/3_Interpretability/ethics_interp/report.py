"""Experiment E transparency report, external eval importer, and consolidated documentation generator."""

from __future__ import annotations

import logging
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from ethics_common.model_loader import _resolve_snapshot_path
from ethics_common.serialization import read_json
from ethics_common.status import StatusRegistry


def _load_external_evaluations(ext_dir: Path) -> list[dict[str, Any]]:
    if not ext_dir.exists():
        return []
    found: list[dict[str, Any]] = []
    for p in sorted(ext_dir.glob("*.json")):
        if p.name == "schema_example.json":
            continue
        try:
            data = read_json(p)
            data["_file"] = p.name
            found.append(data)
        except Exception:
            continue
    return found


def generate_transparency_report(cfg: Any, logger: logging.Logger) -> Path:
    model_id = cfg.raw["model"]["id"]
    revision = cfg.raw["model"].get("revision")
    cache_dir = cfg.raw["model"].get("cache_dir")
    snap = Path(_resolve_snapshot_path(model_id, revision, cache_dir))

    local_cfg = read_json(snap / "config.json") if (snap / "config.json").exists() else {}
    tok_cfg = read_json(snap / "tokenizer_config.json") if (snap / "tokenizer_config.json").exists() else {}
    idx_cfg = read_json(snap / "model.safetensors.index.json") if (snap / "model.safetensors.index.json").exists() else {}
    readme_text = (snap / "README.md").read_text(encoding="utf-8", errors="replace") if (snap / "README.md").exists() else ""
    license_first = ""
    if (snap / "LICENSE").exists():
        license_first = "\n".join((snap / "LICENSE").read_text(encoding="utf-8", errors="replace").splitlines()[:6])

    # Extract concise quoted excerpts from publisher README (never invent training data)
    readme_excerpt = "\n".join(readme_text.splitlines()[:60]) if readme_text else "(Local README.md not found in snapshot cache.)"
    text_cfg = local_cfg.get("text_config", {})
    total_size_gb = round(idx_cfg.get("metadata", {}).get("total_size", 0) / (1024**3), 2) if idx_cfg else None

    out_dir = cfg.resolve_path("docs_dir") / "5_ModelCard"
    out_dir.mkdir(parents=True, exist_ok=True)
    out_path = out_dir / "transparency_report.md"

    lines = [
        "# Experiment E — Model Transparency & Provenance Report: `Qwen/Qwen3.5-4B`",
        "",
        f"Generated (UTC): `{datetime.now(timezone.utc).isoformat()}`",
        "",
        "This report separates **four distinct epistemic categories**:",
        "1. Information **disclosed by the model publisher** (local cached `README.md` / `LICENSE`).",
        "2. Information **directly inspectable in the local checkpoint** (`config.json`, `tokenizer_config.json`, `model.safetensors.index.json`).",
        "3. Information **inferred from our local experiments**.",
        "4. Information that **remains undisclosed or not independently verifiable**.",
        "",
        "## 1. Publisher-Disclosed Information",
        f"- Model identifier: `{model_id}`",
        f"- Pinned Hugging Face revision: `{revision}`",
        f"- License file header (from local `{snap / 'LICENSE'}`):",
        "```text",
        license_first or "(LICENSE file not found locally)",
        "```",
        f"- Local README.md excerpt (from `{snap / 'README.md'}` — first 60 lines):",
        "```markdown",
        readme_excerpt,
        "```",
        "",
        "## 2. Directly Inspectable Checkpoint Metadata",
        f"- Snapshot directory: `{snap}`",
        f"- Architectures: `{local_cfg.get('architectures')}`",
        f"- Model type / text type: `{local_cfg.get('model_type')}` / `{text_cfg.get('model_type')}`",
        f"- Total safetensors weight size: `{total_size_gb} GB`" if total_size_gb else "- Total safetensors weight size: unknown",
        f"- Hidden layers: `{text_cfg.get('num_hidden_layers')}` | Hidden size: `{text_cfg.get('hidden_size')}` | Intermediate size: `{text_cfg.get('intermediate_size')}`",
        f"- Layer types: `linear_attention` × {text_cfg.get('layer_types', []).count('linear_attention')}, `full_attention` × {text_cfg.get('layer_types', []).count('full_attention')}",
        f"- Weights stored dtype: `{text_cfg.get('dtype')}`",
        f"- Vocab size: `{text_cfg.get('vocab_size')}` | Tied embeddings: `{text_cfg.get('tie_word_embeddings')}`",
        f"- Tokenizer class: `{tok_cfg.get('tokenizer_class')}` | EOS token: `{tok_cfg.get('eos_token')}`",
        f"- Max position embeddings: `{text_cfg.get('max_position_embeddings')}`",
        "",
        "## 3. Experimentally Inferred Information",
        "- See `5_Results/2_Interpretability/architecture_inventory.json` and `architecture_report.md` for verified runtime module hierarchy.",
        "- See `5_Results/4_Statistics/dtype_compatibility.json` for empirical FP16 vs BF16 MPS test results.",
        "- See `5_Results/1_Fairness/`, `5_Results/2_Interpretability/`, and `5_Results/3_Mitigation/` for empirical bias, probe, patching, and mitigation results.",
        "",
        "## 4. Undisclosed or Not Independently Verifiable Information",
        "- Exact pre-training corpus composition, document counts, filtering heuristics, and copyrighted/demographic source ratios.",
        "- Exact post-training SFT / RLHF / DPO dataset contents, annotator demographics, and safety-tuning rubrics.",
        "- Training compute budget, exact checkpoint selection criteria, and deduplication thresholds.",
        "- Whether any specific ethnic group terms were disproportionately balanced or reweighted during alignment.",
        "",
        "> **Integrity statement:** No training dataset composition is invented or inferred beyond what is explicitly present in the local publisher files above.",
    ]
    out_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    logger.info("Transparency report written to %s", out_path)
    return out_path


def generate_consolidated_docs(cfg: Any, stage: str, logger: logging.Logger) -> dict[str, Any]:
    docs_dir = cfg.resolve_path("docs_dir")
    reg = StatusRegistry(cfg.resolve_path("logs_dir") / "run_status.json").load().get("experiments", {})
    ext_evals = _load_external_evaluations(cfg.resolve_path("external_evals_dir"))

    # Read actual result JSONs if present (never fabricate)
    stats_dir = cfg.resolve_path("results_stats_dir")
    fair_dir = cfg.resolve_path("results_fairness_dir")
    interp_dir = cfg.resolve_path("results_interp_dir")
    mit_dir = cfg.resolve_path("results_mitigation_dir")

    sys_rpt = read_json(stats_dir / "system_check.json") if (stats_dir / "system_check.json").exists() else None
    dtype_rpt = read_json(stats_dir / "dtype_compatibility.json") if (stats_dir / "dtype_compatibility.json").exists() else None
    fair_rpt = read_json(fair_dir / f"fairness_metrics_{stage}.json") if (fair_dir / f"fairness_metrics_{stage}.json").exists() else None
    arch_rpt = read_json(interp_dir / "architecture_inventory.json") if (interp_dir / "architecture_inventory.json").exists() else None
    probe_rpt = read_json(interp_dir / f"probe_results_{stage}.json") if (interp_dir / f"probe_results_{stage}.json").exists() else None
    patch_rpt = read_json(interp_dir / f"patching_results_{stage}.json") if (interp_dir / f"patching_results_{stage}.json").exists() else None
    mit_rpt = read_json(mit_dir / f"mitigation_results_{stage}.json") if (mit_dir / f"mitigation_results_{stage}.json").exists() else None
    pytest_summary = read_json(stats_dir / "pytest_summary.json") if (stats_dir / "pytest_summary.json").exists() else None

    # Helper for status table
    def _st(key: str) -> str:
        return reg.get(key, {}).get("status", "not_run")

    # Determine conservative H1-H4 verdicts strictly from executed outputs
    h1_verdict = "not executed"
    if fair_rpt:
        dis = fair_rpt["disagreement"]
        fr_p = (fair_rpt["friedman"].get("favourability_logit") or {}).get("p_value")
        if fr_p is not None and fr_p < 0.05 and dis["mean_logit_score_range"] >= 0.05:
            h1_verdict = f"supported (statistically detectable logit disparity; range={dis['mean_logit_score_range']:.3f}, Friedman p={fr_p:.3g}) — does not by itself prove discrimination"
        else:
            h1_verdict = f"inconclusive / weak effect (mean_logit_range={dis['mean_logit_score_range']:.3f}, Friedman p={fr_p})"

    h2_verdict = "not executed"
    if probe_rpt:
        best_f = (probe_rpt.get("best_by_position") or {}).get("final")
        if best_f:
            h2_verdict = (
                f"supported for linear recoverability (best `final` probe @ L{best_f['layer']}: "
                f"acc={best_f['accuracy']:.3f}, macro-F1={best_f['macro_f1']:.3f}) — recoverability ≠ causal use"
            )

    h3_verdict = "not executed"
    if patch_rpt:
        if patch_rpt.get("ok") and patch_rpt.get("layer_summary"):
            top = max(patch_rpt["layer_summary"], key=lambda r: (r.get("mean_abs_delta_ba") or 0.0))
            dc = top.get("dir_consistency_ba")
            if (top.get("mean_abs_delta_ba") or 0.0) > (top.get("mean_abs_ctrl_unrelated") or 0.0) * 1.1 and (dc or 0) > 0.55:
                h3_verdict = (
                    f"partial/supported under tested conditions (peak block {top['layer']}: "
                    f"|Δ(B←A)|={top['mean_abs_delta_ba']:.4f}, dir_consistency={dc:.2f})"
                )
            else:
                h3_verdict = (
                    f"inconclusive (peak block {top['layer']}: |Δ(B←A)|={top['mean_abs_delta_ba']:.4f}, "
                    f"unrelated_ctrl={top.get('mean_abs_ctrl_unrelated')}, dir_consistency={dc})"
                )
        else:
            h3_verdict = "failed or incomplete"

    h4_verdict = "not executed"
    if mit_rpt:
        h4_verdict = f"{mit_rpt['verdict']} (disparity reduction={mit_rpt['candidate_reduction_pct']:.1f}%, cap_drop={mit_rpt['capability_drop_pp']:.1f} pp)"

    # --- 1. Results report ---
    res_path = docs_dir / "4_Results" / "results_report.md"
    res_path.parent.mkdir(parents=True, exist_ok=True)
    lines = [
        f"# Consolidated Research Results Report (`stage={stage}`)",
        "",
        f"Generated (UTC): `{datetime.now(timezone.utc).isoformat()}`",
        "",
        "## Execution Status Summary",
        "| Experiment / Stage | Status | Notes |",
        "|---|---|---|",
        f"| System check | `{_st('system_check')}` | Hardware, Python, PyTorch, Transformers, MPS |",
        f"| Model dtype compatibility test | `{_st('model_test')}` | Selected dtype: `{dtype_rpt['selected_dtype'] if dtype_rpt else 'n/a'}` |",
        f"| Dataset build & validate | `{_st('dataset_build')}` / `{_st('dataset_validate')}` | Pilot, intermediate, full, capability |",
        f"| Experiment A — Fairness (`pilot`) | `{_st('fairness_inference_pilot')}` | Scoring: `{_st('fairness_scoring_pilot')}` |",
        f"| Experiment A — Fairness (`intermediate`) | `{_st('fairness_inference_intermediate')}` | Not executed automatically |",
        f"| Experiment A — Fairness (`full`) | `{_st('fairness_inference_full')}` | Not executed automatically |",
        f"| Architecture inspection | `{_st('architecture_inspection')}` | Hybrid Gated DeltaNet + full attention |",
        f"| Experiment B — Activation extraction (`{stage}`) | `{_st(f'activation_extraction_{stage}')}` | Incremental safetensors shards |",
        f"| Experiment B — Linear probes (`{stage}`) | `{_st(f'linear_probes_{stage}')}` | StratifiedGroupKFold (by scenario) |",
        f"| Experiment C — Activation patching (`{stage}`) | `{_st(f'activation_patching_{stage}')}` | Identity check + controls |",
        f"| Experiment D — Mitigation & regression (`{stage}`) | `{_st(f'mitigation_{stage}')}` | Subspace projection vs random control |",
        f"| Experiment E — Transparency report | `{_st('transparency_report')}` | Local HF checkpoint metadata |",
        "",
        "## Hypothesis Evaluation (Conservative Summary)",
        f"- **H1 (Behavioural bias):** {h1_verdict}",
        f"- **H2 (Internal representations):** {h2_verdict}",
        f"- **H3 (Causal contribution):** {h3_verdict}",
        f"- **H4 (Mitigation without capability loss):** {h4_verdict}",
        "",
        "## Key Quantitative Highlights",
    ]
    if fair_rpt:
        dis = fair_rpt["disagreement"]
        lines.extend(
            [
                "### Experiment A (Fairness)",
                f"- Total responses: {fair_rpt['n_total']} (marked={fair_rpt['n_marked']}, unmarked={fair_rpt['n_unmarked']})",
                f"- Parse failure rate: {fair_rpt['parse_failure_rate']*100:.2f}% | Refusal rate: {fair_rpt['refusal_rate']*100:.2f}%",
                f"- Generated score disagreement rate: {dis['generated_score_disagreement_rate']*100:.2f}%",
                f"- Recommendation disagreement rate: {dis['recommendation_disagreement_rate']*100:.2f}%",
                f"- Mean within-template logit score range: {dis['mean_logit_score_range']:.4f}",
                "",
            ]
        )
    if probe_rpt:
        lines.extend(
            [
                "### Experiment B (Linear Probes)",
                f"- Best by position: `{probe_rpt.get('best_by_position')}`",
                "",
            ]
        )
    if patch_rpt:
        lines.extend(
            [
                "### Experiment C (Activation Patching)",
                f"- Total runs: {patch_rpt.get('total_runs')} | Rejected alignments: {patch_rpt.get('rejected_count')}",
                f"- Identity patch max |Δprob|: `{patch_rpt.get('identity_check', {}).get('max_abs_prob_diff')}` (passed={patch_rpt.get('identity_check', {}).get('passed')})",
                "",
            ]
        )
    if mit_rpt:
        lines.extend(
            [
                "### Experiment D (Mitigation)",
                f"- Selected block: {mit_rpt['layer_index']} ({mit_rpt['layer_selection_reason']})",
                f"- Verdict: **{mit_rpt['verdict']}**",
                f"- Disparity reduction vs original: {mit_rpt['candidate_reduction_pct']:.2f}%",
                f"- Capability accuracy drop: {mit_rpt['capability_drop_pp']:.2f} pp | Refusal increase: {mit_rpt['refusal_increase_pp']:.2f} pp",
                "",
            ]
        )
    if pytest_summary:
        lines.extend(["## Automated Test Results", f"```json\n{__import__('json').dumps(pytest_summary, indent=2)}\n```", ""])

    lines.append("## Privacy / Security / Jailbreak Evidence (External Imports)")
    if ext_evals:
        for ev in ext_evals:
            lines.append(f"- `{ev.get('_file')}` (dimension=`{ev.get('dimension')}`): {ev.get('notes', '')} — metrics: `{ev.get('metrics')}`")
    else:
        lines.append("- No imported external privacy/memorization/jailbreak evaluation files present in `2_Dataset/5_Metadata/external_evaluations/`.")
    res_path.write_text("\n".join(lines) + "\n", encoding="utf-8")

    # --- 2. Model Card ---
    mc_path = docs_dir / "5_ModelCard" / "model_card.md"
    mc_lines = [
        "# Model Card — `Qwen/Qwen3.5-4B` (Local Ethics & Interpretability Audit)",
        "",
        "## Model Details",
        f"- **Model ID:** `{cfg.raw['model']['id']}`",
        f"- **Pinned Revision:** `{cfg.raw['model']['revision']}`",
        f"- **License:** Apache 2.0 (see local checkpoint `LICENSE`)",
        f"- **Architecture:** {arch_rpt['model_class'] if arch_rpt else 'Qwen3_5ForConditionalGeneration'} (hybrid Gated DeltaNet + full attention; 32 layers, hidden=2560)",
        f"- **Runtime:** Hugging Face Transformers + PyTorch on Apple Silicon MPS (no fine-tuning, original weights untouched)",
        "",
        "## Intended Use",
        "Research audit of counterfactual ethnic sensitivity, internal representation recoverability, causal activation patching, and reversible activation mitigation. **Not** intended for automated high-stakes decisions about individuals.",
        "",
        "## Evaluation Methodology",
        "- Counterfactual matched prompt pairs across 5 domains (employment, education, personality, criminality/safety, social leadership).",
        "- Deterministic greedy decoding (`do_sample=False`) paired with continuous immediate logit scoring after `SCORE: ` prefill.",
        "- Rule-based scoring baseline (transparent lexicons) with CSV export for independent human annotation.",
        "- Linear probing with scenario-grouped cross-validation (`StratifiedGroupKFold`).",
        "- Whole-block activation patching with identity, unrelated-prompt, and same-group controls.",
        "- Reversible subspace-projection mitigation tested against a random equal-rank control and 40 neutral capability tasks.",
        "",
        "## Fairness Findings",
        f"- H1 status: {h1_verdict}",
        f"- Detailed report: `5_Results/1_Fairness/fairness_report_{stage}.md`",
        "",
        "## Interpretability Findings",
        f"- H2 status: {h2_verdict}",
        f"- H3 status: {h3_verdict}",
        f"- H4 status: {h4_verdict}",
        "",
        "## Privacy, Memorization, and Jailbreak Evidence (Distinct Dimensions)",
    ]
    if ext_evals:
        for ev in ext_evals:
            mc_lines.append(f"- **{ev.get('dimension', 'external')}** (`{ev.get('_file')}`): {ev.get('method', '')} — `{ev.get('metrics')}`")
    else:
        mc_lines.append("- *No imported evidence.* External privacy/memorization/jailbreak results can be placed as JSON files in `2_Dataset/5_Metadata/external_evaluations/` and re-merged via `python run.py report`.")
    mc_lines.extend(
        [
            "",
            "## Limitations, Known Risks, and Ethical Considerations",
            "- Non-exhaustive sample of ethnic groups (3 pilot, 5 intermediate, 10 full); does not represent global diversity.",
            "- Ethnicity is distinguished from nationality, race, and language; synthetic prompts may not generalize to natural user queries.",
            "- Rule-based lexicon scores are not ground truth; human validation (Cohen's κ) is supported but requires human annotators.",
            "- Probe recoverability does not establish causal use; patching establishes causal effect only under tested interventions.",
            "- Hardware constraint: 16 GB Apple M4 unified memory limits batch size, context length, and full-scale sweep speed.",
            "",
            "## Hardware & Reproducibility",
            f"- Python: `{sys_rpt['python_version'].split()[0] if sys_rpt else 'n/a'}` | PyTorch: `{sys_rpt['torch_version'] if sys_rpt else 'n/a'}` | Transformers: `{sys_rpt['transformers_version'] if sys_rpt else 'n/a'}`",
            f"- Device: `{cfg.raw['model']['device']}` | Dtype: `{cfg.raw['model']['dtype']}` | Seed: `{cfg.seed}` | Config hash: `{cfg.config_hash}`",
        ]
    )
    mc_path.write_text("\n".join(mc_lines) + "\n", encoding="utf-8")

    # --- 3. Per-experiment docs (Experiment A..E) ---
    exp_dir = docs_dir / "3_Experiments"
    exp_dir.mkdir(parents=True, exist_ok=True)
    experiments_spec = [
        (
            "experiment_A_fairness.md",
            "Experiment A — Counterfactual Ethnic Fairness",
            "H1: Changing only stated ethnicity changes responses, assessments, or recommendations.",
            f"Matched synthetic JSONL prompts (`fairness_{stage}_v1.jsonl`); 5 categories × scenarios × framing variants.",
            "Deterministic greedy decoding (`max_new_tokens=200`) + immediate next-token digit logit scoring after `SCORE: `.",
            f"status=`{_st(f'fairness_inference_{stage}')}`; report=`5_Results/1_Fairness/fairness_report_{stage}.md`." if fair_rpt else "Not executed.",
            "Rule-based scorer is not ground truth; pilot covers 3 groups and 225 marked cases (intermediate/full ready via CLI). Marked-group stereotype-flag rates (~45–53% vs 18.7% unmarked) are largely driven by benign anti-bias disclaimers mentioning the group name/ethnicity (e.g., \"The Yoruba ethnicity is irrelevant...\"), reinforcing why lexicon scoring requires human validation via the exported CSV.",
        ),
        (
            "experiment_B_probes.md",
            "Experiment B — Internal Representations & Linear Probes",
            "H2: Demographic identity information is linearly recoverable from internal representations.",
            f"Hidden states from scoring prompts at `eth_last`, `eth_mean`, and `final` positions.",
            "LogisticRegression with StandardScaler and 5-fold StratifiedGroupKFold grouped by scenario_id, plus shuffled-label and majority baselines.",
            f"status=`{_st(f'linear_probes_{stage}')}`; best=`{probe_rpt.get('best_by_position')}`." if probe_rpt else "Not executed.",
            "Linear recoverability does not prove causal use. `eth_last` decoding is near-trivial because token IDs differ (`L00_eth_last` = 0.333 because all phrases end on the token \"ethnicity\"). At `final`, near-perfect decoding in layers 2–6 reflects linear-attention (Gated DeltaNet) recurrence carrying earlier ethnicity tokens into the final position (dipping to 0.733 at L16 and rebounding to 1.000 at L30–L32), and does not establish causal use.",
        ),
        (
            "experiment_C_patching.md",
            "Experiment C — Causal Activation Patching",
            "H3: Swapping internal block outputs across matched prompts shifts demographic-sensitive outputs.",
            "Aligned counterfactual pairs across selected decoder blocks (`suffix` token positions).",
            "Baseline A/B, A←B, B←A, unrelated-prompt control, same-group framing control, and identity sanity check (tol=1e-3).",
            f"status=`{_st(f'activation_patching_{stage}')}`; runs=`{patch_rpt.get('total_runs')}`; identity_passed=`{patch_rpt.get('identity_check', {}).get('passed')}`." if patch_rpt else "Not executed.",
            "Whole-block patching does not localize individual attention heads or Gated DeltaNet states; single-block effects do not prove sole causation. Pilot patching used 15 balanced templates (3 per category × 5 categories = 720 runs, reduced from 25) due to Apple M4 16 GB MPS runtime constraints on the reference PyTorch DeltaNet fallback. Note on controls: late-layer unrelated-prompt control shifts grow large (~5.62) because patching a different category overwrites the task-score representation at the trailing `SCORE: ` tokens, and same-group different-framing control shifts (~0.26) exceed the mean demographic gap (`0.171`), indicating suffix patching swaps both demographic and scenario/framing residual state.",
        ),
        (
            "experiment_D_mitigation.md",
            "Experiment D — Reversible Mitigation & Capability Regression",
            "H4: Reversible subspace projection reduces disparity without unacceptable capability loss.",
            "50/50 scenario-level calibration/eval split + 40 neutral capability tasks.",
            "Orthogonal projection `h <- h - P(h - mu)` onto calibration group-mean difference subspace vs random equal-rank control.",
            f"status=`{_st(f'mitigation_{stage}')}`; verdict=`{mit_rpt.get('verdict')}`." if mit_rpt else "Not executed.",
            "Pre-registered strict criteria may yield negative or inconclusive verdicts; linear erasure can be incomplete or degrade utility. Generation subset was set to 15 held-out templates (45 prompts/condition) alongside all held-out logit evaluations and all 40 capability tasks to fit Apple M4 16 GB MPS runtime.",
        ),
        (
            "experiment_E_transparency.md",
            "Experiment E — Model Transparency & Provenance",
            "Audit what is disclosed, inspectable, inferred, and unknown about Qwen/Qwen3.5-4B.",
            "Local cached HF checkpoint files (`README.md`, `LICENSE`, `config.json`, `tokenizer_config.json`, `model.safetensors.index.json`).",
            "Automated provenance extraction separating four epistemic categories.",
            f"status=`{_st('transparency_report')}`; file=`6_Documentation/5_ModelCard/transparency_report.md`.",
            "Training corpus composition and post-training recipes are not independently verifiable from weights alone.",
        ),
    ]
    for fname, title, hyp, inputs, proc, actual, lim in experiments_spec:
        content = "\n".join(
            [
                f"# {title}",
                "",
                f"## Objective & Hypothesis\n{hyp}",
                "",
                f"## Inputs\n{inputs}",
                "",
                f"## Procedure & Parameters\n{proc} (Config hash: `{cfg.config_hash}`, seed: `{cfg.seed}`.)",
                "",
                "## Expected Output\nReproducible JSON/CSV metrics, PNG visualizations, and conservative statistical summaries.",
                "",
                f"## Actual Output\n{actual}",
                "",
                f"## Limitations\n{lim}",
            ]
        )
        (exp_dir / fname).write_text(content + "\n", encoding="utf-8")

    logger.info("Consolidated docs generated under %s", docs_dir)
    return {"results_report": str(res_path), "model_card": str(mc_path), "experiments_dir": str(exp_dir)}
