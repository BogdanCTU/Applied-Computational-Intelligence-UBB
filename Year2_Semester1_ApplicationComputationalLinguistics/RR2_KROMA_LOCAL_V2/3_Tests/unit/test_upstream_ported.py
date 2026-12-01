"""Tests ported directly from ORIGINAL_KROMA_READONLY/tests/."""

from kroma.agents.utils import extract_confidence, extract_yes_no, majority_vote
from kroma.cli import build_run_parser
from kroma.costs import api_cost
from kroma.metrics.scoring import calculate_metrics
from kroma.tasks.query_engine import query


def test_extract_yes_no():
    assert extract_yes_no("<answer>yes</answer>") == 1
    assert extract_yes_no("<answer>No</answer>") == 0
    assert extract_yes_no("maybe") == 0


def test_extract_confidence():
    assert extract_confidence("<confidence>7</confidence>") == 7
    assert extract_confidence("<confidence>99</confidence>") == 0
    assert extract_confidence("none") == 0


def test_majority_vote():
    assert majority_vote([(1, 8), (1, 6), (0, 9)]) == (1, 7)


def test_metrics():
    precision, recall, f1 = calculate_metrics([1, 0, 1], [1, 1, 0])
    assert precision == 0.5
    assert recall == 0.5
    assert f1 == 0.5
    assert calculate_metrics([], []) == (0.0, 0.0, 0.0)


def test_debate_flag_defaults_to_false():
    args = build_run_parser().parse_args(["--method_config", "cfg", "--llm", "model"])
    assert args.debate is False


def test_debate_flag_is_set():
    args = build_run_parser().parse_args(["--method_config", "cfg", "--llm", "model", "--debate"])
    assert args.debate is True


def test_dictionary_query_strategy():
    dictionary = {
        "envo": {
            "water": {
                "parents": ["http://example.org/liquid"],
                "children": [],
                "synonyms": ["H2O"],
                "labels": ["water"],
            }
        }
    }
    parents, children, synonyms, labels = query(
        "water",
        {"parent": {}, "child": {}},
        dictionary,
        ["envo"],
    )
    assert parents == ["liquid"]
    assert children == []
    assert synonyms == ["H2O"]
    assert labels == ["water"]


def test_api_cost_prices_known_models_and_leaves_local_ones_unpriced(monkeypatch):
    api = {"input_token": 400_000, "output_token": 80_000, "token_count": 480_000, "api_call_cnt": 1000}
    cost = api_cost("gpt-4o-mini", api, pairs=1000)
    assert cost["cost_usd"] == round((400_000 * 0.15 + 80_000 * 0.60) / 1e6, 6)
    assert cost["tokens_per_call"] == 480
    assert cost["cost_usd_per_pair"] == round(cost["cost_usd"] / 1000, 6)
    assert api_cost("qwen2.5:3b", api)["cost_usd"] is None
    monkeypatch.setenv("KROMA_PRICES", '{"llama-3.3-70b-instruct": [0.6, 0.6]}')
    assert api_cost("meta-llama/Llama-3.3-70B-Instruct", api)["cost_usd"] == 0.288
