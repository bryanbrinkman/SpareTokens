"""Fetch real open-access abstracts from Europe PMC and write them as a task file.

NOT YET TESTED against the live service: the environment this was written in could
not reach europepmc.org. Check the output of a small run before loading it.

Usage:
  python scripts/import_europepmc.py "schistosomiasis praziquantel" 50 > data/real_tasks.json
  python scripts/seed.py data/real_tasks.json
"""

import json
import sys
import urllib.parse
import urllib.request

API = "https://www.ebi.ac.uk/europepmc/webservices/rest/search"


def main() -> None:
    topic = sys.argv[1]
    limit = int(sys.argv[2]) if len(sys.argv) > 2 else 25
    params = urllib.parse.urlencode({
        "query": f"({topic}) AND OPEN_ACCESS:y AND HAS_ABSTRACT:y",
        "format": "json",
        "resultType": "core",
        "pageSize": min(limit, 1000),
    })
    with urllib.request.urlopen(f"{API}?{params}", timeout=60) as resp:
        results = json.load(resp)["resultList"]["result"]
    tasks = [
        {
            "source_id": f"{r.get('source', 'MED')}:{r['id']}",
            "title": r.get("title", "").strip(),
            "text": r.get("abstractText", "").strip(),
        }
        for r in results
        if r.get("abstractText")
    ]
    json.dump({"tasks": tasks[:limit]}, sys.stdout, indent=2)
    print(f"Wrote {len(tasks[:limit])} tasks.", file=sys.stderr)


if __name__ == "__main__":
    main()
