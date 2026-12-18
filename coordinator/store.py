"""SQLite storage and the agreement rule for the volunteer-extraction coordinator.

The trust model is borrowed from BOINC: no single volunteer is believed. Every
paper goes to several volunteers, and a record is accepted only when a majority
of them independently produce the same value for every structured field.
"""

from __future__ import annotations

import functools
import json
import secrets
import sqlite3
import threading
import time
from collections import Counter
from pathlib import Path

# --- tunables ---------------------------------------------------------------
TARGET_REPLICAS = 3      # volunteers asked per paper to begin with
MAX_REPLICAS = 5         # extra volunteers allowed when the first ones disagree
QUORUM = 2               # minimum identical answers for a field to count
LEASE_SECONDS = 30 * 60  # an unanswered assignment is handed out again after this

# Fields that must agree. key_finding is free text and is carried, not voted on.
AGREED_FIELDS = (
    "disease",
    "study_design",
    "interventions",
    "sample_size",
    "countries",
    "outcome_direction",
)

SCHEMA = """
CREATE TABLE IF NOT EXISTS volunteers (
    id INTEGER PRIMARY KEY,
    handle TEXT UNIQUE NOT NULL,
    token TEXT UNIQUE NOT NULL,
    joined_at REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS tasks (
    id INTEGER PRIMARY KEY,
    source_id TEXT UNIQUE NOT NULL,
    title TEXT NOT NULL,
    text TEXT NOT NULL,
    synthetic INTEGER NOT NULL DEFAULT 0,
    status TEXT NOT NULL DEFAULT 'open'   -- open | accepted | needs_review
);
CREATE TABLE IF NOT EXISTS assignments (
    task_id INTEGER NOT NULL,
    volunteer_id INTEGER NOT NULL,
    assigned_at REAL NOT NULL,
    PRIMARY KEY (task_id, volunteer_id)
);
CREATE TABLE IF NOT EXISTS submissions (
    task_id INTEGER NOT NULL,
    volunteer_id INTEGER NOT NULL,
    fields TEXT NOT NULL,
    created_at REAL NOT NULL,
    PRIMARY KEY (task_id, volunteer_id)
);
CREATE TABLE IF NOT EXISTS consensus (
    task_id INTEGER PRIMARY KEY,
    fields TEXT NOT NULL,
    votes TEXT NOT NULL,
    decided_at REAL NOT NULL
);
"""


def normalise(field: str, value):
    """Reduce a submitted value to a canonical form so trivial differences still agree."""
    if field in ("interventions", "countries"):
        return tuple(sorted({" ".join(str(v).lower().split()) for v in (value or []) if str(v).strip()}))
    if field == "sample_size":
        return None if value is None else int(value)
    return str(value).strip().lower()


def locked(method):
    @functools.wraps(method)
    def wrapper(self, *args, **kwargs):
        with self.lock:
            return method(self, *args, **kwargs)
    return wrapper


class Store:
    def __init__(self, path: str | Path):
        self.db = sqlite3.connect(str(path), check_same_thread=False, isolation_level=None)
        # Tools run on worker threads and share this connection, so every call takes a lock.
        self.lock = threading.RLock()
        self.db.row_factory = sqlite3.Row
        self.db.execute("PRAGMA journal_mode=WAL")
        self.db.executescript(SCHEMA)

    # --- volunteers ---------------------------------------------------------
    @locked
    def join(self, handle: str) -> str:
        handle = " ".join(handle.split())[:40]
        if not handle:
            raise ValueError("Handle cannot be empty.")
        token = secrets.token_urlsafe(24)
        try:
            with self.lock:
                self.db.execute(
                    "INSERT INTO volunteers (handle, token, joined_at) VALUES (?, ?, ?)",
                    (handle, token, time.time()),
                )
        except sqlite3.IntegrityError:
            raise ValueError(f"The handle '{handle}' is taken. Pick another.") from None
        return token

    @locked
    def volunteer(self, token: str) -> sqlite3.Row:
        row = self.db.execute("SELECT * FROM volunteers WHERE token = ?", (token,)).fetchone()
        if row is None:
            raise ValueError("Unknown volunteer token. Call join first.")
        return row

    # --- tasks --------------------------------------------------------------
    @locked
    def add_task(self, source_id: str, title: str, text: str, synthetic: bool = False) -> bool:
        cur = self.db.execute(
            "INSERT OR IGNORE INTO tasks (source_id, title, text, synthetic) VALUES (?, ?, ?, ?)",
            (source_id, title, text, int(synthetic)),
        )
        return cur.rowcount == 1

    @locked
    def next_task(self, volunteer_id: int) -> sqlite3.Row | None:
        """Pick a paper this volunteer has not seen that still needs answers.

        Papers closest to being finished go first, so records complete steadily
        instead of every paper sitting one answer short.
        """
        now = time.time()
        with self.lock:
            return self._next_task(volunteer_id, now)

    def _next_task(self, volunteer_id: int, now: float) -> sqlite3.Row | None:
        self.db.execute("BEGIN IMMEDIATE")
        try:
            row = self.db.execute(
                """
                SELECT t.*,
                  (SELECT COUNT(*) FROM submissions s WHERE s.task_id = t.id) AS done,
                  (SELECT COUNT(*) FROM assignments a WHERE a.task_id = t.id
                     AND a.assigned_at > :cutoff
                     AND NOT EXISTS (SELECT 1 FROM submissions s
                                     WHERE s.task_id = a.task_id AND s.volunteer_id = a.volunteer_id)
                  ) AS pending
                FROM tasks t
                WHERE t.status = 'open'
                  AND NOT EXISTS (SELECT 1 FROM assignments a
                                  WHERE a.task_id = t.id AND a.volunteer_id = :vid)
                  AND done + pending < CASE WHEN done < :target THEN :target ELSE :max END
                ORDER BY done DESC, t.id
                LIMIT 1
                """,
                {"cutoff": now - LEASE_SECONDS, "vid": volunteer_id,
                 "target": TARGET_REPLICAS, "max": MAX_REPLICAS},
            ).fetchone()
            if row is not None:
                self.db.execute(
                    "INSERT INTO assignments (task_id, volunteer_id, assigned_at) VALUES (?, ?, ?)",
                    (row["id"], volunteer_id, now),
                )
            self.db.execute("COMMIT")
        except Exception:
            self.db.execute("ROLLBACK")
            raise
        return row

    @locked
    def submit(self, volunteer_id: int, task_id: int, fields: dict) -> str:
        """Record one volunteer's answer and re-evaluate agreement. Returns the task status."""
        with self.lock:
            return self._submit(volunteer_id, task_id, fields)

    def _submit(self, volunteer_id: int, task_id: int, fields: dict) -> str:
        self.db.execute("BEGIN IMMEDIATE")
        try:
            assigned = self.db.execute(
                "SELECT 1 FROM assignments WHERE task_id = ? AND volunteer_id = ?",
                (task_id, volunteer_id),
            ).fetchone()
            if assigned is None:
                raise ValueError("That task was not assigned to you. Call get_task first.")
            try:
                self.db.execute(
                    "INSERT INTO submissions (task_id, volunteer_id, fields, created_at) VALUES (?, ?, ?, ?)",
                    (task_id, volunteer_id, json.dumps(fields), time.time()),
                )
            except sqlite3.IntegrityError:
                raise ValueError("You already submitted a result for that task.") from None
            status = self._evaluate(task_id)
            self.db.execute("COMMIT")
        except Exception:
            self.db.execute("ROLLBACK")
            raise
        return status

    def _evaluate(self, task_id: int) -> str:
        task = self.db.execute("SELECT status FROM tasks WHERE id = ?", (task_id,)).fetchone()
        if task["status"] != "open":
            return task["status"]  # a late answer is kept but does not reopen the record
        subs = [json.loads(r["fields"]) for r in self.db.execute(
            "SELECT fields FROM submissions WHERE task_id = ? ORDER BY created_at", (task_id,))]
        n = len(subs)
        winners, votes = {}, {}
        for field in AGREED_FIELDS:
            counts = Counter(normalise(field, s.get(field)) for s in subs)
            value, count = counts.most_common(1)[0]
            votes[field] = f"{count}/{n}"
            if count >= QUORUM and count * 2 > n:
                winners[field] = value
        if len(winners) == len(AGREED_FIELDS):
            # Carry the free-text finding from the first volunteer who matched on everything.
            finding = next(
                (s.get("key_finding", "") for s in subs
                 if all(normalise(f, s.get(f)) == winners[f] for f in AGREED_FIELDS)),
                subs[0].get("key_finding", ""),
            )
            record = {f: (list(v) if isinstance(v, tuple) else v) for f, v in winners.items()}
            record["key_finding"] = finding
            self.db.execute(
                "INSERT INTO consensus (task_id, fields, votes, decided_at) VALUES (?, ?, ?, ?)",
                (task_id, json.dumps(record), json.dumps(votes), time.time()),
            )
            self.db.execute("UPDATE tasks SET status = 'accepted' WHERE id = ?", (task_id,))
            return "accepted"
        if n >= MAX_REPLICAS:
            self.db.execute("UPDATE tasks SET status = 'needs_review' WHERE id = ?", (task_id,))
            return "needs_review"
        return "open"

    # --- reporting ----------------------------------------------------------
    @locked
    def volunteer_stats(self, volunteer_id: int) -> dict:
        submitted = self.db.execute(
            "SELECT COUNT(*) FROM submissions WHERE volunteer_id = ?", (volunteer_id,)).fetchone()[0]
        matched = total = 0
        for row in self.db.execute(
            """SELECT s.fields AS mine, c.fields AS agreed FROM submissions s
               JOIN consensus c ON c.task_id = s.task_id WHERE s.volunteer_id = ?""",
            (volunteer_id,),
        ):
            mine, agreed = json.loads(row["mine"]), json.loads(row["agreed"])
            for f in AGREED_FIELDS:
                total += 1
                matched += normalise(f, mine.get(f)) == normalise(f, agreed.get(f))
        return {
            "papers_submitted": submitted,
            "fields_checked": total,
            "agreement_rate": round(matched / total, 3) if total else None,
        }

    @locked
    def totals(self) -> dict:
        counts = dict(self.db.execute("SELECT status, COUNT(*) FROM tasks GROUP BY status").fetchall())
        return {
            "papers": sum(counts.values()),
            "accepted": counts.get("accepted", 0),
            "open": counts.get("open", 0),
            "needs_review": counts.get("needs_review", 0),
            "volunteers": self.db.execute("SELECT COUNT(*) FROM volunteers").fetchone()[0],
            "submissions": self.db.execute("SELECT COUNT(*) FROM submissions").fetchone()[0],
        }

    @locked
    def accepted_records(self) -> list[dict]:
        out = []
        for row in self.db.execute(
            """SELECT t.source_id, t.title, t.synthetic, c.fields, c.votes FROM consensus c
               JOIN tasks t ON t.id = c.task_id ORDER BY c.decided_at"""):
            rec = json.loads(row["fields"])
            rec.update(source_id=row["source_id"], title=row["title"],
                       synthetic=bool(row["synthetic"]), votes=json.loads(row["votes"]))
            out.append(rec)
        return out

    @locked
    def in_progress(self, limit: int = 50) -> list[dict]:
        """Open papers and how many extractions each has so far. For display only."""
        return [dict(r) for r in self.db.execute(
            """SELECT t.source_id, t.title, t.synthetic, COUNT(s.volunteer_id) AS submissions
               FROM tasks t LEFT JOIN submissions s ON s.task_id = t.id
               WHERE t.status = 'open' GROUP BY t.id
               ORDER BY submissions DESC, t.id LIMIT ?""", (limit,))]

    @locked
    def review_queue(self) -> list[dict]:
        return [dict(r) for r in self.db.execute(
            "SELECT source_id, title FROM tasks WHERE status = 'needs_review' ORDER BY id")]

    @locked
    def leaderboard(self, limit: int = 20) -> list[dict]:
        rows = self.db.execute(
            """SELECT v.id, v.handle, COUNT(s.task_id) AS n FROM volunteers v
               JOIN submissions s ON s.volunteer_id = v.id
               GROUP BY v.id ORDER BY n DESC, v.handle LIMIT ?""", (limit,)).fetchall()
        return [{"handle": r["handle"], **self.volunteer_stats(r["id"])} for r in rows]
