"""Unit tests for Phase 2/3 enhancements: enhanced AST, Roslyn semantic, CommitPack gates, and Wilson CIs."""

from __future__ import annotations

from pathlib import Path

from dataset.collectors.commitpack_collector import (
    CommitPackCSharpCollector,
    classify_commit_defect_category,
    verify_commitpack_fix_evidence,
)
from dataset.preprocessors.enhanced_ast_features import (
    ASTNodeSequenceTransformer,
    ENHANCED_AST_FEATURE_NAMES,
    EnhancedCSharpASTTransformer,
    extract_ast_node_sequence,
    extract_enhanced_csharp_features,
)
from dataset.preprocessors.roslyn_features import (
    ROSLYN_FEATURE_NAMES,
    RoslynSemanticFeatureTransformer,
    extract_roslyn_features_batch,
    is_roslyn_available,
)
from models.evaluator import compute_classification_metrics, compute_wilson_ci
from models.improved_models import ImprovedBugClassifier


def test_enhanced_ast_factory_return_field_and_null_dataflow():
    buggy_factory = (
        "public string ReadFile(string path)\n"
        "{\n"
        "    var stream = File.OpenRead(path);\n"
        "    var reader = new StreamReader(stream);\n"
        "    return reader.ReadToEnd();\n"
        "}"
    )
    clean_returned = (
        "public Stream OpenReader(string path)\n"
        "{\n"
        "    var stream = File.OpenRead(path);\n"
        "    return stream;\n"
        "}"
    )
    f_bug = extract_enhanced_csharp_features(buggy_factory)
    f_ret = extract_enhanced_csharp_features(clean_returned)
    assert set(ENHANCED_AST_FEATURE_NAMES).issubset(f_bug.keys())
    assert f_bug["factory_disposable_creations"] >= 1.0
    assert f_bug["strict_unmanaged_disposable_count"] >= 1.0
    assert f_ret["disposable_returned_count"] >= 1.0

    unguarded_null = (
        "public int NameLen(object obj)\n"
        "{\n"
        "    var user = obj as User;\n"
        "    return user.Name.Length;\n"
        "}"
    )
    guarded_null = (
        "public int NameLen(object obj)\n"
        "{\n"
        "    var user = obj as User;\n"
        "    if (user == null) return 0;\n"
        "    return user.Name.Length;\n"
        "}"
    )
    fn_bad = extract_enhanced_csharp_features(unguarded_null)
    fn_good = extract_enhanced_csharp_features(guarded_null)
    assert fn_bad["nullable_vars_unguarded_deref"] >= 1.0
    assert fn_good["nullable_vars_guarded"] >= 1.0
    assert fn_good["nullable_vars_unguarded_deref"] == 0.0

    # AST node sequence strips repo-specific identifier strings
    seq = extract_ast_node_sequence("public int FooSecretIdentifier(int x) { return x / 2; }")
    assert "method_declaration" in seq or "local_function_statement" in seq
    assert "FooSecretIdentifier" not in seq
    mat = EnhancedCSharpASTTransformer().transform([buggy_factory, clean_returned])
    assert mat.shape == (2, len(ENHANCED_AST_FEATURE_NAMES))
    seqs = ASTNodeSequenceTransformer().transform([buggy_factory, clean_returned])
    assert len(seqs) == 2 and all(isinstance(s, str) and len(s) > 0 for s in seqs)


def test_roslyn_features_and_missing_binary_fallback(tmp_path: Path):
    codes = [
        "public string ReadBad(string p) { var r = new StreamReader(p); return r.ReadToEnd(); }",
        "public string ReadGood(string p) { using var r = new StreamReader(p); return r.ReadToEnd(); }",
        "public int DerefNullable(string? s) { return s.Length; }",
    ]
    if is_roslyn_available():
        feats = extract_roslyn_features_batch(codes, use_cache=False)
        assert len(feats) == 3
        assert feats[0]["roslyn_idisposable_unmanaged"] >= 1.0
        assert feats[1]["roslyn_idisposable_managed"] >= 1.0
        assert feats[2]["roslyn_diag_cs8602"] >= 1.0

    # Graceful zero fallback if Roslyn DLL path does not exist
    tf = RoslynSemanticFeatureTransformer(
        dll_path=tmp_path / "missing" / "RoslynAnalyzer.dll",
        cache_path=tmp_path / "cache.json",
        use_cache=False,
    )
    arr = tf.transform(codes)
    assert arr.shape == (3, len(ROSLYN_FEATURE_NAMES))
    assert float(arr.sum()) == 0.0


def test_commitpack_filters_and_diff_verification():
    assert classify_commit_defect_category("Fix NullReferenceException in GetUser") == "NULL_DEREFERENCE"
    assert classify_commit_defect_category("Prevent file stream resource leak in Reader") == "RESOURCE_LEAK"
    assert classify_commit_defect_category("Fix crash when index is out of range") == "BOUNDARY_CHECK"
    assert classify_commit_defect_category("Refactor and format style in Helper.cs") is None
    assert classify_commit_defect_category("Merge pull request #12 from fix-null") is None

    assert CommitPackCSharpCollector.is_valid_production_cs_path("src/Core/Parser.cs") is True
    assert CommitPackCSharpCollector.is_valid_production_cs_path("tests/CoreTests/ParserTests.cs") is False
    assert CommitPackCSharpCollector.is_valid_production_cs_path("Form1.Designer.cs") is False

    before = "\n".join(
        [
            "public int Len(string s)",
            "{",
            "    int baseOffset = 4;",
            "    int scale = 2;",
            "    return s.Length + baseOffset + scale;",
            "}",
        ]
    )
    after = "\n".join(
        [
            "public int Len(string s)",
            "{",
            "    int baseOffset = 4;",
            "    int scale = 2;",
            "    if (s == null) return 0;",
            "    return s.Length + baseOffset + scale;",
            "}",
        ]
    )
    ok, reason = verify_commitpack_fix_evidence(before, after, "NULL_DEREFERENCE")
    assert ok is True, reason

    unrelated_after = "\n".join(
        [
            "public int Len(string s)",
            "{",
            "    int baseOffset = 5;",
            "    int scale = 2;",
            "    return s.Length + baseOffset + scale;",
            "}",
        ]
    )
    ok_bad, _ = verify_commitpack_fix_evidence(before, unrelated_after, "NULL_DEREFERENCE")
    assert ok_bad is False


def test_improved_model_profiles_and_wilson_ci(sample_csharp_df, tmp_path: Path):
    codes = sample_csharp_df["code"].tolist()
    labels = sample_csharp_df["label"].tolist()
    for profile in ("enhanced_ast", "roslyn_semantic", "combined_all"):
        clf = ImprovedBugClassifier(model_variant="hybrid_lr", seed=42, feature_profile=profile)
        clf.fit(codes, labels, val_codes=codes, val_labels=labels)
        probs = clf.predict_proba(codes)
        assert probs.shape == (len(codes),)
        assert float(probs.min()) >= 0.0 and float(probs.max()) <= 1.0

        save_dir = tmp_path / f"model_{profile}"
        clf.save(save_dir, threshold=0.55)
        loaded = ImprovedBugClassifier.load(save_dir)
        assert loaded.feature_profile == profile
        assert loaded.predict_proba(codes).shape == (len(codes),)

    lo, hi = compute_wilson_ci(31, 48)
    assert 0.45 < lo < 0.65 < hi < 0.80
    metrics = compute_classification_metrics([0, 0, 1, 1], [0.1, 0.2, 0.8, 0.9], threshold=0.5)
    assert "precision_bugged_ci95" in metrics and "recall_bugged_ci95" in metrics


def test_expanded_variable_scoped_csharp_ast_features():
    crypto_leak = (
        "public byte[] GenSalt()\n"
        "{\n"
        "    var rng = new RNGCryptoServiceProvider();\n"
        "    var buf = new byte[16];\n"
        "    rng.GetBytes(buf);\n"
        "    return buf;\n"
        "}"
    )
    f_leak = extract_enhanced_csharp_features(crypto_leak)
    assert f_leak["ext_disposable_creations"] >= 1.0
    assert f_leak["ext_unmanaged_disposables"] >= 1.0
    assert f_leak["ext_unmanaged_without_dispose_flag"] == 1.0

    dispose_and_async = (
        "public async Task<int> RunAsync(UserService svc)\n"
        "{\n"
        "    var item = svc.FirstOrDefault();\n"
        "    int len = item.Name.Length;\n"
        "    await svc.SaveAsync();\n"
        "    return len;\n"
        "}\n"
        "public void Dispose() { }"
    )
    f_async = extract_enhanced_csharp_features(dispose_and_async)
    assert f_async["is_dispose_method_flag"] == 1.0
    assert f_async["await_without_configure_await_count"] >= 1.0
    assert f_async["unguarded_null_src_vars"] >= 1.0
    assert f_async["unguarded_ref_param_deref"] >= 1.0
