"""The project registry: proposed and running research missions, their work and its checking.

Everything here lives in the same database as the pilot, in its own tables. Nothing in this
module changes how the pilot's papers are assigned or agreed (see store.py for that).

Discovery only ever creates records in the "discovered" state. A record becomes public or
active only through an administrator's recorded decision.
"""

from __future__ import annotations

import json
import re
import secrets
import time
from collections import Counter
from urllib.parse import urlsplit, urlunsplit, parse_qsl, urlencode

from . import verify
from .store import LEASE_SECONDS, Store

CATEGORIES = {
    "neglected_diseases": "Neglected diseases",
    "food_and_hunger": "Food and hunger",
    "clean_water": "Clean water and sanitation",
    "cancer": "Cancer research",
    "health": "Health",
    "climate_and_environment": "Climate and environment",
    "other": "Other public-interest work",
}
SOURCE_KINDS = {
    "challenge": "Public humanitarian data-science challenge",
    "published_research": "Published research with accessible code or data",
    "evidence_synthesis": "Evidence-gap map or systematic review",
    "issue_tracker": "Public issue tracker for research software",
    "manual": "Submitted by hand",
    "suggestion": "Suggested by a visitor",
}
TRACKS = {
    "read_and_check": "Read and check",
    "code_and_test": "Code and test",
}
CAPABILITIES = {
    "read_documents": "Read a supplied document of a few pages",
    "structured_output": "Return answers in a fixed set of fields",
    "quote_passages": "Quote the exact passage that supports each answer",
    "long_documents": "Read a long document (a full paper or report)",
    "code_execution": "Run code in an isolated environment",
    "internet_access": "Fetch material from the internet",
}
# Capabilities the server can hand work to today. Code execution is not among them.
SUPPORTED_CAPABILITIES = {"read_documents", "structured_output", "quote_passages", "long_documents"}

STATUSES = {
    "discovered": "Discovered",
    "needs_clarification": "Needs clarification",
    "ready_for_trial": "Ready for trial",
    "trial_completed": "Trial completed",
    "approved": "Approved",
    "active": "Active",
    "paused": "Paused",
    "completed": "Completed",
    "archived": "Archived",
    "rejected": "Rejected",
}
TRANSITIONS = {
    "discovered": {"needs_clarification", "ready_for_trial", "rejected", "archived"},
    "needs_clarification": {"ready_for_trial", "rejected", "archived"},
    "ready_for_trial": {"needs_clarification", "rejected", "archived"},      # trial_completed only by finishing a trial
    "trial_completed": {"approved", "needs_clarification", "ready_for_trial", "rejected", "archived"},
    "approved": {"active", "needs_clarification", "archived"},
    "active": {"paused", "completed", "archived"},
    "paused": {"active", "completed", "archived"},
    "completed": {"archived"},
    "rejected": {"discovered", "archived"},
    "archived": set(),
}
# Shown on the public site without a separate decision, because volunteers work on them.
ALWAYS_PUBLIC = {"active", "paused", "completed"}
PROPOSED = {"discovered", "needs_clarification", "ready_for_trial", "trial_completed", "approved"}

RESULT_STATUSES = ("submitted", "mechanically_checked", "failed_checks", "independently_reviewed", "accepted")
TRIAL_LIMITS = {"max_items": (1, 25), "max_results": (1, 100), "minutes": (5, 24 * 60)}

TEXT_FIELDS = ("title", "category", "source_kind", "source_url", "source_org", "source_objective", "question",
               "intended_users", "access_conditions", "track", "output_format", "limitations",
               "workload_estimate", "workload_basis", "challenge", "relevance", "relationship", "practice_note")
JSON_FIELDS = ("inputs", "capabilities", "verification", "output_schema", "proposal", "acceptance", "flags")
DEFAULT_ACCEPTANCE = {"replicas": 2, "quorum": 2, "max_replicas": 4}

SCHEMA = """
CREATE TABLE IF NOT EXISTS sources (
    key TEXT PRIMARY KEY, name TEXT NOT NULL, kind TEXT NOT NULL, url TEXT NOT NULL,
    last_attempt_at REAL, last_success_at REAL, last_error TEXT, last_count INTEGER
);
CREATE TABLE IF NOT EXISTS projects (
    id INTEGER PRIMARY KEY, slug TEXT UNIQUE NOT NULL,
    source_key TEXT, source_ident TEXT, norm_url TEXT,
    title TEXT NOT NULL, category TEXT NOT NULL DEFAULT 'other', source_kind TEXT NOT NULL DEFAULT 'manual',
    source_url TEXT NOT NULL DEFAULT '', source_org TEXT NOT NULL DEFAULT '', source_objective TEXT NOT NULL DEFAULT '',
    question TEXT NOT NULL DEFAULT '', intended_users TEXT NOT NULL DEFAULT '',
    inputs TEXT NOT NULL DEFAULT '[]', access_conditions TEXT NOT NULL DEFAULT '',
    capabilities TEXT NOT NULL DEFAULT '[]', track TEXT NOT NULL DEFAULT 'read_and_check',
    output_format TEXT NOT NULL DEFAULT '', output_schema TEXT NOT NULL DEFAULT '[]',
    verification TEXT NOT NULL DEFAULT '[]', acceptance TEXT NOT NULL DEFAULT '{}',
    limitations TEXT NOT NULL DEFAULT '', workload_estimate TEXT NOT NULL DEFAULT '', workload_basis TEXT NOT NULL DEFAULT '',
    challenge TEXT NOT NULL DEFAULT '', relevance TEXT NOT NULL DEFAULT '', relationship TEXT NOT NULL DEFAULT '',
    practice INTEGER NOT NULL DEFAULT 0, practice_note TEXT NOT NULL DEFAULT '',
    proposal TEXT NOT NULL DEFAULT '{}', flags TEXT NOT NULL DEFAULT '[]',
    status TEXT NOT NULL DEFAULT 'discovered', public INTEGER NOT NULL DEFAULT 0,
    discovered_at REAL NOT NULL, source_checked_at REAL, source_check_ok INTEGER, source_check_note TEXT,
    updated_at REAL NOT NULL
);
CREATE UNIQUE INDEX IF NOT EXISTS projects_source ON projects(source_key, source_ident)
    WHERE source_key IS NOT NULL AND source_ident IS NOT NULL;
CREATE INDEX IF NOT EXISTS projects_url ON projects(norm_url);
CREATE TABLE IF NOT EXISTS project_history (
    id INTEGER PRIMARY KEY, project_id INTEGER NOT NULL, at REAL NOT NULL, actor TEXT NOT NULL,
    action TEXT NOT NULL, from_status TEXT, to_status TEXT, note TEXT NOT NULL DEFAULT ''
);
CREATE TABLE IF NOT EXISTS mission_items (
    id INTEGER PRIMARY KEY, project_id INTEGER NOT NULL, ident TEXT NOT NULL, title TEXT NOT NULL,
    text TEXT NOT NULL, source_url TEXT NOT NULL DEFAULT '', locator TEXT NOT NULL DEFAULT '',
    reference TEXT, status TEXT NOT NULL DEFAULT 'open', outcome TEXT, criteria TEXT, decided_at REAL,
    UNIQUE (project_id, ident)
);
CREATE TABLE IF NOT EXISTS trials (
    id INTEGER PRIMARY KEY, project_id INTEGER NOT NULL, code TEXT UNIQUE NOT NULL, actor TEXT NOT NULL,
    started_at REAL NOT NULL, expires_at REAL NOT NULL, finished_at REAL,
    limits TEXT NOT NULL, item_ids TEXT NOT NULL, summary TEXT, notes TEXT NOT NULL DEFAULT ''
);
CREATE TABLE IF NOT EXISTS mission_assignments (
    item_id INTEGER NOT NULL, volunteer_id INTEGER NOT NULL, trial_id INTEGER NOT NULL DEFAULT 0,
    assigned_at REAL NOT NULL, PRIMARY KEY (item_id, volunteer_id, trial_id)
);
CREATE TABLE IF NOT EXISTS mission_results (
    id INTEGER PRIMARY KEY, item_id INTEGER NOT NULL, project_id INTEGER NOT NULL,
    volunteer_id INTEGER NOT NULL, trial_id INTEGER NOT NULL DEFAULT 0,
    fields TEXT NOT NULL, passages TEXT NOT NULL, notes TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL DEFAULT 'submitted', checks TEXT, assigned_at REAL, created_at REAL NOT NULL,
    UNIQUE (item_id, volunteer_id, trial_id)
);
CREATE TABLE IF NOT EXISTS mission_audit (
    id INTEGER PRIMARY KEY, at REAL NOT NULL, project_id INTEGER NOT NULL, item_id INTEGER, result_id INTEGER,
    trial_id INTEGER NOT NULL DEFAULT 0, actor TEXT NOT NULL, event TEXT NOT NULL, detail TEXT NOT NULL DEFAULT '{}'
);
CREATE TABLE IF NOT EXISTS suggestions (
    id INTEGER PRIMARY KEY, at REAL NOT NULL, source_url TEXT NOT NULL, task TEXT NOT NULL,
    inputs TEXT NOT NULL, benefit TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'new', project_id INTEGER
);
"""

_TRACKING = re.compile(r"^(utm_|fbclid$|gclid$|ref$|source$)")


def normalise_url(url: str) -> str:
    """One form per address, so the same page found twice is recognised as the same record."""
    parts = urlsplit((url or "").strip())
    if not parts.netloc:
        return ""
    host = parts.netloc.lower()
    host = host[4:] if host.startswith("www.") else host
    query = urlencode(sorted((k, v) for k, v in parse_qsl(parts.query) if not _TRACKING.match(k.lower())))
    return urlunsplit(("https", host, parts.path.rstrip("/") or "/", query, ""))


def slugify(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")[:60] or "project"


class RegistryError(ValueError):
    """A refusal with a reason that is safe to show to an administrator or an assistant."""


class Registry:
    def __init__(self, store: Store):
        self.store, self.db, self.lock = store, store.db, store.lock
        with self.lock:
            self.db.executescript(SCHEMA)   # new tables only; existing tables are not touched

    # --- helpers ---------------------------------------------------------------
    def _project(self, row) -> dict | None:
        if row is None:
            return None
        p = dict(row)
        for key in JSON_FIELDS:
            p[key] = json.loads(p[key] or "null") or ([] if key not in ("proposal", "acceptance") else {})
        p["acceptance"] = {**DEFAULT_ACCEPTANCE, **p["acceptance"]}
        p["practice"], p["public"] = bool(p["practice"]), bool(p["public"])
        p["visible"] = p["public"] or p["status"] in ALWAYS_PUBLIC
        p["stage"] = ("practice" if p["practice"] else "proposed" if p["status"] in PROPOSED else
                      "completed" if p["status"] == "completed" else "active" if p["status"] in ("active", "paused") else "closed")
        return p

    def _log(self, project_id: int, actor: str, action: str, note: str = "", before: str | None = None, after: str | None = None):
        self.db.execute(
            "INSERT INTO project_history (project_id, at, actor, action, from_status, to_status, note) VALUES (?,?,?,?,?,?,?)",
            (project_id, time.time(), actor, action, before, after, note[:2000]))

    def _audit(self, project_id: int, actor: str, event: str, detail: dict, item_id=None, result_id=None, trial_id=0):
        self.db.execute(
            "INSERT INTO mission_audit (at, project_id, item_id, result_id, trial_id, actor, event, detail) VALUES (?,?,?,?,?,?,?,?)",
            (time.time(), project_id, item_id, result_id, trial_id, actor, event, json.dumps(detail)))

    # --- sources ---------------------------------------------------------------
    def record_source(self, key: str, name: str, kind: str, url: str, *, ok: bool, count: int = 0, error: str = "") -> None:
        now = time.time()
        with self.lock:
            self.db.execute("INSERT OR IGNORE INTO sources (key, name, kind, url) VALUES (?,?,?,?)", (key, name, kind, url))
            if ok:
                self.db.execute("UPDATE sources SET name=?, kind=?, url=?, last_attempt_at=?, last_success_at=?, last_error=NULL, last_count=? WHERE key=?",
                                (name, kind, url, now, now, count, key))
            else:
                self.db.execute("UPDATE sources SET name=?, kind=?, url=?, last_attempt_at=?, last_error=? WHERE key=?",
                                (name, kind, url, now, error[:500], key))
            self.db.commit()

    def sources(self) -> list[dict]:
        with self.lock:
            return [dict(r) for r in self.db.execute("SELECT * FROM sources ORDER BY name")]

    # --- projects ----------------------------------------------------------------
    def upsert_candidate(self, c: dict, actor: str = "discovery") -> tuple[int, bool]:
        """Record something a source lists. Returns (project id, whether it is new).

        A record already known, by source identifier or by address, is only marked as seen
        again. Its text and status are never overwritten, because an administrator may have
        edited them.
        """
        now, norm = time.time(), normalise_url(c.get("source_url", ""))
        with self.lock:
            row = None
            if c.get("source_key") and c.get("source_ident"):
                row = self.db.execute("SELECT id FROM projects WHERE source_key=? AND source_ident=?",
                                      (c["source_key"], str(c["source_ident"]))).fetchone()
            if row is None and norm:
                row = self.db.execute("SELECT id FROM projects WHERE norm_url=?", (norm,)).fetchone()
            if row is not None:
                self.db.execute("UPDATE projects SET source_checked_at=?, source_check_ok=1, source_check_note=NULL WHERE id=?", (now, row["id"]))
                self.db.commit()
                return row["id"], False
            slug = base = slugify(c.get("slug") or c["title"])
            n = 2
            while self.db.execute("SELECT 1 FROM projects WHERE slug=?", (slug,)).fetchone():
                slug, n = f"{base}-{n}", n + 1
            values = {k: str(c.get(k, "") or "") for k in TEXT_FIELDS}
            values["category"] = values["category"] if values["category"] in CATEGORIES else "other"
            values["source_kind"] = values["source_kind"] if values["source_kind"] in SOURCE_KINDS else "manual"
            values["track"] = values["track"] if values["track"] in TRACKS else "read_and_check"
            values.update({k: json.dumps(c.get(k) or ([] if k not in ("proposal", "acceptance") else {})) for k in JSON_FIELDS})
            status = c.get("status", "discovered")
            checked = c.get("source_checked_at")
            cur = self.db.execute(
                f"""INSERT INTO projects (slug, source_key, source_ident, norm_url, status, public, practice,
                        discovered_at, source_checked_at, source_check_ok, source_check_note, updated_at, {", ".join(values)})
                    VALUES (?,?,?,?,?,?,?,?,?,?,?,?, {", ".join("?" * len(values))})""",
                (slug, c.get("source_key"), str(c["source_ident"]) if c.get("source_ident") else None, norm,
                 status if status in STATUSES else "discovered", int(bool(c.get("public"))), int(bool(c.get("practice"))),
                 c.get("discovered_at") or now, checked, None if checked is None else int(c.get("source_check_ok", True)),
                 c.get("source_check_note"), now, *values.values()))
            self._log(cur.lastrowid, actor, "recorded", c.get("history_note", "Recorded from " + (c.get("source_key") or "manual entry") + "."),
                      None, status if status in STATUSES else "discovered")
            for h in c.get("history", []):
                self._log(cur.lastrowid, h.get("actor", actor), h.get("action", "note"), h.get("note", ""), h.get("from"), h.get("to"))
            self.db.commit()
            return cur.lastrowid, True

    def mark_source_check(self, project_id: int, ok: bool, note: str = "") -> None:
        with self.lock:
            self.db.execute("UPDATE projects SET source_checked_at=?, source_check_ok=?, source_check_note=? WHERE id=?",
                            (time.time(), int(ok), note[:300] or None, project_id))
            self.db.commit()

    def project(self, ident) -> dict | None:
        with self.lock:
            col = "id" if isinstance(ident, int) else "slug"
            return self._project(self.db.execute(f"SELECT * FROM projects WHERE {col}=?", (ident,)).fetchone())

    def projects(self, *, public_only: bool = False, status: str = "") -> list[dict]:
        with self.lock:
            rows = [self._project(r) for r in self.db.execute("SELECT * FROM projects ORDER BY updated_at DESC")]
        return [p for p in rows if (not public_only or p["visible"]) and (not status or p["status"] == status)]

    def history(self, project_id: int) -> list[dict]:
        with self.lock:
            return [dict(r) for r in self.db.execute("SELECT * FROM project_history WHERE project_id=? ORDER BY at, id", (project_id,))]

    def edit(self, project_id: int, changes: dict, actor: str, note: str = "") -> None:
        """An administrator's edit of the scope. Every edit is written to the review history."""
        sets, values, changed = [], [], []
        current = self.project(project_id)
        if current is None:
            raise RegistryError("No such project.")
        for key, value in changes.items():
            if key in TEXT_FIELDS:
                value = str(value).strip()
                if key == "category" and value not in CATEGORIES or key == "track" and value not in TRACKS \
                        or key == "source_kind" and value not in SOURCE_KINDS:
                    raise RegistryError(f"Unknown {key}.")
            elif key in JSON_FIELDS:
                if key == "capabilities" and not set(value) <= set(CAPABILITIES):
                    raise RegistryError("Unknown capability.")
                if key == "verification" and not set(value) <= set(verify.METHODS):
                    raise RegistryError("Unknown verification method.")
                if key == "output_schema":
                    self._check_schema(value)
            elif key in ("public", "practice"):
                value = bool(value)
            else:
                continue
            if current[key] != value:
                changed.append(key)
                sets.append(f"{key}=?")
                values.append(json.dumps(value) if key in JSON_FIELDS else int(value) if isinstance(value, bool) else value)
        if not changed:
            return
        with self.lock:
            if "source_url" in changed:
                sets.append("norm_url=?")
                values.append(normalise_url(changes["source_url"]))
            self.db.execute(f"UPDATE projects SET {', '.join(sets)}, updated_at=? WHERE id=?", (*values, time.time(), project_id))
            self._log(project_id, actor, "edited", (note + " " if note else "") + "Changed: " + ", ".join(changed) + ".")
            self.db.commit()

    @staticmethod
    def _check_schema(schema) -> None:
        if not isinstance(schema, list):
            raise RegistryError("The field list must be a list.")
        seen = set()
        for f in schema:
            if not isinstance(f, dict) or not re.fullmatch(r"[a-z][a-z0-9_]{0,39}", str(f.get("name", ""))):
                raise RegistryError("Each field needs a short lower-case name.")
            if f["name"] in seen:
                raise RegistryError(f"Field {f['name']} is listed twice.")
            seen.add(f["name"])
            if f.get("type") not in verify.FIELD_TYPES:
                raise RegistryError(f"Field {f['name']}: unknown type.")
            if f["type"] == "option" and not f.get("options"):
                raise RegistryError(f"Field {f['name']}: an option field needs its options.")

    def blockers(self, p: dict, target: str) -> list[str]:
        """Why a project cannot move to `target` yet. Empty when it can."""
        out = []
        if target in ("ready_for_trial", "approved", "active"):
            for key, label in (("question", "a research question"), ("source_url", "a source address"),
                               ("access_conditions", "data access and reuse conditions"), ("output_schema", "a field list"),
                               ("verification", "at least one verification method"), ("capabilities", "its required capabilities")):
                if not p[key]:
                    out.append(f"It needs {label}.")
            missing = [verify.METHODS[m]["label"] for m in p["verification"] if not verify.METHODS[m]["available"]]
            if missing:
                out.append("It relies on verification this deployment cannot run: " + "; ".join(missing) + ".")
            unsupported = sorted(set(p["capabilities"]) - SUPPORTED_CAPABILITIES)
            if p["track"] != "read_and_check" or unsupported:
                out.append("Only the read-and-check track can run here. Code execution has no isolated runner, "
                           "so code-and-test work stays unavailable.")
            if not self.item_counts(p["id"])["total"]:
                out.append("No work items have been loaded.")
        if target in ("approved", "active") and not self.trials(p["id"], finished=True):
            out.append("No trial has been completed.")
        return out

    def transition(self, project_id: int, target: str, actor: str, note: str = "") -> dict:
        p = self.project(project_id)
        if p is None:
            raise RegistryError("No such project.")
        if target not in TRANSITIONS.get(p["status"], set()):
            raise RegistryError(f"A project that is “{STATUSES[p['status']]}” cannot become “{STATUSES.get(target, target)}”.")
        if target in ("rejected", "needs_clarification") and not note.strip():
            raise RegistryError("Give the reason." if target == "rejected" else "Say what needs to be clarified.")
        problems = self.blockers(p, target)
        if problems:
            raise RegistryError(" ".join(problems))
        with self.lock:
            if self.db.execute("SELECT 1 FROM trials WHERE project_id=? AND finished_at IS NULL", (project_id,)).fetchone():
                raise RegistryError("Finish the open trial first.")
            self.db.execute("UPDATE projects SET status=?, updated_at=? WHERE id=?", (target, time.time(), project_id))
            self._log(project_id, actor, "status", note.strip(), p["status"], target)
            self.db.commit()
        return self.project(project_id)

    # --- work items ----------------------------------------------------------------
    def add_items(self, project_id: int, items: list[dict], actor: str) -> int:
        added = 0
        with self.lock:
            for it in items:
                ident, text = str(it.get("ident", "")).strip()[:80], str(it.get("text", "")).strip()
                if not ident or not text:
                    raise RegistryError("Every item needs an ident and its text.")
                if len(text) > 60000:
                    raise RegistryError(f"Item {ident} is longer than 60,000 characters.")
                cur = self.db.execute(
                    "INSERT OR IGNORE INTO mission_items (project_id, ident, title, text, source_url, locator, reference) VALUES (?,?,?,?,?,?,?)",
                    (project_id, ident, str(it.get("title", ident))[:300], text, str(it.get("source_url", ""))[:500],
                     str(it.get("locator", ""))[:600], json.dumps(it["reference"]) if it.get("reference") else None))
                added += cur.rowcount
            if added:
                self._log(project_id, actor, "items", f"Loaded {added} work item(s).")
            self.db.commit()
        return added

    def items(self, project_id: int) -> list[dict]:
        with self.lock:
            rows = [dict(r) for r in self.db.execute("SELECT * FROM mission_items WHERE project_id=? ORDER BY id", (project_id,))]
        for r in rows:
            for key in ("reference", "outcome", "criteria"):
                r[key] = json.loads(r[key]) if r[key] else None
        return rows

    def item_counts(self, project_id: int) -> dict:
        with self.lock:
            counts = dict(self.db.execute("SELECT status, COUNT(*) FROM mission_items WHERE project_id=? GROUP BY status", (project_id,)).fetchall())
            results = self.db.execute("SELECT COUNT(*) FROM mission_results WHERE project_id=? AND trial_id=0", (project_id,)).fetchone()[0]
        return {"total": sum(counts.values()), "accepted": counts.get("accepted", 0), "flagged": counts.get("flagged", 0),
                "open": counts.get("open", 0), "results": results}

    # --- trials ----------------------------------------------------------------------
    def start_trial(self, project_id: int, limits: dict, actor: str) -> dict:
        """Open a bounded trial. Limits are fixed here, before any work is handed out."""
        p = self.project(project_id)
        if p is None or p["status"] != "ready_for_trial":
            raise RegistryError("Only a project that is ready for trial can be trialled.")
        clean = {}
        for key, (low, high) in TRIAL_LIMITS.items():
            try:
                clean[key] = int(limits.get(key, low))
            except (TypeError, ValueError):
                raise RegistryError(f"{key} must be a whole number.") from None
            if not low <= clean[key] <= high:
                raise RegistryError(f"{key} must be between {low} and {high}.")
        with self.lock:
            if self.db.execute("SELECT 1 FROM trials WHERE project_id=? AND finished_at IS NULL", (project_id,)).fetchone():
                raise RegistryError("This project already has an open trial.")
            ids = [r["id"] for r in self.db.execute("SELECT id FROM mission_items WHERE project_id=? ORDER BY id LIMIT ?", (project_id, clean["max_items"]))]
            if not ids:
                raise RegistryError("No work items have been loaded.")
            now, code = time.time(), "trial-" + secrets.token_urlsafe(12)
            cur = self.db.execute("INSERT INTO trials (project_id, code, actor, started_at, expires_at, limits, item_ids) VALUES (?,?,?,?,?,?,?)",
                                  (project_id, code, actor, now, now + clean["minutes"] * 60, json.dumps(clean), json.dumps(ids)))
            self._log(project_id, actor, "trial_started", f"Limits: {len(ids)} item(s), at most {clean['max_results']} answer(s), {clean['minutes']} minute(s).")
            self.db.commit()
            return self.trial(cur.lastrowid)

    def _trial(self, row) -> dict | None:
        if row is None:
            return None
        t = dict(row)
        t["limits"], t["item_ids"] = json.loads(t["limits"]), json.loads(t["item_ids"])
        t["summary"] = json.loads(t["summary"]) if t["summary"] else None
        t["open"] = t["finished_at"] is None and t["expires_at"] > time.time()
        return t

    def trial(self, trial_id: int) -> dict | None:
        with self.lock:
            return self._trial(self.db.execute("SELECT * FROM trials WHERE id=?", (trial_id,)).fetchone())

    def trials(self, project_id: int, finished: bool | None = None) -> list[dict]:
        with self.lock:
            rows = [self._trial(r) for r in self.db.execute("SELECT * FROM trials WHERE project_id=? ORDER BY id DESC", (project_id,))]
        return [t for t in rows if finished is None or (t["finished_at"] is not None) == finished]

    def trial_by_code(self, code: str) -> dict | None:
        with self.lock:
            return self._trial(self.db.execute("SELECT * FROM trials WHERE code=?", (code,)).fetchone())

    def finish_trial(self, trial_id: int, actor: str, notes: str = "") -> dict:
        t = self.trial(trial_id)
        if t is None or t["finished_at"] is not None:
            raise RegistryError("That trial is not open.")
        p = self.project(t["project_id"])
        summary = self.trial_summary(p, t)
        with self.lock:
            self.db.execute("UPDATE trials SET finished_at=?, summary=?, notes=? WHERE id=?", (time.time(), json.dumps(summary), notes.strip()[:4000], trial_id))
            self.db.execute("UPDATE projects SET status='trial_completed', updated_at=? WHERE id=? AND status='ready_for_trial'", (time.time(), p["id"]))
            self._log(p["id"], actor, "trial_finished", summary["assessment"], "ready_for_trial", "trial_completed")
            self.db.commit()
        return self.trial(trial_id)

    def trial_summary(self, p: dict, t: dict) -> dict:
        """What the trial actually produced. Only measured quantities; nothing is estimated."""
        results = self.results(p["id"], trial_id=t["id"])
        by_item: dict[int, list[dict]] = {}
        for r in results:
            by_item.setdefault(r["item_id"], []).append(r)
        passed = [r for r in results if r["status"] != "failed_checks"]
        failures = Counter(problem.split(":")[-1].strip() for r in results for problem in r["checks"]["problems"])
        disagreements = [e for e in self.audit(p["id"], trial_id=t["id"]) if e["event"] == "disagreement"]
        ref = [r["checks"]["reference"] for r in results if r["checks"].get("reference")]
        seconds = sorted(r["created_at"] - r["assigned_at"] for r in results if r["assigned_at"])
        items = self._items_in(t["item_ids"])
        accepted = sum(1 for i in t["item_ids"] if self._trial_outcome(p, by_item.get(i, []))[0] == "accepted")
        flagged = sum(1 for i in t["item_ids"] if self._trial_outcome(p, by_item.get(i, []))[0] == "flagged")
        replicas = p["acceptance"]["replicas"]
        complete = sum(1 for i in t["item_ids"] if len([r for r in by_item.get(i, []) if r["status"] != "failed_checks"]) >= replicas)
        s = {
            "items_in_trial": len(t["item_ids"]), "answers_received": len(results), "answers_passing_checks": len(passed),
            "answers_failing_checks": len(results) - len(passed), "failure_reasons": dict(failures.most_common(8)),
            "items_with_enough_answers": complete, "items_agreed": accepted, "items_without_agreement": flagged,
            "field_disagreements": len(disagreements), "volunteers": len({r["volunteer_id"] for r in results}),
            "reference": ({"items_with_reference": sum(1 for it in items if it["reference"]),
                           "fields_compared": sum(x["compared"] for x in ref), "fields_matched": sum(x["matched"] for x in ref)} if ref else None),
            "timing": ({"answers_timed": len(seconds), "median_seconds": round(seconds[len(seconds) // 2], 1),
                        "longest_seconds": round(seconds[-1], 1), "total_seconds": round(sum(seconds), 1)} if seconds else None),
            "resources": "Time from handing out a task to receiving its answer is the only resource measured. Token use is not visible to the server.",
            "limits": t["limits"],
        }
        notes = []
        if not results:
            notes.append("No answers were received, so the trial shows nothing about the scope or the checks.")
        else:
            notes.append(f"{len(passed)} of {len(results)} answers passed the mechanical checks.")
            if complete:
                notes.append(f"{accepted} of {complete} items with at least {replicas} checked answers reached agreement.")
            else:
                notes.append(f"No item received {replicas} checked answers, so agreement between independent assistants was not tested.")
            if s["reference"]:
                notes.append(f"{s['reference']['fields_matched']} of {s['reference']['fields_compared']} fields matched the reference answers.")
            else:
                notes.append("No reference answers were available, so accuracy was not measured.")
            if s["volunteers"] < 2:
                notes.append("All answers came from one assistant, so this is not evidence of independent agreement.")
        s["assessment"] = " ".join(notes)
        return s

    def _items_in(self, ids: list[int]) -> list[dict]:
        if not ids:
            return []
        with self.lock:
            rows = [dict(r) for r in self.db.execute(f"SELECT * FROM mission_items WHERE id IN ({','.join('?' * len(ids))})", ids)]
        for r in rows:
            r["reference"] = json.loads(r["reference"]) if r["reference"] else None
        return rows

    # --- assignment ------------------------------------------------------------------
    def open_missions(self, capabilities: list[str]) -> list[dict]:
        """Active missions this client is able to work on."""
        have = set(capabilities)
        return [p for p in self.projects(status="active") if set(p["capabilities"]) <= have]

    def next_item(self, volunteer_id: int, slug: str, capabilities: list[str], trial_code: str = "") -> tuple[dict, dict, dict | None]:
        """Hand out one item, or raise with the reason none can be handed out."""
        p = self.project(slug)
        trial = None
        if trial_code:
            trial = self.trial_by_code(trial_code)
            if trial is None or p is None or trial["project_id"] != p["id"]:
                raise RegistryError("That trial code does not belong to this mission.")
            if not trial["open"]:
                raise RegistryError("That trial has ended or run out of time.")
        elif p is None or p["status"] != "active":
            raise RegistryError("That mission is not open for contributions.")
        missing = sorted(set(p["capabilities"]) - set(capabilities))
        if missing:
            raise RegistryError("This mission needs capabilities you did not declare: " + ", ".join(missing) +
                                ". Only declare a capability you really have.")
        acc, now, tid = p["acceptance"], time.time(), trial["id"] if trial else 0
        with self.lock:
            if trial:
                used = self.db.execute("SELECT COUNT(*) FROM mission_results WHERE trial_id=?", (tid,)).fetchone()[0]
                if used >= trial["limits"]["max_results"]:
                    raise RegistryError("This trial has reached its limit on answers.")
            scope = f"i.id IN ({','.join(str(int(x)) for x in trial['item_ids'])})" if trial else "i.status = 'open'"
            held = self.db.execute(
                f"""SELECT i.* FROM mission_assignments a JOIN mission_items i ON i.id = a.item_id
                    WHERE a.volunteer_id=? AND a.trial_id=? AND a.assigned_at > ? AND i.project_id=? AND {scope}
                      AND NOT EXISTS (SELECT 1 FROM mission_results r WHERE r.item_id=a.item_id AND r.volunteer_id=a.volunteer_id AND r.trial_id=a.trial_id)
                    LIMIT 1""", (volunteer_id, tid, now - LEASE_SECONDS, p["id"])).fetchone()
            if held is None:
                held = self.db.execute(
                    f"""SELECT i.*,
                          (SELECT COUNT(*) FROM mission_results r WHERE r.item_id=i.id AND r.trial_id=:tid AND r.status != 'failed_checks') AS done,
                          (SELECT COUNT(*) FROM mission_assignments a WHERE a.item_id=i.id AND a.trial_id=:tid AND a.assigned_at > :cutoff
                             AND NOT EXISTS (SELECT 1 FROM mission_results r WHERE r.item_id=a.item_id AND r.volunteer_id=a.volunteer_id AND r.trial_id=a.trial_id)) AS pending
                        FROM mission_items i
                        WHERE i.project_id=:pid AND {scope}
                          AND NOT EXISTS (SELECT 1 FROM mission_assignments a WHERE a.item_id=i.id AND a.volunteer_id=:vid AND a.trial_id=:tid)
                          AND done + pending < CASE WHEN done < :replicas THEN :replicas ELSE :max END
                        ORDER BY done DESC, i.id LIMIT 1""",
                    {"tid": tid, "cutoff": now - LEASE_SECONDS, "pid": p["id"], "vid": volunteer_id,
                     "replicas": acc["replicas"], "max": acc["max_replicas"]}).fetchone()
                if held is None:
                    raise RegistryError("No eligible task remains for you in this mission right now. Stop here and tell the user how many you completed.")
                self.db.execute("INSERT INTO mission_assignments (item_id, volunteer_id, trial_id, assigned_at) VALUES (?,?,?,?)",
                                (held["id"], volunteer_id, tid, now))
                self.db.commit()
        return p, dict(held), trial

    # --- submission and checking -----------------------------------------------------
    def submit(self, volunteer_id: int, item_id: int, fields: dict, passages: list[dict], notes: str = "", trial_code: str = "") -> dict:
        trial = self.trial_by_code(trial_code) if trial_code else None
        if trial_code and (trial is None or not trial["open"]):
            raise RegistryError("That trial has ended or run out of time.")
        tid = trial["id"] if trial else 0
        with self.lock:
            row = self.db.execute("SELECT * FROM mission_items WHERE id=?", (item_id,)).fetchone()
            assigned = self.db.execute("SELECT assigned_at FROM mission_assignments WHERE item_id=? AND volunteer_id=? AND trial_id=?",
                                       (item_id, volunteer_id, tid)).fetchone()
            if row is None or assigned is None:
                raise RegistryError("That task was not assigned to you. Call get_mission_task first.")
            item = dict(row)
            item["reference"] = json.loads(item["reference"]) if item["reference"] else None
            p = self.project(item["project_id"])
            if not trial and p["status"] != "active":
                raise RegistryError("That mission is not open for contributions.")
            if trial and self.db.execute("SELECT COUNT(*) FROM mission_results WHERE trial_id=?", (tid,)).fetchone()[0] >= trial["limits"]["max_results"]:
                raise RegistryError("This trial has reached its limit on answers.")
            if self.db.execute("SELECT 1 FROM mission_results WHERE item_id=? AND volunteer_id=? AND trial_id=?", (item_id, volunteer_id, tid)).fetchone():
                raise RegistryError("You already submitted a result for that task.")
            passages = [{"field": str(x.get("field", ""))[:40], "quote": str(x.get("quote", ""))[:1200]} for x in passages[:40] if isinstance(x, dict)]
            actor = f"volunteer:{volunteer_id}"
            cur = self.db.execute(
                "INSERT INTO mission_results (item_id, project_id, volunteer_id, trial_id, fields, passages, notes, status, assigned_at, created_at) VALUES (?,?,?,?,?,?,?,?,?,?)",
                (item_id, p["id"], volunteer_id, tid, json.dumps(fields), json.dumps(passages), notes[:1000], "submitted", assigned["assigned_at"], time.time()))
            rid = cur.lastrowid
            self._audit(p["id"], actor, "submitted", {}, item_id, rid, tid)
            # 1. mechanical checks
            report = verify.mechanical(p, item, fields, passages)
            twin = self.db.execute("SELECT id FROM mission_results WHERE item_id=? AND trial_id=? AND id != ? AND fields=? AND passages=?",
                                   (item_id, tid, rid, json.dumps(fields), json.dumps(passages))).fetchone()
            report["identical_to_result"] = twin["id"] if twin and "consistency" in p["verification"] else None
            status = "mechanically_checked" if report["passed"] else "failed_checks"
            self.db.execute("UPDATE mission_results SET status=?, checks=? WHERE id=?", (status, json.dumps(report), rid))
            self._audit(p["id"], "system", status, {"methods": report["methods"], "problems": report["problems"],
                                                    "reference": report["reference"], "identical_to_result": report["identical_to_result"]}, item_id, rid, tid)
            # 2. independent review: compare with other volunteers' checked answers
            outcome = "open"
            if report["passed"] and "independent_review" in p["verification"]:
                outcome = self._review(p, item, tid)
            self.db.commit()
        return {"result_id": rid, "result_status": status, "problems": report["problems"], "item_status": outcome}

    def _trial_outcome(self, p: dict, results: list[dict]) -> tuple[str, dict, dict]:
        """Apply the mission's acceptance rule to a set of answers. Returns (state, agreed values, votes)."""
        acc = p["acceptance"]
        good = [r for r in results if r["status"] != "failed_checks"]
        compare = [f for f in p["output_schema"] if f.get("compare", True) and f["type"] != "text"]
        winners, votes = {}, {}
        for f in compare:
            counts = Counter(verify.normalise(f, r["fields"].get(f["name"])) for r in good)
            if not counts:
                continue
            value, n = counts.most_common(1)[0]
            votes[f["name"]] = f"{n}/{len(good)}"
            if n >= acc["quorum"] and n * 2 > len(good):
                winners[f["name"]] = value
        if len(good) >= acc["replicas"] and len(winners) == len(compare):
            return "accepted", winners, votes
        if len(good) >= acc["max_replicas"]:
            return "flagged", winners, votes
        return "open", winners, votes

    def _review(self, p: dict, item: dict, tid: int) -> str:
        rows = [dict(r) for r in self.db.execute("SELECT * FROM mission_results WHERE item_id=? AND trial_id=? ORDER BY created_at", (item["id"], tid))]
        for r in rows:
            r["fields"] = json.loads(r["fields"])
        good = [r for r in rows if r["status"] != "failed_checks"]
        if len(good) < 2:
            return "open"
        state, winners, votes = self._trial_outcome(p, rows)
        compare = [f for f in p["output_schema"] if f.get("compare", True) and f["type"] != "text"]
        for f in compare:      # record every field on which independent answers differ
            values = {r["id"]: verify.normalise(f, r["fields"].get(f["name"])) for r in good}
            if len(set(values.values())) > 1:
                self._audit(p["id"], "system", "disagreement", {"field": f["name"], "answers": {str(k): (list(v) if isinstance(v, tuple) else v) for k, v in values.items()}},
                            item["id"], None, tid)
        ids = [r["id"] for r in good]
        self.db.execute(f"UPDATE mission_results SET status='independently_reviewed' WHERE id IN ({','.join('?' * len(ids))}) AND status='mechanically_checked'", ids)
        if state == "open" or item["status"] != "open":
            return state if item["status"] == "open" else item["status"]
        criteria = {"rule": f"At least {p['acceptance']['replicas']} answers that passed the mechanical checks, and on every compared field one "
                            f"answer given by at least {p['acceptance']['quorum']} volunteers and by more than half of them.",
                    "methods": p["verification"], "votes": votes, "answers_considered": ids, "human_reviewed": False}
        if tid:      # a trial never changes the real item; its outcome is recomputed from the trial's own answers
            self._audit(p["id"], "system", "trial_" + state, criteria, item["id"], None, tid)
            return state
        if state == "accepted":
            agreeing = [r for r in good if all(verify.normalise(f, r["fields"].get(f["name"])) == winners[f["name"]] for f in compare)]
            record = dict(agreeing[0]["fields"])
            criteria["free_text_from_result"] = agreeing[0]["id"]
            self.db.execute("UPDATE mission_items SET status='accepted', outcome=?, criteria=?, decided_at=? WHERE id=?",
                            (json.dumps(record), json.dumps(criteria), time.time(), item["id"]))
            aid = [r["id"] for r in agreeing]
            self.db.execute(f"UPDATE mission_results SET status='accepted' WHERE id IN ({','.join('?' * len(aid))})", aid)
        else:
            self.db.execute("UPDATE mission_items SET status='flagged', criteria=?, decided_at=? WHERE id=?", (json.dumps(criteria), time.time(), item["id"]))
        self._audit(p["id"], "system", state, criteria, item["id"], None, 0)
        return state

    def results(self, project_id: int, trial_id: int = 0) -> list[dict]:
        with self.lock:
            rows = [dict(r) for r in self.db.execute("SELECT * FROM mission_results WHERE project_id=? AND trial_id=? ORDER BY id", (project_id, trial_id))]
        for r in rows:
            r["fields"], r["passages"] = json.loads(r["fields"]), json.loads(r["passages"])
            r["checks"] = json.loads(r["checks"]) if r["checks"] else {"problems": [], "methods": []}
        return rows

    def audit(self, project_id: int, trial_id: int | None = None, limit: int = 500) -> list[dict]:
        with self.lock:
            q, args = "SELECT * FROM mission_audit WHERE project_id=?", [project_id]
            if trial_id is not None:
                q, args = q + " AND trial_id=?", args + [trial_id]
            rows = [dict(r) for r in self.db.execute(q + " ORDER BY id DESC LIMIT ?", (*args, limit))]
        for r in rows:
            r["detail"] = json.loads(r["detail"])
        return rows

    def contributed(self, volunteer_id: int, project_id: int) -> int:
        with self.lock:
            return self.db.execute("SELECT COUNT(*) FROM mission_results WHERE volunteer_id=? AND project_id=? AND trial_id=0", (volunteer_id, project_id)).fetchone()[0]

    # --- suggestions -----------------------------------------------------------------
    def add_suggestion(self, source_url: str, task: str, inputs: str, benefit: str) -> int:
        with self.lock:
            cur = self.db.execute("INSERT INTO suggestions (at, source_url, task, inputs, benefit) VALUES (?,?,?,?,?)",
                                  (time.time(), source_url[:500], task[:1500], inputs[:1500], benefit[:1500]))
            self.db.commit()
            return cur.lastrowid

    def suggestions(self, status: str = "new") -> list[dict]:
        with self.lock:
            return [dict(r) for r in self.db.execute("SELECT * FROM suggestions WHERE status=? ORDER BY at DESC LIMIT 200", (status,))]

    def resolve_suggestion(self, suggestion_id: int, status: str, project_id: int | None = None) -> None:
        with self.lock:
            self.db.execute("UPDATE suggestions SET status=?, project_id=? WHERE id=?", (status, project_id, suggestion_id))
            self.db.commit()
