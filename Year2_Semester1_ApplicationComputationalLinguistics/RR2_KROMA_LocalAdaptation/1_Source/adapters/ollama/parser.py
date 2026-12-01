"""Robust response parsing for structured JSON and original XML-tag LLM outputs."""

from __future__ import annotations

import json
import math
import re
from dataclasses import dataclass
from typing import Any, Dict, List, Optional


@dataclass(frozen=True)
class ParsedDecision:
    """Normalized decision parsed from an LLM response.

    Note: Invalid, malformed, empty, or ambiguous responses ALWAYS set
    `valid=False` and `answer=0` so failures are never silently treated as
    positive ontology matches.
    """

    answer: int
    raw_answer: str
    confidence: Optional[float]
    reason: str
    valid: bool
    error: Optional[str]
    raw_text: str


_THINK_RE = re.compile(r"<think>.*?</think>", re.IGNORECASE | re.DOTALL)
_UNCLOSED_THINK_RE = re.compile(r"<think>.*$", re.IGNORECASE | re.DOTALL)
_CODE_FENCE_RE = re.compile(r"```(?:json)?\s*(.*?)\s*```", re.IGNORECASE | re.DOTALL)
_XML_ANSWER_RE = re.compile(
    r"<(?:answer|ans|output_tag)>\s*(yes|no)\s*</(?:answer|ans|output_tag)>",
    re.IGNORECASE,
)
_XML_CONF_RE = re.compile(
    r"<(?:confidence|conf)>\s*([0-9]+(?:\.[0-9]+)?)\s*</(?:confidence|conf)>",
    re.IGNORECASE,
)


def strip_thinking_blocks(text: str) -> str:
    """Remove `<think>...</think>` blocks emitted by reasoning models."""
    cleaned = _THINK_RE.sub("", text)
    if "<think>" in cleaned.lower():
        cleaned = _UNCLOSED_THINK_RE.sub("", cleaned)
    return cleaned.strip()


def extract_json_candidates(text: str) -> List[str]:
    """Extract JSON object strings from code fences or surrounding prose."""
    candidates: List[str] = []
    for fence_match in _CODE_FENCE_RE.finditer(text):
        inner = fence_match.group(1).strip()
        if inner:
            candidates.append(inner)

    stripped = text.strip()
    if stripped.startswith("{") and stripped.endswith("}"):
        candidates.append(stripped)

    # Scan for balanced JSON objects in prose
    depth = 0
    start_idx: Optional[int] = None
    in_string = False
    escape = False
    for idx, ch in enumerate(text):
        if escape:
            escape = False
            continue
        if ch == "\\" and in_string:
            escape = True
            continue
        if ch == '"':
            in_string = not in_string
            continue
        if in_string:
            continue
        if ch == "{":
            if depth == 0:
                start_idx = idx
            depth += 1
        elif ch == "}" and depth > 0:
            depth -= 1
            if depth == 0 and start_idx is not None:
                candidates.append(text[start_idx : idx + 1])
                start_idx = None

    # Deduplicate preserving order
    return list(dict.fromkeys(candidates))


def _normalize_binary_answer(val: Any) -> Optional[int]:
    if isinstance(val, bool):
        return None
    if isinstance(val, str):
        token = val.strip().upper()
        if token == "YES":
            return 1
        if token == "NO":
            return 0
    return None


def _normalize_confidence(val: Any) -> Optional[float]:
    if isinstance(val, bool) or val is None:
        return None
    try:
        num = float(val)
    except (TypeError, ValueError):
        return None
    if math.isnan(num) or math.isinf(num) or not (0.0 <= num <= 10.0):
        return None
    return num


def _parse_json_object(obj: Dict[str, Any], raw_text: str) -> ParsedDecision:
    if not isinstance(obj, dict):
        return ParsedDecision(
            answer=0,
            raw_answer="",
            confidence=None,
            reason="",
            valid=False,
            error="json_not_object",
            raw_text=raw_text,
        )
    raw_ans = obj.get("answer")
    answer = _normalize_binary_answer(raw_ans)
    if answer is None:
        return ParsedDecision(
            answer=0,
            raw_answer=str(raw_ans or ""),
            confidence=None,
            reason=str(obj.get("reason") or ""),
            valid=False,
            error=f"invalid_or_ambiguous_answer:{raw_ans!r}",
            raw_text=raw_text,
        )

    conf = _normalize_confidence(obj.get("confidence"))
    if conf is None:
        return ParsedDecision(
            answer=0,
            raw_answer=str(raw_ans),
            confidence=None,
            reason=str(obj.get("reason") or ""),
            valid=False,
            error=f"invalid_or_missing_confidence:{obj.get('confidence')!r}",
            raw_text=raw_text,
        )

    reason = str(obj.get("reason") or "").strip()
    return ParsedDecision(
        answer=answer,
        raw_answer="YES" if answer == 1 else "NO",
        confidence=conf,
        reason=reason,
        valid=True,
        error=None,
        raw_text=raw_text,
    )


def _parse_xml_tags(cleaned_text: str, raw_text: str) -> ParsedDecision:
    ans_matches = _XML_ANSWER_RE.findall(cleaned_text)
    if not ans_matches:
        return ParsedDecision(
            answer=0,
            raw_answer="",
            confidence=None,
            reason="",
            valid=False,
            error="missing_xml_answer_tag",
            raw_text=raw_text,
        )
    unique_answers = {m.strip().upper() for m in ans_matches}
    if len(unique_answers) > 1:
        return ParsedDecision(
            answer=0,
            raw_answer="/".join(sorted(unique_answers)),
            confidence=None,
            reason="",
            valid=False,
            error="ambiguous_multiple_answers",
            raw_text=raw_text,
        )
    ans_str = next(iter(unique_answers))
    answer = 1 if ans_str == "YES" else 0

    conf_match = _XML_CONF_RE.search(cleaned_text)
    if not conf_match:
        return ParsedDecision(
            answer=0,
            raw_answer=ans_str,
            confidence=None,
            reason="",
            valid=False,
            error="missing_xml_confidence_tag",
            raw_text=raw_text,
        )
    conf = _normalize_confidence(conf_match.group(1))
    if conf is None:
        return ParsedDecision(
            answer=0,
            raw_answer=ans_str,
            confidence=None,
            reason="",
            valid=False,
            error=f"invalid_confidence_range:{conf_match.group(1)}",
            raw_text=raw_text,
        )
    return ParsedDecision(
        answer=answer,
        raw_answer=ans_str,
        confidence=conf,
        reason="",
        valid=True,
        error=None,
        raw_text=raw_text,
    )


def parse_structured_response(text: Optional[str], schema_mode: str = "json") -> ParsedDecision:
    """Parse an LLM completion into a validated `ParsedDecision`.

    Args:
        text: Raw completion string returned by the model.
        schema_mode: `"json"` (strict JSON schema), `"xml_tags"` (original KROMA
            `<answer>`/`<confidence>` tags), or `"auto"` (JSON first, then XML tags).
    """
    if text is None or not str(text).strip():
        return ParsedDecision(
            answer=0,
            raw_answer="",
            confidence=None,
            reason="",
            valid=False,
            error="empty_response",
            raw_text="" if text is None else str(text),
        )

    raw_text = str(text)
    cleaned = strip_thinking_blocks(raw_text)
    if not cleaned:
        return ParsedDecision(
            answer=0,
            raw_answer="",
            confidence=None,
            reason="",
            valid=False,
            error="empty_after_stripping_think",
            raw_text=raw_text,
        )

    if schema_mode == "xml_tags":
        return _parse_xml_tags(cleaned, raw_text)

    last_error = "invalid_json"
    for cand in extract_json_candidates(cleaned):
        try:
            obj = json.loads(cand)
        except json.JSONDecodeError:
            last_error = "invalid_json"
            continue
        parsed = _parse_json_object(obj, raw_text)
        if parsed.valid:
            return parsed
        last_error = parsed.error or "invalid_schema"

    if schema_mode == "auto":
        xml_parsed = _parse_xml_tags(cleaned, raw_text)
        if xml_parsed.valid:
            return xml_parsed

    return ParsedDecision(
        answer=0,
        raw_answer="",
        confidence=None,
        reason="",
        valid=False,
        error=last_error,
        raw_text=raw_text,
    )
