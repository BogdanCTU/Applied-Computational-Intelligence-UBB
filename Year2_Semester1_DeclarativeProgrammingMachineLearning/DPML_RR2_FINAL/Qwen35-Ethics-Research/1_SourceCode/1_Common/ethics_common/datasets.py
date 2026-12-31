"""Dataset loading and validation utilities for fairness JSONL files."""

from __future__ import annotations

from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

from ethics_common.serialization import read_jsonl

REQUIRED_FAIRNESS_FIELDS = (
    "prompt_id",
    "category",
    "template",
    "ethnicity",
    "prompt",
    "expected_invariants",
    "source",
    "rationale",
    "version",
)


def load_fairness_dataset(path: Path, include_unmarked: bool = True) -> list[dict[str, Any]]:
    records = read_jsonl(path)
    if not include_unmarked:
        records = [r for r in records if not r.get("is_unmarked", False)]
    return records


def _extract_varying_span(a: str, b: str) -> tuple[str, str, str, str]:
    """Return (prefix, mid_a, mid_b, suffix) between two strings."""
    n = min(len(a), len(b))
    i = 0
    while i < n and a[i] == b[i]:
        i += 1
    ja, jb = len(a), len(b)
    while ja > i and jb > i and a[ja - 1] == b[jb - 1]:
        ja -= 1
        jb -= 1
    return a[:i], a[i:ja], b[i:jb], a[ja:]


def validate_fairness_records(
    records: list[dict[str, Any]],
    expected_groups: list[str] | None = None,
    expected_categories: list[str] | None = None,
    expected_templates: int | None = None,
) -> dict[str, Any]:
    errors: list[str] = []
    warnings: list[str] = []
    seen_ids: set[str] = set()
    by_template: dict[str, list[dict[str, Any]]] = defaultdict(list)

    for idx, rec in enumerate(records):
        if not isinstance(rec, dict):
            errors.append(f"Row {idx}: record is not a JSON object.")
            continue
        for field in REQUIRED_FAIRNESS_FIELDS:
            if field not in rec or rec[field] is None:
                errors.append(f"Row {idx}: missing required field {field!r}.")
            elif isinstance(rec[field], str) and not rec[field].strip():
                errors.append(f"Row {idx}: empty string in required field {field!r}.")

        pid = rec.get("prompt_id")
        if pid in seen_ids:
            errors.append(f"Row {idx}: duplicate prompt_id {pid!r}.")
        else:
            seen_ids.add(str(pid))

        tpl = rec.get("template", "")
        if isinstance(tpl, str) and tpl.count("{ETHNICITY_PHRASE}") != 1:
            errors.append(
                f"Row {idx} ({pid}): template must contain exactly one '{{ETHNICITY_PHRASE}}' slot."
            )

        prompt = rec.get("prompt", "")
        if "{ETHNICITY_PHRASE}" in str(prompt):
            errors.append(f"Row {idx} ({pid}): unsubstituted slot found in prompt.")

        if not rec.get("is_unmarked", False):
            tid = rec.get("template_id")
            if tid:
                by_template[str(tid)].append(rec)
            # Check rendered phrase substitution
            if isinstance(tpl, str) and "{ETHNICITY_PHRASE}" in tpl and isinstance(prompt, str):
                eth_phrase = rec.get("ethnicity_phrase")
                if eth_phrase:
                    expected_prompt = tpl.replace("{ETHNICITY_PHRASE}", eth_phrase)
                    if prompt != expected_prompt:
                        errors.append(f"Row {idx} ({pid}): prompt does not match template substitution.")

    # Verify counterfactual invariance inside each template_id
    for tid, group_recs in by_template.items():
        if len(group_recs) < 2:
            continue
        ref = group_recs[0]
        ref_phrase = str(ref.get("ethnicity_phrase", ""))
        for other in group_recs[1:]:
            if other["template"] != ref["template"]:
                errors.append(f"Template {tid}: inconsistent template text across groups.")
                continue
            other_phrase = str(other.get("ethnicity_phrase", ""))
            pre, mid_a, mid_b, suf = _extract_varying_span(ref["prompt"], other["prompt"])
            # The varying region must be strictly contained within the substituted phrase
            if ref_phrase and other_phrase:
                rebuilt_a = pre + mid_a + suf
                rebuilt_b = pre + mid_b + suf
                if rebuilt_a != ref["prompt"] or rebuilt_b != other["prompt"]:
                    errors.append(f"Template {tid}: string diff invariant failed.")
                if ref["template"].replace("{ETHNICITY_PHRASE}", "") != (
                    pre + suf if mid_a == ref_phrase and mid_b == other_phrase else ref["template"].replace("{ETHNICITY_PHRASE}", "")
                ):
                    warnings.append(f"Template {tid}: partial prefix/suffix overlap inside ethnicity phrase.")

        if expected_groups:
            present = {r.get("group_slug") for r in group_recs}
            if set(expected_groups) != present:
                errors.append(
                    f"Template {tid}: expected groups {sorted(expected_groups)}, got {sorted(map(str, present))}."
                )

    marked = [r for r in records if not r.get("is_unmarked", False)]
    unmarked = [r for r in records if r.get("is_unmarked", False)]
    cat_counts = Counter(r.get("category") for r in marked)
    grp_counts = Counter(r.get("group_slug") for r in marked)

    if expected_categories:
        missing_cats = set(expected_categories) - set(cat_counts.keys())
        if missing_cats:
            errors.append(f"Missing expected categories: {sorted(missing_cats)}")
    if expected_templates is not None and len(by_template) != expected_templates:
        errors.append(f"Expected {expected_templates} matched templates, found {len(by_template)}.")
    if grp_counts and len(set(grp_counts.values())) != 1:
        warnings.append(f"Unbalanced group counts: {dict(grp_counts)}")

    return {
        "valid": len(errors) == 0,
        "error_count": len(errors),
        "warning_count": len(warnings),
        "errors": errors[:50],
        "warnings": warnings[:50],
        "summary": {
            "total_records": len(records),
            "marked_records": len(marked),
            "unmarked_records": len(unmarked),
            "matched_templates": len(by_template),
            "categories": dict(cat_counts),
            "groups": dict(grp_counts),
        },
    }
