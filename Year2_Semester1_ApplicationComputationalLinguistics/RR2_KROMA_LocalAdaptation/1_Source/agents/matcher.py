"""Single-agent and multi-agent debate matchers with deterministic tie resolution."""

from __future__ import annotations

import hashlib
import random
import time
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Tuple

from ..adapters.ollama.parser import ParsedDecision, parse_structured_response
from .prompts import build_local_debate_round_prompt, build_local_matching_prompt
from .retrieval import ConceptContext

VALID_TIE_POLICIES = ("abstain", "reject", "confidence_weighted")


@dataclass
class MatchDecision:
    """Final gated decision for a single candidate `(source, target)` pair."""

    prediction: int
    raw_prediction: int
    confidence: Optional[float]
    reason: str
    accepted: bool
    status: str  # "accepted" | "rejected" | "uncertain"
    valid: bool
    parse_error: Optional[str]
    api_metrics: Dict[str, int]
    latency_ms: float
    raw_responses: List[str] = field(default_factory=list)
    per_call_latencies_ms: List[float] = field(default_factory=list)
    debate_details: Optional[Dict[str, Any]] = None


def apply_confidence_gate(
    parsed: ParsedDecision,
    confidence_threshold: float = 8.5,
) -> Tuple[int, bool, str]:
    """Gate raw parsed LLM decision using KROMA's calibrated threshold.

    Invalid or low-confidence responses are NEVER silently converted to positive matches.
    """
    if not parsed.valid or parsed.confidence is None:
        return 0, False, "uncertain"

    if parsed.answer == 1:
        if parsed.confidence >= confidence_threshold:
            return 1, True, "accepted"
        return 0, False, "uncertain"

    if parsed.confidence >= confidence_threshold:
        return 0, True, "rejected"
    return 0, False, "uncertain"


def resolve_debate_votes(
    agent_votes: List[Dict[str, Any]],
    tie_policy: str = "abstain",
    confidence_threshold: float = 8.5,
) -> Dict[str, Any]:
    """Deterministically resolve multi-agent debate votes independent of agent insertion order.

    Supported `tie_policy` values:
      - `"abstain"` (default): ties produce `prediction=0, accepted=False, status="uncertain"`.
      - `"reject"`: ties resolve to `NO` and are gated against `confidence_threshold`.
      - `"confidence_weighted"`: ties compare sum of YES confidences vs NO confidences;
        exact confidence ties fall back to `"abstain"`.
    """
    if tie_policy not in VALID_TIE_POLICIES:
        raise ValueError(f"Unsupported debate tie_policy '{tie_policy}'. Valid: {VALID_TIE_POLICIES}")

    valid_votes = [v for v in agent_votes if v.get("valid") and v.get("confidence") is not None]
    if not valid_votes:
        return {
            "prediction": 0,
            "raw_prediction": 0,
            "confidence": 0.0,
            "accepted": False,
            "status": "uncertain",
            "valid": False,
            "parse_error": "all_debate_responses_invalid",
            "yes_votes": 0,
            "no_votes": 0,
            "tie_occurred": False,
            "tie_policy": tie_policy,
            "tie_resolution": "all_invalid",
            "reason": "All debate agents returned invalid responses.",
        }

    yes_list = [v for v in valid_votes if int(v["answer"]) == 1]
    no_list = [v for v in valid_votes if int(v["answer"]) == 0]
    yes_votes = len(yes_list)
    no_votes = len(no_list)
    tie_occurred = yes_votes == no_votes

    if not tie_occurred:
        maj_ans = 1 if yes_votes > no_votes else 0
        winning_group = yes_list if maj_ans == 1 else no_list
        avg_conf = round(sum(float(v["confidence"]) for v in winning_group) / len(winning_group), 4)
        synthetic = ParsedDecision(
            answer=maj_ans,
            raw_answer="YES" if maj_ans == 1 else "NO",
            confidence=avg_conf,
            reason="",
            valid=True,
            error=None,
            raw_text="",
        )
        pred, accepted, status = apply_confidence_gate(synthetic, confidence_threshold)
        reasons = sorted(str(v.get("reason") or "") for v in winning_group if v.get("reason"))
        return {
            "prediction": pred,
            "raw_prediction": maj_ans,
            "confidence": avg_conf,
            "accepted": accepted,
            "status": status,
            "valid": True,
            "parse_error": None,
            "yes_votes": yes_votes,
            "no_votes": no_votes,
            "tie_occurred": False,
            "tie_policy": tie_policy,
            "tie_resolution": "majority",
            "reason": reasons[0] if reasons else "Debate majority consensus.",
        }

    # Explicit tie handling — never depends on dictionary or list insertion order
    avg_all_conf = round(sum(float(v["confidence"]) for v in valid_votes) / len(valid_votes), 4)

    if tie_policy == "abstain":
        return {
            "prediction": 0,
            "raw_prediction": 0,
            "confidence": avg_all_conf,
            "accepted": False,
            "status": "uncertain",
            "valid": True,
            "parse_error": None,
            "yes_votes": yes_votes,
            "no_votes": no_votes,
            "tie_occurred": True,
            "tie_policy": tie_policy,
            "tie_resolution": "abstain",
            "reason": f"Debate tied ({yes_votes}-{no_votes}); conservative abstention.",
        }

    if tie_policy == "reject":
        avg_no_conf = round(sum(float(v["confidence"]) for v in no_list) / len(no_list), 4)
        synthetic = ParsedDecision(
            answer=0, raw_answer="NO", confidence=avg_no_conf, reason="", valid=True, error=None, raw_text=""
        )
        pred, accepted, status = apply_confidence_gate(synthetic, confidence_threshold)
        return {
            "prediction": pred,
            "raw_prediction": 0,
            "confidence": avg_no_conf,
            "accepted": accepted,
            "status": status,
            "valid": True,
            "parse_error": None,
            "yes_votes": yes_votes,
            "no_votes": no_votes,
            "tie_occurred": True,
            "tie_policy": tie_policy,
            "tie_resolution": "reject",
            "reason": f"Debate tied ({yes_votes}-{no_votes}); resolved to NO by reject policy.",
        }

    # confidence_weighted
    yes_conf_sum = sum(float(v["confidence"]) for v in yes_list)
    no_conf_sum = sum(float(v["confidence"]) for v in no_list)
    if abs(yes_conf_sum - no_conf_sum) <= 1e-9:
        return {
            "prediction": 0,
            "raw_prediction": 0,
            "confidence": avg_all_conf,
            "accepted": False,
            "status": "uncertain",
            "valid": True,
            "parse_error": None,
            "yes_votes": yes_votes,
            "no_votes": no_votes,
            "tie_occurred": True,
            "tie_policy": tie_policy,
            "tie_resolution": "abstain_equal_confidence",
            "reason": f"Debate tied ({yes_votes}-{no_votes}) with equal confidence; abstaining.",
        }

    maj_ans = 1 if yes_conf_sum > no_conf_sum else 0
    winning_group = yes_list if maj_ans == 1 else no_list
    avg_conf = round(sum(float(v["confidence"]) for v in winning_group) / len(winning_group), 4)
    synthetic = ParsedDecision(
        answer=maj_ans,
        raw_answer="YES" if maj_ans == 1 else "NO",
        confidence=avg_conf,
        reason="",
        valid=True,
        error=None,
        raw_text="",
    )
    pred, accepted, status = apply_confidence_gate(synthetic, confidence_threshold)
    return {
        "prediction": pred,
        "raw_prediction": maj_ans,
        "confidence": avg_conf,
        "accepted": accepted,
        "status": status,
        "valid": True,
        "parse_error": None,
        "yes_votes": yes_votes,
        "no_votes": no_votes,
        "tie_occurred": True,
        "tie_policy": tie_policy,
        "tie_resolution": "confidence_weighted_yes" if maj_ans == 1 else "confidence_weighted_no",
        "reason": f"Debate tied ({yes_votes}-{no_votes}); resolved by confidence sum ({yes_conf_sum:.1f} vs {no_conf_sum:.1f}).",
    }


def evaluate_pair_single(
    model: Any,
    source: ConceptContext,
    target: ConceptContext,
    demonstrations: Optional[List[Tuple[str, str, int, Optional[float]]]] = None,
    rag_context: str = "",
    prompt_variant: str = "kroma_original",
    schema_mode: str = "xml_tags",
    confidence_threshold: float = 8.5,
    reasoning: bool = False,
) -> MatchDecision:
    """Run single-agent local inference on one candidate concept pair."""
    sys_prompt, usr_prompt = build_local_matching_prompt(
        source=source,
        target=target,
        demonstrations=demonstrations,
        rag_context=rag_context,
        prompt_variant=prompt_variant,
        schema_mode=schema_mode,
        reasoning=reasoning,
    )
    started = time.perf_counter()
    raw_text, in_tok, out_tok = model.generate(
        system_prompt=sys_prompt,
        prompt=usr_prompt,
        include_tokens=True,
        truncate=False,
    )
    latency_ms = round((time.perf_counter() - started) * 1000.0, 2)
    parsed = parse_structured_response(raw_text, schema_mode=schema_mode)
    prediction, accepted, status = apply_confidence_gate(parsed, confidence_threshold)

    in_t = int(in_tok or 0)
    out_t = int(out_tok or 0)
    return MatchDecision(
        prediction=prediction,
        raw_prediction=int(parsed.answer) if parsed.valid else 0,
        confidence=parsed.confidence,
        reason=parsed.reason,
        accepted=accepted,
        status=status,
        valid=parsed.valid,
        parse_error=parsed.error,
        api_metrics={
            "input_token": in_t,
            "output_token": out_t,
            "token_count": in_t + out_t,
            "api_calls": 1,
            "api_call_cnt": 1,
        },
        latency_ms=latency_ms,
        raw_responses=[raw_text or ""],
        per_call_latencies_ms=[latency_ms],
    )


def evaluate_pair_debate(
    agents: List[Tuple[str, Any]],
    n_rounds: int,
    source: ConceptContext,
    target: ConceptContext,
    demonstrations: Optional[List[Tuple[str, str, int, Optional[float]]]] = None,
    rag_context: str = "",
    prompt_variant: str = "kroma_original",
    schema_mode: str = "xml_tags",
    confidence_threshold: float = 8.5,
    history_dropout: float = 0.5,
    seed: int = 42,
    tie_policy: str = "abstain",
    reasoning: bool = False,
) -> MatchDecision:
    """Run multi-agent debate across verified <=4B local models with order-independent voting."""
    all_votes: List[Dict[str, Any]] = []
    latest_opinions: List[Tuple[str, int, Optional[float], str]] = []
    raw_responses: List[str] = []
    per_call_latencies: List[float] = []
    total_in = 0
    total_out = 0
    calls = 0

    for round_idx in range(max(1, n_rounds)):
        round_opinions: List[Tuple[str, int, Optional[float], str]] = []
        if round_idx == 0:
            sys_prompt, usr_prompt = build_local_matching_prompt(
                source=source,
                target=target,
                demonstrations=demonstrations,
                rag_context=rag_context,
                prompt_variant=prompt_variant,
                schema_mode=schema_mode,
                reasoning=reasoning,
            )
        else:
            # Canonical sort by agent name + pair/round-deterministic RNG for order independence
            canonical_prior = sorted(latest_opinions, key=lambda x: x[0])
            seed_bytes = f"{seed}:{source.code}:{target.code}:{round_idx}".encode("utf-8")
            round_seed = int(hashlib.sha256(seed_bytes).hexdigest()[:8], 16)
            round_rng = random.Random(round_seed)
            kept = [
                op for op in canonical_prior if len(canonical_prior) <= 1 or round_rng.random() >= history_dropout
            ] or canonical_prior[-1:]
            sys_prompt, usr_prompt = build_local_debate_round_prompt(
                source=source,
                target=target,
                prior_opinions=kept,
                is_final_round=(round_idx == n_rounds - 1),
                schema_mode=schema_mode,
                prompt_variant=prompt_variant,
            )

        for agent_name, model in agents:
            call_started = time.perf_counter()
            raw_text, in_tok, out_tok = model.generate(
                system_prompt=sys_prompt,
                prompt=usr_prompt,
                include_tokens=True,
                truncate=False,
            )
            call_ms = round((time.perf_counter() - call_started) * 1000.0, 2)
            per_call_latencies.append(call_ms)
            calls += 1
            total_in += int(in_tok or 0)
            total_out += int(out_tok or 0)
            raw_responses.append(raw_text or "")

            parsed = parse_structured_response(raw_text, schema_mode=schema_mode)
            vote_rec = {
                "round": round_idx + 1,
                "agent": agent_name,
                "answer": int(parsed.answer) if parsed.valid else 0,
                "confidence": parsed.confidence,
                "valid": bool(parsed.valid),
                "error": parsed.error,
                "reason": parsed.reason,
                "latency_ms": call_ms,
            }
            all_votes.append(vote_rec)
            if parsed.valid and parsed.confidence is not None:
                round_opinions.append((agent_name, parsed.answer, parsed.confidence, parsed.reason))
            else:
                round_opinions.append((agent_name, 0, 0.0, parsed.error or "invalid_response"))

        latest_opinions = round_opinions

    total_pair_latency_ms = round(sum(per_call_latencies), 2)
    resolved = resolve_debate_votes(
        all_votes,
        tie_policy=tie_policy,
        confidence_threshold=confidence_threshold,
    )
    canonical_votes = sorted(all_votes, key=lambda v: (v["round"], v["agent"]))
    debate_details = {
        "n_agents": len(agents),
        "n_rounds": max(1, n_rounds),
        "calls_per_pair": calls,
        "yes_votes": resolved["yes_votes"],
        "no_votes": resolved["no_votes"],
        "tie_occurred": resolved["tie_occurred"],
        "tie_policy": resolved["tie_policy"],
        "tie_resolution": resolved["tie_resolution"],
        "agent_votes": canonical_votes,
    }

    return MatchDecision(
        prediction=resolved["prediction"],
        raw_prediction=resolved["raw_prediction"],
        confidence=resolved["confidence"],
        reason=resolved["reason"],
        accepted=resolved["accepted"],
        status=resolved["status"],
        valid=resolved["valid"],
        parse_error=resolved["parse_error"],
        api_metrics={
            "input_token": total_in,
            "output_token": total_out,
            "token_count": total_in + total_out,
            "api_calls": calls,
            "api_call_cnt": calls,
        },
        latency_ms=total_pair_latency_ms,
        raw_responses=raw_responses,
        per_call_latencies_ms=per_call_latencies,
        debate_details=debate_details,
    )
