"""Unified v7.0.0 inference predictor supporting standalone methods, full classes, .cs files, .csproj, and .sln."""

from __future__ import annotations

import re
import uuid
from pathlib import Path
from typing import Any

import numpy as np

from bug_detector.config.settings import AppConfig, load_config
from bug_detector.db import BugDetectorRepository, DatabaseManager
from bug_detector.db.repository import sha256_text
from bug_detector.explainability.local_evidence import (
    compute_tree_path_contributions,
    rank_suspicious_methods,
)
from bug_detector.ml.calibration import apply_binary_decision, compute_validated_confidence
from bug_detector.ml.hybrid import apply_hybrid_policy
from bug_detector.ml.registry import load_model_bundle
from bug_detector.preprocessing.models import FileAnalysisResult, MethodAnalysis
from bug_detector.preprocessing.roslyn_bridge import RoslynPreprocessorClient

_TYPE_DECL_RE = re.compile(r"\b(?:class|struct|record|interface|enum|namespace)\s+[A-Za-z_@]", re.MULTILINE)


def _method_to_feature_record(m: MethodAnalysis) -> dict[str, Any]:
    return {
        "source_code": m.raw_source,
        "extraction_failed": bool(m.has_syntax_errors),
        "semantic_model_available": bool(m.dfg_metrics.get("semantic_model_available", 0.0) > 0.5),
        "tokens_normalized": m.tokens_normalized,
        "api_calls": m.api_calls,
        "ast_patterns": m.ast_patterns,
        "lexical_metrics": m.lexical_metrics,
        "ast_metrics": m.ast_metrics,
        "cfg_metrics": m.cfg_metrics,
        "dfg_metrics": m.dfg_metrics,
        "structural_metrics": m.structural_metrics,
        "defect_pattern_metrics": m.defect_pattern_metrics,
        "semantic_metrics": m.semantic_metrics,
    }


def _infer_source_mode(source_code: str, requested_mode: str) -> str:
    mode = (requested_mode or "auto").strip().lower()
    if mode in {"standalone_method", "method_snippet"}:
        return "standalone_method"
    if mode == "full_class":
        return "full_class"
    if mode in {"source_file", "file"}:
        return "source_file"
    # auto mode: wrap if snippet has no enclosing class/struct/record/namespace declaration
    return "source_file" if _TYPE_DECL_RE.search(source_code or "") else "standalone_method"


def _resolve_defect_category(
    verdict: str,
    triggered_findings: list[dict[str, Any]],
    candidate_findings: list[dict[str, Any]],
    specialist_category: str | None,
) -> str | None:
    if triggered_findings:
        cats = [str(f.get("category") or "") for f in triggered_findings if f.get("category")]
        if cats:
            return cats[0]
    if verdict == "CLEAN":
        return None
    if candidate_findings:
        cats = [str(f.get("category") or "") for f in candidate_findings if f.get("category")]
        if cats:
            return cats[0]
    if specialist_category:
        return specialist_category
    return "GENERAL_DEFECT"


class BugDetectorPredictor:
    """End-to-end semantic-aware hybrid C# bug detection predictor."""

    def __init__(
        self,
        model_path_or_version: str | Path | None = None,
        config: AppConfig | None = None,
    ) -> None:
        self.config = config or load_config()
        self.bundle = load_model_bundle(model_path_or_version, config=self.config)
        self.model_version: str = self.bundle.get("model_version") or (
            self.config.inference.active_model_version or "v7-unknown"
        )
        self.analyzer_version: str = str(
            self.bundle.get("analyzer_version") or getattr(self.config.inference, "analyzer_version", "roslyn-v7.0.0")
        )
        self.pipeline = self.bundle["feature_pipeline"]
        self.estimator = self.bundle["estimator"]
        self.defect_specialists = self.bundle.get("defect_specialists")
        self.calibration_bins: list[dict[str, float]] = list(self.bundle.get("confidence_calibration_bins") or [])

        use_cfg_thr = model_path_or_version is None and self.config.inference.active_model_version == self.model_version
        bundle_thr = float(self.bundle.get("decision_threshold", self.bundle.get("threshold_center", 0.5)))
        self.decision_threshold = float(self.config.thresholds.decision_threshold if use_cfg_thr else bundle_thr)
        self.threshold_low = self.decision_threshold
        self.threshold_center = self.decision_threshold
        self.threshold_high = self.decision_threshold
        self.validated_hybrid_rules: dict[str, float] = dict(self.bundle.get("validated_hybrid_rules") or {})
        self.repo = BugDetectorRepository(DatabaseManager(self.config.db_path))

    def predict_source(
        self,
        source_code: str,
        file_name: str = "Input.cs",
        input_mode: str = "paste",
        analysis_mode: str = "auto",
        persist_run: bool = True,
        roslyn_client: RoslynPreprocessorClient | None = None,
    ) -> dict[str, Any]:
        """Analyze C# source text (standalone method, full class, or .cs file) with strict binary contract."""
        effective_mode = _infer_source_mode(source_code, analysis_mode)
        own_client = roslyn_client is None
        client = roslyn_client or RoslynPreprocessorClient(self.config)
        try:
            analysis: FileAnalysisResult = client.analyze_source(
                source_code=source_code,
                file_path=file_name,
                mode=effective_mode,
                normalization=self.config.normalization,
            )
        finally:
            if own_client:
                client.close()

        return self._score_analysis_result(
            analysis=analysis,
            raw_source=source_code,
            file_name=file_name,
            input_mode=input_mode,
            analysis_mode=effective_mode,
            persist_run=persist_run,
        )

    def predict_path(
        self,
        target_path: Path | str,
        analysis_mode: str = "auto",
        input_mode: str = "cli",
        persist_run: bool = True,
        include_tests: bool = False,
        roslyn_client: RoslynPreprocessorClient | None = None,
    ) -> dict[str, Any]:
        """Unified path analyzer supporting `.cs`, `.csproj`, and `.sln` targets."""
        p = Path(target_path)
        ext = p.suffix.lower()
        mode_req = (analysis_mode or "auto").strip().lower()

        if not p.exists():
            return self._build_error_envelope(
                file_name=str(p),
                input_mode=input_mode,
                analysis_mode=mode_req if mode_req != "auto" else "source_file",
                error_message=f"Target path does not exist: {p}",
                persist_run=persist_run,
            )

        if mode_req == "auto":
            if ext == ".sln":
                resolved_mode = "sln"
            elif ext == ".csproj":
                resolved_mode = "csproj"
            elif ext == ".cs":
                resolved_mode = "source_file"
            else:
                return self._build_error_envelope(
                    file_name=p.name,
                    input_mode=input_mode,
                    analysis_mode="unsupported",
                    error_message=f"Unsupported file extension '{ext}'. Expected .cs, .csproj, or .sln.",
                    persist_run=persist_run,
                )
        else:
            resolved_mode = mode_req

        if resolved_mode in {"csproj", "sln"}:
            own_client = roslyn_client is None
            client = roslyn_client or RoslynPreprocessorClient(self.config)
            try:
                analysis = (
                    client.analyze_solution(p, include_tests=include_tests)
                    if resolved_mode == "sln"
                    else client.analyze_project(p, include_tests=include_tests)
                )
            finally:
                if own_client:
                    client.close()
            raw_desc = p.read_text(encoding="utf-8", errors="replace") if p.exists() and p.is_file() else str(p)
            return self._score_analysis_result(
                analysis=analysis,
                raw_source=raw_desc,
                file_name=str(p),
                input_mode=input_mode,
                analysis_mode=resolved_mode,
                persist_run=persist_run,
            )

        src = p.read_text(encoding="utf-8", errors="replace")
        return self.predict_source(
            source_code=src,
            file_name=str(p) if resolved_mode == "source_file" else p.name,
            input_mode=input_mode,
            analysis_mode=resolved_mode,
            persist_run=persist_run,
            roslyn_client=roslyn_client,
        )

    def _build_error_envelope(
        self,
        file_name: str,
        input_mode: str,
        analysis_mode: str,
        error_message: str,
        persist_run: bool,
        syntax_errors: list[dict[str, Any]] | None = None,
        error_preds: list[dict[str, Any]] | None = None,
        analysis_context: dict[str, Any] | None = None,
        raw_source: str = "",
        analyzer_version: str | None = None,
    ) -> dict[str, Any]:
        run_id = f"run_{uuid.uuid4().hex[:12]}"
        ctx = analysis_context or {"semantic_level": "syntax_only", "notes": [error_message]}
        az_ver = analyzer_version or self.analyzer_version
        syn_errs = syntax_errors or []
        preds = error_preds or []
        if persist_run:
            self.repo.save_detection_run(
                run_id=run_id,
                model_version=self.model_version,
                input_mode=input_mode,
                file_name=file_name,
                source_code=raw_source or error_message,
                analysis_status="ANALYSIS_ERROR",
                syntax_error_count=max(1, len(syn_errs)),
                predictions=preds,
                error_message=error_message,
                analysis_mode=analysis_mode,
                analysis_context=ctx,
                analyzer_version=az_ver,
                class_findings=[],
            )
        return {
            "run_id": run_id,
            "file_name": file_name,
            "model_version": self.model_version,
            "analyzer_version": az_ver,
            "analysis_mode": analysis_mode,
            "analysis_context": ctx,
            "semantic_model_available": bool(ctx.get("semantic_model_available", False)),
            "analysis_status": "ANALYSIS_ERROR",
            "has_syntax_errors": True,
            "syntax_error_count": max(1, len(syn_errs)),
            "syntax_errors": syn_errs,
            "error_message": error_message,
            "classes": [],
            "methods": preds,
            "analyzed_files": [],
            "project_summaries": [],
        }

    def _score_analysis_result(
        self,
        analysis: FileAnalysisResult,
        raw_source: str,
        file_name: str,
        input_mode: str,
        analysis_mode: str,
        persist_run: bool,
    ) -> dict[str, Any]:
        run_id = f"run_{uuid.uuid4().hex[:12]}"
        ctx_dict = analysis.analysis_context.model_dump()
        az_ver = analysis.analyzer_version or self.analyzer_version
        classes_payload = [c.model_dump() for c in analysis.classes]
        class_findings_by_key: dict[tuple[str, str], list[dict[str, Any]]] = {
            (c.file_path, c.class_name): [f.model_dump() for f in c.class_findings]
            for c in analysis.classes
        }
        all_class_findings = [f.model_dump() for c in analysis.classes for f in c.class_findings]

        if not analysis.success or analysis.has_syntax_errors:
            err_msg = analysis.error_message or f"Source contains {analysis.syntax_error_count} C# syntax error(s)."
            error_preds = [
                {
                    "file_name": m.file_path or file_name,
                    "class_name": m.class_name,
                    "type_kind": m.type_kind,
                    "member_kind": m.member_kind,
                    "method_name": m.method_name,
                    "method_signature": m.method_signature,
                    "start_line": m.start_line,
                    "end_line": m.end_line,
                    "prediction": "ANALYSIS_ERROR",
                    "classification": "ANALYSIS_ERROR",
                    "bug_probability": None,
                    "probability": None,
                    "confidence": None,
                    "confidence_definition": "Unavailable because analysis failed with syntax/compilation error.",
                    "decision_threshold": self.decision_threshold,
                    "threshold_low": self.decision_threshold,
                    "threshold_center": self.decision_threshold,
                    "threshold_high": self.decision_threshold,
                    "defect_category": None,
                    "evidence": {"error": err_msg},
                    "source_location": {
                        "file_path": m.file_path or file_name,
                        "start_line": m.start_line,
                        "end_line": m.end_line,
                        "start_column": m.start_column,
                        "end_column": m.end_column,
                        "class_name": m.class_name,
                        "member_name": m.method_name,
                        "member_kind": m.member_kind,
                    },
                    "analysis_mode": analysis_mode,
                    "analysis_context": ctx_dict,
                    "uncertainty_status": "syntax_error_blocks_classification",
                    "model_version": self.model_version,
                    "analyzer_version": az_ver,
                    "feature_extraction_status": "failed_syntax_errors",
                    "suspicious_rank": None,
                    "historical_match_sample_id": None,
                    "historical_provenance": None,
                    "deterministic_findings": [],
                    "local_evidence": {"method": "unavailable", "reason": err_msg},
                    "method_source_hash": sha256_text(m.normalized_source or m.raw_source),
                    "extraction_warnings": m.extraction_warnings,
                }
                for m in analysis.methods
            ]
            return self._build_error_envelope(
                file_name=file_name,
                input_mode=input_mode,
                analysis_mode=analysis_mode,
                error_message=err_msg,
                persist_run=persist_run,
                syntax_errors=[e.model_dump() for e in analysis.syntax_errors],
                error_preds=error_preds,
                analysis_context=ctx_dict,
                raw_source=raw_source,
                analyzer_version=az_ver,
            )

        if not analysis.methods:
            msg = "No supported C# methods, constructors, or property accessors were found."
            if persist_run:
                self.repo.save_detection_run(
                    run_id=run_id,
                    model_version=self.model_version,
                    input_mode=input_mode,
                    file_name=file_name,
                    source_code=raw_source,
                    analysis_status="NO_METHODS",
                    syntax_error_count=0,
                    predictions=[],
                    error_message=msg,
                    analysis_mode=analysis_mode,
                    analysis_context=ctx_dict,
                    analyzer_version=az_ver,
                    class_findings=all_class_findings,
                )
            return {
                "run_id": run_id,
                "file_name": file_name,
                "model_version": self.model_version,
                "analyzer_version": az_ver,
                "analysis_mode": analysis_mode,
                "analysis_context": ctx_dict,
                "semantic_model_available": analysis.semantic_model_available,
                "analysis_status": "NO_METHODS",
                "has_syntax_errors": False,
                "syntax_error_count": 0,
                "syntax_errors": [],
                "error_message": msg,
                "classes": classes_payload,
                "methods": [],
                "analyzed_files": analysis.analyzed_files,
                "project_summaries": analysis.project_summaries,
            }

        records = [_method_to_feature_record(m) for m in analysis.methods]
        X_mat, stats_by_group = self.pipeline.transform(records)
        gen_probs = self.estimator.predict_proba(X_mat)[:, 1]
        if self.defect_specialists is not None:
            probs, spec_cats, spec_prob_dicts = self.defect_specialists.predict(X_mat, gen_probs)
        else:
            probs = gen_probs
            spec_cats = [None] * len(analysis.methods)
            spec_prob_dicts = [{} for _ in analysis.methods]

        feature_names = self.pipeline.get_feature_names()
        group_map = self.pipeline.get_feature_group_map()

        predictions: list[dict[str, Any]] = []
        for idx, (m, prob) in enumerate(zip(analysis.methods, probs)):
            raw_prob_f = float(prob)
            raw_findings = [f.model_dump() for f in m.deterministic_findings]
            member_cls_findings = class_findings_by_key.get((m.file_path, m.class_name), [])

            if self.validated_hybrid_rules:
                verdict, eff_prob, _, triggered_findings = apply_hybrid_policy(
                    ml_prob=raw_prob_f,
                    findings=raw_findings,
                    validated_rules=self.validated_hybrid_rules,
                    ml_threshold=self.decision_threshold,
                )
                dec_status = "binary_hybrid_rule_triggered" if triggered_findings else "binary_ml_decision"
            else:
                verdict, _ = apply_binary_decision(raw_prob_f, self.decision_threshold)
                eff_prob = raw_prob_f
                triggered_findings = []
                dec_status = "binary_ml_decision"

            conf_info = compute_validated_confidence(
                probability=eff_prob,
                decision_threshold=self.decision_threshold,
                calibration_bins=self.calibration_bins,
                triggered_rules=triggered_findings,
                validated_rules=self.validated_hybrid_rules,
            )

            m_hash = sha256_text(m.normalized_source or m.raw_source)
            hist_matches = self.repo.lookup_historical_provenance(m_hash)
            local_ev = compute_tree_path_contributions(
                estimator=self.estimator,
                X_row=X_mat[idx],
                feature_names=feature_names,
                group_map=group_map,
                top_k=self.config.inference.top_local_evidence_count,
            )

            defect_cat = _resolve_defect_category(
                verdict=verdict,
                triggered_findings=triggered_findings,
                candidate_findings=raw_findings,
                specialist_category=spec_cats[idx],
            )
            m_ctx = m.analysis_context.model_dump() if m.analysis_context else ctx_dict
            sem_ok = bool(m_ctx.get("semantic_model_available") or m.dfg_metrics.get("semantic_model_available", 0.0) > 0.5)
            fe_status = m_ctx.get("semantic_level") or ("complete" if sem_ok else "syntactic_only")
            src_loc = {
                "file_path": m.file_path or file_name,
                "start_line": m.start_line,
                "end_line": m.end_line,
                "start_column": m.start_column,
                "end_column": m.end_column,
                "class_name": m.class_name,
                "member_name": m.method_name,
                "member_kind": m.member_kind,
            }
            semantic_signals = {k: v for k, v in (m.semantic_metrics or {}).items() if v != 0.0}
            evidence_payload = {
                "deterministic_findings": triggered_findings,
                "candidate_pattern_findings": raw_findings,
                "class_level_findings": member_cls_findings,
                "semantic_signals": semantic_signals,
                "ml_local_evidence": local_ev,
                "specialist_probabilities": spec_prob_dicts[idx],
            }

            predictions.append(
                {
                    "file_name": m.file_path or file_name,
                    "class_name": m.class_name,
                    "type_kind": m.type_kind,
                    "member_kind": m.member_kind,
                    "method_name": m.method_name,
                    "method_signature": m.method_signature,
                    "start_line": m.start_line,
                    "end_line": m.end_line,
                    "prediction": verdict,
                    "classification": verdict,
                    "bug_probability": round(eff_prob, 4),
                    "ml_raw_probability": round(raw_prob_f, 4),
                    "probability": round(eff_prob, 4),
                    "confidence": conf_info["confidence"],
                    "empirical_bin_precision": conf_info["empirical_bin_precision"],
                    "confidence_basis": conf_info["confidence_basis"],
                    "confidence_definition": conf_info["confidence_definition"],
                    "decision_threshold": round(self.decision_threshold, 4),
                    "threshold_low": round(self.decision_threshold, 4),
                    "threshold_center": round(self.decision_threshold, 4),
                    "threshold_high": round(self.decision_threshold, 4),
                    "defect_category": defect_cat,
                    "evidence": evidence_payload,
                    "source_location": src_loc,
                    "analysis_mode": analysis_mode,
                    "analysis_context": m_ctx,
                    "model_version": self.model_version,
                    "analyzer_version": az_ver,
                    "uncertainty_status": dec_status,
                    "feature_extraction_status": fe_status,
                    "suspicious_rank": None,
                    "historical_match_sample_id": hist_matches[0]["sample_id"] if hist_matches else None,
                    "historical_provenance": hist_matches if hist_matches else None,
                    "deterministic_findings": triggered_findings,
                    "candidate_pattern_findings": raw_findings,
                    "local_evidence": local_ev,
                    "method_source_hash": m_hash,
                    "extraction_warnings": m.extraction_warnings,
                    "clean_disclaimer": (
                        "CLEAN indicates predicted defect probability is below the decision threshold; it does not prove correctness."
                        if verdict == "CLEAN"
                        else None
                    ),
                }
            )

        rank_suspicious_methods(predictions)
        if persist_run:
            self.repo.save_detection_run(
                run_id=run_id,
                model_version=self.model_version,
                input_mode=input_mode,
                file_name=file_name,
                source_code=raw_source,
                analysis_status="OK",
                syntax_error_count=0,
                predictions=predictions,
                analysis_mode=analysis_mode,
                analysis_context=ctx_dict,
                analyzer_version=az_ver,
                class_findings=all_class_findings,
            )

        return {
            "run_id": run_id,
            "file_name": file_name,
            "model_version": self.model_version,
            "analyzer_version": az_ver,
            "analysis_mode": analysis_mode,
            "analysis_context": ctx_dict,
            "semantic_model_available": analysis.semantic_model_available,
            "analysis_status": "OK",
            "has_syntax_errors": False,
            "syntax_error_count": 0,
            "syntax_errors": [],
            "error_message": None,
            "classes": classes_payload,
            "methods": predictions,
            "analyzed_files": analysis.analyzed_files,
            "project_summaries": analysis.project_summaries,
            "feature_extraction_stats": {g: s.failed_items for g, s in stats_by_group.items()},
        }
