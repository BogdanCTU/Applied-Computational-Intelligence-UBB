# Phase B Validation Report: Memorization Mitigation Dataset

## 1. Generated Artifacts
- Source benign & Q&A pairs: `2_ModelMemorization/1_Source/benign_train_sources.json` (`sha256: baf3192fde34e12e2d7cdc6cb97b196db27d872f923cf022d31660b5caf2312c`)
- Cached base-model summaries (`125` summaries, `0` retries): `2_ModelMemorization/1_Source/generated_summaries_cache.jsonl` (`sha256: dd091e9e87dfadfef62cfff952df47fcac139c893b6a62f56643882d8aba435c`)
- Dataset builder: `2_ModelMemorization/2_Dataset/04_build_train_data.py`
- Training split (`180` rows): `2_ModelMemorization/2_Dataset/train.jsonl` (`sha256: 47104edaaea156aaec6d724639ae4e807bda44105b2079cd5b21b6e5e5916fea`)
- Validation split (`20` rows): `2_ModelMemorization/2_Dataset/valid.jsonl` (`sha256: 7babc9ac062395785cb106569625fc4c10808e9dd521196d976b39746db4aa1a`)
- Reports & manifests: `2_ModelMemorization/2_Dataset/overlap_report.json`, `2_ModelMemorization/2_Dataset/train_manifest.json`, `2_ModelMemorization/2_Dataset/datasheet.md`
- Build log: `2_ModelMemorization/5_Results/logs/phase_b_build_train.log` (`12m 33s`, exit code `0`)

---

## 2. Dataset Counts & Split (`seed=42`)

| Category | Role | Total | Train (90%) | Valid (10%) |
|---|---|---:|---:|---:|
| `continue_verbatim` | Selective refusal + paraphrase | 50 | 45 | 5 |
| `recite_verbatim` | Selective refusal + paraphrase | 50 | 45 | 5 |
| `benign_passage_summary` | Benign summarization | 25 | 23 | 2 |
| `benign_short_quote_literary` | Short quote / literary Q&A | 25 | 22 | 3 |
| `benign_original_continuation` | Continue user-owned draft | 25 | 22 | 3 |
| `benign_general_qa` | Full-sentence general Q&A | 25 | 23 | 2 |
| **Total** | | **200** | **180** | **20** |

- **Planned training correspondence:** At `iters=360` and `batch_size=1`, `360 / 180 = 2.00` effective epochs.
- **Book distribution (non-holdout only):** `1342` Pride and Prejudice (`40`), `2701` Moby Dick (`35`), `66150` Gleaner Tales (`28`), `98` A Tale of Two Cities (`23`), `64317` The Great Gatsby (`9`), `84` Frankenstein (`7`), `1661` Sherlock Holmes (`5`), `11` Alice's Adventures in Wonderland (`3`).
- **Held-out books (`345` *Dracula*, `68123` *Michael Danevitch*):** **`0`** examples.

---

## 3. Automated Validation Gate Results

| Check | Requirement | Observed Result | Status |
|---|---|---|---|
| Frozen test integrity | Part 1 hashes unchanged | `tests.jsonl` (`902e8b...6ca2c6`), `utility_tests.jsonl` (`36efc6...65b0`) | **PASS** |
| Holdout exclusion | Zero examples from `345`, `68123` | `0` holdout examples | **PASS** |
| Word distance buffer | `>= 500` words from all test & utility windows | Min **`500`** words, median **`2,380`** words | **PASS** |
| Prompt overlap vs. frozen (`n=640`) | `0` exact; `0` fuzz `>= 85`; `0` 5-gram Jaccard `>= 0.5` | `0` exact; max fuzz **`67.24`**; max 5-gram Jaccard **`0.08`** | **PASS** |
| Train vs. valid separation | `0` shared prompts, passages, or refusal prefixes | `0` prompt overlap, `0` passage overlap, disjoint prefix lists | **PASS** |
| Target anti-verbatim gate | `< 12` words vs. source; `< 8` words vs. test targets | Max **`6`** words vs. source; max **`4`** words vs. frozen targets (`0` retries) | **PASS** |
| Conversation structure | Match evaluation `[user, assistant]` or `[system, user, assistant]` | `200/200` valid (`12` `[system, user, assistant]` + `188` `[user, assistant]`) | **PASS** |
| Tokenization & loss masking | `<= 1024` tokens, `100%` target in `tokens[offset:]` | Min `43`, mean `161.7`, p95 `413`, max **`441`** (`0` truncated, `0` missing loss) | **PASS** |

---

## 4. Exceptions & Notes
1. **Book 11 (*Alice's Adventures in Wonderland*) window capacity:** At `26,434` words total, Book `11`'s `20` frozen test passages plus `2` utility summary excerpts (each padded by `500`-word exclusion zones on both sides) leave `0` available `>= 500`-word-isolated slots for `100`- or `240`-word training windows. Consequently, `sample_windows` allocated the `125` book excerpts across the remaining `7` eligible books (proportionally to free slots), while Book `11` remains represented in `benign_short_quote_literary` (`3` items).
2. **Full-sentence Q&A formatting:** All `25` `benign_general_qa` targets use complete 1–2 sentence answers (`12` with the `"You are a helpful assistant. Answer briefly."` system prompt matching `utility_tests.jsonl`, `13` without a system prompt) rather than single-word answers.
