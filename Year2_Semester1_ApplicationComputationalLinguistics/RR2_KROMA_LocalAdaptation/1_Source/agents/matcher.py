"""Single-agent and multi-agent debate matchers with confidence gating."""

from __future__ import annotations

import random
import time
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Tuple

from kroma.agents.utils import majority_vote

from ..adapters.ollama.parser import ParsedDecision, parse_structured_response
from .prompts import build_local_debate_round_prompt, build_local_matching_prompt
from .retrieval import ConceptContext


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


def apply_confidence_gate(
    parsed: ParsedDecision,
    confidence_threshold: float = 8.5,
) -> Tuple[int, bool, str]:
    """Gate raw parsed LLM decision using KROMA's calibrated threshold (default 8.5).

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


def evaluate_pair_single(
    model: Any,
    source: ConceptContext,
    target: ConceptContext,
    demonstrations: Optional[List[Tuple[str, str, int, Optional[float]]]] = None,
    rag_context: str = "",
    prompt_variant: str = "standard",
    schema_mode: str = "json",
    confidence_threshold: float = 8.5,
) -> MatchDecision:
    """Run single-agent local inference on one candidate concept pair."""
    sys_prompt, usr_prompt = build_local_matching_prompt(
        source=source,
        target=target,
        demonstrations=demonstrations,
        rag_context=rag_context,
        prompt_variant=prompt_variant,
        schema_mode=schema_mode,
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
    )


def evaluate_pair_debate(
    agents: List[Tuple[str, Any]],
    n_rounds: int,
    source: ConceptContext,
    target: ConceptContext,
    demonstrations: Optional[List[Tuple[str, str, int, Optional[float]]]] = None,
    rag_context: str = "",
    prompt_variant: str = "standard",
    schema_mode: str = "json",
    confidence_threshold: float = 8.5,
    history_dropout: float = 0.5,
    seed: int = 42,
) -> MatchDecision:
    """Run multi-agent debate across verified <=4B local models (Mode H)."""
    rng = random.Random(seed)
    all_valid_votes: List[Tuple[int, int]] = []
    latest_opinions: List[Tuple[str, int, Optional[float], str]] = []
    raw_responses: List[str] = []
    total_in = 0
    total_out = 0
    calls = 0
    started = time.perf_counter()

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
            )
        else:
            kept = [
                op for op in latest_opinions if len(latest_opinions) <= 1 or rng.random() >= history_dropout
            ] or latest_opinions[-1:]
            sys_prompt, usr_prompt = build_local_debate_round_prompt(
                source=source,
                target=target,
                prior_opinions=kept,
                is_final_round=(round_idx == n_rounds - 1),
                schema_mode=schema_mode,
            )

        for agent_name, model in agents:
            raw_text, in_tok, out_tok = model.generate(
                system_prompt=sys_prompt,
                prompt=usr_prompt,
                include_tokens=True,
                truncate=False,
            )
            calls += 1
            total_in += int(in_tok or 0)
            total_out += int(out_tok or 0)
            raw_responses.append(raw_text or "")

            parsed = parse_structured_response(raw_text, schema_mode=schema_mode)
            if parsed.valid and parsed.confidence is not None:
                all_valid_votes.append((parsed.answer, int(round(parsed.confidence))))
                round_opinions.append((agent_name, parsed.answer, parsed.confidence, parsed.reason))
            else:
                round_opinions.append((agent_name, 0, 0.0, parsed.error or "invalid_response"))

        latest_opinions = round_opinions

    latency_ms = round((time.perf_counter() - started) * 1000.0, 2)
    if not all_valid_votes:
        return MatchDecision(
            prediction=0,
            raw_prediction=0,
            confidence=0.0,
            reason="All debate agents returned invalid responses.",
            accepted=False,
            status="uncertain",
            valid=False,
            parse_error="all_debate_responses_invalid",
            api_metrics={
                "input_token": total_in,
                "output_token": total_out,
                "token_count": total_in + total_out,
                "api_calls": calls,
                "api_call_cnt": calls,
            },
            latency_ms=latency_ms,
            raw_responses=raw_responses,
        )

    maj_ans, avg_conf = majority_vote(all_valid_votes)
    reasons = [r for _, a, _, r in latest_opinions if a == maj_ans and r]
    synthetic = ParsedDecision(
        answer=maj_ans,
        raw_answer="YES" if maj_ans == 1 else "NO",
        confidence=float(avg_conf),
        reason=reasons[0] if reasons else "Debate consensus.",
        valid=True,
        error=None,
        raw_text="",
    )
    prediction, accepted, status = apply_confidence_gate(synthetic, confidence_threshold)
    return MatchDecision(
        prediction=prediction,
        raw_prediction=int(maj_ans),
        confidence=float(avg_conf),
        reason=synthetic.reason,
        accepted=accepted,
        status=status,
        valid=True,
        parse_error=None,
        api_metrics={
            "input_token": total_in,
            "output_token": total_out,
            "token_count": total_in + total_out,
            "api_calls": calls,
            "api_call_cnt": calls,
        },
        latency_ms=latency_ms,
        raw_responses=raw_responses,
    )
