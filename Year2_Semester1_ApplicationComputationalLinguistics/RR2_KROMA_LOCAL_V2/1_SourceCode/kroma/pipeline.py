"""Ontology matching run.

MatchingRun preserves the original KROMA 4-stage pipeline:
prepare (load, graph init, offline refinement, SciBERT+Node2Vec VectorStore) ->
score_pairs (few-shot + context + RAG + LLM inference + online refinement + periodic snapshots) ->
finish (final offline refinement, metrics, provenance, immutable 5_Build artifacts).
"""

import hashlib
import json
import logging
import os
from pathlib import Path
import random
import sys
import time
from typing import Any, Callable, Dict, List, Optional, Tuple

import numpy as np

from kroma.agents.inference import infer as agent_inference
from kroma.algorithms.node2vec import compute_combined_embeddings
from kroma.algorithms.refinement import offline_refine, online_refine
from kroma.algorithms.utils import compute_node_ranks, merge_graphs
from kroma.config.constants import (
    DEFAULT_CHAT_BACKEND,
    DEFAULT_CHAT_MODEL,
    DEFAULT_CONFIDENCE_THRESHOLD,
    DEFAULT_CONTEXT_LENGTH,
    DEFAULT_EMBED_MODEL,
    DEFAULT_MAX_TOKENS,
    DEFAULT_OLLAMA_TIMEOUT,
    DEFAULT_OLLAMA_URL,
    DEFAULT_TEMPERATURE,
    EVAL_SIZE_FRACTIONS,
    N_SHOT_DEMO,
    NODE2VEC_DEFAULTS,
    OFFLINE_REFINE_EVERY,
    RANDOM_SEED,
    RETRIEVAL_TOP_K,
)
from kroma.costs import api_cost
from kroma.decorators import timed
from kroma.inference.factory import create_embedding_model
from kroma.metrics.scoring import calculate_metrics, confusion_counts
from kroma.model_providers.ollama_provider import verify_eligible_model
from kroma.observers import MetricsListener
from kroma.paths import configs_dir, logs_dir, metrics_dir, predictions_dir, resolve_project_path, results_dir
from kroma.provenance import (
    build_run_signature,
    compute_source_checksums,
    load_dataset_provenance,
    make_run_id,
)
from kroma.repository import PredictionRepository, ReviewRepository
from kroma.retrieval.vector_store import VectorStore
from kroma.tasks.builder import build_ontology_matching_task
from kroma.tasks.loader import CsvAlignmentLoader
from kroma.tasks.prompts.builders import list_to_str
from kroma.tasks.query_engine import bind_conceptnet_embedder
from kroma.utils.file import load_cache, load_config


class MatchingRun:
    """One KROMA evaluation over a configured dataset and local model."""

    def __init__(self, args, listener=None, progress_callback: Optional[Callable[[Dict[str, Any]], None]] = None):
        self.args = args
        self.listener = listener or MetricsListener()
        self.progress_callback = progress_callback
        self.pair_results: List[Dict[str, Any]] = []
        self.runtime_messages: List[str] = []
        self.errors: List[str] = []
        self.expert_review_count = 0
        self.model_metadata: Dict[str, Any] = {}
        self.run_id: Optional[str] = None

    def _emit(self, phase: str, processed: int = 0, total: int = 0, message: str = "", error: Optional[str] = None) -> None:
        if message:
            self.runtime_messages.append(message)
        if error:
            self.errors.append(error)
        if self.progress_callback:
            self.progress_callback(
                {
                    "phase": phase,
                    "processed": processed,
                    "total": total,
                    "elapsed_seconds": round(time.time() - getattr(self, "started", time.time()), 3),
                    "message": message,
                    "error": error,
                    "pair_results": list(self.pair_results),
                }
            )

    def execute(self) -> dict:
        self.prepare()
        self.score_pairs()
        return self.finish()

    def prepare(self) -> None:
        self.started = time.time()
        random.seed(RANDOM_SEED)
        np.random.seed(RANDOM_SEED)

        if not getattr(self.args, "online_kb", False):
            os.environ["KROMA_OFFLINE"] = "1"
        else:
            os.environ["KROMA_OFFLINE"] = "0"

        self._configure_logging()
        self._emit("Loading configuration", message="Loading method, dataset, and dictionary configs")
        self._load_configs()
        self._verify_models()
        self._open_outputs()
        self._emit("Loading dataset", message=f"Loading ontology matching task '{self.task_key}'")
        self._build_task()
        self._emit("Refining concept graph", message="Initializing merged ontology graph and offline refinement")
        self._prepare_graph()
        self._replay_checkpoint_refinement()
        self._emit("Generating embeddings", message="Computing or loading SciBERT + Node2Vec embeddings")
        self._build_stores()

        self.y_true: List[int] = []
        self.y_pred: List[int] = []
        self.output = {
            "run_id": self.run_id,
            "checkpoint_key": self.checkpoint_key,
            "method": self.method_name,
            "datasets": [str(path) for path in self.csv_paths],
            "agent_backend": self.agent_type,
            "agent_model": self.agent_name,
            "model_metadata": self.model_metadata,
            "embedding_model": self.embed_model_name,
            "task": self.dataset_cfg["task_name"],
            "subtask": self.dataset_cfg["subtask"],
            "is_demo": bool(self.dataset_cfg.get("is_demo", False)),
            "query_options": self.query_opts,
            "confidence_threshold": self.confidence_threshold,
            "enable_knowledge_retrieval": self.enable_knowledge_retrieval,
            "enable_refinement": self.enable_refinement,
            "n_shot_demo": self.n_shot_demo,
            "temperature": self.temperature,
            "context_length": self.context_length,
            "max_tokens": self.max_tokens,
            "timeout": self.timeout,
            "n_rounds": self.n_rounds,
            "agent_configs": self.agent_configs,
            "offline_mode": os.environ.get("KROMA_OFFLINE", "1") == "1",
            "dataset_provenance": load_dataset_provenance(self.task_key),
            "api_metrics": dict(self.listener.api),
            "metrics": dict(precision=-1, recall=-1, f1=-1),
        }

    def score_pairs(self) -> None:
        limit = int(len(self.task_aligns) * EVAL_SIZE_FRACTIONS[self.args.size])
        if limit < len(self.task_aligns):
            self.task_aligns = random.sample(self.task_aligns, limit)

        max_pairs = getattr(self.args, "max_pairs", None)
        if max_pairs is not None and max_pairs > 0 and max_pairs < len(self.task_aligns):
            self.task_aligns = self.task_aligns[:max_pairs]

        total_pairs = len(self.task_aligns)
        self._emit("Scoring candidate pairs", processed=0, total=total_pairs, message=f"Scoring {total_pairs} candidate pairs")

        for index, (src_key, tgt_key, label) in enumerate(self.task_aligns, 1):
            precision, recall, f1 = calculate_metrics(self.y_true, self.y_pred)
            self.output["metrics"] = dict(precision=precision, recall=recall, f1=f1)
            self.logger.info(f"Observation {index}/{total_pairs} — F1 so far: {f1:.3f}")
            if self.enable_refinement and index % OFFLINE_REFINE_EVERY == 0:
                self._snapshot_refine(index)

            src_code, tgt_code = src_key[0], tgt_key[0]
            if not getattr(self.args, "no_resume", False) and self.predictions.seen((src_code, tgt_code)):
                existing = self.predictions.get_row((src_code, tgt_code))
                if existing is not None:
                    self.y_true.append(int(existing["true_relation"]))
                    self.y_pred.append(int(existing["pred_relation"]))
                    if existing.get("expert_review"):
                        self.expert_review_count += 1
                    self.pair_results.append(existing)
                    self._emit(
                        "Scoring candidate pairs",
                        processed=index,
                        total=total_pairs,
                        message=f"Resumed pair {index}/{total_pairs}: {src_code} <-> {tgt_code}",
                    )
                    continue

            self._score_pair(src_key, tgt_key, label, f1, index, total_pairs)

    def finish(self) -> dict:
        if self.enable_refinement:
            self._emit("Final offline refinement", processed=len(self.task_aligns), total=len(self.task_aligns))
            timed(self.listener, "offline_refinement")(offline_refine)(
                adj=self.compressed_graph,
                rank_attr=self.rank_attr_map,
            )

        total = time.time() - self.started
        precision, recall, f1 = calculate_metrics(self.y_true, self.y_pred)
        counts = confusion_counts(self.y_true, self.y_pred)
        mode = "baseline" if getattr(self.args, "baseline", False) else "results"

        # Copy checkpointed predictions to immutable 5_Build/predictions/ artifact
        pred_dest = predictions_dir() / mode / self.task_key / f"{self.run_id}.jsonl"
        self.predictions.copy_to_build(pred_dest)
        self.predictions.close()

        metrics_dest = metrics_dir() / mode / self.task_key / f"{self.run_id}.metrics.json"
        metrics_dest.parent.mkdir(parents=True, exist_ok=True)
        summary_dest = results_dir() / mode / self.task_key / f"{self.run_id}.summary.json"
        summary_dest.parent.mkdir(parents=True, exist_ok=True)

        self.output.update(
            {
                "running_time": round(total, 3),
                "api_metrics": dict(self.listener.api),
                "metrics": {
                    "precision": round(precision, 6),
                    "recall": round(recall, 6),
                    "f1": round(f1, 6),
                    **counts,
                    "total_pairs": len(self.y_true),
                    "expert_review_count": self.expert_review_count,
                },
                "cost": api_cost(self.agent_name, self.listener.api, pairs=len(self.y_true)),
                "timings": {
                    "offline_refinement": round(self.listener.timings["offline_refinement"], 4),
                    "online_refinement": round(self.listener.timings["online_refinement"], 4),
                    "total": round(total, 3),
                },
                "artifacts": {
                    "predictions": str(pred_dest),
                    "metrics": str(metrics_dest),
                    "summary": str(summary_dest),
                    "reviews": str(self.reviews.path),
                    "checkpoint": self.predictions.name,
                },
                "source_checksums": compute_source_checksums(),
            }
        )

        with metrics_dest.open("w", encoding="utf-8") as handle:
            json.dump(self.output, handle, indent=2)

        summary_payload = dict(self.output)
        summary_payload["pair_results"] = self.pair_results
        with summary_dest.open("w", encoding="utf-8") as handle:
            json.dump(summary_payload, handle, indent=2)

        self._emit(
            "Completed",
            processed=len(self.y_true),
            total=len(self.task_aligns),
            message=f"Completed {len(self.y_true)} pairs — F1: {f1:.3f}, P: {precision:.3f}, R: {recall:.3f}",
        )
        return self.output

    def _configure_logging(self) -> None:
        log_path = logs_dir() / "kroma.log"
        root_logger = logging.getLogger()
        if not root_logger.handlers:
            logging.basicConfig(
                filename=str(log_path),
                filemode="a",
                level=logging.INFO,
                format="[%(levelname)s] %(message)s",
            )
            console = logging.StreamHandler(sys.stdout)
            console.setLevel(logging.INFO)
            console.setFormatter(logging.Formatter("[%(levelname)s] %(message)s"))
            root_logger.addHandler(console)
        self.logger = logging.getLogger("kroma")
        self.logger.info(f"Logging initialized — writing to {log_path}")

    def _load_configs(self) -> None:
        method_cfg_name = getattr(self.args, "method_config", None)
        llm_folder = getattr(self.args, "llm", None)

        if method_cfg_name and llm_folder:
            method_path = configs_dir() / "method" / llm_folder / f"{method_cfg_name}.jsonl"
            if not method_path.exists():
                method_path = configs_dir() / "method" / llm_folder / f"{method_cfg_name}.json"
            self.logger.info(f"Method config path: {method_path}")
            method_cfg = load_config(method_path)
        else:
            method_cfg = {
                "agent_type": getattr(self.args, "backend", None) or DEFAULT_CHAT_BACKEND,
                "agent_name": getattr(self.args, "model", None) or DEFAULT_CHAT_MODEL,
                "embedding_model": DEFAULT_EMBED_MODEL,
                "task": getattr(self.args, "dataset", None) or "demo_small",
                "method_name": "kroma",
                "query_options": None,
            }

        self.agent_type = getattr(self.args, "backend", None) or method_cfg.get("agent_type", DEFAULT_CHAT_BACKEND)
        self.agent_configs = method_cfg.get("agent_configs", [])
        explicit_model = getattr(self.args, "model", None)
        if explicit_model:
            self.agent_name = explicit_model
        elif method_cfg.get("agent_name"):
            self.agent_name = method_cfg["agent_name"]
        elif self.agent_configs:
            self.agent_name = "+".join(cfg.get("agent_name", "unknown") for cfg in self.agent_configs)
        else:
            self.agent_name = DEFAULT_CHAT_MODEL

        self.method_name = method_cfg.get("method_name", "kroma")
        self.task_key = getattr(self.args, "dataset", None) or method_cfg["task"]
        self.embed_model_name = method_cfg.get("embedding_model", DEFAULT_EMBED_MODEL)
        self.n_rounds = method_cfg.get("n_rounds", 1)
        self.dropout = method_cfg.get("dropout", 0.0)

        dataset_path = configs_dir() / "datasets" / f"{self.task_key}.json"
        self.logger.info(f"Dataset config path: {dataset_path}")
        self.dataset_cfg = load_config(dataset_path)

        if method_cfg.get("query_options") is not None:
            self.query_opts = list(method_cfg["query_options"])
        else:
            self.query_opts = list(self.dataset_cfg.get("default_query_options", ["ontology"]))

        # Ablation and threshold configuration
        if getattr(self.args, "no_knowledge_retrieval", False):
            self.enable_knowledge_retrieval = False
        else:
            self.enable_knowledge_retrieval = bool(
                getattr(
                    self.args,
                    "enable_knowledge_retrieval",
                    method_cfg.get("enable_knowledge_retrieval", True),
                )
            )
        if getattr(self.args, "no_refinement", False):
            self.enable_refinement = False
        else:
            self.enable_refinement = bool(
                getattr(
                    self.args,
                    "enable_refinement",
                    method_cfg.get("enable_refinement", True),
                )
            )

        self.confidence_threshold = float(
            getattr(self.args, "confidence_threshold", DEFAULT_CONFIDENCE_THRESHOLD)
        )
        self.n_shot_demo = int(getattr(self.args, "n_shot", N_SHOT_DEMO))
        self.temperature = float(getattr(self.args, "temperature", DEFAULT_TEMPERATURE))
        self.context_length = int(getattr(self.args, "context_length", DEFAULT_CONTEXT_LENGTH))
        self.max_tokens = int(getattr(self.args, "max_tokens", DEFAULT_MAX_TOKENS))
        self.timeout = int(getattr(self.args, "timeout", DEFAULT_OLLAMA_TIMEOUT))
        self.ollama_url = getattr(self.args, "ollama_url", None) or DEFAULT_OLLAMA_URL

        csv_folder = resolve_project_path(self.dataset_cfg["csv_folder"])
        self.csv_paths = [csv_folder / f"{name}.csv" for name in self.dataset_cfg["datasets"]]
        self.demo_csv_path = (
            resolve_project_path(self.dataset_cfg["demo_csv"])
            if self.dataset_cfg.get("demo_csv")
            else None
        )

        dictionary_paths = load_config(configs_dir() / "dictionary.json")
        self.dictionary: Dict[str, Any] = {}
        for key, raw_path in dictionary_paths.items():
            resolved = resolve_project_path(raw_path)
            if resolved.exists():
                self.dictionary[key] = load_cache(resolved)
            else:
                self.dictionary[key] = {}

    def _verify_models(self) -> None:
        """Verify local Ollama models enforce strict <= 4B parameter limit."""
        if self.agent_type == "ollama" and not self.args.debate:
            info = verify_eligible_model(self.agent_name, base_url=self.ollama_url)
            self.model_metadata = info.to_dict()
        elif self.args.debate and self.agent_configs:
            verified = []
            for cfg in self.agent_configs:
                if cfg.get("agent_type", "ollama") == "ollama":
                    verified.append(
                        verify_eligible_model(cfg["agent_name"], base_url=self.ollama_url).to_dict()
                    )
            self.model_metadata = {"debate_agents": verified}

    def _open_outputs(self) -> None:
        sig_payload = {
            "task": self.task_key,
            "method": self.method_name,
            "agent_type": self.agent_type,
            "agent_name": self.agent_name,
            "debate": bool(getattr(self.args, "debate", False)),
            "size": getattr(self.args, "size", "full"),
            "max_pairs": getattr(self.args, "max_pairs", None),
            "reasoning": bool(getattr(self.args, "reasoning", False)),
            "active_learning": bool(getattr(self.args, "active_learning", False)),
            "confidence_threshold": self.confidence_threshold,
            "enable_knowledge_retrieval": self.enable_knowledge_retrieval,
            "enable_refinement": self.enable_refinement,
            "n_shot_demo": self.n_shot_demo,
            "temperature": self.temperature,
            "context_length": self.context_length,
            "max_tokens": self.max_tokens,
            "timeout": self.timeout,
            "n_rounds": self.n_rounds,
            "agent_configs": self.agent_configs,
            "seed": RANDOM_SEED,
        }
        self.checkpoint_key = build_run_signature(sig_payload)
        self.run_id = make_run_id(self.task_key, self.agent_name, sig_payload)
        mode = "baseline" if getattr(self.args, "baseline", False) else "results"

        self.predictions = PredictionRepository(
            self.task_key,
            self.method_name,
            self.agent_name,
            debate=bool(getattr(self.args, "debate", False)),
            size=getattr(self.args, "size", "full"),
            reasoning=bool(getattr(self.args, "reasoning", False)),
            baseline=bool(getattr(self.args, "baseline", False)),
            active_learning=bool(getattr(self.args, "active_learning", False)),
            compare_models=bool(getattr(self.args, "compare_models", False)),
            bisim=bool(getattr(self.args, "bisim", False)),
            checkpoint_key=self.checkpoint_key,
        )
        self.reviews = ReviewRepository(self.dataset_cfg["subtask"], mode=mode, run_id=self.run_id)

    def _build_task(self) -> None:
        src_dict = self.dataset_cfg.get("source_dict")
        tgt_dict = self.dataset_cfg.get("target_dict")
        loader = CsvAlignmentLoader(
            self.csv_paths,
            dataset=self.dataset_cfg["dataset_type"],
            dictionary=self.dictionary,
            source_dict_key=src_dict,
            target_dict_key=tgt_dict,
        )
        source, target, raw_alignments = loader.load()

        explicit_demo = None
        if self.demo_csv_path and self.demo_csv_path.exists():
            demo_loader = CsvAlignmentLoader(
                [self.demo_csv_path],
                dataset=self.dataset_cfg["dataset_type"],
            )
            _, _, explicit_demo = demo_loader.load()

        (
            self.source,
            self.target,
            self.task_aligns,
            self.source_meta,
            self.target_meta,
            self.source_map,
            self.target_map,
            self.demo_pool,
        ) = build_ontology_matching_task(
            source,
            target,
            raw_alignments,
            sample_sz=self.dataset_cfg["sample_sz"],
            dictionary=self.dictionary,
            query_opts=self.query_opts,
            enable_knowledge_retrieval=self.enable_knowledge_retrieval,
            explicit_demo_alignments=explicit_demo,
        )

    def _prepare_graph(self) -> None:
        self.compressed_graph = merge_graphs(self.source, self.target)
        for src, tgt, _ in self.task_aligns:
            self.compressed_graph.setdefault(src, set())
            self.compressed_graph.setdefault(tgt, set())
        nodes = set(self.compressed_graph) | {
            child for children in self.compressed_graph.values() for child in children
        }
        self.rank_attr_map = compute_node_ranks(self.compressed_graph)
        self.equiv_classes = {node: node for node in nodes}
        if self.enable_refinement:
            offline_refine(adj=self.compressed_graph, rank_attr=self.rank_attr_map)

    def _build_stores(self) -> None:
        self.embedder = create_embedding_model("huggingface", self.embed_model_name)
        bind_conceptnet_embedder(self.embedder)

        eval_src = {src[0] for src, _, _ in self.task_aligns}
        eval_tgt = {tgt[0] for _, tgt, _ in self.task_aligns}
        source_nodes = list(self.source.keys())
        target_nodes = list(self.target.keys())

        src_text, src_combined = self._combined_with_cache("source", source_nodes, self.source_meta)
        tgt_text, tgt_combined = self._combined_with_cache("target", target_nodes, self.target_meta)

        self.source_text_map = {node[0]: src_text[i] for i, node in enumerate(source_nodes)}
        self.target_text_map = {node[0]: tgt_text[i] for i, node in enumerate(target_nodes)}
        self.source_vec_map = {node[0]: src_combined[i] for i, node in enumerate(source_nodes)}
        self.target_vec_map = {node[0]: tgt_combined[i] for i, node in enumerate(target_nodes)}

        pool_src = [node for node in source_nodes if node[0] not in eval_src]
        pool_tgt = [node for node in target_nodes if node[0] not in eval_tgt]

        self.src_store = VectorStore()
        self.tgt_store = VectorStore()
        if pool_src:
            self.src_store.add(
                ext_ids=pool_src,
                embeddings=[self.source_vec_map[node[0]] for node in pool_src],
            )
        if pool_tgt:
            self.tgt_store.add(
                ext_ids=pool_tgt,
                embeddings=[self.target_vec_map[node[0]] for node in pool_tgt],
            )

    def _combined_with_cache(
        self,
        side: str,
        nodes: List[Tuple[str, str]],
        meta: Dict[str, Dict[str, List[str]]],
    ) -> Tuple[np.ndarray, np.ndarray]:
        if not nodes:
            return np.zeros((0, 768), dtype="float32"), np.zeros((0, 896), dtype="float32")

        labels = [
            f"{meta.get(node[0], {}).get('labels', [node[0]])[0]}"
            for node in nodes
        ]
        edge_digest = hashlib.sha256(
            json.dumps(
                {str(k): sorted(str(v) for v in vs) for k, vs in self.compressed_graph.items()},
                sort_keys=True,
            ).encode("utf-8")
        ).hexdigest()[:12]
        cache_sig = hashlib.sha256(
            json.dumps(
                {
                    "task": self.task_key,
                    "side": side,
                    "embed_model": self.embed_model_name,
                    "kr": self.enable_knowledge_retrieval,
                    "labels": labels,
                    "edges": edge_digest,
                    "node2vec": NODE2VEC_DEFAULTS,
                },
                sort_keys=True,
            ).encode("utf-8")
        ).hexdigest()[:16]

        from kroma.paths import embeddings_cache_dir

        cache_path = embeddings_cache_dir() / f"{self.task_key}_{side}_{cache_sig}.npz"
        if cache_path.exists():
            loaded = np.load(cache_path)
            return loaded["text"], loaded["combined"]

        text = np.asarray(self.embedder.encode(labels), dtype="float32")
        combined = np.asarray(
            compute_combined_embeddings(
                adj_dict=self.compressed_graph,
                node_keys=nodes,
                text_embs=text,
                n2v_kwargs=dict(NODE2VEC_DEFAULTS),
                combine_method="concat",
                alpha=0.5,
            ),
            dtype="float32",
        )
        np.savez_compressed(cache_path, text=text, combined=combined)
        return text, combined

    def _replay_checkpoint_refinement(self) -> None:
        """Reconstruct online-refinement state before resuming a checkpoint.

        Checkpoints store per-pair accepted decisions rather than a mutable graph.
        Replaying only accepted rows makes a resumed run follow the same graph
        transition sequence as an uninterrupted run without inventing new edges.
        """
        if not self.enable_refinement:
            return
        for row in self.predictions.rows:
            if not row.get("accepted", False):
                continue
            src = (row.get("source"), row.get("source_uri"))
            tgt = (row.get("target"), row.get("target_uri"))
            if not all(src) or not all(tgt):
                continue
            self.equiv_classes, _ = online_refine(
                self.compressed_graph,
                self.rank_attr_map,
                self.equiv_classes,
                [(src, tgt)],
                int(row.get("pred_relation", 0)),
            )

    def _snapshot_refine(self, index: int) -> None:
        snapshot = {node: set(children) for node, children in self.compressed_graph.items()}
        snapshot_ranks = compute_node_ranks(snapshot)
        started = time.time()
        refined = timed(self.listener, "offline_refinement")(offline_refine)(snapshot, snapshot_ranks)
        self.rank_attr_map = compute_node_ranks(refined)
        self.logger.info(f"[Benchmark] offline_refine at idx={index} took {time.time() - started:.3f}s")

    def _build_demo_block(self) -> str:
        if self.n_shot_demo <= 0 or not self.demo_pool:
            return ""
        demonstrations = random.sample(self.demo_pool, min(self.n_shot_demo, len(self.demo_pool)))
        lines = ["Here are some examples of source<->target -> relation:"]
        for s_key, t_key, lbl in demonstrations:
            s_code, t_code = s_key[0], t_key[0]
            s_lbl = list_to_str(self.source_meta.get(s_code, {}).get("labels", [s_code]))
            t_lbl = list_to_str(self.target_meta.get(t_code, {}).get("labels", [t_code]))
            related = "are related." if str(lbl) == "1" else "do not appear to be related."
            lines.append(f'The concept "{s_lbl}" and "{t_lbl}" {related}\n')
        return "\n".join(lines) + "\n"

    def _score_pair(self, src_key, tgt_key, label, f1, index: int, total_pairs: int) -> None:
        src_code, tgt_code = src_key[0], tgt_key[0]
        src_meta = self.source_meta.get(src_code, {"parents": [], "children": [], "synonyms": [], "labels": [src_code]})
        tgt_meta = self.target_meta.get(tgt_code, {"parents": [], "children": [], "synonyms": [], "labels": [tgt_code]})
        src_label = list_to_str(src_meta.get("labels") or [src_code])
        tgt_label = list_to_str(tgt_meta.get("labels") or [tgt_code])

        src_emb = self.source_text_map.get(src_code)
        if src_emb is None:
            src_emb = np.asarray(self.embedder.encode([src_label])[0], dtype="float32")
        tgt_emb = self.target_text_map.get(tgt_code)
        if tgt_emb is None:
            tgt_emb = np.asarray(self.embedder.encode([tgt_label])[0], dtype="float32")

        denom = float(np.linalg.norm(src_emb) * np.linalg.norm(tgt_emb))
        similarity = float(np.dot(src_emb, tgt_emb) / denom) if denom > 0 else 0.0
        self.logger.info(f"Pair cosine(sim)={similarity:.3f} for {src_label} <-> {tgt_label}")

        demo_block = self._build_demo_block()
        if self.enable_knowledge_retrieval:
            meta_block = (
                f'The source concept "{src_label}" has parents {", ".join(src_meta["parents"])}, '
                f'children {", ".join(src_meta["children"])}, synonyms {", ".join(src_meta["synonyms"])}, '
                f'and labels {", ".join(src_meta["labels"])}.\n'
                f'The target concept "{tgt_label}" has parents {", ".join(tgt_meta["parents"])}, '
                f'children {", ".join(tgt_meta["children"])}, synonyms {", ".join(tgt_meta["synonyms"])}, '
                f'and labels {", ".join(tgt_meta["labels"])}.\n\n'
            )
            src_qvec = self.source_vec_map.get(src_code)
            tgt_qvec = self.target_vec_map.get(tgt_code)
            src_hits = self.src_store.query(src_qvec, top_k=RETRIEVAL_TOP_K) if src_qvec is not None else []
            tgt_hits = self.tgt_store.query(tgt_qvec, top_k=RETRIEVAL_TOP_K) if tgt_qvec is not None else []
            src_ctx = [
                f"{list_to_str(self.source_meta[name]['labels'])}"
                for (name, _), _ in src_hits
                if name in self.source_meta
            ]
            tgt_ctx = [
                f"{list_to_str(self.target_meta[name]['labels'])}"
                for (name, _), _ in tgt_hits
                if name in self.target_meta
            ]
            rag_block = (
                f'For the source concept "{src_label}", the most similar context labels are: {", ".join(src_ctx) or "none"}. '
                f'For the target concept "{tgt_label}", the most similar context labels are: {", ".join(tgt_ctx) or "none"}.\n\n'
            )
        else:
            meta_block = ""
            rag_block = ""

        details = agent_inference(
            debate=bool(getattr(self.args, "debate", False)),
            agent_configs=self.agent_configs,
            backend=self.agent_type,
            model_name=self.agent_name,
            source_term=(src_code, self.source.get(src_key, [])),
            target_term=(tgt_code, self.target.get(tgt_key, [])),
            pcmaps={"source": self.source_map, "target": self.target_map},
            dictionary=self.dictionary,
            options=self.query_opts,
            embed_model=self.embedder,
            store=(self.src_store, self.tgt_store),
            n_rounds=self.n_rounds,
            dropout=self.dropout,
            reasoning=bool(getattr(self.args, "reasoning", False)),
            active_learning=bool(getattr(self.args, "active_learning", False)),
            f1_score=f1,
            bisim=bool(getattr(self.args, "bisim", False)),
            context=demo_block + meta_block + rag_block,
            confidence_threshold=self.confidence_threshold,
            enable_knowledge_retrieval=self.enable_knowledge_retrieval,
            temperature=self.temperature,
            max_tokens=self.max_tokens,
            context_length=self.context_length,
            timeout=self.timeout,
            host_url=self.ollama_url,
            return_details=True,
        )

        prediction = details["prediction"]
        llm_metrics = details["metrics"]
        confidence = details["confidence"]
        accept = details["accept"]
        decision_status = details["decision_status"]
        expert_review = details["expert_review"]
        parse_status = details["parse_status"]
        raw_responses = details["raw_responses"]

        self.listener.add_api(llm_metrics)

        refinement_effect = "disabled" if not self.enable_refinement else "skipped_uncertain"
        expert_questions = []
        if accept and self.enable_refinement:
            self.equiv_classes, expert_questions = timed(self.listener, "online_refinement")(online_refine)(
                self.compressed_graph,
                self.rank_attr_map,
                self.equiv_classes,
                [(src_key, tgt_key)],
                prediction,
            )
            if expert_questions:
                expert_review = True
                refinement_effect = f"conflict_queued ({len(expert_questions)} edge(s))"
            else:
                refinement_effect = "merged" if prediction == 1 else "preserved_split"

        if expert_review:
            self.expert_review_count += 1
            reason = "refinement_conflict" if expert_questions else f"{decision_status}_{parse_status}"
            self.reviews.append(src_key, tgt_key, expert_questions, reason=reason, confidence=confidence)

        row = dict(
            source_label=src_label,
            target_label=tgt_label,
            source=src_code,
            source_uri=src_key[1],
            target=tgt_code,
            target_uri=tgt_key[1],
            similarity=round(similarity, 6),
            confidence=confidence,
            true_relation=int(label),
            pred_relation=int(prediction),
            raw_prediction=int(details["raw_prediction"]),
            decision_status=decision_status,
            parse_status=parse_status,
            accepted=accept,
            expert_review=expert_review,
            refinement_effect=refinement_effect,
            raw_response=raw_responses[-1] if raw_responses else "",
            api_metrics=llm_metrics,
        )
        self.predictions.append(row)
        self.pair_results.append(row)
        self.y_true.append(int(label))
        self.y_pred.append(int(prediction))

        self._emit(
            "Scoring candidate pairs",
            processed=index,
            total=total_pairs,
            message=f"{src_code} <-> {tgt_code}: {decision_status} (pred={prediction}, conf={confidence})",
        )
