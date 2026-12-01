"""Tests for original prompt preservation and independent few-shot isolation."""

from kroma.tasks.builder import build_ontology_matching_task
from kroma.tasks.prompts.builders import build_task_prompt
from kroma.tasks.prompts.templates import SYSTEM_PROMPT, TASK_PROMPT, TASK_REASONING_PROMPT


def test_prompt_wording_and_reasoning_selection():
    src = ("cardiac_muscle", ["muscle"], ["myocyte"], ["heart muscle"], ["cardiac muscle"])
    tgt = ("myocardium", ["muscle"], [], ["heart muscle"], ["myocardium"])

    sys_p, user_p = build_task_prompt(src, tgt, reasoning=False)
    assert sys_p == SYSTEM_PROMPT
    assert "Only output <answer>Yes</answer> or <answer>No</answer>." in user_p
    assert "<think>" not in user_p

    _, reason_p = build_task_prompt(src, tgt, reasoning=True)
    assert "<think>" in reason_p and "Rethink of your solution." in reason_p


def test_demo_pool_is_disjoint_from_eval_pairs():
    G1 = {(f"s{i}", f"urn:s{i}"): [] for i in range(10)}
    G2 = {(f"t{i}", f"urn:t{i}"): [] for i in range(10)}
    alignments = [((f"s{i}", f"urn:s{i}"), (f"t{i}", f"urn:t{i}"), "1") for i in range(10)]
    alignments += [((f"s{i}", f"urn:s{i}"), (f"t{(i + 1) % 10}", f"urn:t{(i + 1) % 10}"), "0") for i in range(10)]

    _, _, sampled, _, _, pc1, pc2, demo_pool = build_ontology_matching_task(
        G1, G2, alignments, sample_sz=3, demo_pool_size=6
    )
    eval_pairs = {(s[0], t[0]) for s, t, _ in sampled}
    demo_pairs = {(s[0], t[0]) for s, t, _ in demo_pool}
    assert eval_pairs.isdisjoint(demo_pairs)
    assert len(demo_pairs) > 0
    assert "parent" in pc1 and "child" in pc1 and pc1["parent"] is not pc1["child"]
    assert "parent" in pc2 and "child" in pc2
