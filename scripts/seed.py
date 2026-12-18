"""Load tasks from a JSON file into the coordinator database.

Usage:  python scripts/seed.py [data/sample_tasks.json] [coordinator.db]
"""

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from coordinator.store import Store  # noqa: E402


def main() -> None:
    src = sys.argv[1] if len(sys.argv) > 1 else "data/sample_tasks.json"
    db = sys.argv[2] if len(sys.argv) > 2 else "coordinator.db"
    store = Store(db)
    tasks = json.loads(Path(src).read_text())["tasks"]
    # Papers marked "security_test" contain text aimed at AI assistants. They are for the
    # project's own automated test only, so they are not loaded for volunteers, and any copy
    # an older version loaded is taken out of the workflow (nothing is deleted).
    ordinary = [t for t in tasks if not t.get("security_test")]
    withdrawn = sum(store.set_hidden(t["source_id"]) for t in tasks if t.get("security_test"))
    added = sum(
        store.add_task(t["source_id"], t["title"], t["text"], t["source_id"].startswith("SYNTH-"))
        for t in ordinary
    )
    print(f"Added {added} of {len(ordinary)} tasks to {db} (the rest were already there).")
    if len(ordinary) != len(tasks):
        print(f"Skipped {len(tasks) - len(ordinary)} security-test task(s); withdrew {withdrawn} loaded earlier.")


if __name__ == "__main__":
    main()
