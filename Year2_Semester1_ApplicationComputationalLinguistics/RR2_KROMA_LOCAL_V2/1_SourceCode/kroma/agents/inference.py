"""Single-model and debate inference strategies."""

from abc import ABC, abstractmethod
from typing import Any, Dict, List, Optional, Tuple

from kroma.agents.factory import create_agents, create_agents_from_config
from kroma.agents.utils import (
    evaluate_decision,
    majority_vote,
    parse_llm_decision,
)
from kroma.config.constants import (
    DEFAULT_CONFIDENCE_THRESHOLD,
    DEFAULT_CONTEXT_LENGTH,
    DEFAULT_MAX_TOKENS,
    DEFAULT_OLLAMA_TIMEOUT,
    DEFAULT_TEMPERATURE,
)
from kroma.tasks.prompts.builders import (
    build_last_round_prompt,
    build_round_prompt,
    build_task_prompt,
)
from kroma.tasks.query_engine import query


def expand_term(term, pcmap, dictionary, options, enable_knowledge_retrieval: bool = True):
    if not enable_knowledge_retrieval:
        return term[0], [], [], [], [term[0]]
    parents, children, synonyms, labels = query(term[0], pcmap, dictionary, options)
    return term[0], parents, children, synonyms, labels


def _run_rounds(agents, n_rounds, src, tgt, context_block, reasoning, examples=None):
    history: List[Tuple[int, float]] = []
    valid_votes: List[Tuple[int, float]] = []
    parse_statuses: List[str] = []
    raw_responses: List[str] = []
    metrics = {
        "input_token": 0,
        "output_token": 0,
        "token_count": 0,
        "api_call_cnt": 0,
    }

    for round_idx in range(n_rounds):
        if round_idx == 0:
            system_prompt, base_prompt = build_task_prompt(
                src, tgt, examples=examples, reasoning=reasoning
            )
            user_prompt = (context_block + base_prompt) if context_block else base_prompt
        elif round_idx == n_rounds - 1:
            system_prompt, base_prompt = build_last_round_prompt(src, tgt, history, perturb=False)
            user_prompt = (context_block + base_prompt) if context_block else base_prompt
        else:
            system_prompt, base_prompt = build_round_prompt(src, tgt, history, perturb=False)
            user_prompt = (context_block + base_prompt) if context_block else base_prompt

        for agent in agents.values():
            response, input_tokens, output_tokens = agent.generate(
                system_prompt,
                user_prompt,
                include_tokens=True,
                truncate=False,
            )
            raw_responses.append(response)
            in_tok = int(input_tokens or 0)
            out_tok = int(output_tokens or 0)
            metrics["input_token"] += in_tok
            metrics["output_token"] += out_tok
            metrics["token_count"] += in_tok + out_tok
            metrics["api_call_cnt"] += 1

            ans, conf, status = parse_llm_decision(
                response,
                require_confidence=(round_idx == 0),
            )
            parse_statuses.append(status)
            conf_num = float(conf) if conf is not None else 0.0
            ans_num = int(ans) if ans is not None else 0
            history.append((ans_num, conf_num))
            if status == "valid" and ans is not None:
                valid_votes.append((ans, conf_num if conf is not None else 0.0))

    if not valid_votes:
        return 0, metrics, 0.0, "malformed", raw_responses

    # Preserve valid-vote majority; if any round was malformed and no valid confidence exists, mark malformed
    prediction, confidence = majority_vote(valid_votes)
    final_status = "valid" if parse_statuses[-1] == "valid" else parse_statuses[-1]
    if final_status == "valid" and n_rounds > 1 and all(
        parse_llm_decision(r, require_confidence=True)[2] != "valid" for r in raw_responses
    ):
        # Debate ROUND_PROMPT in upstream templates omits <confidence>; inherit round-0 valid confidences if present
        r0_confs = [
            parse_llm_decision(r, require_confidence=True)[1]
            for r in raw_responses[: len(agents)]
        ]
        valid_r0 = [c for c in r0_confs if c is not None and c > 0]
        if valid_r0:
            confidence = round(sum(valid_r0) / len(valid_r0), 3)

    return prediction, metrics, float(confidence), final_status, raw_responses


class InferenceStrategy(ABC):
    """Chooses agents and how many debate rounds to run."""

    @abstractmethod
    def agents(
        self,
        backend,
        model_name,
        agent_configs,
        *,
        temperature: float = DEFAULT_TEMPERATURE,
        max_tokens: int = DEFAULT_MAX_TOKENS,
        context_length: int = DEFAULT_CONTEXT_LENGTH,
        timeout: int = DEFAULT_OLLAMA_TIMEOUT,
        host_url: Optional[str] = None,
    ):
        """Return the agent mapping and the number of rounds."""

    def run(
        self,
        backend,
        model_name,
        source_term,
        target_term,
        pcmaps,
        dictionary,
        options,
        agent_configs,
        n_rounds=3,
        reasoning=False,
        active_learning=False,
        f1_score=0.0,
        context=None,
        confidence_threshold: float = DEFAULT_CONFIDENCE_THRESHOLD,
        enable_knowledge_retrieval: bool = True,
        examples=None,
        temperature: float = DEFAULT_TEMPERATURE,
        max_tokens: int = DEFAULT_MAX_TOKENS,
        context_length: int = DEFAULT_CONTEXT_LENGTH,
        timeout: int = DEFAULT_OLLAMA_TIMEOUT,
        host_url: Optional[str] = None,
        return_details: bool = False,
    ):
        agents, rounds = self.agents(
            backend,
            model_name,
            agent_configs,
            temperature=temperature,
            max_tokens=max_tokens,
            context_length=context_length,
            timeout=timeout,
            host_url=host_url,
        )
        if rounds is None:
            rounds = n_rounds

        source = expand_term(
            source_term,
            pcmaps["source"],
            dictionary,
            options,
            enable_knowledge_retrieval=enable_knowledge_retrieval,
        )
        target = expand_term(
            target_term,
            pcmaps["target"],
            dictionary,
            options,
            enable_knowledge_retrieval=enable_knowledge_retrieval,
        )
        raw_pred, metrics, confidence, parse_status, raw_responses = _run_rounds(
            agents,
            rounds,
            source,
            target,
            context or "",
            reasoning,
            examples=examples,
        )
        prediction, accept, decision_status, expert_review = evaluate_decision(
            answer=raw_pred if parse_status == "valid" else None,
            confidence=confidence,
            parse_status=parse_status,
            threshold=confidence_threshold,
            active_learning=active_learning,
            f1_score=f1_score,
        )
        if return_details:
            return {
                "prediction": prediction,
                "raw_prediction": raw_pred,
                "metrics": metrics,
                "confidence": confidence,
                "accept": accept,
                "parse_status": parse_status,
                "decision_status": decision_status,
                "expert_review": expert_review,
                "raw_responses": raw_responses,
            }
        return prediction, metrics, confidence, accept


class SingleModelInference(InferenceStrategy):
    """One model, one round."""

    def agents(self, backend, model_name, agent_configs, **kwargs):
        return create_agents(1, backend, model_name, **kwargs), 1


class DebateInference(InferenceStrategy):
    """One agent per config, across the configured number of rounds."""

    def __init__(self, n_rounds: int):
        self.n_rounds = n_rounds

    def agents(self, backend, model_name, agent_configs, **kwargs):
        return create_agents_from_config(agent_configs, **kwargs), self.n_rounds


def infer(
    debate: bool,
    backend: str,
    model_name: str,
    source_term: Tuple[str, Any],
    target_term: Tuple[str, Any],
    pcmaps: Dict[str, Dict[str, set]],
    dictionary: Dict[str, Any],
    options: List[str],
    embed_model=None,
    store=None,
    agent_configs: List[Dict[str, str]] = None,
    n_rounds: int = 3,
    dropout: float = 0.5,
    reasoning: bool = False,
    active_learning: bool = False,
    f1_score: float = 0.0,
    bisim: bool = False,
    context: str = None,
    confidence_threshold: float = DEFAULT_CONFIDENCE_THRESHOLD,
    enable_knowledge_retrieval: bool = True,
    examples=None,
    temperature: float = DEFAULT_TEMPERATURE,
    max_tokens: int = DEFAULT_MAX_TOKENS,
    context_length: int = DEFAULT_CONTEXT_LENGTH,
    timeout: int = DEFAULT_OLLAMA_TIMEOUT,
    host_url: Optional[str] = None,
    return_details: bool = False,
):
    """Run single-model or debate inference for one alignment pair."""
    strategy = DebateInference(n_rounds) if debate else SingleModelInference()
    return strategy.run(
        backend=backend,
        model_name=model_name,
        source_term=source_term,
        target_term=target_term,
        pcmaps=pcmaps,
        dictionary=dictionary,
        options=options,
        agent_configs=agent_configs or [],
        n_rounds=n_rounds,
        reasoning=reasoning,
        active_learning=active_learning,
        f1_score=f1_score,
        context=context,
        confidence_threshold=confidence_threshold,
        enable_knowledge_retrieval=enable_knowledge_retrieval,
        examples=examples,
        temperature=temperature,
        max_tokens=max_tokens,
        context_length=context_length,
        timeout=timeout,
        host_url=host_url,
        return_details=return_details,
    )
