"""Prompt builders restoring upstream KROMA templates alongside legacy variants.

Upstream templates and helpers copied/adapted from:
- `kroma-main-original/src/kroma/tasks/prompts/templates.py`
- `kroma-main-original/src/kroma/tasks/prompts/builders.py`
- `kroma-main-original/src/kroma/pipeline.py`
(CC BY 4.0, Copyright (c) 2025 Lam Nguyen, Erika Barcelos, Roger French, and Yinghui Wu).

Scientific-integrity and defect fixes over upstream:
- Fixes upstream `pipeline.py` L264 inverted polarity (`true_relation == 0 -> "are related."`)
  so positive examples (`1`) map to `"are related."` and negatives (`0`) to `"do not appear to be related."`.
- Replaces ambiguous `<output_tag>` literal in debate round prompts with explicit
  `<answer>Yes</answer>` / `<answer>No</answer>` and `<confidence>0-10</confidence>`.
- Falls back to raw primary label only when `clean_terms()` removes every label token.
"""

from __future__ import annotations

from typing import List, Optional, Tuple

from .retrieval import ConceptContext


# ----------------------------------------------------------------------------
# Upstream KROMA verbatim templates (CC BY 4.0)
# ----------------------------------------------------------------------------

UPSTREAM_SYSTEM_PROMPT = """
You are OntoMapper, an agent that determines whether two ontology concepts are closedly related based on their names and hierarchical relationships. Given the following inputs for each concept: names, parent concepts, and child concepts, analyze the provided information and output "Yes" if the concepts are closedly related, or "No" if they are different. Your decision should be based solely on the comparison of the concept names (which may include multiple labels) and their hierarchical context.
"""

UPSTREAM_TASK_PROMPT = """
{demonstrations}
Task definition: The task of Ontology Mapping can be defined as follows. Given the source and target ontologies, the objective is to generate a set of mappings between the concepts of source ontologies and target ontologies. This is essentially a binary classification task that determines if two concepts, given their names (multiple labels per concept possible) and/or additional structural contexts, refer to the same real-world entity.
Given the lists of names and hierarchical relationships associated with two concepts, your task is to determine whether these concepts refer to the same real-world entity or not. Consider the following:

Source Concept Names: {src_names}
Parent Concepts of the Source Concept: {src_parents}
Child Concepts of the Source Concept: {src_children}
Synonym Concepts of the Source Concept: {src_synonyms}

Target Concept Names: {tgt_names}
Parent Concepts of the Target Concept: {tgt_parents}
Child Concepts of the Target Concept: {tgt_children}
Synonym Concepts of the Target Concept: {tgt_synonyms}

Analyze the names and the hierarchical information provided for each concept and provide a conclusion on whether these two concepts refer to the same real-world entity or not (“Yes” or “No”) based on their associated names and hierarchical relationships. 
Only output <answer>Yes</answer> or <answer>No</answer>.

As you completed the above task, give a score of how confident you are with your answer? Only a single number within the range of 0 to 10 (i.e. <confidence>0-10</confidence>).
"""

UPSTREAM_TASK_REASONING_PROMPT = """
<think>

{demonstrations}
Task definition: The task of Ontology Mapping can be defined as follows. Given the source and target ontologies, the objective is to generate a set of mappings between the concepts of source ontologies and target ontologies. This is essentially a binary classification task that determines if two concepts, given their names (multiple labels per concept possible) and/or additional structural contexts, refer to the same real-world entity.
Given the lists of names and hierarchical relationships associated with two concepts, your task is to determine whether these concepts refer to the same real-world entity or not. Consider the following:

Source Concept Names: {src_names}
Parent Concepts of the Source Concept: {src_parents}
Child Concepts of the Source Concept: {src_children}
Synonym Concepts of the Source Concept: {src_synonyms}

Target Concept Names: {tgt_names}
Parent Concepts of the Target Concept: {tgt_parents}
Child Concepts of the Target Concept: {tgt_children}
Synonym Concepts of the Target Concept: {tgt_synonyms}

Analyze the names and the hierarchical information provided for each concept and provide a conclusion on whether these two concepts refer to the same real-world entity or not (“Yes” or “No”) based on their associated names and hierarchical relationships. 
Only output <answer>Yes</answer> or <answer>No</answer>.

As you completed the above task, give a score of how confident you are with your answer? Only a single number within the range of 0 to 10 (i.e. <confidence>0-10</confidence>).

</think>
Rethink of your solution.
"""

UPSTREAM_ROUND_PROMPT = """
These are the solutions to the problem from other agents:
{agent_answers}
Using the solutions from other agents as additional information, can you give an updated response by analyzing the names and the hierarchical information provided for each concept and provide a conclusion on whether these two concepts are closedly related or different (“Yes” or “No”) based on their associated names and hierarchical relationships. Only output <answer>Yes</answer> or <answer>No</answer>, and <confidence>0-10</confidence>.
"""

UPSTREAM_LAST_ROUND_PROMPT = """
This is the last round of debate. Come up with a conclusive answer. These are the solutions to the problem from other agents:
{agent_answers}
Using the solutions from other agents as additional information, can you give an updated response by analyzing the names and the hierarchical information provided for each concept and provide a conclusion on whether these two concepts are closedly related or different (“Yes” or “No”) based on their associated names and hierarchical relationships. Only output <answer>Yes</answer> or <answer>No</answer>, and <confidence>0-10</confidence>.
"""


# ----------------------------------------------------------------------------
# Legacy / Diagnostic instructions
# ----------------------------------------------------------------------------

JSON_OUTPUT_INSTRUCTIONS = """Return ONLY a valid JSON object matching this exact schema:
{
  "answer": "YES" or "NO",
  "confidence": <number from 0 to 10>,
  "reason": "<one concise sentence>"
}"""

XML_OUTPUT_INSTRUCTIONS = """Only output <answer>Yes</answer> or <answer>No</answer>
and <confidence>0-10</confidence>."""


def clean_terms(terms: List[str]) -> List[str]:
    """Filter out short, numeric or underscore-containing terms (from upstream KROMA)."""
    return [t for t in terms if len(t) >= 2 and "_" not in t and not any(c.isdigit() for c in t)]


def list_to_str(items: List[str]) -> str:
    """Convert list of strings into a comma-separated string (or 'none')."""
    return ", ".join(map(str, items)) if items else "none"


def _fmt(items: List[str]) -> str:
    return ", ".join(items) if items else "none"


def format_kroma_demonstrations(
    examples: Optional[List[Tuple[str, str, int, Optional[float]]]],
) -> str:
    """Format few-shot examples matching upstream KROMA pipeline.py with corrected polarity."""
    if not examples:
        return ""
    lines = ["Here are some examples of source↔target → relation:"]
    for src_lbl, tgt_lbl, label, conf in examples:
        # Polarity fix: 1 means related/equivalent, 0 means not related.
        related = "are related." if int(label) == 1 else "do not appear to be related."
        conf_txt = f" (confidence {conf:.1f})" if conf is not None else ""
        lines.append(f"The concept “{src_lbl}” and “{tgt_lbl}” {related}{conf_txt}")
    return "\n\n".join(lines) + "\n\n"


def format_demonstrations_block(
    examples: Optional[List[Tuple[str, str, int, Optional[float]]]],
) -> str:
    """Format positive and negative few-shot alignment examples (legacy local format)."""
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
    prompt_variant: str = "kroma_original",
    schema_mode: str = "xml_tags",
    reasoning: bool = False,
) -> Tuple[str, str]:
    """Build (system_prompt, user_prompt) for binary ontology matching."""
    if prompt_variant == "kroma_original":
        s_raw_names = list(dict.fromkeys(source.labels + [source.code]))
        t_raw_names = list(dict.fromkeys(target.labels + [target.code]))
        s_names = clean_terms(s_raw_names) or source.labels or [source.code]
        t_names = clean_terms(t_raw_names) or target.labels or [target.code]
        s_par = clean_terms(source.parents)
        s_chi = clean_terms(source.children)
        s_syn = clean_terms(source.synonyms)
        t_par = clean_terms(target.parents)
        t_chi = clean_terms(target.children)
        t_syn = clean_terms(target.synonyms)

        demo_block = format_kroma_demonstrations(demonstrations)
        rag_block = f"{rag_context.strip()}\n\n" if rag_context and rag_context.strip() else ""
        combined_prefix = f"{demo_block}{rag_block}"

        tmpl = UPSTREAM_TASK_REASONING_PROMPT if reasoning else UPSTREAM_TASK_PROMPT
        user_prompt = tmpl.format(
            demonstrations=combined_prefix,
            src_names=list_to_str(s_names),
            src_parents=list_to_str(s_par),
            src_children=list_to_str(s_chi),
            src_synonyms=list_to_str(s_syn),
            tgt_names=list_to_str(t_names),
            tgt_parents=list_to_str(t_par),
            tgt_children=list_to_str(t_chi),
            tgt_synonyms=list_to_str(t_syn),
        )
        if schema_mode == "json":
            user_prompt = f"{user_prompt.rstrip()}\n\n{JSON_OUTPUT_INSTRUCTIONS}"
        return UPSTREAM_SYSTEM_PROMPT.strip(), user_prompt.strip()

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

    # Legacy "standard" variant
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
    schema_mode: str = "xml_tags",
    prompt_variant: str = "kroma_original",
) -> Tuple[str, str]:
    """Build prompt for multi-agent debate rounds."""
    if prompt_variant == "kroma_original":
        history_lines = []
        for agent_label, ans, conf, _reason in prior_opinions:
            conf_str = f"{int(round(conf))}" if conf is not None else "0"
            history_lines.append(f"{ans} (confidence {conf_str})")
        agent_answers = "\n".join(history_lines)
        tmpl = UPSTREAM_LAST_ROUND_PROMPT if is_final_round else UPSTREAM_ROUND_PROMPT
        user_prompt = tmpl.format(agent_answers=agent_answers).strip()
        if schema_mode == "json":
            user_prompt = f"{user_prompt}\n\n{JSON_OUTPUT_INSTRUCTIONS}"
        return UPSTREAM_SYSTEM_PROMPT.strip(), user_prompt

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
