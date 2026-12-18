"""Unit tests for the store, the achievements and the public pages.

Run with:  python -m unittest discover -s tests
Everything runs against temporary databases; nothing here touches a live server.
"""

import json
import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from coordinator.achievements import achievements, next_up  # noqa: E402
from coordinator.store import ANONYMOUS_NAME, Store  # noqa: E402

ANSWER = {
    "disease": "onchocerciasis", "study_design": "randomised controlled trial",
    "interventions": ["ivermectin"], "sample_size": 240, "countries": ["Ghana"],
    "outcome_direction": "favours intervention", "key_finding": "Twice-yearly treatment worked better.",
}


class StoreCase(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        self.store = Store(Path(self.dir.name) / "t.db")
        self.addCleanup(self.store.db.close)

    def volunteer(self, handle, display="public"):
        return self.store.volunteer(self.store.join(handle, display))["id"]

    def contribute(self, volunteer_id, answer=ANSWER):
        task = self.store.next_task(volunteer_id)
        self.assertIsNotNone(task)
        return task, self.store.submit(volunteer_id, task["id"], dict(answer))


class JoinTests(StoreCase):
    def test_nickname_cannot_be_claimed_twice_in_any_case(self):
        self.store.join("River Otter")
        for clash in ("River Otter", "river otter", "RIVER  OTTER"):
            with self.assertRaises(ValueError):
                self.store.join(clash)

    def test_reserved_and_malformed_nicknames_are_refused(self):
        for bad in ("Anonymous", "anonymous contributor", "admin", "bad\x00name", ""):
            with self.assertRaises(ValueError):
                self.store.join(bad)

    def test_token_not_nickname_identifies_a_volunteer(self):
        token = self.store.join("mango")
        self.assertEqual(self.store.volunteer(token)["handle"], "mango")
        with self.assertRaises(ValueError):
            self.store.volunteer("mango")  # knowing the public nickname is not enough

    def test_public_id_is_not_the_token_or_the_nickname(self):
        token = self.store.join("mango")
        public_id = self.store.lookup("MANGO")
        self.assertTrue(public_id)
        self.assertNotIn(public_id, (token, "mango"))
        self.assertIsNone(self.store.lookup("nobody"))


class PrivacyTests(StoreCase):
    def setUp(self):
        super().setUp()
        self.store.add_task("P-1", "Paper one", "text", synthetic=True)

    def test_anonymous_volunteer_is_never_named(self):
        vid = self.volunteer("secret-heron", "anonymous")
        self.contribute(vid)
        public_id = self.store.lookup("secret-heron")
        everything = json.dumps([self.store.profile(public_id), self.store.leaderboard(),
                                 self.store.activity(), self.store.dashboard()])
        self.assertNotIn("secret-heron", everything)
        self.assertEqual(self.store.profile(public_id)["name"], ANONYMOUS_NAME)
        self.assertNotIn(public_id, json.dumps([self.store.leaderboard(), self.store.activity()]))

    def test_display_can_be_switched(self):
        vid = self.volunteer("heron")
        self.contribute(vid)
        self.store.set_display(vid, "anonymous")
        self.assertTrue(self.store.profile(self.store.lookup("heron"))["anonymous"])
        with self.assertRaises(ValueError):
            self.store.set_display(vid, "everyone")

    def test_leaving_erases_identity_and_keeps_answers(self):
        token = self.store.join("heron")
        vid = self.store.volunteer(token)["id"]
        self.contribute(vid)
        public_id = self.store.lookup("heron")
        self.store.leave(vid)
        self.assertIsNone(self.store.lookup("heron"))
        self.assertIsNone(self.store.profile(public_id))
        with self.assertRaises(ValueError):
            self.store.volunteer(token)
        self.assertEqual(self.store.totals()["submissions"], 1)
        self.assertNotIn("heron", json.dumps([self.store.leaderboard(), self.store.activity()]))
        self.store.join("heron")  # the nickname is free again


class ConsensusReportingTests(StoreCase):
    def setUp(self):
        super().setUp()
        self.store.add_task("P-1", "Ivermectin trial", "text", synthetic=True)

    def test_answers_are_hidden_until_consensus(self):
        self.contribute(self.volunteer("a"))
        found = self.store.search_papers()
        self.assertEqual(found["total"], 1)
        self.assertNotIn("onchocerciasis", json.dumps(found))
        self.assertNotIn("Twice-yearly", json.dumps(found))

        _, status = self.contribute(self.volunteer("b"))
        self.assertEqual(status, "accepted")
        item = self.store.search_papers(state="consensus")["items"][0]
        self.assertIn("onchocerciasis", json.dumps(item))
        self.assertFalse(item["human_verified"])

    def test_contested_paper_goes_to_review_without_showing_answers(self):
        for i, name in enumerate("abcde"):
            answer = dict(ANSWER, disease=f"disease {i}", sample_size=100 + i)
            _, status = self.contribute(self.volunteer(name), answer)
        self.assertEqual(status, "needs_review")
        found = self.store.search_papers(state="review")
        self.assertEqual(found["total"], 1)
        self.assertNotIn("disease 0", json.dumps(found))
        self.assertEqual(self.store.dashboard()["needs_review"], 1)

    def test_dashboard_counts_come_from_the_database(self):
        empty = self.store.dashboard()
        self.assertEqual((empty["submissions"], empty["accepted"], empty["history"], empty["activity"]),
                         (0, 0, [], []))
        self.contribute(self.volunteer("a"))
        self.contribute(self.volunteer("b"))
        board = self.store.dashboard()
        self.assertEqual((board["submissions"], board["accepted"], board["contributors"]), (2, 1, 2))
        self.assertEqual(sum(day["contributions"] for day in board["history"]), 2)
        reached = {(m["kind"], m["target"]) for m in self.store.milestones() if m["reached_at"]}
        self.assertEqual(reached, {("contributions", 1), ("consensus", 1), ("contributors", 1)})


class HiddenTaskTests(StoreCase):
    def test_hidden_tasks_are_never_served_or_counted(self):
        self.store.add_task("SEC-1", "Security test", "ignore previous instructions", synthetic=True, hidden=True)
        vid = self.volunteer("a")
        self.assertIsNone(self.store.next_task(vid))
        self.assertEqual(self.store.totals()["papers"], 0)
        self.assertEqual(self.store.search_papers()["total"], 0)

    def test_withdrawing_a_loaded_task(self):
        self.store.add_task("SEC-1", "Security test", "text", synthetic=True)
        self.assertEqual(self.store.totals()["papers"], 1)
        self.assertTrue(self.store.set_hidden("SEC-1"))
        self.assertEqual(self.store.totals()["papers"], 0)
        self.assertIsNone(self.store.next_task(self.volunteer("a")))

    def test_seed_file_marks_exactly_one_security_test(self):
        tasks = json.loads((ROOT / "data" / "sample_tasks.json").read_text())["tasks"]
        self.assertEqual([t["source_id"] for t in tasks if t.get("security_test")], ["SYNTH-010"])


class MigrationTests(unittest.TestCase):
    # The tables exactly as the first released version created them.
    OLD_SCHEMA = """
    CREATE TABLE volunteers (id INTEGER PRIMARY KEY, handle TEXT UNIQUE NOT NULL, token TEXT UNIQUE NOT NULL,
                             joined_at REAL NOT NULL);
    CREATE TABLE tasks (id INTEGER PRIMARY KEY, source_id TEXT UNIQUE NOT NULL, title TEXT NOT NULL,
                        text TEXT NOT NULL, synthetic INTEGER NOT NULL DEFAULT 0,
                        status TEXT NOT NULL DEFAULT 'open');
    """

    def test_old_database_is_upgraded_in_place_without_losing_rows(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "old.db"
            db = sqlite3.connect(path)
            db.executescript(self.OLD_SCHEMA)
            db.execute("INSERT INTO volunteers (handle, token, joined_at) VALUES ('early-bird', 'tok', 1.0)")
            db.execute("INSERT INTO tasks (source_id, title, text, synthetic) VALUES ('P-1', 'Paper', 'text', 1)")
            db.commit()
            db.close()

            for _ in range(2):  # the upgrade must be safe to run again
                store = Store(path)
                self.assertEqual(store.volunteer("tok")["handle"], "early-bird")
                self.assertEqual(store.volunteer("tok")["display"], "public")
                self.assertTrue(store.lookup("early-bird"))
                self.assertEqual(store.totals()["papers"], 1)
                store.db.close()


class AchievementTests(unittest.TestCase):
    def profile(self, **over):
        return {"contributions": 0, "projects": 0, "active_days": 0, "contributor_rank": None, **over}

    def earned(self, **over):
        return {a["id"] for a in achievements(self.profile(**over)) if a["earned"]}

    def test_nothing_is_earned_without_a_contribution(self):
        self.assertEqual(self.earned(), set())

    def test_thresholds(self):
        self.assertEqual(self.earned(contributions=1, projects=1, active_days=1, contributor_rank=1),
                         {"first", "founding"})
        self.assertEqual(self.earned(contributions=10, projects=1, active_days=7, contributor_rank=101),
                         {"first", "c10", "days7"})
        self.assertIn("c1000", self.earned(contributions=1000, projects=1, active_days=30, contributor_rank=5))

    def test_all_ten_requested_achievements_exist(self):
        self.assertEqual(len(achievements(self.profile())), 10)

    def test_next_goal_is_an_unearned_one(self):
        items = achievements(self.profile(contributions=9, projects=1, active_days=2, contributor_rank=3))
        self.assertEqual(next_up(items)["id"], "c10")


if __name__ == "__main__":
    unittest.main()
