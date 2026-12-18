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
import unicodedata
from collections import Counter
from pathlib import Path

# --- tunables ---------------------------------------------------------------
TARGET_REPLICAS = 3      # volunteers asked per paper to begin with
MAX_REPLICAS = 5         # extra volunteers allowed when the first ones disagree
QUORUM = 2               # minimum identical answers for a field to count
LEASE_SECONDS = 30 * 60  # an unanswered assignment is handed out again after this

DISPLAY_MODES = ("public", "anonymous")
RESERVED_HANDLES = {"anonymous", "anonymous contributor", "spare tokens", "admin", "administrator"}
ANONYMOUS_NAME = "Anonymous contributor"
DAY = 86400


def _day(day_number: int) -> str:
    """UTC calendar date for a whole number of days since 1970."""
    return time.strftime("%Y-%m-%d", time.gmtime(day_number * DAY))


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
        self._migrate()

    def _migrate(self) -> None:
        """Bring an older database up to date. Only ever adds columns and indexes."""
        def add(table: str, column: str, ddl: str) -> None:
            have = {r["name"] for r in self.db.execute(f"PRAGMA table_info({table})")}
            if column not in have:
                self.db.execute(f"ALTER TABLE {table} ADD COLUMN {column} {ddl}")

        with self.lock:
            # Public profile identifier: random, not derived from the handle or the token.
            add("volunteers", "public_id", "TEXT")
            # 'public' shows the handle; 'anonymous' shows "Anonymous contributor" everywhere.
            add("volunteers", "display", "TEXT NOT NULL DEFAULT 'public'")
            # Set when a volunteer leaves; their handle and token are replaced at that moment.
            add("volunteers", "left_at", "REAL")
            # Hidden papers are never handed out and never counted (security-test fixtures).
            add("tasks", "hidden", "INTEGER NOT NULL DEFAULT 0")
            for row in self.db.execute("SELECT id FROM volunteers WHERE public_id IS NULL").fetchall():
                self.db.execute("UPDATE volunteers SET public_id = ? WHERE id = ?",
                                (secrets.token_urlsafe(9), row["id"]))
            self.db.execute(
                "CREATE UNIQUE INDEX IF NOT EXISTS volunteers_public_id ON volunteers (public_id)")
            self.db.execute(
                "CREATE INDEX IF NOT EXISTS submissions_volunteer ON submissions (volunteer_id, created_at)")
            self.db.execute(
                "CREATE INDEX IF NOT EXISTS submissions_created ON submissions (created_at)")

    # --- volunteers ---------------------------------------------------------
    @locked
    def join(self, handle: str, display: str = "public") -> str:
        handle = " ".join(handle.split())[:40]
        if not handle:
            raise ValueError("Handle cannot be empty.")
        if any(unicodedata.category(ch).startswith("C") for ch in handle):
            raise ValueError("Handle contains characters that cannot be displayed. Use plain text.")
        if handle.lower() in RESERVED_HANDLES or handle.lower().startswith("former-contributor-"):
            raise ValueError(f"The handle '{handle}' is reserved. Pick another.")
        if display not in DISPLAY_MODES:
            raise ValueError("display must be 'public' or 'anonymous'.")
        token = secrets.token_urlsafe(24)
        try:
            # Handles differing only by capitals would be easy to confuse on public pages.
            clash = self.db.execute(
                "SELECT 1 FROM volunteers WHERE lower(handle) = lower(?)", (handle,)).fetchone()
            if clash:
                raise sqlite3.IntegrityError
            self.db.execute(
                "INSERT INTO volunteers (handle, token, joined_at, public_id, display)"
                " VALUES (?, ?, ?, ?, ?)",
                (handle, token, time.time(), secrets.token_urlsafe(9), display),
            )
        except sqlite3.IntegrityError:
            raise ValueError(f"The handle '{handle}' is taken. Pick another.") from None
        return token

    @locked
    def set_display(self, volunteer_id: int, display: str) -> None:
        if display not in DISPLAY_MODES:
            raise ValueError("display must be 'public' or 'anonymous'.")
        self.db.execute("UPDATE volunteers SET display = ? WHERE id = ?", (display, volunteer_id))

    @locked
    def leave(self, volunteer_id: int) -> None:
        """Remove a volunteer's identity: handle and token are replaced and the profile closes.

        Their submitted extractions stay, because accepted records were decided using them,
        but they are no longer linked to any name.
        """
        self.db.execute(
            "UPDATE volunteers SET handle = ?, token = ?, display = 'anonymous', left_at = ? WHERE id = ?",
            ("former-contributor-" + secrets.token_hex(6), "revoked:" + secrets.token_urlsafe(24),
             time.time(), volunteer_id))

    @locked
    def volunteer(self, token: str) -> sqlite3.Row:
        row = self.db.execute("SELECT * FROM volunteers WHERE token = ?", (token,)).fetchone()
        if row is None:
            raise ValueError("Unknown volunteer token. Call join first.")
        return row

    # --- tasks --------------------------------------------------------------
    @locked
    def add_task(self, source_id: str, title: str, text: str, synthetic: bool = False,
                 hidden: bool = False) -> bool:
        cur = self.db.execute(
            "INSERT OR IGNORE INTO tasks (source_id, title, text, synthetic, hidden) VALUES (?, ?, ?, ?, ?)",
            (source_id, title, text, int(synthetic), int(hidden)),
        )
        return cur.rowcount == 1

    @locked
    def set_hidden(self, source_id: str, hidden: bool = True) -> bool:
        """Take a paper out of (or return it to) the volunteer workflow. Nothing is deleted."""
        cur = self.db.execute(
            "UPDATE tasks SET hidden = ? WHERE source_id = ? AND hidden != ?",
            (int(hidden), source_id, int(hidden)))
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
            # A repeated request returns the paper this volunteer already holds and has not
            # answered, so a retry never uses up a second paper.
            held = self.db.execute(
                """SELECT t.* FROM assignments a JOIN tasks t ON t.id = a.task_id
                   WHERE a.volunteer_id = ? AND a.assigned_at > ? AND t.status = 'open' AND t.hidden = 0
                     AND NOT EXISTS (SELECT 1 FROM submissions s
                                     WHERE s.task_id = a.task_id AND s.volunteer_id = a.volunteer_id)
                   ORDER BY a.assigned_at LIMIT 1""",
                (volunteer_id, now - LEASE_SECONDS)).fetchone()
            if held is not None:
                self.db.execute("COMMIT")
                return held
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
                WHERE t.status = 'open' AND t.hidden = 0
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
    def available_for(self, volunteer_id: int | None = None, now: float | None = None) -> int:
        """How many papers this volunteer could be handed right now (read-only).

        With no volunteer, the number open to someone who has not joined yet. The figure
        can change at any moment as other volunteers take and finish papers.
        """
        now = now or time.time()
        return self.db.execute(
            """
            SELECT COUNT(*) FROM (
              SELECT t.id,
                (SELECT COUNT(*) FROM submissions s WHERE s.task_id = t.id) AS done,
                (SELECT COUNT(*) FROM assignments a WHERE a.task_id = t.id
                   AND a.assigned_at > :cutoff AND (:vid IS NULL OR a.volunteer_id != :vid)
                   AND NOT EXISTS (SELECT 1 FROM submissions s
                                   WHERE s.task_id = a.task_id AND s.volunteer_id = a.volunteer_id)
                ) AS pending
              FROM tasks t
              WHERE t.status = 'open' AND t.hidden = 0
                AND (:vid IS NULL OR NOT EXISTS (
                      SELECT 1 FROM assignments a WHERE a.task_id = t.id AND a.volunteer_id = :vid
                        AND (a.assigned_at <= :cutoff OR EXISTS (
                              SELECT 1 FROM submissions s
                              WHERE s.task_id = a.task_id AND s.volunteer_id = a.volunteer_id))))
            ) WHERE done + pending < CASE WHEN done < :target THEN :target ELSE :max END
            """,
            {"cutoff": now - LEASE_SECONDS, "vid": volunteer_id,
             "target": TARGET_REPLICAS, "max": MAX_REPLICAS}).fetchone()[0]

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
        counts = dict(self.db.execute(
            "SELECT status, COUNT(*) FROM tasks WHERE hidden = 0 GROUP BY status").fetchall())
        return {
            "papers": sum(counts.values()),
            "accepted": counts.get("accepted", 0),
            "open": counts.get("open", 0),
            "needs_review": counts.get("needs_review", 0),
            "volunteers": self.db.execute(
                "SELECT COUNT(*) FROM volunteers WHERE left_at IS NULL").fetchone()[0],
            "submissions": self.db.execute(
                "SELECT COUNT(*) FROM submissions s JOIN tasks t ON t.id = s.task_id"
                " WHERE t.hidden = 0").fetchone()[0],
        }

    @locked
    def accepted_records(self) -> list[dict]:
        out = []
        for row in self.db.execute(
            """SELECT t.source_id, t.title, t.synthetic, c.fields, c.votes FROM consensus c
               JOIN tasks t ON t.id = c.task_id WHERE t.hidden = 0 ORDER BY c.decided_at"""):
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
               WHERE t.status = 'open' AND t.hidden = 0 GROUP BY t.id
               ORDER BY submissions DESC, t.id LIMIT ?""", (limit,))]

    @locked
    def review_queue(self) -> list[dict]:
        return [dict(r) for r in self.db.execute(
            "SELECT source_id, title FROM tasks WHERE status = 'needs_review' AND hidden = 0 ORDER BY id")]

    # --- public site: everything below only reads ------------------------------
    @staticmethod
    def _public(v) -> dict:
        """How a volunteer may be shown publicly. Anonymous volunteers get no name and no link."""
        if v["display"] == "public" and v["left_at"] is None:
            return {"name": v["handle"], "profile": v["public_id"]}
        return {"name": ANONYMOUS_NAME, "profile": None}

    @locked
    def history(self, now: float | None = None, days: int = 90) -> list[dict]:
        """Contributions per UTC day, from the first contribution (at most `days` back) to today."""
        today = int((now or time.time()) // DAY)
        counts = dict(self.db.execute(
            """SELECT CAST(s.created_at / 86400 AS INTEGER) AS d, COUNT(*) FROM submissions s
               JOIN tasks t ON t.id = s.task_id WHERE t.hidden = 0 GROUP BY d""").fetchall())
        if not counts:
            return []
        start = max(min(counts), today - days + 1)
        return [{"date": _day(d), "contributions": counts.get(d, 0)} for d in range(start, today + 1)]

    @locked
    def activity(self, limit: int = 12) -> list[dict]:
        """The most recent real events. Never includes anyone's answers."""
        events = []
        for r in self.db.execute(
            """SELECT s.created_at AS at, t.title, v.handle, v.public_id, v.display, v.left_at
               FROM submissions s JOIN tasks t ON t.id = s.task_id
               JOIN volunteers v ON v.id = s.volunteer_id
               WHERE t.hidden = 0 ORDER BY s.created_at DESC LIMIT ?""", (limit,)):
            events.append({"type": "contribution", "at": r["at"], "paper": r["title"], **self._public(r)})
        for r in self.db.execute(
            """SELECT c.decided_at AS at, t.title FROM consensus c JOIN tasks t ON t.id = c.task_id
               WHERE t.hidden = 0 ORDER BY c.decided_at DESC LIMIT ?""", (limit,)):
            events.append({"type": "consensus", "at": r["at"], "paper": r["title"]})
        for r in self.db.execute(
            """SELECT t.title, (SELECT MAX(created_at) FROM submissions s WHERE s.task_id = t.id) AS at
               FROM tasks t WHERE t.status = 'needs_review' AND t.hidden = 0
               ORDER BY at DESC LIMIT ?""", (limit,)):
            if r["at"] is not None:
                events.append({"type": "review", "at": r["at"], "paper": r["title"]})
        for r in self.db.execute(
            """SELECT joined_at AS at, handle, public_id, display, left_at FROM volunteers
               WHERE left_at IS NULL ORDER BY joined_at DESC LIMIT ?""", (limit,)):
            events.append({"type": "joined", "at": r["at"], **self._public(r)})
        events.sort(key=lambda e: e["at"], reverse=True)
        return events[:limit]

    @locked
    def dashboard(self, now: float | None = None) -> dict:
        now = now or time.time()
        t = self.totals()
        q = ("SELECT COUNT(DISTINCT s.{col}) FROM submissions s JOIN tasks t ON t.id = s.task_id"
             " WHERE t.hidden = 0 AND s.created_at > ?")
        flags = self.db.execute(
            "SELECT COUNT(*) AS n, COALESCE(SUM(synthetic), 0) AS fictional FROM tasks WHERE hidden = 0"
        ).fetchone()
        return {
            **t,
            "processed": self.db.execute(q.format(col="task_id"), (0,)).fetchone()[0],
            "contributors": self.db.execute(q.format(col="volunteer_id"), (0,)).fetchone()[0],
            "active_30d": self.db.execute(q.format(col="volunteer_id"), (now - 30 * DAY,)).fetchone()[0],
            "completion": round(100 * t["accepted"] / t["papers"], 1) if t["papers"] else 0,
            "fictional_papers": flags["fictional"],
            "available_now": self.available_for(None, now),
            "history": self.history(now),
            "activity": self.activity(),
            "updated_at": now,
        }

    @locked
    def search_papers(self, q: str = "", disease: str = "", design: str = "", state: str = "",
                      sort: str = "recent", offset: int = 0, limit: int = 12) -> dict:
        """Papers for the public explorer.

        Extracted fields are included only for accepted papers. While a paper is open or
        contested, only the number of contributions is shown, so nobody can read another
        volunteer's answers before submitting their own.
        """
        items = []
        for r in self.db.execute(
            """SELECT t.id, t.source_id, t.title, t.text, t.synthetic, t.status,
                      c.fields, c.votes, c.decided_at,
                      (SELECT COUNT(*) FROM submissions s WHERE s.task_id = t.id) AS n,
                      (SELECT MAX(created_at) FROM submissions s WHERE s.task_id = t.id) AS last
               FROM tasks t LEFT JOIN consensus c ON c.task_id = t.id
               WHERE t.hidden = 0 ORDER BY t.id"""):
            accepted = r["status"] == "accepted" and r["fields"]
            items.append({
                "order": r["id"],
                "source_id": r["source_id"],
                "title": r["title"],
                "summary": r["text"],
                "fictional": bool(r["synthetic"]),
                "state": {"accepted": "consensus", "needs_review": "review"}.get(
                    r["status"], "in_progress" if r["n"] else "awaiting"),
                "contributions": r["n"],
                "last_activity": r["decided_at"] or r["last"],
                "fields": json.loads(r["fields"]) if accepted else None,
                "votes": json.loads(r["votes"]) if accepted else None,
                # No reviewer tooling exists yet, so nothing is ever marked verified.
                "human_verified": False,
            })
        facets = {
            "disease": sorted({i["fields"]["disease"] for i in items if i["fields"]}),
            "design": sorted({i["fields"]["study_design"] for i in items if i["fields"]}),
        }
        needle = " ".join(q.lower().split())
        if needle:
            items = [i for i in items if needle in i["title"].lower()
                     or needle in i["source_id"].lower() or needle in i["summary"].lower()]
        if disease:
            items = [i for i in items if i["fields"] and i["fields"].get("disease") == disease]
        if design:
            items = [i for i in items if i["fields"] and i["fields"].get("study_design") == design]
        if state:
            items = [i for i in items if i["state"] == state]
        if sort == "contributions":
            items.sort(key=lambda i: (-i["contributions"], i["order"]))
        elif sort == "status":
            rank = {"review": 0, "in_progress": 1, "awaiting": 2, "consensus": 3}
            items.sort(key=lambda i: (rank[i["state"]], i["order"]))
        elif sort == "title":
            items.sort(key=lambda i: i["title"].lower())
        else:  # most recent activity first; papers nobody has touched keep their loading order
            items.sort(key=lambda i: (-(i["last_activity"] or 0), i["order"]))
        offset = max(0, offset)
        limit = max(1, min(limit, 50))
        return {
            "total": len(items),
            "offset": offset,
            "items": items[offset:offset + limit],
            "facets": facets,
            "rule": {"quorum": QUORUM, "target": TARGET_REPLICAS, "max": MAX_REPLICAS},
        }

    @locked
    def lookup(self, handle: str) -> str | None:
        """Public profile id for a handle, so someone can check that their contribution arrived."""
        row = self.db.execute(
            "SELECT public_id FROM volunteers WHERE lower(handle) = lower(?) AND left_at IS NULL",
            (" ".join(handle.split()),)).fetchone()
        return row["public_id"] if row else None

    @locked
    def profile(self, public_id: str, now: float | None = None) -> dict | None:
        v = self.db.execute(
            "SELECT * FROM volunteers WHERE public_id = ? AND left_at IS NULL", (public_id,)).fetchone()
        if v is None:
            return None
        subs = self.db.execute(
            """SELECT s.created_at, t.title, t.source_id, t.status, t.synthetic FROM submissions s
               JOIN tasks t ON t.id = s.task_id
               WHERE s.volunteer_id = ? AND t.hidden = 0 ORDER BY s.created_at DESC""",
            (v["id"],)).fetchall()
        by_status = Counter(r["status"] for r in subs)
        days = Counter(int(r["created_at"] // DAY) for r in subs)
        today = int((now or time.time()) // DAY)
        rank = None
        if subs:
            first = subs[-1]["created_at"]
            rank = 1 + self.db.execute(
                """SELECT COUNT(*) FROM (SELECT MIN(created_at) AS m FROM submissions
                   GROUP BY volunteer_id) WHERE m < ?""", (first,)).fetchone()[0]
        stats = self.volunteer_stats(v["id"])
        public = v["display"] == "public"
        return {
            "id": v["public_id"],
            "name": v["handle"] if public else ANONYMOUS_NAME,
            "anonymous": not public,
            "joined_at": v["joined_at"],
            "contributions": len(subs),
            "last_contribution_at": subs[0]["created_at"] if subs else None,
            "available": self.available_for(v["id"], now),
            "consensus": by_status.get("accepted", 0),
            "awaiting": by_status.get("open", 0),
            "in_review": by_status.get("needs_review", 0),
            "projects": 1 if subs else 0,
            "active_days": len(days),
            "contributor_rank": rank,
            "all_fictional": bool(subs) and all(r["synthetic"] for r in subs),
            "agreement_rate": stats["agreement_rate"],
            "fields_checked": stats["fields_checked"],
            "calendar": {_day(d): n for d, n in sorted(days.items()) if d > today - 371},
            "history": [{"at": r["created_at"], "paper": r["title"], "source_id": r["source_id"],
                         "state": {"accepted": "consensus", "needs_review": "review"}.get(
                             r["status"], "in_progress"),
                         "fictional": bool(r["synthetic"])} for r in subs[:50]],
        }

    @locked
    def leaderboard(self, period: str = "all", limit: int = 20, now: float | None = None) -> list[dict]:
        """Contributors by number of contributions. Agreement is deliberately not ranked.

        Anonymous contributors are left out altogether, as the setup guide promises.
        """
        now = now or time.time()
        since = {"week": now - 7 * DAY, "month": now - 30 * DAY}.get(period, 0)
        rows = self.db.execute(
            """SELECT v.handle, v.public_id, v.display, v.left_at, COUNT(*) AS n
               FROM submissions s JOIN volunteers v ON v.id = s.volunteer_id
               JOIN tasks t ON t.id = s.task_id
               WHERE t.hidden = 0 AND v.left_at IS NULL AND v.display = 'public' AND s.created_at > ?
               GROUP BY v.id ORDER BY n DESC, MIN(s.created_at) LIMIT ?""", (since, limit)).fetchall()
        return [{**self._public(r), "contributions": r["n"]} for r in rows]

    @locked
    def milestones(self) -> list[dict]:
        """Community-wide milestones, each with the moment it was actually reached (or None)."""
        series = {
            "contributions": ([1, 10, 100, 1000, 10000],
                              """SELECT s.created_at FROM submissions s JOIN tasks t ON t.id = s.task_id
                                 WHERE t.hidden = 0 ORDER BY s.created_at"""),
            "consensus": ([1, 10, 100, 1000],
                          """SELECT c.decided_at FROM consensus c JOIN tasks t ON t.id = c.task_id
                             WHERE t.hidden = 0 ORDER BY c.decided_at"""),
            "contributors": ([1, 10, 100, 1000],
                             """SELECT MIN(s.created_at) AS m FROM submissions s
                                JOIN tasks t ON t.id = s.task_id WHERE t.hidden = 0
                                GROUP BY s.volunteer_id ORDER BY m"""),
        }
        out = []
        for kind, (targets, sql) in series.items():
            current = self.db.execute(f"SELECT COUNT(*) FROM ({sql})").fetchone()[0]
            for target in targets:
                row = self.db.execute(f"{sql} LIMIT 1 OFFSET ?", (target - 1,)).fetchone()
                out.append({"kind": kind, "target": target, "current": min(current, target),
                            "reached_at": row[0] if row else None})
                if row is None:
                    break  # show only the next unreached milestone of each kind
        return out
