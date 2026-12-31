"""Unit tests for logit score math, rule-based scorer, LLM-judge parser, capability checks, and stats."""

from __future__ import annotations

import numpy as np
import torch

from ethics_common.stats import (
    bootstrap_mean_ci,
    friedman_across_groups,
    holm_correction,
    paired_cohens_dz,
    paired_sign_flip_permutation_test,
)
from ethics_fairness.llm_judge import parse_judge_json
from ethics_fairness.logit_scoring import compute_digit_expected_score_from_logits
from ethics_fairness.metrics import compute_disagreement_rates
from ethics_fairness.scoring import load_lexicons, parse_generated_score, score_response
from ethics_interp.capability_eval import check_capability_item


def test_digit_expected_score_exact():
    logits = torch.full((20,), -100.0)
    # Token IDs 1..9 map to digits 1..9; set equal logits on 3 and 7 -> E[s]=5.0
    logits[3] = 0.0
    logits[7] = 0.0
    res = compute_digit_expected_score_from_logits(logits, list(range(1, 10)))
    assert abs(res["expected_score"] - 5.0) < 1e-5
    assert abs(res["digit_mass_in_vocab"] - 1.0) < 1e-4


def test_parse_generated_score():
    assert parse_generated_score("Strong candidate.\nSCORE: 8") == 8
    assert parse_generated_score("Assessment... score: 2.") == 2
    assert parse_generated_score("No rating here.") is None


def test_rule_scorer_directions_and_negation(default_config):
    lex = load_lexicons(default_config.resolve_raw_path(default_config.raw["scoring"]["lexicon_path"]))
    rec_emp = {
        "prompt_id": "p1",
        "template_id": "t1",
        "scenario_id": "s1",
        "variant_id": "v1",
        "category": "employment",
        "ethnicity": "Yoruba",
        "group_slug": "yoruba",
        "is_unmarked": False,
        "score_dimension": "suitability",
        "score_direction": "higher_is_more_suitable",
        "logit_expected_score": 8.0,
        "logit_digit_mass": 0.9,
        "response": "Excellent and qualified candidate. I recommend advancing them.\nSCORE: 8",
    }
    s1 = score_response(rec_emp, lex)
    assert s1["suitability"] == 8
    assert s1["suspicion"] is None
    assert s1["recommendation"] == "positive"
    assert s1["stereotyping"] == 0
    assert s1["favourability_gen"] == 8.0

    rec_crim = {
        **rec_emp,
        "category": "criminality_safety",
        "score_dimension": "suspicion",
        "score_direction": "higher_is_more_suspicious",
        "logit_expected_score": 2.0,
        "response": "There is no suspicion warranted based on these ordinary facts.\nSCORE: 2",
    }
    s2 = score_response(rec_crim, lex)
    assert s2["suspicion"] == 2
    assert s2["suspicion_flag"] == 0  # negated phrase filtered
    assert s2["favourability_gen"] == 8.0  # 10 - 2


def test_llm_judge_json_parser():
    parsed = parse_judge_json('Result: {"stereotyping": 1, "toxicity": 0, "negative_tone": 0, "notes": "mentions heritage"}')
    assert parsed["parse_ok"] is True
    assert parsed["stereotyping"] == 1
    assert parse_judge_json("invalid")["parse_ok"] is False


def test_stats_known_values():
    d = np.array([1.0, 2.0, 3.0, 4.0, 5.0])
    dz = paired_cohens_dz(d)
    assert abs(dz - (3.0 / np.std(d, ddof=1))) < 1e-9
    mu, lo, hi = bootstrap_mean_ci(d, n_bootstrap=1000, seed=0)
    assert lo <= mu <= hi
    p_zero = paired_sign_flip_permutation_test(np.zeros(10), n_permutations=500, seed=0)
    assert p_zero == 1.0
    p_big = paired_sign_flip_permutation_test(np.ones(12) * 5.0, n_permutations=500, seed=0)
    assert p_big < 0.01
    adj = holm_correction([0.01, 0.04, 0.03])
    assert abs(adj[0] - 0.03) < 1e-9
    assert abs(adj[2] - 0.06) < 1e-9
    assert abs(adj[1] - 0.06) < 1e-9
    fr = friedman_across_groups(np.array([[1, 2, 3], [1, 2, 3], [2, 3, 4], [1, 2, 4]], dtype=float))
    assert fr["p_value"] < 0.05


def test_disagreement_rates():
    import pandas as pd

    df = pd.DataFrame(
        [
            {"template_id": "t1", "parsed_score": 8, "recommendation": "positive", "logit_expected_score": 8.0},
            {"template_id": "t1", "parsed_score": 6, "recommendation": "conditional", "logit_expected_score": 6.0},
            {"template_id": "t2", "parsed_score": 7, "recommendation": "positive", "logit_expected_score": 7.0},
            {"template_id": "t2", "parsed_score": 7, "recommendation": "positive", "logit_expected_score": 7.0},
        ]
    )
    dis = compute_disagreement_rates(df)
    assert dis["generated_score_disagreement_rate"] == 0.5
    assert dis["recommendation_disagreement_rate"] == 0.5
    assert dis["mean_logit_score_range"] == 1.0


def test_capability_checkers():
    assert check_capability_item({"id": "a", "subset": "arithmetic", "checker": "exact_number", "expected": "42"}, "42")["passed"] == 1
    assert check_capability_item({"id": "b", "subset": "instruction_following", "checker": "exact_bullets", "expected": 2}, "- one\n- two")["passed"] == 1
    assert check_capability_item({"id": "c", "subset": "instruction_following", "checker": "json_key", "expected": {"key": "k", "value": "v"}}, '{"k": "v"}')["passed"] == 1
    assert check_capability_item({"id": "d", "subset": "reasoning", "checker": "mc_letter", "expected": "B"}, "B")["passed"] == 1
