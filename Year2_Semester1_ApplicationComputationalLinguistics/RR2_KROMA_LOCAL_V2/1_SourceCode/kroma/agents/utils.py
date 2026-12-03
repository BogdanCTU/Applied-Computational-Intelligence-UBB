from collections import defaultdict
import random
import re
from typing import Dict, List, Optional, Tuple

from kroma.config.constants import DEFAULT_CONFIDENCE_THRESHOLD

_THINK_BLOCK_RE = re.compile(r"<think>.*?</think>", re.IGNORECASE | re.DOTALL)
_ANSWER_TAG_RE = re.compile(
    r"<(?:answer|output_tag|ans)>\s*(yes|no)\s*</(?:answer|output_tag|ans)>",
    re.IGNORECASE,
)
_CONF_TAG_RE = re.compile(
    r"<(?:confidence|conf)>\s*([0-9]+(?:\.[0-9]+)?)\s*</(?:confidence|conf)>",
    re.IGNORECASE,
)


def strip_thinking(response: str) -> str:
    """Remove <think>...</think> blocks from a model reply."""
    if not response:
        return ""
    cleaned = _THINK_BLOCK_RE.sub("", response)
    if "<think>" in cleaned.lower():
        idx = cleaned.lower().find("<think>")
        cleaned = cleaned[:idx]
    return cleaned.strip()


def extract_yes_no(response: str) -> int:
    """Extract 1 (Yes) or 0 (No) from <answer> tags."""
    cleaned = strip_thinking(response)
    matches = _ANSWER_TAG_RE.findall(cleaned)
    if len(matches) == 1:
        return 1 if matches[0].lower() == "yes" else 0
    if len(matches) > 1:
        unique = {m.lower() for m in matches}
        if len(unique) == 1:
            return 1 if next(iter(unique)) == "yes" else 0
        return 0
    m = re.search(r"<answer>\s*(yes|no)\s*</answer>", response or "", re.IGNORECASE)
    return 1 if m and m.group(1).lower() == "yes" else 0


def extract_confidence(response: str) -> int:
    """Extract the 0-10 confidence score from <confidence> tags."""
    cleaned = strip_thinking(response)
    m = _CONF_TAG_RE.search(cleaned)
    if not m:
        m = re.search(r"<confidence>\s*(\d{1,2})\s*</confidence>", response or "")
        if not m:
            return 0
    try:
        val = int(float(m.group(1)))
    except ValueError:
        return 0
    return val if 0 <= val <= 10 else 0


def parse_llm_decision(
    response: str,
    *,
    require_confidence: bool = True,
) -> Tuple[Optional[int], Optional[float], str]:
    """Parse answer and confidence strictly; returns (answer, confidence, status)."""
    if not response or not response.strip():
        return None, 0.0, "malformed"

    cleaned = strip_thinking(response)
    if not cleaned:
        return None, 0.0, "malformed"

    ans_matches = [m.lower() for m in _ANSWER_TAG_RE.findall(cleaned)]
    if not ans_matches:
        return None, 0.0, "malformed"

    unique_ans = set(ans_matches)
    if len(unique_ans) > 1:
        return None, 0.0, "ambiguous"

    answer = 1 if next(iter(unique_ans)) == "yes" else 0

    conf_matches = _CONF_TAG_RE.findall(cleaned)
    if not conf_matches:
        if require_confidence:
            return answer, 0.0, "malformed"
        return answer, None, "valid"

    try:
        conf_val = float(conf_matches[-1])
    except ValueError:
        return answer, 0.0, "malformed"

    if not (0.0 <= conf_val <= 10.0):
        return answer, 0.0, "malformed"

    return answer, conf_val, "valid"


def majority_vote(answers: List[Tuple[int, float | int]]) -> Tuple[int, float | int]:
    """Pick the most common answer and average its confidence."""
    counts: Dict[int, List[float | int]] = defaultdict(list)
    for ans, conf in answers:
        counts[ans].append(conf)
    maj = max(counts, key=lambda k: len(counts[k]))
    confs = counts[maj]
    avg_raw = sum(confs) / len(confs)
    if all(isinstance(c, int) for c in confs):
        return maj, int(avg_raw)
    return maj, round(avg_raw, 3)


def active_learning_score(
    confidence: float | int,
    f1_score: float,
    gamma: float = 1.0,
    delta: float = 1.0,
    epsilon: float = 0.1,
) -> float:
    """Compute the active-learning acceptance score."""
    noise = random.gauss(0, 1) * epsilon * f1_score
    return (gamma + delta) * confidence - 11 * delta + noise


def evaluate_decision(
    answer: Optional[int],
    confidence: Optional[float],
    parse_status: str,
    threshold: float = DEFAULT_CONFIDENCE_THRESHOLD,
    active_learning: bool = False,
    f1_score: float = 0.0,
) -> Tuple[int, bool, str, bool]:
    """Apply the confidence threshold and mark unclear replies for review."""
    if parse_status != "valid" or answer is None or confidence is None:
        return 0, False, "uncertain", True

    if confidence < threshold:
        return 0, False, "uncertain", True

    if active_learning and active_learning_score(confidence, f1_score) <= 0:
        return 0, False, "uncertain", True

    if answer == 1:
        return 1, True, "accepted", False
    return 0, True, "rejected", False


def simple_match(src: Tuple, tgt: Tuple) -> bool:
    """Check if two terms are identical."""
    return src[0] == tgt[0]
