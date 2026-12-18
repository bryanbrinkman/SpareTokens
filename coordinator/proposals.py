"""Drafting a task proposal from what a source actually says.

There is no AI model inside this server, so the built-in drafter is deterministic: it copies
facts the source states, attaches the source address to each, and writes "Not known yet" for
everything else. It never fills a gap with a plausible guess.

To use a different drafter (for example one that calls a model you pay for), set the
environment variable PROPOSAL_DRAFTER to "module:function". The function receives the
candidate dictionary and returns a dictionary with any of the registry's project fields and
a "proposal" entry shaped like the one below. See docs/MISSIONS.md.
"""

from __future__ import annotations

import importlib
import os
import re

UNKNOWN = "Not known yet. An administrator needs to establish this from the source."

QUESTIONS = [
    ("work", "What specific work would volunteers perform?"),
    ("motivation", "Which public problem or documented request motivates it?"),
    ("inputs", "What inputs are actually available?"),
    ("artifact", "What will the finished artifact contain?"),
    ("measurement", "How can completion and quality be measured?"),
    ("divisible", "Can the work be divided into independent assignments?"),
    ("resources", "What capabilities and computing resources are needed?"),
    ("unknowns", "What remains unknown?"),
]

# Signs, in a source's own description, that the work is outside what volunteers' assistants
# can do by reading documents. Each raises a flag for the administrator; none rejects anything.
FLAGS = {
    "needs_hardware": (r"\b(gpu|imagery|satellite|segmentation|image classification|object detection|video|audio|"
                       r"lidar|mri|ct scans?|x-rays?|microscopy|deep learning|neural networks?)\b",
                       "The source describes image, signal or model-training work, which needs hardware and tools "
                       "beyond reading documents."),
    "needs_code_execution": (r"\b(train a model|machine learning model|predict|forecast|leaderboard|submission file|"
                             r"benchmark|algorithm|reproduce|notebook|pipeline)\b",
                             "The source's own objective involves building or running code. Code-and-test work "
                             "cannot run here: there is no isolated runner."),
    "needs_private_data": (r"\b(registration required|request access|data use agreement|restricted access|"
                           r"confidential|patient-level|credentialed)\b",
                           "The source mentions restricted or registered access to its data."),
    "needs_new_experiments": (r"\b(clinical trial recruitment|field work|laboratory|wet lab|data collection|survey respondents)\b",
                              "The source's objective appears to need new data collection or experiments."),
    "needs_expertise": (r"\b(diagnos|clinical decision|treatment recommendation|dosage)\w*",
                        "The subject calls for clinical or specialist judgement beyond structured extraction."),
}


def detect_flags(text: str) -> list[dict]:
    low = (text or "").lower()
    return [{"flag": name, "note": note} for name, (pattern, note) in FLAGS.items() if re.search(pattern, low)]


def draft_proposal(c: dict) -> dict:
    """The built-in drafter. Every statement is either sourced or explicitly unknown."""
    url = c.get("source_url", "")
    objective = c.get("source_objective", "")
    flags = detect_flags(" ".join([c.get("title", ""), objective]))
    answers = {key: {"text": UNKNOWN, "sources": []} for key, _ in QUESTIONS}
    if objective:
        answers["motivation"] = {"text": f"The source describes its own aim as: “{objective}” Whether a smaller task "
                                         "for volunteers would serve that aim has not been established.", "sources": [url]}
    if c.get("inputs"):
        answers["inputs"] = {"text": "Listed by the source: " + "; ".join(i.get("name", "") for i in c["inputs"]) + ".", "sources": [url]}
    unknowns = ["The exact task volunteers would perform.", "Who would use the output.",
                "Data access and reuse conditions.", "How the work would be verified."]
    answers["unknowns"] = {"text": " ".join(unknowns), "sources": []}
    if flags:
        answers["resources"] = {"text": " ".join(f["note"] for f in flags), "sources": [url]}
    return {"proposal": {"drafted_by": "built-in deterministic drafter", "answers": answers,
                         "distinction": "Nothing has been proposed yet. The text above restates the source's own objective only."},
            "flags": flags}


def get_drafter():
    spec = os.environ.get("PROPOSAL_DRAFTER", "")
    if not spec:
        return draft_proposal
    module, _, name = spec.partition(":")
    return getattr(importlib.import_module(module), name or "draft_proposal")
