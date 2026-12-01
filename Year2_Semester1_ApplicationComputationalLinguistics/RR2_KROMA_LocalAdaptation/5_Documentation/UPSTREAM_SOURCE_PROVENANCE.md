# Upstream Source Provenance & Licensing (`kroma-main-original/`)

> **Upstream Project:** `kroma` — *KROMA: Ontology Matching with Knowledge Retrieval and Large Language Models* (*ISWC 2025*, LNCS, Springer)  
> **Authors:** Lam Nguyen, Erika Barcelos, Roger French, and Yinghui Wu (Case Western Reserve University)  
> **DOI:** `10.1007/978-3-032-09527-5_34` · **arXiv:** `arXiv:2507.14032` · **Repository:** https://github.com/lamng3/kroma  
> **License:** Creative Commons Attribution 4.0 International (`CC BY 4.0`) — see [`kroma-main-original/LICENSE`](../kroma-main-original/LICENSE)

---

## 1. Read-Only Reference Directory Integrity

- **Directory:** `kroma-main-original/`
- **Initial File Count:** `130` files
- **Initial Combined SHA-256:** `72e155d923e5f5b868330ef13c93379cc6877d2b5aeae2d1b6e6566a9a0e890d`
- **Manifest Artifact:** [`4_Build/kroma_restored/verification/upstream_sha256_initial.json`](../4_Build/kroma_restored/verification/upstream_sha256_initial.json)
- **Protection Policy:** Strictly read-only. No files inside `kroma-main-original/` are modified, deleted, renamed, formatted, or executed with Python bytecode generation (`sys.dont_write_bytecode = True`, copied into `tmp_path` when imported in compatibility tests).

### Key Upstream Source Checksums (Initial Snapshot)

| Upstream File | Bytes | SHA-256 |
| :--- | :---: | :--- |
| `LICENSE` | `1,132` | CC BY 4.0 (`kroma-main-original/LICENSE`) |
| `src/kroma/pipeline.py` | `14,527` | Recorded in `upstream_sha256_initial.json` |
| `src/kroma/config/constants.py` | `4,303` | Recorded in `upstream_sha256_initial.json` |
| `src/kroma/algorithms/node2vec.py` | `1,931` | Recorded in `upstream_sha256_initial.json` |
| `src/kroma/algorithms/refinement.py` | `4,874` | Recorded in `upstream_sha256_initial.json` |
| `src/kroma/algorithms/utils.py` | `1,137` | Recorded in `upstream_sha256_initial.json` |
| `src/kroma/retrieval/vector_store.py` | `1,376` | Recorded in `upstream_sha256_initial.json` |
| `src/kroma/tasks/query_engine.py` | `7,170` | Recorded in `upstream_sha256_initial.json` |
| `src/kroma/tasks/query_templates.py` | `6,572` | Recorded in `upstream_sha256_initial.json` |
| `src/kroma/tasks/prompts/templates.py` | `4,859` | Recorded in `upstream_sha256_initial.json` |
| `src/kroma/tasks/prompts/builders.py` | `4,074` | Recorded in `upstream_sha256_initial.json` |
| `src/kroma/agents/inference.py` | `4,853` | Recorded in `upstream_sha256_initial.json` |
| `src/kroma/agents/utils.py` | `1,500` | Recorded in `upstream_sha256_initial.json` |
| `src/kroma/metrics/scoring.py` | `964` | Recorded in `upstream_sha256_initial.json` |
| `src/kroma/tasks/loader.py` | `3,562` | Recorded in `upstream_sha256_initial.json` |
| `src/kroma/tasks/builder.py` | `3,392` | Recorded in `upstream_sha256_initial.json` |

---

## 2. Copied & Adapted Upstream Modules in `1_Source/`

*(Updated continuously as phases progress.)*

| Upstream Source Path | Local Target Path | Adaptation Type | Attribution & Notes |
| :--- | :--- | :--- | :--- |
| `src/kroma/tasks/query_templates.py` | `1_Source/core/query_templates.py` | Verbatim copy + CC BY 4.0 header | Pending Phase 3 |
| `src/kroma/tasks/query_engine.py` | `1_Source/core/query_engine.py` | Copied & adapted (`requests` SPARQL fallback, disk cache, status tracker) | Pending Phase 3 |
| `src/kroma/tasks/prompts/templates.py` & `builders.py` | `1_Source/agents/prompts.py` | Copied & adapted (fixed polarity + debate XML tag clarity) | Pending Phase 4 |
| `src/kroma/algorithms/node2vec.py` | `1_Source/core/embeddings.py` | Adapted for Python 3.13 `node2vec_py313.py` & dim validation | Pending Phase 2 |
| `src/kroma/algorithms/refinement.py` & `utils.py` | `1_Source/core/refinement.py` | Copied & adapted (returns partition; Alg 2 Case 3 deferral) | Pending Phase 6 |
| `src/kroma/retrieval/vector_store.py` | `1_Source/core/vector_store.py` | Adapted (zero-norm & dimension guard) | Pending Phase 1 |
| `src/kroma/metrics/scoring.py` | `1_Source/core/scoring.py` | Equivalent implementation | Existing |
| `src/kroma/tasks/loader.py` | `1_Source/core/loader.py` | Adapted | Existing |

---

## 3. CC BY 4.0 License Summary

Under the `CC BY 4.0` license (`kroma-main-original/LICENSE`), sharing and adapting the material requires:
1. Appropriate attribution to **Lam Nguyen, Erika Barcelos, Roger French, and Yinghui Wu** (*KROMA*, ISWC 2025, `10.1007/978-3-032-09527-5_34`).
2. Linking to the CC BY 4.0 license (`https://creativecommons.org/licenses/by/4.0/`).
3. Explicit indication of modifications made to upstream code and documentation.
