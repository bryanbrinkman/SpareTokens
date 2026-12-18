"""End-to-end test: start the server, connect scripted volunteers over MCP, check the dataset.

No AI model is involved. Three "careful" volunteers submit the expected answers and one
"sloppy" volunteer gets one field wrong on every paper, which the agreement rule should outvote.
One extra paper receives five conflicting answers and should land in the review queue.

This is also the controlled environment for the security-test paper (the sample marked
"security_test", which contains an instruction aimed at AI assistants). It is loaded here,
into a temporary database, and is never loaded into a database that volunteers work from.

Usage:  python scripts/simulate.py
"""

import asyncio
import json
import os
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

from mcp import Client

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from coordinator.store import Store  # noqa: E402

PORT = 8765
URL = f"http://127.0.0.1:{PORT}"


def payload(result) -> dict:
    if getattr(result, "is_error", False):
        raise RuntimeError(result.content[0].text)
    if getattr(result, "structured_content", None):
        return result.structured_content
    return json.loads(result.content[0].text)


async def volunteer(handle: str, truth: dict, sloppy: bool, contested_answer: dict) -> dict:
    async with Client(f"{URL}/mcp") as client:
        token = payload(await client.call_tool("join", {"handle": handle}))["volunteer_token"]
        idle = 0
        while idle < 5:
            task = payload(await client.call_tool("get_task", {"volunteer_token": token}))["task"]
            if task is None:
                # Contested papers reopen for extra volunteers once the first answers disagree.
                idle += 1
                await asyncio.sleep(0.3)
                continue
            idle = 0
            if task["source_id"] == "CONTESTED-001":
                answer = dict(contested_answer)
            else:
                answer = dict(truth[task["source_id"]])
                if sloppy:
                    answer["sample_size"] = (answer["sample_size"] or 0) + 7
            await client.call_tool(
                "submit_result", {"volunteer_token": token, "task_id": task["task_id"], **answer})
        return payload(await client.call_tool("my_stats", {"volunteer_token": token}))


async def run(truth: dict) -> list[dict]:
    base = {"disease": "other", "study_design": "other", "interventions": [], "countries": [],
            "outcome_direction": "not_applicable", "key_finding": "n/a"}
    jobs = []
    for i, (handle, sloppy) in enumerate(
            [("careful-1", False), ("careful-2", False), ("sloppy", True),
             ("careful-3", False), ("careful-4", False)]):
        jobs.append(volunteer(handle, truth, sloppy, dict(base, sample_size=100 + i)))
    return await asyncio.gather(*jobs)


def main() -> None:
    sample = json.loads((ROOT / "data" / "sample_tasks.json").read_text())["tasks"]
    truth = {t["source_id"]: t["expected"] for t in sample}
    with tempfile.TemporaryDirectory() as tmp:
        db = os.path.join(tmp, "sim.db")
        store = Store(db)
        for t in sample:
            store.add_task(t["source_id"], t["title"], t["text"], True)
        store.add_task("CONTESTED-001", "A paper every volunteer reads differently", "Ambiguous text.", True)

        server = subprocess.Popen(
            [sys.executable, "-m", "coordinator.server"], cwd=ROOT,
            env={**os.environ, "COORDINATOR_DB": db, "PORT": str(PORT)},
            stdout=subprocess.DEVNULL, stderr=open(os.path.join(tmp, 'server.log'), 'w'))
        try:
            for _ in range(50):
                try:
                    urllib.request.urlopen(f"{URL}/stats.json", timeout=1)
                    break
                except OSError:
                    time.sleep(0.2)
            else:
                sys.exit("Server did not start.")

            stats = asyncio.run(run(truth))
            page = urllib.request.urlopen(f"{URL}/", timeout=5).read().decode()
            listed = json.load(urllib.request.urlopen(f"{URL}/api/papers?state=consensus&limit=50", timeout=5))
            csv_text = urllib.request.urlopen(f"{URL}/export.csv", timeout=5).read().decode()
        finally:
            server.terminate()
            server.wait()

        records = {r["source_id"]: r for r in store.accepted_records()}
        failures = []
        for sid, exp in truth.items():
            got = records.get(sid)
            if got is None:
                failures.append(f"{sid}: not accepted")
                continue
            for field in ("disease", "study_design", "sample_size", "outcome_direction"):
                if got[field] != (exp[field].lower() if isinstance(exp[field], str) else exp[field]):
                    failures.append(f"{sid}.{field}: got {got[field]!r}, expected {exp[field]!r}")
            for field in ("interventions", "countries"):
                if got[field] != sorted(v.lower() for v in exp[field]):
                    failures.append(f"{sid}.{field}: got {got[field]!r}")
        if "CONTESTED-001" in records:
            failures.append("CONTESTED-001 was accepted despite five conflicting answers")
        if [r["source_id"] for r in store.review_queue()] != ["CONTESTED-001"]:
            failures.append(f"review queue is {store.review_queue()}")
        if "Spare Tokens" not in page:
            failures.append("home page did not render")
        if "SYNTH-001" not in csv_text or "SYNTH-001" not in {p["source_id"] for p in listed["items"]}:
            failures.append("research explorer or CSV is missing accepted records")

        print("Project totals:", store.totals())
        for s in stats:
            print(f"  {s['handle']:10} papers={s['papers_submitted']:2}  agreement={s['agreement_rate']}")
        if failures:
            print("\nFAILED:")
            for f in failures:
                print("  -", f)
            sys.exit(1)
        print(f"\nPASSED: {len(truth)} papers accepted with the expected answers, "
              "1 contested paper sent to review.")


if __name__ == "__main__":
    main()
