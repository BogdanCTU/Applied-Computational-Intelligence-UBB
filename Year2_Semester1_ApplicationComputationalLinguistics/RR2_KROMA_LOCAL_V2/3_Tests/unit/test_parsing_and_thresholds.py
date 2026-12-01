"""Tests for response parsing, malformed safety, and tau=8.5 confidence thresholds."""

from kroma.agents.utils import evaluate_decision, parse_llm_decision


def test_think_block_is_stripped_before_parsing():
    resp = (
        "<think>Maybe <answer>Yes</answer>? No, wait, they differ.</think>\n"
        "<answer>No</answer>\n<confidence>9</confidence>"
    )
    ans, conf, status = parse_llm_decision(resp)
    assert status == "valid"
    assert ans == 0
    assert conf == 9.0


def test_malformed_and_ambiguous_never_become_accepted_positive():
    for bad in [
        "",
        "<think>unclosed reasoning with <answer>Yes</answer>",
        "<answer>Yes</answer>",  # missing confidence
        "<answer>Yes</answer><answer>No</answer><confidence>10</confidence>",  # ambiguous
        "<answer>Maybe</answer><confidence>9</confidence>",
        "<answer>Yes</answer><confidence>15</confidence>",  # out of range
    ]:
        ans, conf, status = parse_llm_decision(bad)
        pred, accepted, dec_status, expert_review = evaluate_decision(ans, conf, status, threshold=8.5)
        assert pred == 0
        assert accepted is False
        assert dec_status == "uncertain"
        assert expert_review is True


def test_confidence_threshold_boundary_at_8_5():
    # Just below 8.5 -> uncertain + expert review, pred=0 even if Yes
    ans, conf, status = parse_llm_decision("<answer>Yes</answer><confidence>8.4</confidence>")
    pred, accepted, dec_status, expert = evaluate_decision(ans, conf, status, threshold=8.5)
    assert (pred, accepted, dec_status, expert) == (0, False, "uncertain", True)

    # Exactly 8.5 with Yes -> accepted positive
    ans, conf, status = parse_llm_decision("<answer>Yes</answer><confidence>8.5</confidence>")
    pred, accepted, dec_status, expert = evaluate_decision(ans, conf, status, threshold=8.5)
    assert (pred, accepted, dec_status, expert) == (1, True, "accepted", False)

    # High confidence No -> accepted rejection (distinguished from uncertain)
    ans, conf, status = parse_llm_decision("<answer>No</answer><confidence>9</confidence>")
    pred, accepted, dec_status, expert = evaluate_decision(ans, conf, status, threshold=8.5)
    assert (pred, accepted, dec_status, expert) == (0, True, "rejected", False)
