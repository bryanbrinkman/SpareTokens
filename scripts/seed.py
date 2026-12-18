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
    added = sum(
        store.add_task(t["source_id"], t["title"], t["text"], t["source_id"].startswith("SYNTH-"))
        for t in tasks
    )
    print(f"Added {added} of {len(tasks)} tasks to {db} (the rest were already there).")


if __name__ == "__main__":
    main()
