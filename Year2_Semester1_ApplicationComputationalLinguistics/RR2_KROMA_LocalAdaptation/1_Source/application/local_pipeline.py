"""End-to-end KROMA ontology matching pipeline with local Ollama execution (<=4B) and zero leakage."""

from __future__ import annotations

import csv
import hashlib
import random
import time
import tracemalloc
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Set, Tuple

import numpy as np

from ..core.embeddings import (
    build_graph,
    combine_embeddings,
    get_structural_embeddings,
    train_node2vec,
)
from ..core.loader import CsvAlignmentLoader
from ..core.providers import create_embedding_model, create_inference_model
from ..core.query_engine import RetrievalStatusTracker, configure_retrieval_caches
from ..core.refinement import (
    compute_node_ranks,
    merge_graphs,
    offline_refine_with_partition,
    online_refine,
    propagate_ranks_through_partition,
)
from ..core.runtime import MetricsListener, timed
from ..core.vector_store import VectorStore

from ..adapters import embeddings as _emb_reg  # noqa: F401
from ..adapters import ollama as _ollama_reg  # noqa: F401
from ..adapters.embeddings.cache import (
    CachedEmbeddingModel,
    CachedStructuralEmbeddings,
    compute_graph_cache_key,
)
from ..adapters.ollama.metadata import (
    fetch_ollama_model_metadata,
    fetch_ollama_version,
    verify_model_parameter_limit,
)
from ..agents.matcher import MatchDecision, evaluate_pair_debate, evaluate_pair_single
from ..agents.retrieval import (
    ConceptContext,
    build_bidirectional_adjacency,
    enrich_concept_context,
    load_extended_dictionary,
)
from ..evaluation.calibration import CalibrationResult, calibrate_confidence_threshold
from ..evaluation.evaluator import (
    CandidateStageMetrics,
    compute_candidate_generation_metrics,
    compute_full_evaluation,
    get_peak_memory_mb,
)
from .config import ExperimentConfig, LLMConfig
from .data_splits import (
    DataLeakageError,
    LabeledPair,
    PairRecord,
    create_stratified_partitions,
    load_external_demonstrations,
    select_independent_demonstrations,
    validate_partition_isolation,
)
from .experiment_manager import (
    ExperimentManager,
    collect_runtime_environment,
    compute_prompt_sha256,
    compute_source_tree_sha256,
)

EVAL_SIZE_FRACTIONS: Dict[str, float] = {
    "xsmall": 0.2,
    "small": 0.4,
    "medium": 0.6,
    "large": 0.8,
    "full": 1.0,
}

UPSTREAM_REFERENCE_SHA256 = "72e155d923e5f5b868330ef13c93379cc6877d2b5aeae2d1b6e6566a9a0e890d"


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


def _graph_summary(graph: Dict[str, Set[str]], equiv_classes: Dict[str, str]) -> Dict[str, int]:
    return {
        "nodes": len(graph),
        "edges": sum(len(vs) for vs in graph.values()),
        "equivalence_blocks": len(set(equiv_classes.values())),
    }


def _refined_equivalence_context(
    s_code: str,
    t_code: str,
    equiv_classes: Dict[str, str],
    src_contexts: Dict[str, ConceptContext],
    tgt_contexts: Dict[str, ConceptContext],
) -> str:
    """Format label-free structural equivalence context derived solely from prior refinement."""
    blocks: Dict[str, List[str]] = defaultdict(list)
    for node, bid in equiv_classes.items():
        blocks[bid].append(node)

    s_block = equiv_classes.get(s_code, s_code)
    t_block = equiv_classes.get(t_code, t_code)
    s_peers = [n for n in sorted(blocks.get(s_block, [])) if n != s_code]
    t_peers = [n for n in sorted(blocks.get(t_block, [])) if n != t_code]

    hints: List[str] = []
    if s_block == t_block and s_code != t_code:
        hints.append(f"Refined equivalence graph currently places '{s_code}' and '{t_code}' in the same block.")
    if s_peers:
        peer_names = [
            src_contexts[n].labels[0] if n in src_contexts else tgt_contexts[n].labels[0]
            for n in s_peers[:3]
            if n in src_contexts or n in tgt_contexts
        ]
        if peer_names:
            hints.append(f"Refined source-block peers: {', '.join(peer_names)}.")
    if t_peers:
        peer_names = [
            src_contexts[n].labels[0] if n in src_contexts else tgt_contexts[n].labels[0]
            for n in t_peers[:3]
            if n in src_contexts or n in tgt_contexts
        ]
        if peer_names:
            hints.append(f"Refined target-block peers: {', '.join(peer_names)}.")
    return "\n".join(hints)


def _load_demonstration_pool_pairs(csv_path: str | Path) -> Tuple[List[LabeledPair], Dict[str, str], Dict[str, str]]:
    """Load `demonstration_pool.csv` as `LabeledPair` records plus label maps."""
    path = Path(csv_path)
    if not path.exists():
        raise FileNotFoundError(f"External demonstrations CSV not found: {csv_path}")
    pairs: List[LabeledPair] = []
    src_lbls: Dict[str, str] = {}
    tgt_lbls: Dict[str, str] = {}
    with path.open("r", encoding="utf-8") as handle:
        for row in csv.DictReader(handle):
            sc = row.get("source", "").strip()
            tc = row.get("target", "").strip()
            su = row.get("source_uri", sc).strip()
            tu = row.get("target_uri", tc).strip()
            sl = row.get("source_label", sc).strip()
            tl = row.get("target_label", tc).strip()
            rel = int(str(row.get("Relation", row.get("relation", "0"))).strip() == "1")
            if not sc or not tc:
                continue
            src_lbls[sc] = sl or sc
            tgt_lbls[tc] = tl or tc
            pairs.append(
                LabeledPair(
                    pair=PairRecord(source=sc, source_uri=su, target=tc, target_uri=tu),
                    relation=rel,
                    provenance=str(path),
                )
            )
    return pairs, src_lbls, tgt_lbls


class LocalKromaPipeline:
    """Executes and tracks the restored local KROMA ontology matching pipeline."""

    def __init__(
        self,
        config: ExperimentConfig,
        resume_id: Optional[str] = None,
        explicit_experiment_id: Optional[str] = None,
        llm_model_override: Any = None,
        debate_models_override: Optional[List[Tuple[str, Any]]] = None,
        embed_model_override: Any = None,
        progress_callback: Optional[Callable[[str, int, int], None]] = None,
    ) -> None:
        self.config = config
        self.listener = MetricsListener()
        self.manager = ExperimentManager(
            config_dict=config.to_dict(),
            mode=config.mode,
            dataset_name=config.dataset.name,
            model_name=config.llm.model,
            resume_id=resume_id,
            explicit_experiment_id=explicit_experiment_id,
            temporal_root=config.temporal_root,
            build_root=config.build_root,
        )
        self._llm_override = llm_model_override
        self._debate_overrides = debate_models_override
        self._embed_override = embed_model_override
        self._progress = progress_callback

    def _emit_progress(self, stage: str, current: int = 0, total: int = 0) -> None:
        if self._progress is not None:
            self._progress(stage, current, total)

    def _validate_protocol_guardrails(self) -> None:
        if self.config.eval_size not in EVAL_SIZE_FRACTIONS:
            raise ValueError(
                f"Unsupported eval_size '{self.config.eval_size}'. Valid: {sorted(EVAL_SIZE_FRACTIONS)}"
            )
        if self.config.dataset.benchmark_protocol == "kroma_original" and not self.config.allow_non_primary_threshold:
            if self.config.calibration_protocol != "fixed_reference":
                raise ValueError(
                    "Primary restored KROMA protocol forbids adaptive calibration "
                    f"(got calibration_protocol='{self.config.calibration_protocol}')."
                )
            if abs(float(self.config.confidence_threshold) - 8.5) > 1e-9:
                raise ValueError(
                    "Primary restored KROMA protocol enforces fixed confidence_threshold=8.5 "
                    f"(got {self.config.confidence_threshold}). Set allow_non_primary_threshold=True for diagnostic runs."
                )

    def _build_llm(self, llm_cfg: LLMConfig) -> Tuple[Any, Dict[str, Any]]:
        meta_dict: Dict[str, Any] = {
            "provider": llm_cfg.provider,
            "model": llm_cfg.model,
            "endpoint": llm_cfg.endpoint,
        }
        ollama_version: Optional[str] = None
        if llm_cfg.provider == "ollama":
            meta = fetch_ollama_model_metadata(
                llm_cfg.model,
                endpoint=llm_cfg.endpoint,
                timeout=min(llm_cfg.timeout, 30),
            )
            if llm_cfg.max_parameters is not None:
                verify_model_parameter_limit(meta, max_parameters=llm_cfg.max_parameters, require_known=True)
            ollama_version = fetch_ollama_version(llm_cfg.endpoint, timeout=5)
            meta_dict = meta.to_dict()
            meta_dict["ollama_version"] = ollama_version

        use_format_json = False if self.config.schema_mode == "xml_tags" else bool(llm_cfg.format_json)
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
                "format_json": use_format_json,
                "think": llm_cfg.think,
                "seed": llm_cfg.seed,
                "verify_max_parameters": llm_cfg.max_parameters,
            },
        )
        if llm_cfg.provider == "ollama" and hasattr(model.provider, "format_json"):
            model.provider.format_json = use_format_json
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
        cache_ver = "kroma_restored_v1" if self.config.dataset.benchmark_protocol == "kroma_original" else "legacy"
        return CachedEmbeddingModel(
            raw_embedder,
            model_name=f"{emb_cfg.provider}__{emb_cfg.model}",
            cache_dir=emb_cfg.cache_dir,
            cache_version=cache_ver,
            metadata={"text_input_mode": emb_cfg.text_input_mode},
        )

    def execute(self) -> Dict[str, Any]:
        random.seed(self.config.seed)
        np.random.seed(self.config.seed)
        tracemalloc.start()
        try:
            return self._execute_impl()
        finally:
            if tracemalloc.is_tracing():
                tracemalloc.stop()
            self.manager.close()

    def _execute_impl(self) -> Dict[str, Any]:
        started_wall = time.perf_counter()
        self._validate_protocol_guardrails()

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

        self._emit_progress("initializing_models", 0, 0)
        self.manager.save_model_metadata(model_metadata_list)
        embedder = self._build_embedder()

        # 2. Load alignment CSV, optional full reference CSV, and ontology DAG taxonomies
        self._emit_progress("loading_dataset", 0, 0)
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

        # 3. Construct reference sets & deterministic partitions (zero test-label leakage)
        all_labeled_pairs: List[LabeledPair] = [
            LabeledPair(
                pair=PairRecord(source=s[0], source_uri=s[1], target=t[0], target_uri=t[1]),
                relation=int(str(lbl).strip() == "1"),
                provenance=str(align_path),
            )
            for s, t, lbl in raw_alignments
        ]
        benchmark_sample_positives: Set[Tuple[str, str]] = {
            lp.pair_id for lp in all_labeled_pairs if lp.relation == 1
        }
        full_reference_positives: Set[Tuple[str, str]] = set(benchmark_sample_positives)
        if ds.reference_alignments_csv and Path(ds.reference_alignments_csv).exists():
            ref_loader = CsvAlignmentLoader([ds.reference_alignments_csv], dataset="generic")
            _, _, ref_rows = ref_loader.load()
            full_reference_positives = {
                (s[0], t[0]) for s, t, lbl in ref_rows if str(lbl).strip() == "1"
            }

        # Apply optional deterministic sample_sz cap before partitioning if configured < full set
        pos_pool = sorted([lp for lp in all_labeled_pairs if lp.relation == 1], key=lambda x: x.pair_id)
        neg_pool = sorted([lp for lp in all_labeled_pairs if lp.relation == 0], key=lambda x: x.pair_id)
        rng_sample = random.Random(self.config.seed)
        if len(pos_pool) > ds.sample_sz:
            pos_pool = rng_sample.sample(pos_pool, ds.sample_sz)
        if len(neg_pool) > ds.sample_sz:
            neg_pool = rng_sample.sample(neg_pool, ds.sample_sz)
        working_pool = pos_pool + neg_pool

        frac = EVAL_SIZE_FRACTIONS[self.config.eval_size]
        if frac < 1.0 and len(working_pool) > 1:
            limit = max(1, int(len(working_pool) * frac))
            working_pool = rng_sample.sample(sorted(working_pool, key=lambda x: x.pair_id), limit)

        train_split, cal_split, test_split, split_manifest = create_stratified_partitions(
            working_pool,
            dataset_name=ds.name,
            train_ratio=self.config.train_ratio,
            calibration_ratio=self.config.calibration_ratio,
            test_ratio=self.config.test_ratio,
            seed=self.config.seed,
        )
        self.manager.save_split_manifest(split_manifest.to_dict())

        # Strictly extract unlabeled PairRecords for matcher & separate ground-truth dicts
        cal_unlabeled: List[PairRecord] = [lp.pair for lp in cal_split]
        test_unlabeled: List[PairRecord] = [lp.pair for lp in test_split]
        cal_gt_map: Dict[Tuple[str, str], int] = {lp.pair_id: lp.relation for lp in cal_split}
        test_gt_map: Dict[Tuple[str, str], int] = {lp.pair_id: lp.relation for lp in test_split}
        cal_ids: Set[Tuple[str, str]] = set(cal_gt_map.keys())
        test_ids: Set[Tuple[str, str]] = set(test_gt_map.keys())
        train_ids: Set[Tuple[str, str]] = {lp.pair_id for lp in train_split}
        validate_partition_isolation(train_ids, cal_ids, test_ids)

        # 4. Graph initialization, structural rank calculation, and initial offline refinement
        compressed_graph = merge_graphs(src_tax_adj, tgt_tax_adj)
        all_graph_nodes = set(compressed_graph) | {
            ch for children in compressed_graph.values() for ch in children
        }
        for node in all_graph_nodes:
            compressed_graph.setdefault(node, set())
        raw_ranks = compute_node_ranks(compressed_graph)
        rank_attr_map = dict(raw_ranks)
        equiv_classes: Dict[str, str] = {n: n for n in all_graph_nodes}
        pre_refinement_state = _graph_summary(compressed_graph, equiv_classes)
        refinement_invocations = {"offline": 0, "online": 0}
        refinement_affected_pairs = 0

        if self.config.enable_refinement:
            refined_init, rep_map_init = timed(self.listener, "offline_refinement")(offline_refine_with_partition)(
                {k: list(v) for k, v in compressed_graph.items()},
                rank_attr_map,
            )
            collapsed_ranks = compute_node_ranks({k: set(v) for k, v in refined_init.items()})
            rank_attr_map = propagate_ranks_through_partition(collapsed_ranks, rep_map_init, rank_attr_map)
            refinement_invocations["offline"] += 1

        # 5. Load dictionaries and enrich context via restored KROMA query_engine (label-free!)
        t_ret_start = time.perf_counter()
        dictionaries: Dict[str, Dict[str, Dict[str, List[str]]]] = {}
        if self.config.enable_knowledge_retrieval:
            for dict_key, dict_path in ds.dictionaries.items():
                if Path(dict_path).exists():
                    dictionaries[dict_key] = load_extended_dictionary(dict_path)
                    # Register all dictionary keys onto contexts cleanly; populate labels from dict
                    for c_code, rec in dictionaries[dict_key].items():
                        lbls = rec.get("labels") or []
                        if lbls:
                            if dict_key in ("src", "bio_src", "mouse", "ncit", "envo", "mi2", "yago", "nell"):
                                src_labels.setdefault(c_code, lbls[0])
                            if dict_key in ("tgt", "bio_tgt", "human", "doid", "sweet", "matonto", "wikidata", "dbpedia"):
                                tgt_labels.setdefault(c_code, lbls[0])
                        src_tax_adj.setdefault(c_code, set()) if dict_key in ("src", "bio_src", "mouse", "ncit", "envo", "mi2", "yago", "nell") else None
                        tgt_tax_adj.setdefault(c_code, set()) if dict_key in ("tgt", "bio_tgt", "human", "doid", "sweet", "matonto", "wikidata", "dbpedia") else None

        if self.config.enable_knowledge_retrieval and self.config.enable_external_retrieval:
            configure_retrieval_caches(
                self.config.retrieval_cache_dir,
                embedder=embedder,
                reset_circuits=True,
            )

        retrieval_tracker = RetrievalStatusTracker(
            requested_options=list(ds.query_options),
            enabled=self.config.enable_knowledge_retrieval,
            external_enabled=self.config.enable_external_retrieval,
        )

        src_parents_map, src_children_map = build_bidirectional_adjacency(
            (p, c) for p, cs in src_tax_adj.items() for c in cs
        )
        tgt_parents_map, tgt_children_map = build_bidirectional_adjacency(
            (p, c) for p, cs in tgt_tax_adj.items() for c in cs
        )

        src_ids = sorted(src_tax_adj.keys())
        tgt_ids = sorted(tgt_tax_adj.keys())
        eval_src_nodes = {p.source for p in cal_unlabeled} | {p.source for p in test_unlabeled}
        eval_tgt_nodes = {p.target for p in cal_unlabeled} | {p.target for p in test_unlabeled}
        lazy_non_eval = self.config.embeddings.text_input_mode == "upstream_label"

        def _lightweight_context(
            cid: str, uri: str, code_to_label: Dict[str, str], dict_opts: List[str]
        ) -> ConceptContext:
            lbl = code_to_label.get(cid, "")
            if not lbl:
                for opt in dict_opts:
                    rec = (dictionaries.get(opt) or {}).get(cid)
                    if rec and rec.get("labels"):
                        lbl = str(rec["labels"][0]).strip()
                        break
            return ConceptContext(code=cid, uri=uri, labels=[lbl or cid])

        src_contexts: Dict[str, ConceptContext] = {
            cid: (
                enrich_concept_context(
                    code=cid,
                    uri=src_uris.get(cid, ""),
                    parents_map=src_parents_map,
                    children_map=src_children_map,
                    dictionary=dictionaries,
                    query_options=ds.query_options,
                    code_to_label=src_labels,
                    enable_knowledge_retrieval=self.config.enable_knowledge_retrieval,
                    allow_external=self.config.enable_external_retrieval,
                    tracker=retrieval_tracker,
                )
                if (not lazy_non_eval or cid in eval_src_nodes)
                else _lightweight_context(cid, src_uris.get(cid, ""), src_labels, ds.query_options)
            )
            for cid in src_ids
        }
        tgt_contexts: Dict[str, ConceptContext] = {
            cid: (
                enrich_concept_context(
                    code=cid,
                    uri=tgt_uris.get(cid, ""),
                    parents_map=tgt_parents_map,
                    children_map=tgt_children_map,
                    dictionary=dictionaries,
                    query_options=ds.query_options,
                    code_to_label=tgt_labels,
                    enable_knowledge_retrieval=self.config.enable_knowledge_retrieval,
                    allow_external=self.config.enable_external_retrieval,
                    tracker=retrieval_tracker,
                )
                if (not lazy_non_eval or cid in eval_tgt_nodes)
                else _lightweight_context(cid, tgt_uris.get(cid, ""), tgt_labels, ds.query_options)
            )
            for cid in tgt_ids
        }
        self.listener.add_timing("retrieval", time.perf_counter() - t_ret_start)

        # Build static demonstrations strictly from independent train/external pool (NEVER eval/cal)
        static_demonstrations: List[Tuple[str, str, int, Optional[float]]] = []
        demo_provenance = "zero_shot"
        demo_pair_ids: Set[Tuple[str, str]] = set()
        demo_audit: Dict[str, Any] = {
            "requested_count": self.config.n_shot_demo,
            "actual_count": 0,
            "positive_count": 0,
            "negative_count": 0,
            "entity_overlap_sources": 0,
            "entity_overlap_targets": 0,
            "pair_overlap_count": 0,
            "demo_pair_ids": [],
        }
        forbidden_srcs = {p.source for p in cal_unlabeled} | {p.source for p in test_unlabeled}
        forbidden_tgts = {p.target for p in cal_unlabeled} | {p.target for p in test_unlabeled}
        src_ctx_lbls = {k: (v.labels[0] if v.labels else k) for k, v in src_contexts.items()}
        tgt_ctx_lbls = {k: (v.labels[0] if v.labels else k) for k, v in tgt_contexts.items()}

        if self.config.demonstrations_csv and self.config.n_shot_demo > 0:
            demo_pool_pairs, d_src_lbls, d_tgt_lbls = _load_demonstration_pool_pairs(self.config.demonstrations_csv)
            # Enforce overlap check strictly via load_external_demonstrations semantics
            for lp in demo_pool_pairs:
                if lp.pair_id in (cal_ids | test_ids):
                    raise DataLeakageError(
                        f"External demonstration pair {lp.pair_id} overlaps calibration/test evaluation data."
                    )
            merged_src_lbls = {**d_src_lbls, **src_ctx_lbls}
            merged_tgt_lbls = {**d_tgt_lbls, **tgt_ctx_lbls}
            static_demonstrations, demo_pair_ids, demo_audit = select_independent_demonstrations(
                demo_pool_pairs,
                forbidden_pair_ids=cal_ids | test_ids,
                forbidden_source_ids=forbidden_srcs,
                forbidden_target_ids=forbidden_tgts,
                n_shot=self.config.n_shot_demo,
                seed=self.config.seed,
                code_to_label_src=merged_src_lbls,
                code_to_label_tgt=merged_tgt_lbls,
            )
            demo_provenance = f"external_pool:{self.config.demonstrations_csv}"
        elif self.config.demonstrations_csv:
            # Even when n_shot_demo == 0, still validate no overlap if explicitly provided
            load_external_demonstrations(self.config.demonstrations_csv, forbidden_pair_ids=cal_ids | test_ids)
        elif train_split and self.config.n_shot_demo > 0:
            static_demonstrations, demo_pair_ids, demo_audit = select_independent_demonstrations(
                train_split,
                forbidden_pair_ids=cal_ids | test_ids,
                forbidden_source_ids=forbidden_srcs,
                forbidden_target_ids=forbidden_tgts,
                n_shot=self.config.n_shot_demo,
                seed=self.config.seed,
                code_to_label_src=src_ctx_lbls,
                code_to_label_tgt=tgt_ctx_lbls,
            )
            demo_provenance = f"stratified_train_split:{split_manifest.split_id}"

        validate_partition_isolation(demo_pair_ids, cal_ids, test_ids)

        retrieval_summary = retrieval_tracker.to_dict()
        provenance = {
            "upstream_reference_sha256": UPSTREAM_REFERENCE_SHA256,
            "source_tree_sha256": compute_source_tree_sha256(),
            "prompt_sha256": compute_prompt_sha256(self.config.prompt_variant, self.config.schema_mode),
            "benchmark_protocol": ds.benchmark_protocol,
            "eval_size": self.config.eval_size,
            "demo_provenance": demo_provenance,
            "demo_count": len(static_demonstrations),
            "demo_audit": demo_audit,
            "retrieval_completeness": retrieval_summary,
            "split_id": split_manifest.split_id,
            "split_manifest_sha256": split_manifest.manifest_sha256,
            "calibration_protocol": self.config.calibration_protocol,
            "decoding_params": {
                "temperature": self.config.llm.temperature,
                "seed": self.config.llm.seed,
                "num_ctx": self.config.llm.num_ctx,
                "max_output_tokens": self.config.llm.max_output_tokens,
                "format_json": False if self.config.schema_mode == "xml_tags" else self.config.llm.format_json,
                "think": self.config.llm.think,
                "reasoning": self.config.reasoning,
            },
            "node2vec_params": {
                "dimensions": self.config.embeddings.node2vec_dimensions,
                "walk_length": self.config.embeddings.node2vec_walk_length,
                "num_walks": self.config.embeddings.node2vec_num_walks,
                "p": self.config.embeddings.node2vec_p,
                "q": self.config.embeddings.node2vec_q,
                "window": self.config.embeddings.node2vec_window,
                "min_count": self.config.embeddings.node2vec_min_count,
                "epochs": self.config.embeddings.node2vec_epochs,
                "text_input_mode": self.config.embeddings.text_input_mode,
                "combine_method": self.config.embeddings.combine_method,
            },
            "refinement_enabled": self.config.enable_refinement,
            "defer_rank_inversion": self.config.defer_rank_inversion,
            "offline_refine_every": self.config.offline_refine_every,
            "debate_tie_policy": self.config.debate_tie_policy,
            "seed": self.config.seed,
            "runtime_environment": collect_runtime_environment(),
        }
        fingerprint = {
            "alignment_csv": str(align_path),
            "alignment_sha256": _file_sha256(align_path),
            "total_raw_alignments": len(raw_alignments),
            "benchmark_sample_positives": len(benchmark_sample_positives),
            "full_reference_positives": len(full_reference_positives),
            "source_nodes": len(src_tax_adj),
            "target_nodes": len(tgt_tax_adj),
        }
        self.manager.save_config_snapshot(self.config.to_dict(), fingerprint, provenance=provenance)
        self.manager.log_event(
            "pipeline_started",
            **fingerprint,
            demo_provenance=demo_provenance,
            retrieval_coverage=retrieval_summary["coverage_status"],
        )

        # 6. Textual embeddings + Node2Vec structural embeddings -> joint vectors
        self._emit_progress("generating_embeddings", 0, len(src_ids) + len(tgt_ids))
        t_emb_start = time.perf_counter()
        emb_cfg = self.config.embeddings
        src_texts = [src_contexts[cid].ground_set_text(emb_cfg.text_input_mode) for cid in src_ids]
        tgt_texts = [tgt_contexts[cid].ground_set_text(emb_cfg.text_input_mode) for cid in tgt_ids]
        src_text_embs = np.asarray(embedder.encode(src_texts), dtype=np.float32)
        tgt_text_embs = np.asarray(embedder.encode(tgt_texts), dtype=np.float32)

        n2v_kwargs = {
            "dimensions": emb_cfg.node2vec_dimensions,
            "walk_length": emb_cfg.node2vec_walk_length,
            "num_walks": emb_cfg.node2vec_num_walks,
            "p": emb_cfg.node2vec_p,
            "q": emb_cfg.node2vec_q,
            "window": emb_cfg.node2vec_window,
            "min_count": emb_cfg.node2vec_min_count,
            "epochs": emb_cfg.node2vec_epochs,
            "workers": emb_cfg.node2vec_workers,
            "seed": self.config.seed,
        }

        # Compute Node2Vec once on merged compressed_graph (with optional disk cache)
        struct_cache = (
            CachedStructuralEmbeddings(emb_cfg.struct_cache_dir)
            if emb_cfg.struct_cache_dir
            else None
        )
        struct_key = compute_graph_cache_key(compressed_graph, n2v_kwargs) if struct_cache else None
        all_keys = src_ids + tgt_ids
        cached_all = (
            struct_cache.load(struct_key, all_keys, emb_cfg.node2vec_dimensions)
            if struct_cache and struct_key
            else None
        )
        if cached_all is not None:
            src_struct = cached_all[: len(src_ids)]
            tgt_struct = cached_all[len(src_ids) :]
        else:
            merged_nx = build_graph(compressed_graph)
            n2v_model = train_node2vec(merged_nx, **n2v_kwargs)
            src_struct = get_structural_embeddings(n2v_model, src_ids)
            tgt_struct = get_structural_embeddings(n2v_model, tgt_ids)
            if struct_cache and struct_key:
                node_vecs: Dict[str, np.ndarray] = {}
                for nk in sorted(set(str(x) for x in merged_nx.nodes()) | set(str(x) for x in all_keys)):
                    try:
                        node_vecs[nk] = np.asarray(n2v_model.wv[nk], dtype=np.float32)
                    except KeyError:
                        pass
                struct_cache.save(struct_key, node_vecs, emb_cfg.node2vec_dimensions)

        src_joint = combine_embeddings(src_text_embs, src_struct, method=emb_cfg.combine_method, alpha=emb_cfg.alpha)
        tgt_joint = combine_embeddings(tgt_text_embs, tgt_struct, method=emb_cfg.combine_method, alpha=emb_cfg.alpha)

        src_vec_map = {cid: src_joint[i] for i, cid in enumerate(src_ids)}
        tgt_vec_map = {cid: tgt_joint[i] for i, cid in enumerate(tgt_ids)}

        # Upstream KROMA builds RAG stores from non-eval pool (pool_src, pool_tgt)
        eval_src_codes = {p.source for p in test_unlabeled} | {p.source for p in cal_unlabeled}
        eval_tgt_codes = {p.target for p in test_unlabeled} | {p.target for p in cal_unlabeled}
        if ds.benchmark_protocol == "kroma_original":
            rag_src_ids = [k for k in src_ids if k not in eval_src_codes] or src_ids
            rag_tgt_ids = [k for k in tgt_ids if k not in eval_tgt_codes] or tgt_ids
        else:
            rag_src_ids = src_ids
            rag_tgt_ids = tgt_ids

        rag_src_store = VectorStore()
        rag_tgt_store = VectorStore()
        rag_src_store.add(rag_src_ids, [src_vec_map[k] for k in rag_src_ids])
        rag_tgt_store.add(rag_tgt_ids, [tgt_vec_map[k] for k in rag_tgt_ids])

        diag_tgt_store = VectorStore()
        diag_tgt_store.add(tgt_ids, tgt_joint)
        self.listener.add_timing("embedding", time.perf_counter() - t_emb_start)

        # 7. Diagnostic Candidate Recall@K + optional legacy candidate filtering
        t_cand_start = time.perf_counter()
        top_targets_by_src: Dict[str, Set[str]] = {}
        for s_cid in src_ids:
            hits = diag_tgt_store.query(src_vec_map[s_cid], top_k=ds.top_k)
            top_targets_by_src[s_cid] = {tid for tid, _ in hits}
        full_pool_size = sum(len(v) for v in top_targets_by_src.values())

        surviving_test_tuples = [
            ((p.source, p.source_uri), (p.target, p.target_uri), "1")
            for p in test_unlabeled
            if (not ds.filter_candidates_by_topk) or (p.target in top_targets_by_src.get(p.source, set()))
        ]
        eval_split_positives = {lp.pair_id for lp in test_split if lp.relation == 1}
        cand_stage: CandidateStageMetrics = compute_candidate_generation_metrics(
            all_ground_truth_positives=full_reference_positives,
            candidate_pairs=surviving_test_tuples,
            top_k=ds.top_k,
            evaluated_split_positives=eval_split_positives,
            benchmark_sample_positives=len(benchmark_sample_positives),
            filter_candidates_by_topk=ds.filter_candidates_by_topk,
            full_ontology_candidate_pool_size=full_pool_size,
            total_evaluated_pairs=len(test_unlabeled),
        )
        self.listener.add_timing("candidate_generation", time.perf_counter() - t_cand_start)
        self.manager.log_event("candidate_generation_complete", **cand_stage.to_dict())

        # Helper to evaluate ONE unlabeled PairRecord (zero access to ground truth!)
        def _evaluate_unlabeled_pair(
            pair: PairRecord,
            active_threshold: float,
        ) -> Tuple[MatchDecision, float]:
            s_code, t_code = pair.source, pair.target
            s_ctx = src_contexts[s_code]
            t_ctx = tgt_contexts[t_code]
            sim = _cosine(src_vec_map[s_code], tgt_vec_map[t_code])

            src_rag_hits = [
                src_contexts[cid].labels[0]
                for cid, _ in rag_src_store.query(src_vec_map[s_code], top_k=self.config.rag_top_k + 1)
                if cid != s_code
            ][: self.config.rag_top_k]
            tgt_rag_hits = [
                tgt_contexts[cid].labels[0]
                for cid, _ in rag_tgt_store.query(tgt_vec_map[t_code], top_k=self.config.rag_top_k + 1)
                if cid != t_code
            ][: self.config.rag_top_k]

            if self.config.prompt_variant == "kroma_original":
                rag_parts = [
                    f"For the source concept “{s_ctx.labels[0]}”, the most similar context labels are: {', '.join(src_rag_hits) or 'none'}. "
                    f"For the target concept “{t_ctx.labels[0]}”, the most similar context labels are: {', '.join(tgt_rag_hits) or 'none'}."
                ]
            else:
                rag_parts = [
                    f"Retrieved similar source concepts: {', '.join(src_rag_hits) or 'none'}.",
                    f"Retrieved similar target concepts: {', '.join(tgt_rag_hits) or 'none'}.",
                ]
            if self.config.enable_refinement:
                ref_ctx = _refined_equivalence_context(s_code, t_code, equiv_classes, src_contexts, tgt_contexts)
                if ref_ctx:
                    rag_parts.append(ref_ctx)
            rag_text = "\n".join(rag_parts)

            if debate_agents:
                dec = evaluate_pair_debate(
                    agents=debate_agents,
                    n_rounds=self.config.debate_rounds,
                    source=s_ctx,
                    target=t_ctx,
                    demonstrations=static_demonstrations,
                    rag_context=rag_text,
                    prompt_variant=self.config.prompt_variant,
                    schema_mode=self.config.schema_mode,
                    confidence_threshold=active_threshold,
                    history_dropout=self.config.debate_dropout,
                    seed=self.config.seed,
                    tie_policy=self.config.debate_tie_policy,
                    reasoning=self.config.reasoning,
                )
            else:
                dec = evaluate_pair_single(
                    model=primary_model,
                    source=s_ctx,
                    target=t_ctx,
                    demonstrations=static_demonstrations,
                    rag_context=rag_text,
                    prompt_variant=self.config.prompt_variant,
                    schema_mode=self.config.schema_mode,
                    confidence_threshold=active_threshold,
                    reasoning=self.config.reasoning,
                )
            return dec, sim

        # 8. Optional held-out calibration (legacy diagnostic mode ONLY)
        active_threshold = float(self.config.confidence_threshold)
        calibration_report: Optional[CalibrationResult] = None
        if self.config.calibration_protocol == "held_out_calibration_split" and cal_unlabeled:
            cal_preds: List[Dict[str, Any]] = []
            for cal_idx, pair in enumerate(cal_unlabeled, 1):
                self._emit_progress("calibrating", cal_idx, len(cal_unlabeled))
                if ds.filter_candidates_by_topk and pair.target not in top_targets_by_src.get(pair.source, set()):
                    cal_preds.append(
                        {"source": pair.source, "target": pair.target, "raw_prediction": 0, "confidence": 0.0, "valid": True}
                    )
                    continue
                dec, _ = _evaluate_unlabeled_pair(pair, active_threshold)
                self.listener.add_api(dec.api_metrics)
                cal_preds.append(
                    {
                        "source": pair.source,
                        "target": pair.target,
                        "raw_prediction": int(dec.raw_prediction),
                        "confidence": dec.confidence,
                        "valid": bool(dec.valid),
                    }
                )
            calibration_report = calibrate_confidence_threshold(
                cal_preds,
                cal_gt_map,
                test_pair_ids=test_ids,
                train_pair_ids=train_ids | demo_pair_ids,
                fallback_threshold=active_threshold,
            )
            active_threshold = calibration_report.selected_threshold
            self.manager.log_event("calibration_complete", **calibration_report.to_dict())

        # 9. Prediction generation over strictly unlabeled test pairs (with checkpoint + refinement resume)
        seen_map, _ = self.manager.load_checkpoint()
        saved_ref_state = self.manager.load_refinement_state()
        if saved_ref_state:
            equiv_classes.update(saved_ref_state.get("equiv_classes", {}))
            rank_attr_map.update({k: int(v) for k, v in saved_ref_state.get("rank_attr_map", {}).items()})
            for s_edge, t_edge in saved_ref_state.get("delta_edges", []):
                compressed_graph.setdefault(s_edge, set()).add(t_edge)
                compressed_graph.setdefault(t_edge, set())
            refinement_invocations = dict(saved_ref_state.get("refinement_invocations", refinement_invocations))
            refinement_affected_pairs = int(saved_ref_state.get("refinement_affected_pairs", refinement_affected_pairs))
        recorded_delta_edges: List[List[str]] = list((saved_ref_state or {}).get("delta_edges", []))

        rows: List[Dict[str, Any]] = []
        to_evaluate: List[PairRecord] = []

        for pair in test_unlabeled:
            if pair.pair_id in seen_map:
                cached_row = seen_map[pair.pair_id]
                rows.append(cached_row)
                self.listener.add_api(cached_row.get("api_metrics", {}))
                continue

            if ds.filter_candidates_by_topk and pair.target not in top_targets_by_src.get(pair.source, set()):
                pruned_row = {
                    "source": pair.source,
                    "source_uri": pair.source_uri,
                    "source_label": src_contexts[pair.source].labels[0],
                    "target": pair.target,
                    "target_uri": pair.target_uri,
                    "target_label": tgt_contexts[pair.target].labels[0],
                    "similarity": round(_cosine(src_vec_map[pair.source], tgt_vec_map[pair.target]), 6),
                    "confidence": 0.0,
                    "reason": "Pruned before LLM inference by top-k candidate filter.",
                    "pred_relation": 0,
                    "raw_prediction": 0,
                    "confidence_threshold": active_threshold,
                    "accepted": False,
                    "status": "pruned_by_candidate_filter",
                    "valid": True,
                    "parse_error": None,
                    "refinement_affected": False,
                    "refinement_action": None,
                    "latency_ms": 0.0,
                    "per_call_latencies_ms": [],
                    "api_metrics": {"input_token": 0, "output_token": 0, "token_count": 0, "api_calls": 0},
                }
                self.manager.record_prediction(pruned_row)
                rows.append(pruned_row)
                continue

            to_evaluate.append(pair)

        def _persist_refinement_snapshot() -> None:
            self.manager.save_refinement_state(
                {
                    "equiv_classes": equiv_classes,
                    "rank_attr_map": rank_attr_map,
                    "delta_edges": recorded_delta_edges,
                    "refinement_invocations": refinement_invocations,
                    "refinement_affected_pairs": refinement_affected_pairs,
                }
            )

        graph_dirty = False

        def _process_decision(
            pair_idx: int,
            pair: PairRecord,
            dec: MatchDecision,
            sim: float,
            allow_offline: bool = True,
        ) -> None:
            nonlocal rank_attr_map, equiv_classes, refinement_affected_pairs, graph_dirty
            s_code, t_code = pair.source, pair.target
            pred_val = int(dec.prediction)
            status_val = dec.status
            accepted_val = bool(dec.accepted)
            ref_affected = False
            ref_action: Optional[str] = None

            should_online_refine = (
                (accepted_val and pred_val == 1)
                or (status_val == "rejected" and equiv_classes.get(s_code) == equiv_classes.get(t_code))
            )
            if self.config.enable_refinement and should_online_refine:
                refine_pred = 1 if (accepted_val and pred_val == 1) else 0
                prev_s_block = equiv_classes.get(s_code, s_code)
                prev_t_block = equiv_classes.get(t_code, t_code)
                equiv_classes, expert_qs = timed(self.listener, "online_refinement")(online_refine)(
                    compressed_graph,
                    rank_attr_map,
                    equiv_classes,
                    [(s_code, t_code)],
                    refine_pred,
                    defer_rank_inversion=self.config.defer_rank_inversion,
                )
                if refine_pred == 1:
                    recorded_delta_edges.append([s_code, t_code])
                    graph_dirty = True
                refinement_invocations["online"] += 1
                if expert_qs:
                    ref_affected = True
                    ref_action = "deferred_bisim_conflict"
                    refinement_affected_pairs += 1
                    for eq_src, eq_tgt in expert_qs:
                        self.manager.record_expert_review(
                            s_code, t_code, "rank_conflict_online_refine", f"{eq_src}->{eq_tgt}"
                        )
                elif (
                    equiv_classes.get(s_code) != prev_s_block
                    or equiv_classes.get(t_code) != prev_t_block
                ):
                    ref_affected = True
                    ref_action = "merged_equivalence_block" if refine_pred == 1 else "split_equivalence_block"

            if (
                self.config.enable_refinement
                and allow_offline
                and graph_dirty
                and pair_idx % max(1, self.config.offline_refine_every) == 0
            ):
                snapshot = {n: set(ch) for n, ch in compressed_graph.items()}
                snap_ranks = compute_node_ranks(snapshot)
                refined_snap, rep_snap = timed(self.listener, "offline_refinement")(offline_refine_with_partition)(
                    {k: list(v) for k, v in snapshot.items()},
                    snap_ranks,
                )
                collapsed_ranks = compute_node_ranks({k: set(v) for k, v in refined_snap.items()})
                rank_attr_map = propagate_ranks_through_partition(collapsed_ranks, rep_snap, snap_ranks)
                refinement_invocations["offline"] += 1
                graph_dirty = False
                _persist_refinement_snapshot()

            row: Dict[str, Any] = {
                "source": s_code,
                "source_uri": pair.source_uri,
                "source_label": src_contexts[s_code].labels[0],
                "target": t_code,
                "target_uri": pair.target_uri,
                "target_label": tgt_contexts[t_code].labels[0],
                "similarity": round(sim, 6),
                "confidence": dec.confidence,
                "reason": dec.reason,
                "pred_relation": pred_val,
                "raw_prediction": int(dec.raw_prediction),
                "confidence_threshold": active_threshold,
                "accepted": accepted_val,
                "status": status_val,
                "valid": bool(dec.valid),
                "parse_error": dec.parse_error,
                "refinement_affected": ref_affected,
                "refinement_action": ref_action,
                "latency_ms": dec.latency_ms,
                "per_call_latencies_ms": dec.per_call_latencies_ms,
                "api_metrics": dec.api_metrics,
            }
            if dec.debate_details is not None:
                row["debate_details"] = dec.debate_details

            self.manager.record_prediction(row)
            rows.append(row)

            if status_val == "uncertain" and self.config.enable_active_learning and ref_action is None:
                self.manager.record_expert_review(
                    s_code,
                    t_code,
                    dec.parse_error or f"low_confidence:{dec.confidence}",
                )

        try:
            if self.config.max_concurrency <= 1 or len(to_evaluate) <= 1:
                for pair_idx, pair in enumerate(to_evaluate, 1):
                    self._emit_progress("matching", pair_idx, len(to_evaluate))
                    dec, sim = _evaluate_unlabeled_pair(pair, active_threshold)
                    self.listener.add_api(dec.api_metrics)
                    _process_decision(pair_idx, pair, dec, sim, allow_offline=True)
            else:
                with ThreadPoolExecutor(max_workers=self.config.max_concurrency) as pool:
                    futures = [
                        (pair, pool.submit(_evaluate_unlabeled_pair, pair, active_threshold))
                        for pair in to_evaluate
                    ]
                    for pair_idx, (pair, fut) in enumerate(futures, 1):
                        dec, sim = fut.result()
                        self.listener.add_api(dec.api_metrics)
                        _process_decision(pair_idx, pair, dec, sim, allow_offline=False)
        finally:
            if self.config.enable_refinement:
                _persist_refinement_snapshot()

        # 10. Final offline refinement pass (label-free) & final alignment persistence
        final_collapsed_graph: Dict[str, List[str]] = {}
        if self.config.enable_refinement:
            final_collapsed_graph, final_rep_map = timed(self.listener, "offline_refinement")(
                offline_refine_with_partition
            )(
                {k: list(v) for k, v in compressed_graph.items()},
                rank_attr_map,
            )
            final_collapsed_ranks = compute_node_ranks({k: set(v) for k, v in final_collapsed_graph.items()})
            rank_attr_map = propagate_ranks_through_partition(final_collapsed_ranks, final_rep_map, rank_attr_map)
            refinement_invocations["offline"] += 1
            _persist_refinement_snapshot()

        accepted_correspondences = [
            {
                "source": r["source"],
                "source_uri": r["source_uri"],
                "source_label": r["source_label"],
                "target": r["target"],
                "target_uri": r["target_uri"],
                "target_label": r["target_label"],
                "confidence": r["confidence"],
                "similarity": r["similarity"],
                "refinement_action": r.get("refinement_action"),
            }
            for r in rows
            if int(r["pred_relation"]) == 1 and r.get("status") == "accepted"
        ]
        self.manager.save_final_alignment(
            {
                "experiment_id": self.manager.experiment_id,
                "dataset": ds.name,
                "accepted_count": len(accepted_correspondences),
                "deferred_bisim_conflicts": sum(
                    1 for r in rows if r.get("refinement_action") == "deferred_bisim_conflict"
                ),
                "correspondences": accepted_correspondences,
                "collapsed_graph_nodes": len(final_collapsed_graph) if self.config.enable_refinement else len(compressed_graph),
            }
        )

        post_refinement_state = _graph_summary(compressed_graph, equiv_classes)
        total_time = time.perf_counter() - started_wall
        peak_mem = get_peak_memory_mb()
        tracemalloc.stop()

        # 11. Post-prediction evaluation (ground-truth test labels accessed ONLY here)
        model_label = (
            "+".join(name for name, _ in debate_agents) if debate_agents else self.config.llm.model
        )
        n_agents = len(debate_agents) if debate_agents else 1
        n_rounds = self.config.debate_rounds if debate_agents else 1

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
            confidence_threshold=active_threshold,
            calibration_protocol=self.config.calibration_protocol,
            ground_truth_map=test_gt_map,
            debate_n_agents=n_agents,
            debate_n_rounds=n_rounds,
            peak_memory_mb=peak_mem,
        ).to_dict()

        report["demo_provenance"] = demo_provenance
        report["demo_audit"] = demo_audit
        report["retrieval_completeness"] = retrieval_summary
        report["split_manifest"] = split_manifest.to_dict()
        if calibration_report is not None:
            report["calibration_result"] = calibration_report.to_dict()
        report["refinement_summary"] = {
            "enabled": self.config.enable_refinement,
            "invocations": refinement_invocations,
            "affected_pairs": refinement_affected_pairs,
            "deferred_conflicts": sum(
                1 for r in rows if r.get("refinement_action") == "deferred_bisim_conflict"
            ),
            "pre_refinement_state": pre_refinement_state,
            "post_refinement_state": post_refinement_state,
        }

        saved_report = self.manager.save_metrics(report, provenance=provenance)
        self._emit_progress("completed", len(to_evaluate), len(to_evaluate))
        self.manager.log_event(
            "pipeline_completed",
            precision=saved_report["precision"],
            recall=saved_report["recall"],
            f1=saved_report["f1"],
            average_precision=saved_report["average_precision"],
            total_execution_time_s=saved_report["total_execution_time_s"],
        )
        return saved_report
