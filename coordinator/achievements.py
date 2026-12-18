"""Achievements, worked out from a contributor's real record.

Nothing here rewards matching other people's answers, and nothing is taken away for
missing a day: "active days" counts days with a contribution, not an unbroken streak.
"""

from __future__ import annotations

FOUNDING_LIMIT = 100  # the first 100 people to contribute are founding contributors

_COUNTS = [
    (1, "first", "First Contribution", "Submitted a first extraction."),
    (10, "c10", "10 Contributions", "Submitted 10 extractions."),
    (50, "c50", "50 Contributions", "Submitted 50 extractions."),
    (100, "c100", "100 Contributions", "Submitted 100 extractions."),
    (500, "c500", "500 Contributions", "Submitted 500 extractions."),
    (1000, "c1000", "1,000 Contributions", "Submitted 1,000 extractions."),
]


def achievements(profile: dict) -> list[dict]:
    n = profile["contributions"]
    out = [{"id": key, "name": name, "description": text, "group": "contributions",
            "current": min(n, target), "target": target, "earned": n >= target}
           for target, key, name, text in _COUNTS]
    rank = profile.get("contributor_rank")
    out.append({
        "id": "founding", "name": "Founding Contributor", "group": "community",
        "description": f"One of the first {FOUNDING_LIMIT} people to contribute to Spare Tokens.",
        "current": 1 if rank and rank <= FOUNDING_LIMIT else 0, "target": 1,
        "earned": bool(rank and rank <= FOUNDING_LIMIT),
    })
    out.append({
        "id": "projects5", "name": "Five Projects Supported", "group": "community",
        "description": "Contributed to five different projects. Only one project exists so far.",
        "current": min(profile["projects"], 5), "target": 5, "earned": profile["projects"] >= 5,
    })
    for target, key, name in ((7, "days7", "Seven Active Days"), (30, "days30", "Thirty Active Days")):
        out.append({
            "id": key, "name": name, "group": "days",
            "description": f"Contributed on {target} different days. They do not need to be in a row.",
            "current": min(profile["active_days"], target), "target": target,
            "earned": profile["active_days"] >= target,
        })
    return out


def next_up(items: list[dict]) -> dict | None:
    """The unearned achievement the contributor is proportionally closest to."""
    pending = [a for a in items if not a["earned"] and a["id"] != "founding"]
    return max(pending, key=lambda a: a["current"] / a["target"]) if pending else None
