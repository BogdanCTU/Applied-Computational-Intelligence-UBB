"""Shared fixtures and offline tiny transformer builder for unit tests."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Dict, List

import pytest
from tokenizers import Tokenizer
from tokenizers.models import WordLevel
from tokenizers.pre_tokenizers import Whitespace
from transformers import PreTrainedTokenizerFast, RobertaConfig, RobertaForSequenceClassification

from dataset.schema import DatasetRecord, records_to_dataframe


def pytest_configure(config: pytest.Config) -> None:
    config.addinivalue_line(
        "markers",
        "integration: marks tests requiring real collected datasets, downloaded/trained models, or Streamlit app smoke checks",
    )


@pytest.fixture
def sample_csharp_records() -> List[Dict]:
    """Synthetic multi-repo C# dataset with Clean/Bugged pairs, Methods and Classes."""
    pairs = [
        (
            "RepoAlpha",
            "c1001",
            "Method",
            "NULL_DEREFERENCE",
            "public int GetLength(string text)\n{\n    return text.Length;\n}",
            "public int GetLength(string text)\n{\n    if (text == null) return 0;\n    return text.Length;\n}",
        ),
        (
            "RepoBeta",
            "c1002",
            "Method",
            "RESOURCE_LEAK",
            "public string ReadAll(string path)\n{\n    var sr = new StreamReader(path);\n    return sr.ReadToEnd();\n}",
            "public string ReadAll(string path)\n{\n    using var sr = new StreamReader(path);\n    return sr.ReadToEnd();\n}",
        ),
        (
            "RepoGamma",
            "c1003",
            "Method",
            "NULL_DEREFERENCE",
            "public void ProcessUser(User u)\n{\n    Console.WriteLine(u.Name.Trim());\n}",
            "public void ProcessUser(User u)\n{\n    if (u?.Name == null) return;\n    Console.WriteLine(u.Name.Trim());\n}",
        ),
        (
            "RepoDelta",
            "c1004",
            "Class",
            "RESOURCE_LEAK",
            "public class FileLoader\n{\n    public byte[] Load(string p)\n    {\n        var fs = File.OpenRead(p);\n        var buf = new byte[fs.Length];\n        fs.Read(buf, 0, buf.Length);\n        return buf;\n    }\n}",
            "public class FileLoader\n{\n    public byte[] Load(string p)\n    {\n        using var fs = File.OpenRead(p);\n        var buf = new byte[fs.Length];\n        fs.Read(buf, 0, buf.Length);\n        return buf;\n    }\n}",
        ),
        (
            "RepoEpsilon",
            "c1005",
            "Method",
            "SECURITY_CWE-89",
            "public object FindUser(SqlConnection conn, string name)\n{\n    var cmd = new SqlCommand(\"SELECT * FROM Users WHERE Name = '\" + name + \"'\", conn);\n    return cmd.ExecuteScalar();\n}",
            "public object FindUser(SqlConnection conn, string name)\n{\n    var cmd = new SqlCommand(\"SELECT * FROM Users WHERE Name = @name\", conn);\n    cmd.Parameters.AddWithValue(\"@name\", name);\n    return cmd.ExecuteScalar();\n}",
        ),
        (
            "RepoZeta",
            "c1006",
            "Class",
            "NULL_DEREFERENCE",
            "public class OrderService\n{\n    public decimal Total(Order o)\n    {\n        return o.Items.Sum(i => i.Price);\n    }\n}",
            "public class OrderService\n{\n    public decimal Total(Order o)\n    {\n        if (o?.Items == null) return 0m;\n        return o.Items.Sum(i => i.Price);\n    }\n}",
        ),
        (
            "RepoEta",
            "c1007",
            "Method",
            "GENERAL_BUG_FIX",
            "public int Divide(int a, int b)\n{\n    return a / b;\n}",
            "public int Divide(int a, int b)\n{\n    if (b == 0) throw new ArgumentException(nameof(b));\n    return a / b;\n}",
        ),
        (
            "RepoTheta",
            "c1008",
            "Method",
            "UNINITIALIZED_VALUE",
            "public int ParseOrFail(string raw)\n{\n    int x;\n    if (raw != null) int.TryParse(raw, out x);\n    return raw.Length;\n}",
            "public int ParseOrFail(string raw)\n{\n    if (string.IsNullOrEmpty(raw)) return 0;\n    return int.TryParse(raw, out var x) ? x : 0;\n}",
        ),
    ]

    records: List[Dict] = []
    for idx, (repo, commit, stype, cat, bugged, clean) in enumerate(pairs):
        pair_id = f"test::{repo}::{idx}"
        b_id = f"{pair_id}::bugged"
        c_id = f"{pair_id}::clean"
        records.append(
            DatasetRecord(
                sample_id=b_id,
                source="inferredbugs",
                repository=repo,
                commit_id=commit,
                file_path=f"src/{repo}.cs",
                code=bugged,
                label=1,
                bug_category=cat,
                sample_type=stype,
                parent_sample_id=pair_id,
                license="MIT",
                label_confidence="high",
                pair_id=pair_id,
            ).to_dict()
        )
        records.append(
            DatasetRecord(
                sample_id=c_id,
                source="inferredbugs",
                repository=repo,
                commit_id=commit,
                file_path=f"src/{repo}.cs",
                code=clean,
                label=0,
                bug_category="NONE",
                sample_type=stype,
                parent_sample_id=b_id,
                license="MIT",
                label_confidence="high",
                pair_id=pair_id,
            ).to_dict()
        )
    return records


@pytest.fixture
def sample_csharp_df(sample_csharp_records):
    return records_to_dataframe(sample_csharp_records)


@pytest.fixture
def tiny_local_transformer_dir(tmp_path: Path) -> Path:
    """Create a tiny offline Roberta transformer checkpoint + tokenizer for unit tests."""
    model_dir = tmp_path / "tiny_roberta"
    model_dir.mkdir(parents=True, exist_ok=True)

    vocab = {
        "<s>": 0,
        "<pad>": 1,
        "</s>": 2,
        "<unk>": 3,
        "public": 4,
        "int": 5,
        "void": 6,
        "string": 7,
        "class": 8,
        "return": 9,
        "if": 10,
        "null": 11,
        "var": 12,
        "new": 13,
        "using": 14,
        "{": 15,
        "}": 16,
        "(": 17,
        ")": 18,
        ";": 19,
        "text": 20,
        "Length": 21,
        "==": 22,
    }
    tok_backend = Tokenizer(WordLevel(vocab=vocab, unk_token="<unk>"))
    tok_backend.pre_tokenizer = Whitespace()
    fast_tok = PreTrainedTokenizerFast(
        tokenizer_object=tok_backend,
        bos_token="<s>",
        eos_token="</s>",
        cls_token="<s>",
        sep_token="</s>",
        pad_token="<pad>",
        unk_token="<unk>",
    )
    fast_tok.save_pretrained(model_dir)

    cfg = RobertaConfig(
        vocab_size=len(vocab),
        hidden_size=32,
        num_hidden_layers=1,
        num_attention_heads=2,
        intermediate_size=64,
        max_position_embeddings=64,
        num_labels=2,
        pad_token_id=1,
        bos_token_id=0,
        eos_token_id=2,
    )
    model = RobertaForSequenceClassification(cfg)
    model.save_pretrained(model_dir)
    return model_dir
