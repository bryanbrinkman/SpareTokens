"""Verification methods for research missions.

Each mission names the methods that apply to it. A method either runs here ("available")
or is declared but not runnable in this deployment, in which case missions that depend on
it cannot be activated. Agreement between assistants is one signal among several.
"""

from __future__ import annotations

import re

METHODS = {
    "schema": {
        "label": "Structured schema validation",
        "description": "Every answer must fit the mission's field list: allowed options, types and required fields.",
        "available": True,
    },
    "supporting_passage": {
        "label": "Supporting-passage check",
        "description": ("Each fact must come with a quotation that appears word for word in the supplied "
                        "document. The position of the quotation in the document is recorded."),
        "available": True,
    },
    "consistency": {
        "label": "Duplicate and inconsistency detection",
        "description": ("Flags answers that contradict their own quotation (for example a number that does not "
                        "appear in it) and answers that are identical in every word to another volunteer's."),
        "available": True,
    },
    "reference_sample": {
        "label": "Comparison with a manually reviewed reference sample",
        "description": ("Where an item has a reference answer entered by a person, answers are compared with it. "
                        "Used in trials to measure accuracy, not only agreement."),
        "available": True,
    },
    "independent_review": {
        "label": "Independent review with recorded disagreements",
        "description": ("The same item goes to several volunteers who cannot see each other's answers. "
                        "Field-by-field agreement and every disagreement are recorded."),
        "available": True,
    },
    "numeric_tolerance": {
        "label": "Reproduction of known numerical outputs within a tolerance",
        "description": "Compares a reproduced number with a published baseline, within a tolerance fixed in advance.",
        "available": False,
        "missing": "Needs the code-and-test runner, which this deployment does not have.",
    },
    "software_tests": {
        "label": "Automated software tests",
        "description": "Runs a defined test suite against submitted code.",
        "available": False,
        "missing": "Needs an isolated runner for untrusted code. None exists in this deployment.",
    },
}

FIELD_TYPES = ("option", "text", "number", "list", "boolean")
MIN_QUOTE = 8


def squash(text: str) -> str:
    """Lower-case and collapse whitespace and typographic quotes, for comparing quotations."""
    text = (text or "").replace("\u2019", "'").replace("\u2018", "'").replace("\u201c", '"').replace("\u201d", '"')
    return re.sub(r"\s+", " ", text).strip().lower()


def normalise(field: dict, value):
    """A comparable form of one answer, so trivial differences do not count as disagreement."""
    kind = field["type"]
    if value is None or value == "":
        return None
    if kind == "list":
        return tuple(sorted({squash(str(v)) for v in value if str(v).strip()}))
    if kind == "number":
        return float(value)
    if kind == "boolean":
        return bool(value)
    return squash(str(value))


def check_schema(schema: list[dict], fields: dict) -> list[str]:
    problems = []
    known = {f["name"] for f in schema}
    for name in fields:
        if name not in known:
            problems.append(f"{name}: not a field of this mission")
    for f in schema:
        name, kind, value = f["name"], f["type"], fields.get(f["name"])
        if value is None or value == "" or value == []:
            if f.get("required"):
                problems.append(f"{name}: required")
            continue
        if kind == "option" and value not in f.get("options", []):
            problems.append(f"{name}: must be one of {', '.join(f.get('options', []))}")
        elif kind == "number" and (isinstance(value, bool) or not isinstance(value, (int, float))):
            problems.append(f"{name}: must be a number")
        elif kind == "list" and not (isinstance(value, list) and all(isinstance(v, str) for v in value)):
            problems.append(f"{name}: must be a list of text values")
        elif kind == "boolean" and not isinstance(value, bool):
            problems.append(f"{name}: must be true or false")
        elif kind == "text" and not isinstance(value, str):
            problems.append(f"{name}: must be text")
    return problems


def check_passages(schema: list[dict], fields: dict, passages: list[dict], document: str) -> tuple[list[str], list[dict]]:
    """Every fact that needs support must quote the document exactly. Returns problems and locations."""
    problems, located = [], []
    doc = squash(document)
    by_field: dict[str, list[str]] = {}
    for p in passages:
        by_field.setdefault(str(p.get("field", "")), []).append(str(p.get("quote", "")))
    for f in schema:
        name, value = f["name"], fields.get(f["name"])
        if not f.get("needs_passage") or value is None or value == "" or value == []:
            continue
        if value in f.get("passage_unless", []):      # e.g. "no": an absence cannot be quoted
            continue
        quotes = by_field.get(name, [])
        if not quotes:
            problems.append(f"{name}: no supporting passage given")
            continue
        for quote in quotes:
            q = squash(quote)
            if len(q) < MIN_QUOTE:
                problems.append(f"{name}: supporting passage is too short to check")
                continue
            at = doc.find(q)
            if at < 0:
                problems.append(f"{name}: supporting passage does not appear in the document")
            else:
                located.append({"field": name, "quote": quote.strip()[:600], "offset": at, "length": len(q)})
    return problems, located


def check_consistency(schema: list[dict], fields: dict, located: list[dict]) -> list[str]:
    """Answers that contradict their own quotation."""
    problems = []
    quotes: dict[str, str] = {}
    for p in located:
        quotes[p["field"]] = quotes.get(p["field"], "") + " " + squash(p["quote"])
    for f in schema:
        name, value = f["name"], fields.get(f["name"])
        if f["type"] == "number" and f.get("needs_passage") and value is not None and name in quotes:
            digits = re.sub(r"[,\s\u00a0]", "", quotes[name])
            shown = f"{value:g}" if isinstance(value, float) else str(value)
            if shown not in digits:
                problems.append(f"{name}: the number {shown} does not appear in its supporting passage")
    return problems


def compare_reference(schema: list[dict], fields: dict, reference: dict | None) -> dict | None:
    if not reference:
        return None
    compared = {f["name"]: normalise(f, fields.get(f["name"])) == normalise(f, reference.get(f["name"]))
                for f in schema if f.get("compare", True) and f["name"] in reference}
    return {"matched": sum(compared.values()), "compared": len(compared),
            "mismatched_fields": sorted(k for k, v in compared.items() if not v)}


def within_tolerance(value: float, baseline: float, tolerance: float, relative: bool = True) -> bool:
    """For the code-and-test track: is a reproduced number close enough to the published one?"""
    gap = abs(value - baseline)
    return gap <= (abs(baseline) * tolerance if relative else tolerance)


def mechanical(project: dict, item: dict, fields: dict, passages: list[dict]) -> dict:
    """Run every mechanical method the mission names. Agreement and review happen separately."""
    methods, schema = project["verification"], project["output_schema"]
    report = {"methods": [], "problems": [], "passages": [], "reference": None}
    located: list[dict] = []
    if "schema" in methods:
        report["methods"].append("schema")
        report["problems"] += check_schema(schema, fields)
    if "supporting_passage" in methods:
        report["methods"].append("supporting_passage")
        problems, located = check_passages(schema, fields, passages, item["text"])
        report["problems"] += problems
        report["passages"] = located
    if "consistency" in methods:
        report["methods"].append("consistency")
        report["problems"] += check_consistency(schema, fields, located)
    if "reference_sample" in methods and item.get("reference"):
        report["methods"].append("reference_sample")
        report["reference"] = compare_reference(schema, fields, item["reference"])
    report["passed"] = not report["problems"]
    return report
