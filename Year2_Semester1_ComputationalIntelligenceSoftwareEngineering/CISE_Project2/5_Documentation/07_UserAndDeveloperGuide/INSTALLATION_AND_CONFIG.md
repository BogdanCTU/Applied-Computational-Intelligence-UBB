# Installation and Configuration Reference (`v7.0.0`)

## 1. Prerequisites

- Python `3.13+` with project virtual environment (`.venv/`)
- `.NET 9.0` SDK (`dotnet --version` -> `9.0.321`+, supplying bundled `Microsoft.CodeAnalysis.NetAnalyzers.dll` & MSBuild SDKs via `Microsoft.Build.Locator`)
- Git CLI (for sparse-cloning InferredBugs and mining local GitHub repositories)
- Optional: `GITHUB_TOKEN` in `.env` (raises GitHub REST API rate limit from `60 req/hr` to `5,000 req/hr`)

## 2. Setup Steps

```bash
# 1. Build the Roslyn C# preprocessor (4.14.0 + MSBuildLocator 1.9.1) in Release mode
dotnet build 2_SourceCode/RoslynPreprocessor/RoslynPreprocessor.csproj -c Release

# 2. Apply SQLite v5-v7 migrations cleanly
PYTHONPATH=2_SourceCode .venv/bin/python -W default -m bug_detector init-db

# 3. Copy .env.example if using GitHub REST API collection
cp .env.example .env
```

## 3. Configuration Reference (`4_AppBuild/Config/active_config.json`)

Validated via Pydantic v2 models in `2_SourceCode/bug_detector/config/settings.py`:

| Section | Key Parameters | `v7.0.0` Active Value / Default |
| --- | --- | --- |
| `collection` | `inferredbugs_max_records`, `github_max_repos`, `hard_negatives_max_repos`, `hard_negative_min_complexity` | `5000`, `60`, `45`, `4` |
| `normalization` | `strip_comments`, `collapse_whitespace`, `abstract_string_literals`, `abstract_numeric_literals`, `preserve_special_literals` | `true` |
| `features` | `experiment_code` (`A`–`O`), `enabled_groups`, `tfidf_max_token_features`, `tfidf_max_api_features`, `tfidf_max_ast_pattern_features` | `N` (all `8` groups including `semantic`), `300`, `100`, `150` |
| `thresholds` | `binary_mode`, `decision_threshold`, `calibration_method` | `true`, `0.48`, `"isotonic"` |
| `validation` | `outer_folds`, `inner_folds`, `independent_test_repo_fraction`, `hard_negative_test_repos` | `5`, `3`, `0.22`, `12` |
| `inference` | `active_model_version`, `active_model_path`, `require_clean_syntax`, `top_local_evidence_count` | `v7_lo_N_20261207_124708`, `true`, `8` |
