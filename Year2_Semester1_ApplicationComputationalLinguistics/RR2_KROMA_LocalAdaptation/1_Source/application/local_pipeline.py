"""Full 14-step local KROMA ontology matching pipeline."""

from __future__ import annotations

import csv
import hashlib
import random
import time
import tracemalloc
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Tuple

import numpy as np

from kroma.algorithms.node2vec import compute_combined_embeddings
from kroma.algorithms.refinement import offline_refine, online_refine
from kroma.algorithms.utils import compute_node_ranks, merge_graphs
from kroma.config.constants import NODE2VEC_DEFAULTS
from kroma.decorators import timed
from kroma.inference.factory import create_embedding_model, create_inference_model
from kroma.observers import MetricsListener
from kroma.retrieval.vector_store import VectorStore
from kroma.tasks.loader import CsvAlignmentLoader

from ..adapters import embeddings as _emb_reg  # noqa: F401 (registers ollama embeddings)
from ..adapters import ollama as _ollama_reg  # noqa: F401 (registers ollama chat)
from ..adapters.embeddings.cache import CachedEmbeddingModel
from ..adapters.ollama.metadata import fetch_ollama_model_metadata, verify_model_parameter_limit
from ..agents.matcher import MatchDecision, evaluate_pair_debate, evaluate_pair_single
from ..agents.retrieval import (
    ConceptContext,
    build_bidirectional_adjacency,
    enrich_concept_context,
    load_extended_dictionary,
)
from ..evaluation.evaluator import (
    CandidateStageMetrics,
    compute_candidate_generation_metrics,
    compute_full_evaluation,
    get_peak_memory_mb,
)
from .config import ExperimentConfig, LLMConfig
from .experiment_manager import ExperimentManager


def _load_taxonomy_edges(
    csv_path: Optional[str],
) -> Tuple[Dict[str, Set[str]], Dict[str, str], Dict[str, str]]:
    """Load `parent_code,parent_uri,child_code,child_uri` taxonomy edges if provided."""
    adj: Dict[str, Set[str]] = {}
    uris: Dict[str, str] = {}
    labels: Dict[str, str] = {}
    if not csv_path:
        return adj, uris, labels
    path = Path(csv_path)
    if not path.exists():
        raise FileNotFoundError(f"Ontology taxonomy CSV not found: {csv_path}")

    with path.open("r", encoding="utf-8") as handle:
        reader = csv.DictReader(handle)
        for row in reader:
            p_code = row["parent_code"].strip()
            p_uri = row.get("parent_uri", "").strip()
            c_code = row["child_code"].strip()
            c_uri = row.get("child_uri", "").strip()
            adj.setdefault(p_code, set()).add(c_code)
            adj.setdefault(c_code, set())
            if p_uri:
                uris[p_code] = p_uri
                labels[p_code] = p_uri.split("#")[-1] if "#" in p_uri else p_uri.rstrip("/").split("/")[-1]
            if c_uri:
                uris[c_code] = c_uri
                labels[c_code] = c_uri.split("#")[-1] if "#" in c_uri else c_uri.rstrip("/").split("/")[-1]
    return adj, uris, labels


def _file_sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def _cosine(a: np.ndarray, b: np.ndarray) -> float:
    na = float(np.linalg.norm(a))
    nb = float(np.linalg.norm(b))
    if na == 0.0 or nb == 0.0:
        return 0.0
    return float(np.dot(a, b) / (na * nb))


class LocalKromaPipeline:
    """Executes and tracks the 14-step KROMA pipeline with local Ollama models."""

    def __init__(
        self,
        config: ExperimentConfig,
        resume_id: Optional[str] = None,
        llm_model_override: Any = None,
        debate_models_override: Optional[List[Tuple[str, Any]]] = None,
        embed_model_override: Any = None,
    ) -> None:
        self.config = config
        self.listener = MetricsListener()
        self.manager = ExperimentManager(
            config_dict=config.to_dict(),
            mode=config.mode,
            dataset_name=config.dataset.name,
            model_name=config.llm.model,
            resume_id=resume_id,
        )
        self._llm_override = llm_model_override
        self._debate_overrides = debate_models_override
        self._embed_override = embed_model_override

    def _build_llm(self, llm_cfg: LLMConfig) -> Tuple[Any, Dict[str, Any]]:
        meta_dict: Dict[str, Any] = {
            "provider": llm_cfg.provider,
            "model": llm_cfg.model,
            "endpoint": llm_cfg.endpoint,
        }
        if llm_cfg.provider == "ollama":
            meta = fetch_ollama_model_metadata(
                llm_cfg.model,
                endpoint=llm_cfg.endpoint,
                timeout=min(llm_cfg.timeout, 30),
            )
            if llm_cfg.max_parameters is not None:
                verify_model_parameter_limit(meta, max_parameters=llm_cfg.max_parameters, require_known=True)
            meta_dict = meta.to_dict()

        model = create_inference_model(
            llm_cfg.provider,
            llm_cfg.model,
            host_url=llm_cfg.endpoint,
            temperature=llm_cfg.temperature,
            max_tokens=llm_cfg.max_output_tokens,
            num_ctx=llm_cfg.num_ctx,
            timeout=llm_cfg.timeout,
            max_retries=llm_cfg.max_retries,
            extra_options={
                "format_json": llm_cfg.format_json,
                "think": llm_cfg.think,
                "seed": llm_cfg.seed,
                "verify_max_parameters": llm_cfg.max_parameters,
            },
        )
        # Ensure BaseModel forwards Ollama-specific options cleanly to provider
        if llm_cfg.provider == "ollama" and hasattr(model.provider, "format_json"):
            model.provider.format_json = llm_cfg.format_json
            model.provider.think = llm_cfg.think
            model.provider.seed = llm_cfg.seed
            model.provider.max_output_tokens = llm_cfg.max_output_tokens
            model.provider.verify_max_parameters = llm_cfg.max_parameters
        return model, meta_dict

    def _build_embedder(self) -> Any:
        if self._embed_override is not None:
            return self._embed_override
        emb_cfg = self.config.embeddings
        raw_embedder = create_embedding_model(
            emb_cfg.provider,
            emb_cfg.model,
            host_url=emb_cfg.endpoint,
        )
        return CachedEmbeddingModel(
            raw_embedder,
            model_name=f"{emb_cfg.provider}__{emb_cfg.model}",
            cache_dir=emb_cfg.cache_dir,
        )

    def execute(self) -> Dict[str, Any]:
        random.seed(self.config.seed)
        np.random.seed(self.config.seed)
        tracemalloc.start()
        started_wall = time.perf_counter()

        # 1. Verify and instantiate LLM(s) and embedder
        model_metadata_list: List[Dict[str, Any]] = []
        debate_agents: List[Tuple[str, Any]] = []
        primary_model: Any = None

        if self._debate_overrides is not None:
            debate_agents = list(self._debate_overrides)
            model_metadata_list = [{"override": name} for name, _ in debate_agents]
        elif self.config.debate_agents:
            for ag_cfg in self.config.debate_agents:
                ag_model, ag_meta = self._build_llm(ag_cfg)
                debate_agents.append((ag_cfg.model, ag_model))
                model_metadata_list.append(ag_meta)
        elif self._llm_override is not None:
            primary_model = self._llm_override
            model_metadata_list = [{"override": self.config.llm.model}]
        else:
            primary_model, meta_dict = self._build_llm(self.config.llm)
            model_metadata_list = [meta_dict]

        self.manager.save_model_metadata(model_metadata_list)
        embedder = self._build_embedder()

        # 2. Load alignment CSV and optional ontology DAG taxonomies
        ds = self.config.dataset
        align_path = Path(ds.alignment_csv)
        if not align_path.exists():
            raise FileNotFoundError(f"Alignment CSV not found: {ds.alignment_csv}")

        loader = CsvAlignmentLoader([str(align_path)], dataset=ds.dataset_type)
        g1_raw, g2_raw, raw_alignments = loader.load()

        src_tax_adj, src_uris, src_labels = _load_taxonomy_edges(ds.source_ontology_csv)
        tgt_tax_adj, tgt_uris, tgt_labels = _load_taxonomy_edges(ds.target_ontology_csv)

        for (s_code, s_uri), (t_code, t_uri), _ in raw_alignments:
            src_tax_adj.setdefault(s_code, set())
            tgt_tax_adj.setdefault(t_code, set())
            if s_uri:
                src_uris.setdefault(s_code, s_uri)
                src_labels.setdefault(s_code, s_uri.split("#")[-1] if "#" in s_uri else s_code)
            if t_uri:
                tgt_uris.setdefault(t_code, t_uri)
                tgt_labels.setdefault(t_code, t_uri.split("#")[-1] if "#" in t_uri else t_code)

        for (s_code, s_uri), children in g1_raw.items():
            src_tax_adj.setdefault(s_code, set()).update(c[0] for c in children)
            if s_uri:
                src_uris.setdefault(s_code, s_uri)
        for (t_code, t_uri), children in g2_raw.items():
            tgt_tax_adj.setdefault(t_code, set()).update(c[0] for c in children)
            if t_uri:
                tgt_uris.setdefault(t_code, t_uri)

        fingerprint = {
            "alignment_csv": str(align_path),
            "alignment_sha256": _file_sha256(align_path),
            "total_raw_alignments": len(raw_alignments),
            "source_nodes": len(src_tax_adj),
            "target_nodes": len(tgt_tax_adj),
        }
        self.manager.save_config_snapshot(self.config.to_dict(), fingerprint)
        self.manager.log_event("pipeline_started", **fingerprint)

        # 3. Sample alignments deterministically (preserving all when len <= 2*sample_sz)
        positives = [m for m in raw_alignments if m[2] == "1"]
        negatives = [m for m in raw_alignments if m[2] != "1"]
        if len(positives) > ds.sample_sz:
            positives = random.sample(positives, ds.sample_sz)
        if len(negatives) > ds.sample_sz:
            negatives = random.sample(negatives, ds.sample_sz)
        sampled_aligns = positives + negatives
        random.shuffle(sampled_aligns)

        # 4. Graph initialization, structural rank calculation, and initial offline refinement
        compressed_graph = merge_graphs(src_tax_adj, tgt_tax_adj)
        all_graph_nodes = set(compressed_graph) | {
            ch for children in compressed_graph.values() for ch in children
        }
        for node in all_graph_nodes:
            compressed_graph.setdefault(node, set())
        rank_attr_map = compute_node_ranks(compressed_graph)
        equiv_classes: Dict[str, str] = {n: n for n in all_graph_nodes}

        if self.config.enable_refinement:
            timed(self.listener, "offline_refinement")(offline_refine)(
                adj={k: list(v) for k, v in compressed_graph.items()},
                rank_attr=rank_attr_map,
            )

        # 5. Load dictionaries and enrich 2-hop + external context for all concepts
        dictionaries: Dict[str, Dict[str, Dict[str, List[str]]]] = {}
        if self.config.enable_knowledge_retrieval:
            for dict_key, dict_path in ds.dictionaries.items():
                if Path(dict_path).exists():
                    dictionaries[dict_key] = load_extended_dictionary(dict_path)

        src_parents_map, src_children_map = build_bidirectional_adjacency(
            (p, c) for p, cs in src_tax_adj.items() for c in cs
        )
        tgt_parents_map, tgt_children_map = build_bidirectional_adjacency(
            (p, c) for p, cs in tgt_tax_adj.items() for c in cs
        )

        src_ids = sorted(src_tax_adj.keys())
        tgt_ids = sorted(tgt_tax_adj.keys())

        src_contexts: Dict[str, ConceptContext] = {
            cid: enrich_concept_context(
                code=cid,
                uri=src_uris.get(cid, ""),
                parents_map=src_parents_map,
                children_map=src_children_map,
                dictionary=dictionaries,
                query_options=ds.query_options,
                code_to_label=src_labels,
                enable_knowledge_retrieval=self.config.enable_knowledge_retrieval,
            )
            for cid in src_ids
        }
        tgt_contexts: Dict[str, ConceptContext] = {
            cid: enrich_concept_context(
                code=cid,
                uri=tgt_uris.get(cid, ""),
                parents_map=tgt_parents_map,
                children_map=tgt_children_map,
                dictionary=dictionaries,
                query_options=ds.query_options,
                code_to_label=tgt_labels,
                enable_knowledge_retrieval=self.config.enable_knowledge_retrieval,
            )
            for cid in tgt_ids
        }

        # 6. Textual embeddings (SciBERT or Mode G embedder) + Node2Vec structural embeddings -> joint vectors
        emb_cfg = self.config.embeddings
        src_texts = [src_contexts[cid].ground_set_text() for cid in src_ids]
        tgt_texts = [tgt_contexts[cid].ground_set_text() for cid in tgt_ids]
        src_text_embs = np.asarray(embedder.encode(src_texts), dtype=np.float32)
        tgt_text_embs = np.asarray(embedder.encode(tgt_texts), dtype=np.float32)

        n2v_kwargs = {
            "dimensions": emb_cfg.node2vec_dimensions,
            "walk_length": emb_cfg.node2vec_walk_length,
            "num_walks": emb_cfg.node2vec_num_walks,
            "p": emb_cfg.node2vec_p,
            "q": emb_cfg.node2vec_q,
            "workers": emb_cfg.node2vec_workers,
            "seed": self.config.seed,
        }
        src_joint = compute_combined_embeddings(
            adj_dict=compressed_graph,
            node_keys=src_ids,
            text_embs=src_text_embs,
            n2v_kwargs=n2v_kwargs,
            combine_method=emb_cfg.combine_method,
            alpha=emb_cfg.alpha,
        )
        tgt_joint = compute_combined_embeddings(
            adj_dict=compressed_graph,
            node_keys=tgt_ids,
            text_embs=tgt_text_embs,
            n2v_kwargs=n2v_kwargs,
            combine_method=emb_cfg.combine_method,
            alpha=emb_cfg.alpha,
        )

        src_vec_map = {cid: src_joint[i] for i, cid in enumerate(src_ids)}
        tgt_vec_map = {cid: tgt_joint[i] for i, cid in enumerate(tgt_ids)}

        # Populate VectorStores with consistent joint vector dimensions (fixes upstream mismatch)
        src_store = VectorStore()
        tgt_store = VectorStore()
        src_store.add(src_ids, src_joint)
        tgt_store.add(tgt_ids, tgt_joint)

        # 7. Candidate filtering (top-k per source concept) & Candidate Generation Recall
        top_targets_by_src: Dict[str, Set[str]] = {}
        for s_cid in src_ids:
            hits = tgt_store.query(src_vec_map[s_cid], top_k=ds.top_k)
            top_targets_by_src[s_cid] = {tid for tid, _ in hits}

        gt_positives = {(s[0], t[0]) for s, t, lbl in sampled_aligns if str(lbl) == "1"}
        surviving_candidates = [
            (s, t, lbl) for s, t, lbl in sampled_aligns if t[0] in top_targets_by_src.get(s[0], set())
        ]
        cand_stage: CandidateStageMetrics = compute_candidate_generation_metrics(
            all_ground_truth_positives=gt_positives,
            candidate_pairs=surviving_candidates,
            top_k=ds.top_k,
        )
        self.manager.log_event("candidate_generation_complete", **cand_stage.to_dict())

        # 8. Load checkpoint for resume
        seen_map, existing_rows = self.manager.load_checkpoint()
        rows: List[Dict[str, Any]] = []

        # Helper to evaluate one pair (LLM call + prompt)
        def _evaluate_one(
            s_code: str,
            t_code: str,
            demos: List[Tuple[str, str, int, Optional[float]]],
        ) -> Tuple[MatchDecision, float]:
            s_ctx = src_contexts[s_code]
            t_ctx = tgt_contexts[t_code]
            sim = _cosine(src_vec_map[s_code], tgt_vec_map[t_code])

            src_rag_hits = [
                src_contexts[cid].labels[0]
                for cid, _ in src_store.query(src_vec_map[s_code], top_k=self.config.rag_top_k + 1)
                if cid != s_code
            ][: self.config.rag_top_k]
            tgt_rag_hits = [
                tgt_contexts[cid].labels[0]
                for cid, _ in tgt_store.query(tgt_vec_map[t_code], top_k=self.config.rag_top_k + 1)
                if cid != t_code
            ][: self.config.rag_top_k]
            rag_text = (
                f"Retrieved similar source concepts: {', '.join(src_rag_hits) or 'none'}.\n"
                f"Retrieved similar target concepts: {', '.join(tgt_rag_hits) or 'none'}."
            )

            if debate_agents:
                dec = evaluate_pair_debate(
                    agents=debate_agents,
                    n_rounds=self.config.debate_rounds,
                    source=s_ctx,
                    target=t_ctx,
                    demonstrations=demos,
                    rag_context=rag_text,
                    prompt_variant=self.config.prompt_variant,
                    schema_mode=self.config.schema_mode,
                    confidence_threshold=self.config.confidence_threshold,
                    history_dropout=self.config.debate_dropout,
                    seed=self.config.seed,
                )
            else:
                dec = evaluate_pair_single(
                    model=primary_model,
                    source=s_ctx,
                    target=t_ctx,
                    demonstrations=demos,
                    rag_context=rag_text,
                    prompt_variant=self.config.prompt_variant,
                    schema_mode=self.config.schema_mode,
                    confidence_threshold=self.config.confidence_threshold,
                )
            return dec, sim

        # 9. Sequential (or bounded-concurrent) evaluation loop with checkpointing & refinement
        to_evaluate: List[Tuple[int, Tuple[str, str], Tuple[str, str], str]] = []
        for idx, (s_key, t_key, lbl) in enumerate(sampled_aligns, 1):
            s_code, t_code = s_key[0], t_key[0]
            if (s_code, t_code) in seen_map:
                cached_row = seen_map[(s_code, t_code)]
                rows.append(cached_row)
                self.listener.add_api(cached_row.get("api_metrics", {}))
                continue

            if ds.filter_candidates_by_topk and t_code not in top_targets_by_src.get(s_code, set()):
                pruned_row = {
                    "source": s_code,
                    "source_uri": s_key[1],
                    "source_label": src_contexts[s_code].labels[0],
                    "target": t_code,
                    "target_uri": t_key[1],
                    "target_label": tgt_contexts[t_code].labels[0],
                    "similarity": round(_cosine(src_vec_map[s_code], tgt_vec_map[t_code]), 6),
                    "confidence": 0.0,
                    "reason": "Pruned before LLM inference by top-k candidate filter.",
                    "true_relation": int(lbl),
                    "pred_relation": 0,
                    "raw_prediction": 0,
                    "confidence_threshold": self.config.confidence_threshold,
                    "accepted": False,
                    "status": "pruned_by_candidate_filter",
                    "valid": True,
                    "parse_error": None,
                    "latency_ms": 0.0,
                    "api_metrics": {"input_token": 0, "output_token": 0, "token_count": 0, "api_calls": 0},
                }
                self.manager.record_prediction(pruned_row)
                rows.append(pruned_row)
                continue

            to_evaluate.append((idx, s_key, t_key, lbl))

        def _build_demos() -> List[Tuple[str, str, int, Optional[float]]]:
            correct_rows = [
                r
                for r in rows
                if r.get("status") in ("accepted", "rejected")
                and int(r.get("pred_relation", -1)) == int(r.get("true_relation", -2))
            ]
            if not correct_rows:
                return []
            sample_rows = random.sample(correct_rows, min(self.config.n_shot_demo, len(correct_rows)))
            return [
                (r["source_label"], r["target_label"], int(r["true_relation"]), r.get("confidence"))
                for r in sample_rows
            ]

        if self.config.max_concurrency <= 1 or len(to_evaluate) <= 1:
            for pair_idx, (idx, s_key, t_key, lbl) in enumerate(to_evaluate, 1):
                s_code, t_code = s_key[0], t_key[0]
                demos = _build_demos()
                dec, sim = _evaluate_one(s_code, t_code, demos)
                self.listener.add_api(dec.api_metrics)

                row = {
                    "source": s_code,
                    "source_uri": s_key[1],
                    "source_label": src_contexts[s_code].labels[0],
                    "target": t_code,
                    "target_uri": t_key[1],
                    "target_label": tgt_contexts[t_code].labels[0],
                    "similarity": round(sim, 6),
                    "confidence": dec.confidence,
                    "reason": dec.reason,
                    "true_relation": int(lbl),
                    "pred_relation": int(dec.prediction),
                    "raw_prediction": int(dec.raw_prediction),
                    "confidence_threshold": self.config.confidence_threshold,
                    "accepted": bool(dec.accepted),
                    "status": dec.status,
                    "valid": bool(dec.valid),
                    "parse_error": dec.parse_error,
                    "latency_ms": dec.latency_ms,
                    "api_metrics": dec.api_metrics,
                }
                self.manager.record_prediction(row)
                rows.append(row)

                if dec.status == "uncertain" and self.config.enable_active_learning:
                    self.manager.record_expert_review(
                        s_code,
                        t_code,
                        dec.parse_error or f"low_confidence:{dec.confidence}",
                    )

                if self.config.enable_refinement:
                    if dec.accepted:
                        equiv_classes, expert_qs = timed(self.listener, "online_refinement")(online_refine)(
                            compressed_graph,
                            rank_attr_map,
                            equiv_classes,
                            [(s_code, t_code)],
                            dec.prediction,
                        )
                        for eq_src, eq_tgt in expert_qs or []:
                            self.manager.record_expert_review(
                                s_code, t_code, "rank_conflict_online_refine", f"{eq_src}->{eq_tgt}"
                            )
                    if pair_idx % max(1, self.config.offline_refine_every) == 0:
                        snapshot = {n: set(ch) for n, ch in compressed_graph.items()}
                        snap_ranks = compute_node_ranks(snapshot)
                        refined = timed(self.listener, "offline_refinement")(offline_refine)(
                            {k: list(v) for k, v in snapshot.items()},
                            snap_ranks,
                        )
                        rank_attr_map = compute_node_ranks({k: set(v) for k, v in refined.items()})
        else:
            # Optional bounded concurrency (only when explicitly configured after stability verification)
            fixed_demos = _build_demos()
            with ThreadPoolExecutor(max_workers=self.config.max_concurrency) as pool:
                futures = [
                    (s_key, t_key, lbl, pool.submit(_evaluate_one, s_key[0], t_key[0], fixed_demos))
                    for _, s_key, t_key, lbl in to_evaluate
                ]
                for pair_idx, (s_key, t_key, lbl, fut) in enumerate(futures, 1):
                    s_code, t_code = s_key[0], t_key[0]
                    dec, sim = fut.result()
                    self.listener.add_api(dec.api_metrics)
                    row = {
                        "source": s_code,
                        "source_uri": s_key[1],
                        "source_label": src_contexts[s_code].labels[0],
                        "target": t_code,
                        "target_uri": t_key[1],
                        "target_label": tgt_contexts[t_code].labels[0],
                        "similarity": round(sim, 6),
                        "confidence": dec.confidence,
                        "reason": dec.reason,
                        "true_relation": int(lbl),
                        "pred_relation": int(dec.prediction),
                        "accepted": bool(dec.accepted),
                        "status": dec.status,
                        "valid": bool(dec.valid),
                        "parse_error": dec.parse_error,
                        "latency_ms": dec.latency_ms,
                        "api_metrics": dec.api_metrics,
                    }
                    self.manager.record_prediction(row)
                    rows.append(row)
                    if dec.status == "uncertain" and self.config.enable_active_learning:
                        self.manager.record_expert_review(
                            s_code, t_code, dec.parse_error or f"low_confidence:{dec.confidence}"
                        )
                    if self.config.enable_refinement and dec.accepted:
                        equiv_classes, expert_qs = timed(self.listener, "online_refinement")(online_refine)(
                            compressed_graph, rank_attr_map, equiv_classes, [(s_code, t_code)], dec.prediction
                        )
                        for eq_src, eq_tgt in expert_qs or []:
                            self.manager.record_expert_review(
                                s_code, t_code, "rank_conflict_online_refine", f"{eq_src}->{eq_tgt}"
                            )

        # 10. Final offline refinement & full evaluation report
        if self.config.enable_refinement:
            timed(self.listener, "offline_refinement")(offline_refine)(
                adj={k: list(v) for k, v in compressed_graph.items()},
                rank_attr=rank_attr_map,
            )

        total_time = time.perf_counter() - started_wall
        peak_mem = get_peak_memory_mb()
        tracemalloc.stop()

        model_label = (
            "+".join(name for name, _ in debate_agents) if debate_agents else self.config.llm.model
        )
        report = compute_full_evaluation(
            experiment_id=self.manager.experiment_id,
            mode=self.config.mode,
            dataset=self.config.dataset.name,
            model=model_label,
            embedding_model=f"{self.config.embeddings.provider}:{self.config.embeddings.model}",
            reproduction_classification=self.config.reproduction_classification,
            candidate_stage=cand_stage,
            rows=rows,
            total_execution_time_s=total_time,
            timings=self.listener.timings,
            confidence_threshold=self.config.confidence_threshold,
            peak_memory_mb=peak_mem,
        ).to_dict()

        self.manager.save_metrics(report)
        self.manager.log_event(
            "pipeline_completed",
            precision=report["precision"],
            recall=report["recall"],
            f1=report["f1"],
            total_execution_time_s=report["total_execution_time_s"],
        )
        return report
