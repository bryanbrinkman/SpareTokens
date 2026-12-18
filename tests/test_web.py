"""Starts the real server on a temporary database and checks the public pages and API.

Run with:  python -m unittest discover -s tests
"""

import json
import os
import subprocess
import sys
import tempfile
import time
import unittest
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from coordinator.store import Store  # noqa: E402

PORT = 8766
URL = f"http://127.0.0.1:{PORT}"
ANSWER = {"disease": "leprosy", "study_design": "cohort study", "interventions": ["rifampicin"],
          "sample_size": 90, "countries": ["India"], "outcome_direction": "favours intervention",
          "key_finding": "UNIQUE-FINDING-TEXT"}


def get(path):
    try:
        with urllib.request.urlopen(URL + path, timeout=10) as r:
            return r.status, {k.lower(): v for k, v in r.headers.items()}, r.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        return e.code, {k.lower(): v for k, v in e.headers.items()}, e.read().decode("utf-8", "replace")


class WebTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.dir = tempfile.TemporaryDirectory()
        db = Path(cls.dir.name) / "web.db"
        store = Store(db)
        store.add_task("W-1", "Agreed paper", "text", synthetic=True)
        store.add_task("W-2", "Open paper", "text", synthetic=True)
        store.add_task("W-SEC", "Hidden security paper", "text", synthetic=True, hidden=True)
        ids = {}
        for handle, display in (("visible-vole", "public"), ("hidden-hare", "anonymous")):
            ids[handle] = store.volunteer(store.join(handle, display))["id"]
        for vid in ids.values():  # both answer W-1, which reaches consensus
            task = store.next_task(vid)
            store.submit(vid, task["id"], dict(ANSWER))
        task = store.next_task(ids["visible-vole"])  # one answer on W-2, still open
        store.submit(ids["visible-vole"], task["id"], dict(ANSWER, disease="SECRET-PENDING-ANSWER"))
        cls.public_id = store.lookup("visible-vole")
        cls.anon_id = store.lookup("hidden-hare")
        store.db.close()
        env = dict(os.environ, COORDINATOR_DB=str(db), PORT=str(PORT), HOST="127.0.0.1")
        cls.server = subprocess.Popen([sys.executable, "-m", "coordinator.server"], cwd=ROOT, env=env,
                                      stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        for _ in range(60):
            try:
                urllib.request.urlopen(URL + "/stats.json", timeout=1).close()
                return
            except OSError:
                time.sleep(0.25)
        cls.tearDownClass()
        raise RuntimeError("server did not start")

    @classmethod
    def tearDownClass(cls):
        cls.server.terminate()
        cls.server.wait(timeout=10)
        cls.dir.cleanup()

    def test_pages_load_with_pilot_disclosure_and_security_headers(self):
        for path in ("/", "/join", "/explore", "/community", "/projects", "/transparency", "/methodology",
                     f"/u/{self.public_id}"):
            status, headers, body = get(path)
            self.assertEqual(status, 200, path)
            self.assertIn("ictional", body, path)
            self.assertIn("script-src 'self'", headers.get("content-security-policy", ""), path)
            self.assertNotIn("<script>", body, path)  # no inline scripts

    def test_original_endpoints_keep_their_contract(self):
        status, _, body = get("/stats.json")
        stats = json.loads(body)
        self.assertEqual(status, 200)
        for key in ("papers", "accepted", "needs_review", "submissions", "volunteers"):
            self.assertIn(key, stats)
        self.assertEqual((stats["papers"], stats["accepted"], stats["submissions"]), (2, 1, 3))
        status, headers, body = get("/export.csv")
        self.assertEqual(status, 200)
        self.assertIn("text/csv", headers["content-type"])
        self.assertIn("W-1", body)
        self.assertNotIn("W-2", body)

    def test_pending_answers_and_hidden_papers_are_not_published(self):
        everything = "".join(get(p)[2] for p in (
            "/api/papers?limit=50", "/api/dashboard", "/api/community", "/export.csv",
            f"/api/contributors/{self.public_id}"))
        self.assertNotIn("SECRET-PENDING-ANSWER", everything)
        self.assertNotIn("W-SEC", everything)
        self.assertIn("UNIQUE-FINDING-TEXT", get("/api/papers?state=consensus")[2])

    def test_anonymous_contributor_is_not_named_anywhere(self):
        everything = "".join(get(p)[2] for p in (
            "/api/dashboard", "/api/community?period=all", "/api/community?period=week",
            f"/api/contributors/{self.anon_id}", f"/u/{self.anon_id}", "/"))
        self.assertNotIn("hidden-hare", everything)
        self.assertIn("visible-vole", get("/api/community")[2])

    def test_lookup_confirms_only_real_contributions(self):
        found = json.loads(get("/api/lookup?handle=Visible-Vole")[2])
        self.assertTrue(found["found"])
        self.assertEqual(found["profile"]["contributions"], 2)
        missing = json.loads(get("/api/lookup?handle=never-joined")[2])
        self.assertFalse(missing["found"])

    def test_unknown_addresses_return_404(self):
        for path in ("/nope", "/u/not-a-real-id", "/api/contributors/not-a-real-id",
                     "/static/../store.py", "/static/%2e%2e/store.py"):
            self.assertEqual(get(path)[0], 404, path)
        self.assertIn("Spare Tokens", get("/nope")[2])

    def test_static_assets_and_metadata(self):
        for path in ("/static/app.css", "/static/app.js", "/static/og.png", "/favicon.ico",
                     "/robots.txt", "/sitemap.xml"):
            self.assertEqual(get(path)[0], 200, path)
        home = get("/")[2]
        for tag in ('property="og:image"', 'name="twitter:card"', 'name="description"', 'rel="canonical"'):
            self.assertIn(tag, home)


if __name__ == "__main__":
    unittest.main()
