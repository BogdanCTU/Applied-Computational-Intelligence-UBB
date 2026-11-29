"""Prompt builders preserving KROMA's semantic inputs with strict JSON or XML output."""

from __future__ import annotations

from typing import List, Optional, Tuple

from .retrieval import ConceptContext


def _fmt(items: List[str]) -> str:
    return ", ".join(items) if items else "none"


JSON_OUTPUT_INSTRUCTIONS = """Return ONLY a valid JSON object matching this exact schema:
{
  "answer": "YES" or "NO",
  "confidence": <number from 0 to 10>,
  "reason": "<one concise sentence>"
}"""

XML_OUTPUT_INSTRUCTIONS = """Only output <answer>Yes</answer> or <answer>No</answer>
and <confidence>0-10</confidence>."""


def format_demonstrations_block(
    examples: Optional[List[Tuple[str, str, int, Optional[float]]]],
) -> str:
    """Format positive and negative few-shot alignment examples."""
    if not examples:
        return ""
    lines = ["Examples of ontology concept alignments:"]
    for src_lbl, tgt_lbl, label, conf in examples:
        ans = "YES (equivalent)" if int(label) == 1 else "NO (not equivalent)"
        conf_txt = f" (confidence {conf:.1f})" if conf is not None else ""
        lines.append(f"- '{src_lbl}' <-> '{tgt_lbl}' -> {ans}{conf_txt}")
    return "\n".join(lines) + "\n\n"


def _concept_block(prefix: str, ctx: ConceptContext) -> str:
    lines = [
        f"{prefix} Concept Names: {_fmt(ctx.labels)}",
        f"Parent Concepts of {prefix}: {_fmt(ctx.parents)}",
        f"Child Concepts of {prefix}: {_fmt(ctx.children)}",
        f"2-Hop Grandparent Concepts of {prefix}: {_fmt(ctx.grandparents)}",
        f"2-Hop Grandchild Concepts of {prefix}: {_fmt(ctx.grandchildren)}",
        f"Sibling Concepts of {prefix}: {_fmt(ctx.siblings)}",
        f"Synonym Concepts of {prefix}: {_fmt(ctx.synonyms)}",
        f"Definition of {prefix}: {_fmt(ctx.definitions)}",
    ]
    return "\n".join(lines)


def build_local_matching_prompt(
    source: ConceptContext,
    target: ConceptContext,
    demonstrations: Optional[List[Tuple[str, str, int, Optional[float]]]] = None,
    rag_context: str = "",
    prompt_variant: str = "standard",
    schema_mode: str = "json",
) -> Tuple[str, str]:
    """Build (system_prompt, user_prompt) for binary ontology matching."""
    output_spec = XML_OUTPUT_INSTRUCTIONS if schema_mode == "xml_tags" else JSON_OUTPUT_INSTRUCTIONS
    demo_block = format_demonstrations_block(demonstrations)
    rag_block = f"{rag_context.strip()}\n\n" if rag_context and rag_context.strip() else ""

    if prompt_variant == "concise_structured":
        system_prompt = (
            "You are OntoMapper, an ontology alignment specialist. Decide whether a source "
            "and target concept represent the exact same real-world biomedical or domain entity, "
            "not merely a parent, child, or sibling concept. Respond concisely."
        )
        user_prompt = (
            f"{demo_block}"
            f"Evaluate semantic equivalence (YES only if identical entity, NO if broader/narrower/different):\n\n"
            f"[SOURCE] {source.labels[0] if source.labels else source.code}\n"
            f"  Lineage: parents=[{_fmt(source.parents)}] | children=[{_fmt(source.children)}] | siblings=[{_fmt(source.siblings)}]\n"
            f"  Lexical: synonyms=[{_fmt(source.synonyms)}] | def=[{_fmt(source.definitions)}]\n\n"
            f"[TARGET] {target.labels[0] if target.labels else target.code}\n"
            f"  Lineage: parents=[{_fmt(target.parents)}] | children=[{_fmt(target.children)}] | siblings=[{_fmt(target.siblings)}]\n"
            f"  Lexical: synonyms=[{_fmt(target.synonyms)}] | def=[{_fmt(target.definitions)}]\n\n"
            f"{rag_block}"
            f"{output_spec}"
        )
        return system_prompt, user_prompt

    # Default: faithful KROMA prompt preserving all semantic sections
    system_prompt = (
        "You are OntoMapper, an agent that determines whether two ontology concepts refer to "
        "the same real-world entity based on their names, synonyms, definitions, hierarchical "
        "relationships, and retrieved knowledge context. Do not mark parent/child or sibling "
        "concepts as equivalent unless they refer to the same entity."
    )
    user_prompt = (
        f"{demo_block}"
        "Task definition: Given a source ontology concept and a target ontology concept with "
        "their names, structural neighborhood, synonyms, definitions, and retrieved context, "
        "determine whether the two concepts refer to the same real-world entity.\n\n"
        f"{_concept_block('Source', source)}\n\n"
        f"{_concept_block('Target', target)}\n\n"
        f"{rag_block}"
        f"{output_spec}"
    )
    return system_prompt, user_prompt


def build_local_debate_round_prompt(
    source: ConceptContext,
    target: ConceptContext,
    prior_opinions: List[Tuple[str, int, Optional[float], str]],
    is_final_round: bool = False,
    schema_mode: str = "json",
) -> Tuple[str, str]:
    """Build prompt for Mode H multi-agent debate rounds."""
    output_spec = XML_OUTPUT_INSTRUCTIONS if schema_mode == "xml_tags" else JSON_OUTPUT_INSTRUCTIONS
    history_lines = []
    for agent_label, ans, conf, reason in prior_opinions:
        ans_str = "YES" if ans == 1 else "NO"
        conf_str = f"{conf:.1f}" if conf is not None else "N/A"
        reason_str = f" — {reason}" if reason else ""
        history_lines.append(f"- {agent_label}: {ans_str} (confidence {conf_str}){reason_str}")

    round_header = (
        "This is the final round of multi-agent ontology matching debate. Provide a conclusive decision."
        if is_final_round
        else "Review the opinions from other agents and update your decision if warranted."
    )
    system_prompt = (
        "You are OntoMapper participating in a structured ontology alignment debate. "
        "Critically verify whether the two concepts denote the exact same entity."
    )
    user_prompt = (
        f"{round_header}\n\n"
        f"{_concept_block('Source', source)}\n\n"
        f"{_concept_block('Target', target)}\n\n"
        "Other agents' previous assessments:\n"
        + "\n".join(history_lines)
        + f"\n\n{output_spec}"
    )
    return system_prompt, user_prompt
