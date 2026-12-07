# Data Collection Guide

## 1. End-to-End Pipeline Execution

```bash
PYTHONPATH=2_SourceCode .venv/bin/python -m bug_detector build-dataset
```

This single command:
1. Sparse-clones `microsoft/InferredBugs` (`inferredbugs/csharp`) into `1_Database/External/InferredBugs` if not present.
2. Runs `InferredBugsIngestor`, `GitHubBugFixCollector` (with resumable checkpointing in `1_Database/Datasets/v5/checkpoints/`), and `HardNegativeCollector` over `RoslynPreprocessor.dll`.
3. Enforces deduplication, cross-label conflict removal, and disjoint repository isolation across sources.
4. Exports `1_Database/Datasets/v5/csharp_bug_detection_v5.0.0.parquet`, `.csv`, and `dataset_audit_report_v5.0.0.json`, and persists all records/exclusions into `1_Database/SQLite/bug_detector_v5.db`.

## 2. Live GitHub REST API Mode

To collect directly from arbitrary GitHub repositories via REST API v3:

1. Set `GITHUB_TOKEN=<your_pat>` in `.env` (unauthenticated requests are limited to `60/hr`; authenticated requests allow `5,000/hr`).
2. Run:
```bash
PYTHONPATH=2_SourceCode .venv/bin/python -m bug_detector collect-github --repos owner/repo1 owner/repo2 --max-commits 50 --max-pairs 15
```
`GitHubRestClient` automatically tracks `X-RateLimit-Remaining`/`X-RateLimit-Reset` headers and retries transient HTTP `429`/`5xx` errors with exponential backoff.

## 3. Dataset Pipeline Diagram

```mermaid
flowchart TD
    A["InferredBugs (2,891 bug dirs)"] --> R["RoslynPreprocessor.dll"]
    B["GitHub Commits (60 repos)"] --> F["Commit & Diff Filter"] --> R
    C["Test-Backed Repos (45 repos)"] --> H["Complexity >= 4 & Clean History"] --> R
    R --> D["Deduplicator & Cross-Label Conflict Guard"]
    D -->|Valid| DB[("SQLite v5 + Parquet/CSV")]
    D -->|Rejected| EX["dataset_exclusions + Audit JSON"]
```


## 4. `v8.0.0` Evidence-Verified Pipeline & Manual Annotation

To build `v8.0.0` (`1_Database/Datasets/v8/`) without modifying `v5`, `v6`, or `v7`:

```bash
# Build v8.0.0 (872 methods / 184 repos) and locked frozen_eval_v8.0.0 (157 methods / 23 repos)
PYTHONPATH=2_SourceCode .venv/bin/python -m bug_detector build-v8-dataset

# Export a human-review annotation queue (all items start with manual_verdict="PENDING")
PYTHONPATH=2_SourceCode .venv/bin/python -m bug_detector export-annotations \
  --dataset-version v8.0.0 \
  --output-dir 1_Database/Datasets/v8/annotations \
  --limit 30

# Import completed human annotations into SQLite manual_annotations
PYTHONPATH=2_SourceCode .venv/bin/python -m bug_detector import-annotations \
  --input 1_Database/Datasets/v8/annotations/v8.0.0_annotation_queue.csv \
  --reviewer "Annotator Name"
```

- Uses `frozen_eval_v8_repos_manifest.json` (`30` GitHub + `45` InferredBugs repos, permanently disjoint from `v8.0.0`, `real_world_eval_v6.0.0`, and `real_world_eval_v7.0.0`).
- Runs `v8_evidence_verifier.py` and 5-gram token Jaccard near-duplicate detection (`detect_and_filter_near_duplicates`, threshold `0.90`).
