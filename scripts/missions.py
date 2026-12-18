"""Administrator commands for research missions. Run on the machine that holds the database.

  python scripts/missions.py refresh [source-key]     fetch the curated sources; record new candidates
  python scripts/missions.py list                     every project and its status
  python scripts/missions.py add-url URL              fetch one page and record it as a candidate
  python scripts/missions.py load [folder]            load prepared candidates from data/missions/*.json

The database is the one named by COORDINATOR_DB (default coordinator.db).

`refresh` is safe to repeat and safe to schedule: a candidate already known is not added
twice, a source that fails is recorded as failed, and nothing is ever published or started.
On Fly.io, for example:   fly ssh console -C "python scripts/missions.py refresh"
"""

import json
import os
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from coordinator import discovery  # noqa: E402
from coordinator.proposals import get_drafter  # noqa: E402
from coordinator.registry import STATUSES, Registry  # noqa: E402
from coordinator.store import Store  # noqa: E402


def load(registry: Registry, folder: Path) -> None:
    """Record prepared candidates. Existing records are left exactly as they are."""
    for path in sorted(folder.glob("*.json")):
        c = json.loads(path.read_text(encoding="utf-8"))
        items = c.pop("items", [])
        pid, new = registry.upsert_candidate(c, actor="prepared file " + path.name)
        added = registry.add_items(pid, items, "prepared file " + path.name) if new and items else 0
        print(f"{path.name}: {'recorded' if new else 'already in the registry'}" + (f", {added} item(s)" if added else ""))


def main() -> None:
    command = sys.argv[1] if len(sys.argv) > 1 else "list"
    registry = Registry(Store(os.environ.get("COORDINATOR_DB", "coordinator.db")))
    if command == "refresh":
        failed = False
        for r in discovery.refresh(registry, only=sys.argv[2] if len(sys.argv) > 2 else "", draft=get_drafter()):
            state = "skipped" if r["ok"] is None else "ok" if r["ok"] else "FAILED"
            print(f"{r['key']:22} {state:8} listed={r['found']:3} new={r['new']:3} {r['note']}")
            failed = failed or r["ok"] is False
        sys.exit(1 if failed else 0)
    elif command == "list":
        for p in registry.projects():
            checked = time.strftime("%Y-%m-%d", time.gmtime(p["source_checked_at"])) if p["source_checked_at"] else "never"
            print(f"{p['id']:4} {STATUSES[p['status']]:20} {'public ' if p['visible'] else 'hidden '} checked={checked}  {p['title'][:70]}")
    elif command == "add-url":
        try:
            c = discovery.manual_candidate(sys.argv[2])
        except discovery.FetchError as err:
            sys.exit(f"Not recorded. {err}")
        c.update({k: v for k, v in get_drafter()(c).items() if not c.get(k)})
        pid, new = registry.upsert_candidate(c, actor="admin (command line)")
        print(f"Project {pid}: {'recorded as discovered' if new else 'already in the registry'}")
    elif command == "load":
        load(registry, Path(sys.argv[2]) if len(sys.argv) > 2 else ROOT / "data" / "missions")
    else:
        sys.exit(__doc__)


if __name__ == "__main__":
    main()
