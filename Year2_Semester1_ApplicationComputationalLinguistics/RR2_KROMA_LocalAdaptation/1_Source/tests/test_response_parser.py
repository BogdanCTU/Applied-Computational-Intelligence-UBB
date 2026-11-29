"""Tests for structured JSON/XML parsing, malformed responses, and confidence gating."""

from importlib import import_module

parser_mod = import_module("1_Source.adapters.ollama.parser")
matcher_mod = import_module("1_Source.agents.matcher")


def test_parse_valid_json_and_fences_and_prose():
    d1 = parser_mod.parse_structured_response('{"answer": "YES", "confidence": 9, "reason": "Identical"}')
    assert d1.valid is True and d1.answer == 1 and d1.confidence == 9.0

    fenced = 'Sure, here is the result:\n```json\n{"answer": "no", "confidence": 8.5, "reason": "Different"}\n```\nHope this helps.'
    d2 = parser_mod.parse_structured_response(fenced)
    assert d2.valid is True and d2.answer == 0 and d2.confidence == 8.5

    with_think = '<think>Analyzing parents and children...</think>\n{"answer":"YES","confidence":10,"reason":"Exact match."}'
    d3 = parser_mod.parse_structured_response(with_think)
    assert d3.valid is True and d3.answer == 1 and d3.confidence == 10.0


def test_parse_invalid_or_ambiguous_never_becomes_positive():
    bad_inputs = [
        "",
        "   ",
        None,
        "<think>unfinished thought",
        "not json at all",
        '{"answer": "YES"}',  # missing confidence
        '{"answer": "YES", "confidence": 11}',  # out of range > 10
        '{"answer": "YES", "confidence": -1}',  # negative confidence
        '{"answer": "YES", "confidence": "high"}',  # non-numeric confidence
        '{"answer": "MAYBE", "confidence": 9}',  # ambiguous answer
        '{"answer": "YES/NO", "confidence": 9}',  # ambiguous answer
        '{"answer": true, "confidence": 9}',  # boolean instead of YES/NO
    ]
    for payload in bad_inputs:
        dec = parser_mod.parse_structured_response(payload)
        assert dec.valid is False, f"Expected invalid for {payload!r}"
        assert dec.answer == 0, f"Invalid response {payload!r} must NEVER yield positive match"


def test_confidence_gate_respects_threshold_8_5():
    high_yes = parser_mod.ParsedDecision(1, "YES", 9.0, "ok", True, None, "")
    assert matcher_mod.apply_confidence_gate(high_yes, 8.5) == (1, True, "accepted")

    low_yes = parser_mod.ParsedDecision(1, "YES", 7.0, "unsure", True, None, "")
    assert matcher_mod.apply_confidence_gate(low_yes, 8.5) == (0, False, "uncertain")

    high_no = parser_mod.ParsedDecision(0, "NO", 9.0, "distinct", True, None, "")
    assert matcher_mod.apply_confidence_gate(high_no, 8.5) == (0, True, "rejected")

    invalid = parser_mod.ParsedDecision(0, "", None, "", False, "invalid_json", "")
    assert matcher_mod.apply_confidence_gate(invalid, 8.5) == (0, False, "uncertain")


def test_xml_tag_compatibility_mode():
    ok = parser_mod.parse_structured_response("<answer>Yes</answer>\n<confidence>9</confidence>", schema_mode="xml_tags")
    assert ok.valid is True and ok.answer == 1 and ok.confidence == 9.0

    bad_range = parser_mod.parse_structured_response("<answer>Yes</answer>\n<confidence>99</confidence>", schema_mode="xml_tags")
    assert bad_range.valid is False and bad_range.answer == 0
