"""Research missions: discovery, the registry, checking, trials, the admin queue and public pages.

Run with:  python -m unittest discover -s tests
No test here touches the internet: source pages are replaced by fixed text.
"""

import asyncio
import http.cookiejar
import json
import os
import re
import subprocess
import sys
import tempfile
import time
import unittest
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from coordinator import discovery, verify  # noqa: E402
from coordinator.proposals import UNKNOWN, draft_proposal  # noqa: E402
from coordinator.registry import Registry, RegistryError, normalise_url  # noqa: E402
from coordinator.store import Store  # noqa: E402

DOC = ("Title: A water filter trial\n\nAbstract: We ran a cluster-randomised controlled trial in Kenya. "
       "Households received a ceramic water filter or nothing. Diarrhoea in children fell by 30% among 412 households.")
SCHEMA = [
    {"name": "randomised", "type": "option", "options": ["yes", "no", "unclear"], "required": True,
     "needs_passage": True, "passage_unless": ["no", "unclear"]},
    {"name": "households", "type": "number", "needs_passage": True},
    {"name": "countries", "type": "list", "needs_passage": True},
    {"name": "note", "type": "text", "compare": False},
]
GOOD = ({"randomised": "yes", "households": 412, "countries": ["Kenya"], "note": "x"},
        [{"field": "randomised", "quote": "cluster-randomised controlled trial"},
         {"field": "households", "quote": "among 412 households"},
         {"field": "countries", "quote": "controlled trial in Kenya"}])
CAPS = ["read_documents", "structured_output", "quote_passages"]


def candidate(**over):
    c = {"source_key": "t", "source_ident": "1", "source_url": "https://example.org/a", "title": "Water filters",
         "question": "Was it randomised?", "access_conditions": "CC BY", "output_schema": SCHEMA, "capabilities": CAPS,
         "verification": ["schema", "supporting_passage", "consistency", "reference_sample", "independent_review"]}
    c.update(over)
    return c


class Base(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.store = Store(Path(self.dir.name) / "m.db")
        self.reg = Registry(self.store)

    def tearDown(self):
        self.dir.cleanup()

    def volunteer(self, handle):
        return self.store.volunteer(self.store.join(handle))["id"]

    def ready(self, items=2, **over):
        pid, _ = self.reg.upsert_candidate(candidate(**over))
        self.reg.add_items(pid, [{"ident": f"d{i}", "text": DOC, "reference": {"randomised": "yes", "countries": ["Kenya"]} if i == 0 else None}
                                 for i in range(items)], "test")
        self.reg.transition(pid, "ready_for_trial", "test")
        return pid

    def activate(self, pid):
        t = self.reg.start_trial(pid, {"max_items": 1, "max_results": 2, "minutes": 5}, "test")
        self.reg.finish_trial(t["id"], "test")
        self.reg.transition(pid, "approved", "test")
        self.reg.transition(pid, "active", "test")


class DiscoveryTests(Base):
    PAGE = ('<div class="x panel-container"><h3 class="a panel-competition-title"><a href="/competitions/7/pumps/" class="c">Pump it Up</a></h3>'
            '<div class="row row-description"><p class="m">Predict which water pumps are faulty.<span></span></p></div></div>'
            '<div class="x panel-container"><h3 class="a panel-competition-title"><a href="/competitions/9/fog/" class="c">Fog nets</a></h3></div>')

    def sources(self, **over):
        src = {"key": "dd", "name": "DrivenData", "kind": "challenge", "url": "https://www.drivendata.org/competitions/",
               "adapter": "drivendata_listing", "enabled": True}
        src.update(over)
        return mock.patch.object(discovery, "load_sources", return_value=[src])

    def test_refresh_records_candidates_once_and_never_publishes(self):
        with self.sources(), mock.patch.object(discovery, "fetch", return_value=("https://www.drivendata.org/competitions/", self.PAGE)):
            first = discovery.refresh(self.reg)
            second = discovery.refresh(self.reg)
        self.assertEqual((first[0]["ok"], first[0]["found"], first[0]["new"]), (True, 2, 2))
        self.assertEqual(second[0]["new"], 0)
        projects = self.reg.projects()
        self.assertEqual(len(projects), 2)
        self.assertTrue(all(p["status"] == "discovered" and not p["visible"] for p in projects))
        self.assertEqual(self.reg.projects(public_only=True), [])
        pump = next(p for p in projects if p["title"] == "Pump it Up")
        self.assertEqual(pump["source_url"], "https://www.drivendata.org/competitions/7/pumps/")
        self.assertEqual(pump["category"], "clean_water")
        self.assertEqual(pump["proposal"]["answers"]["work"]["text"], UNKNOWN)      # nothing invented
        self.assertTrue(any(f["flag"] == "needs_code_execution" for f in pump["flags"]))

    def test_failed_source_is_recorded_and_not_marked_fresh(self):
        with self.sources(), mock.patch.object(discovery, "fetch", return_value=("https://www.drivendata.org/competitions/", self.PAGE)):
            discovery.refresh(self.reg)
        before = self.reg.projects()[0]["source_checked_at"]
        ok_at = self.reg.sources()[0]["last_success_at"]
        time.sleep(0.02)
        with self.sources(), mock.patch.object(discovery, "fetch", side_effect=discovery.FetchError("The source answered with HTTP 503.")):
            report = discovery.refresh(self.reg)
        self.assertIs(report[0]["ok"], False)
        src = self.reg.sources()[0]
        self.assertEqual(src["last_error"], "The source answered with HTTP 503.")
        self.assertEqual(src["last_success_at"], ok_at)
        self.assertGreater(src["last_attempt_at"], ok_at)
        self.assertEqual(self.reg.projects()[0]["source_checked_at"], before)

    def test_changed_layout_is_a_failure_not_an_empty_success(self):
        with self.sources(), mock.patch.object(discovery, "fetch", return_value=("https://www.drivendata.org/competitions/", "<html>redesigned</html>")):
            report = discovery.refresh(self.reg)
        self.assertIs(report[0]["ok"], False)
        self.assertIn("format", report[0]["note"])

    def test_disabled_source_is_skipped_with_its_reason(self):
        with self.sources(adapter="", enabled=False, disabled_reason="Not connected."):
            report = discovery.refresh(self.reg)
        self.assertIsNone(report[0]["ok"])
        self.assertEqual(report[0]["note"], "Not connected.")
        self.assertEqual(self.reg.sources(), [])

    def test_every_enabled_source_has_an_adapter(self):
        for src in discovery.load_sources():
            if src.get("enabled", True):
                self.assertIn(src["adapter"], discovery.ADAPTERS, src["key"])
            else:
                self.assertTrue(src.get("disabled_reason"), src["key"])

    def test_fetch_refuses_plain_http_and_private_hosts(self):
        for url in ("http://example.org/", "https://127.0.0.1/", "https://localhost/x", "file:///etc/passwd"):
            with self.assertRaises(discovery.FetchError):
                discovery.fetch(url, check_robots=False)

    def test_duplicates_by_identifier_and_by_normalised_address(self):
        self.assertEqual(normalise_url("HTTPS://WWW.Example.org/a/?utm_source=x#top"), normalise_url("https://example.org/a"))
        a, new_a = self.reg.upsert_candidate(candidate())
        b, new_b = self.reg.upsert_candidate(candidate(title="Renamed upstream"))
        c, new_c = self.reg.upsert_candidate(candidate(source_key="manual", source_ident="zz", source_url="https://www.example.org/a/#x"))
        self.assertEqual((new_a, new_b, new_c), (True, False, False))
        self.assertEqual({a, b, c}, {a})
        self.assertEqual(self.reg.project(a)["title"], "Water filters")       # an admin's text is never overwritten

    def test_built_in_drafter_only_restates_the_source(self):
        d = draft_proposal({"title": "X", "source_url": "https://example.org/x", "source_objective": "Segment tumours in CT scans."})
        answers = d["proposal"]["answers"]
        self.assertEqual(answers["motivation"]["sources"], ["https://example.org/x"])
        self.assertIn("Segment tumours in CT scans.", answers["motivation"]["text"])
        self.assertEqual(answers["artifact"]["text"], UNKNOWN)
        self.assertIn("needs_hardware", [f["flag"] for f in d["flags"]])


class LifecycleTests(Base):
    def test_blockers_and_transitions(self):
        pid, _ = self.reg.upsert_candidate({"source_url": "https://example.org/b", "title": "Bare"})
        with self.assertRaises(RegistryError) as err:
            self.reg.transition(pid, "ready_for_trial", "admin")
        self.assertIn("research question", str(err.exception))
        with self.assertRaises(RegistryError):
            self.reg.transition(pid, "active", "admin")                       # not a permitted step at all
        with self.assertRaises(RegistryError):
            self.reg.transition(pid, "rejected", "admin")                     # needs a reason
        self.reg.transition(pid, "rejected", "admin", "Needs satellite imagery.")
        last = self.reg.history(pid)[-1]
        self.assertEqual((last["from_status"], last["to_status"], last["note"]), ("discovered", "rejected", "Needs satellite imagery."))

    def test_cannot_approve_without_a_finished_trial(self):
        pid = self.ready()
        with self.assertRaises(RegistryError):
            self.reg.transition(pid, "approved", "admin")
        self.assertIn("No trial has been completed.", self.reg.blockers(self.reg.project(pid), "approved"))
        self.activate(pid)
        self.assertEqual(self.reg.project(pid)["status"], "active")
        self.reg.transition(pid, "paused", "admin")
        self.assertEqual(self.reg.open_missions(CAPS), [])

    def test_code_and_test_stays_unavailable(self):
        pid, _ = self.reg.upsert_candidate(candidate(track="code_and_test", capabilities=CAPS + ["code_execution"]))
        self.reg.add_items(pid, [{"ident": "a", "text": DOC}], "t")
        with self.assertRaises(RegistryError) as err:
            self.reg.transition(pid, "ready_for_trial", "admin")
        self.assertIn("no isolated runner", str(err.exception))
        self.assertFalse(verify.METHODS["software_tests"]["available"])

    def test_visibility(self):
        pid = self.ready()
        self.assertFalse(self.reg.project(pid)["visible"])
        self.reg.edit(pid, {"public": True}, "admin")
        p = self.reg.project(pid)
        self.assertTrue(p["visible"])
        self.assertEqual(p["stage"], "proposed")
        self.assertEqual(self.reg.open_missions(CAPS), [])                    # visible is not the same as open for work


class WorkTests(Base):
    def test_capability_routing(self):
        pid = self.ready(capabilities=CAPS + ["long_documents"])
        self.activate(pid)
        slug = self.reg.project(pid)["slug"]
        self.assertEqual(self.reg.open_missions(CAPS), [])
        self.assertEqual(len(self.reg.open_missions(CAPS + ["long_documents"])), 1)
        with self.assertRaises(RegistryError) as err:
            self.reg.next_item(self.volunteer("ann"), slug, CAPS)
        self.assertIn("long_documents", str(err.exception))

    def test_inactive_mission_gives_no_work(self):
        pid = self.ready()
        with self.assertRaises(RegistryError):
            self.reg.next_item(self.volunteer("ann"), self.reg.project(pid)["slug"], CAPS)

    def test_checks_review_statuses_and_audit(self):
        pid = self.ready(items=1)
        self.activate(pid)
        slug = self.reg.project(pid)["slug"]
        ann, bo, cy = (self.volunteer(h) for h in ("ann", "bo", "cy"))
        _, item, _ = self.reg.next_item(ann, slug, CAPS)
        self.assertEqual(self.reg.next_item(ann, slug, CAPS)[1]["id"], item["id"])     # asking again returns the held item
        first = self.reg.submit(ann, item["id"], *GOOD)
        self.assertEqual((first["result_status"], first["item_status"]), ("mechanically_checked", "open"))
        # an invented quotation and a number that is not in its passage both fail
        _, item_b, _ = self.reg.next_item(bo, slug, CAPS)
        bad = self.reg.submit(bo, item_b["id"], {"randomised": "yes", "households": 500, "countries": ["Kenya"]},
                              [{"field": "randomised", "quote": "double-blind randomised study"},
                               {"field": "households", "quote": "among 412 households"},
                               {"field": "countries", "quote": "controlled trial in Kenya"}])
        self.assertEqual(bad["result_status"], "failed_checks")
        self.assertEqual(len(bad["problems"]), 2)
        with self.assertRaises(RegistryError):
            self.reg.submit(bo, item_b["id"], *GOOD)                                   # no second try on the same task
        self.assertEqual(self.reg.items(pid)[0]["status"], "open")                     # a failed answer never counts
        _, item_c, _ = self.reg.next_item(cy, slug, CAPS)
        fields = dict(GOOD[0], countries=["kenya "], note="different free text")
        done = self.reg.submit(cy, item_c["id"], fields, GOOD[1])
        self.assertEqual(done["item_status"], "accepted")
        statuses = sorted(r["status"] for r in self.reg.results(pid))
        self.assertEqual(statuses, ["accepted", "accepted", "failed_checks"])
        item = self.reg.items(pid)[0]
        self.assertEqual(item["status"], "accepted")
        self.assertFalse(item["criteria"]["human_reviewed"])
        self.assertIn("rule", item["criteria"])
        events = [a["event"] for a in self.reg.audit(pid)]
        for expected in ("submitted", "mechanically_checked", "failed_checks", "accepted"):
            self.assertIn(expected, events)
        ref = next(r for r in self.reg.results(pid) if r["volunteer_id"] == ann)["checks"]["reference"]
        self.assertEqual((ref["matched"], ref["compared"]), (2, 2))

    def test_disagreement_is_recorded_and_item_flagged(self):
        pid = self.ready(items=1, acceptance={"replicas": 2, "quorum": 2, "max_replicas": 2})
        self.activate(pid)
        slug = self.reg.project(pid)["slug"]
        for handle, answer in (("ann", "yes"), ("bo", "unclear")):
            v = self.volunteer(handle)
            _, item, _ = self.reg.next_item(v, slug, CAPS)
            out = self.reg.submit(v, item["id"], dict(GOOD[0], randomised=answer), GOOD[1])
        self.assertEqual(out["item_status"], "flagged")
        disagreements = [a for a in self.reg.audit(pid) if a["event"] == "disagreement"]
        self.assertEqual(disagreements[0]["detail"]["field"], "randomised")
        self.assertEqual({r["status"] for r in self.reg.results(pid)}, {"independently_reviewed"})

    def test_passage_not_required_for_an_absence(self):
        report = verify.mechanical({"verification": ["schema", "supporting_passage"], "output_schema": SCHEMA},
                                   {"text": DOC, "reference": None}, {"randomised": "no"}, [])
        self.assertTrue(report["passed"])
        report = verify.mechanical({"verification": ["schema", "supporting_passage"], "output_schema": SCHEMA},
                                   {"text": DOC, "reference": None}, {"randomised": "yes"}, [])
        self.assertFalse(report["passed"])

    def test_trial_is_isolated_and_bounded(self):
        pid = self.ready(items=3)
        slug = self.reg.project(pid)["slug"]
        ann, bo = self.volunteer("ann"), self.volunteer("bo")
        pilot_before = self.store.totals()
        with self.assertRaises(RegistryError):
            self.reg.start_trial(pid, {"max_items": 999, "max_results": 2, "minutes": 5}, "admin")
        t = self.reg.start_trial(pid, {"max_items": 2, "max_results": 3, "minutes": 5}, "admin")
        with self.assertRaises(RegistryError):
            self.reg.start_trial(pid, {"max_items": 1, "max_results": 1, "minutes": 5}, "admin")   # one at a time
        with self.assertRaises(RegistryError):
            self.reg.transition(pid, "needs_clarification", "admin", "x")                           # not while it runs
        with self.assertRaises(RegistryError):
            self.reg.next_item(ann, slug, CAPS)                                                     # no code, no work
        with self.assertRaises(RegistryError):
            self.reg.next_item(ann, slug, CAPS, "trial-wrong")
        seen = set()
        for v in (ann, bo, ann):
            _, item, trial = self.reg.next_item(v, slug, CAPS, t["code"])
            seen.add(item["id"])
            self.reg.submit(v, item["id"], *GOOD, trial_code=t["code"])
        self.assertLessEqual(seen, set(t["item_ids"]))
        self.assertEqual(len(t["item_ids"]), 2)
        with self.assertRaises(RegistryError) as err:
            self.reg.next_item(bo, slug, CAPS, t["code"])
        self.assertIn("limit", str(err.exception))
        done = self.reg.finish_trial(t["id"], "admin", "looked fine")
        s = done["summary"]
        self.assertEqual((s["answers_received"], s["answers_passing_checks"], s["items_agreed"], s["volunteers"]), (3, 3, 1, 2))
        self.assertIsNotNone(s["timing"])
        # nothing leaked into real work or public numbers
        self.assertEqual(self.reg.project(pid)["status"], "trial_completed")
        self.assertEqual(self.reg.results(pid), [])
        self.assertEqual(self.reg.item_counts(pid)["accepted"], 0)
        self.assertTrue(all(i["status"] == "open" for i in self.reg.items(pid)))
        self.assertEqual(self.store.totals(), pilot_before)
        self.assertEqual(self.reg.contributed(ann, pid), 0)
        with self.assertRaises(RegistryError):
            self.reg.submit(ann, item["id"], *GOOD, trial_code=t["code"])                           # closed for good


# --- the running server ----------------------------------------------------------------
PORT, ADMIN = 8767, "test-admin-token-0123456789"
URL = f"http://127.0.0.1:{PORT}"


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **k):
        return None


def browser():
    jar = http.cookiejar.CookieJar()
    return urllib.request.build_opener(urllib.request.HTTPCookieProcessor(jar), NoRedirect), jar


def call(opener, path, data=None, base=URL):
    body = urllib.parse.urlencode(data).encode() if data is not None else None
    try:
        with opener.open(urllib.request.Request(base + path, data=body), timeout=10) as r:
            return r.status, r.read().decode("utf-8", "replace"), r.headers
    except urllib.error.HTTPError as err:
        return err.code, err.read().decode("utf-8", "replace"), err.headers


def start(db, port, **env):
    proc = subprocess.Popen([sys.executable, "-m", "coordinator.server"], cwd=ROOT, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                            env={**os.environ, "COORDINATOR_DB": str(db), "PORT": str(port), "JOIN_CODE": "", **env})
    for _ in range(100):
        try:
            urllib.request.urlopen(f"http://127.0.0.1:{port}/stats.json", timeout=1).close()
            return proc
        except OSError:
            time.sleep(0.1)
    proc.kill()
    raise RuntimeError("server did not start")


class ServerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.dir = tempfile.TemporaryDirectory()
        db = Path(cls.dir.name) / "s.db"
        store = Store(db)
        store.add_task("P-1", "Pilot paper", "text", synthetic=True)
        reg = Registry(store)
        cls.hidden, _ = reg.upsert_candidate(candidate(title="Hidden discovered thing"))
        cls.shown, _ = reg.upsert_candidate(candidate(source_ident="2", source_url="https://example.org/shown", title="Shown proposal",
                                                      public=True, relationship="None. The authors have not been contacted."))
        reg.add_items(cls.shown, [{"ident": "d1", "text": DOC}, {"ident": "d2", "text": DOC}], "test")
        store.db.close()
        cls.proc = start(db, PORT, ADMIN_TOKEN=ADMIN)
        cls.off = start(Path(cls.dir.name) / "off.db", PORT + 1, ADMIN_TOKEN="")
        cls.admin, cls.jar = browser()
        status, _, _ = call(cls.admin, "/admin/login", {"token": ADMIN})
        assert status == 303, status
        _, page, _ = call(cls.admin, "/admin")
        cls.csrf = re.search(r'name="csrf" value="([0-9a-f]+)"', page).group(1)

    @classmethod
    def tearDownClass(cls):
        for p in (cls.proc, cls.off):
            p.terminate()
            p.wait(timeout=10)
        cls.dir.cleanup()

    def post(self, path, **data):
        return call(self.admin, path, {"csrf": self.csrf, **data})

    def test_admin_does_not_exist_without_the_secret(self):
        base = f"http://127.0.0.1:{PORT + 1}"
        anon, _ = browser()
        for path in ("/admin", "/admin/p/1"):
            self.assertEqual(call(anon, path, base=base)[0], 404)
        self.assertEqual(call(anon, "/admin/login", {"token": ""}, base=base)[0], 404)
        self.assertEqual(call(anon, "/admin/refresh", {}, base=base)[0], 404)

    def test_visitors_cannot_use_admin_controls(self):
        anon, jar = browser()
        status, page, _ = call(anon, "/admin")
        self.assertEqual(status, 200)
        self.assertIn("Administrator sign-in", page)
        self.assertNotIn("Hidden discovered thing", page)
        status, page, _ = call(anon, f"/admin/p/{self.hidden}")
        self.assertNotIn("Hidden discovered thing", page)
        self.assertEqual(call(anon, "/admin/login", {"token": "wrong-token-wrong-token"})[0], 401)
        self.assertEqual(len(jar), 0)
        status, _, headers = call(anon, f"/admin/p/{self.shown}/status", {"to": "ready_for_trial", "csrf": self.csrf})
        self.assertEqual((status, headers.get("location")), (303, "/admin"))
        # a forged cookie is not a session
        forged = urllib.request.build_opener(NoRedirect)
        forged.addheaders = [("Cookie", f"st_admin={int(time.time()) + 999}.{'0' * 64}")]
        self.assertIn("Administrator sign-in", call(forged, "/admin")[1])

    def test_signed_in_admin_needs_the_form_token(self):
        cookie = next(c for c in self.jar if c.name == "st_admin")
        self.assertTrue(cookie.has_nonstandard_attr("HttpOnly"))
        self.assertEqual(cookie.path, "/admin")
        self.assertEqual(call(self.admin, f"/admin/p/{self.hidden}/status", {"to": "archived", "csrf": "nope"})[0], 403)
        status, page, _ = call(self.admin, "/admin")
        self.assertIn("Hidden discovered thing", page)

    def test_admin_trial_flow_and_public_pages(self):
        anon, _ = browser()
        # proposed and public: shown as proposed, not open for work
        status, page, _ = call(anon, "/missions")
        self.assertEqual(status, 200)
        self.assertIn("Shown proposal", page)
        self.assertNotIn("Hidden discovered thing", page)
        self.assertIn("Fictional-data pilot", page)
        slug = "shown-proposal"
        status, page, _ = call(anon, f"/missions/{slug}")
        self.assertEqual(status, 200)
        self.assertIn("Proposed", page)
        self.assertIn("The authors have not been contacted.", page)
        self.assertEqual(call(anon, "/missions/hidden-discovered-thing")[0], 404)
        # status changes need a reason where one is required, and are refused when blocked
        status, page, _ = self.post(f"/admin/p/{self.shown}/status", to="approved")
        self.assertEqual(status, 400)
        status, page, _ = self.post(f"/admin/p/{self.shown}/status", to="ready_for_trial")
        self.assertEqual(status, 200)
        status, page, _ = self.post(f"/admin/p/{self.shown}/trial-start", max_items="2", max_results="4", minutes="10")
        self.assertEqual(status, 200)
        code = re.search(r"trial-[A-Za-z0-9_-]{8,}", page).group(0)
        self.assertNotIn(code, call(anon, f"/missions/{slug}")[1])

        async def work():
            from mcp import Client
            async with Client(f"{URL}/mcp") as c:
                def data(r):
                    return (r.structured_content or json.loads(r.content[0].text)), getattr(r, "is_error", False)
                listed, _ = data(await c.call_tool("list_missions", {"capabilities": CAPS}))
                tokens = [data(await c.call_tool("join", {"handle": h}))[0]["volunteer_token"] for h in ("trial-one", "trial-two")]
                try:
                    r = await c.call_tool("get_mission_task", {"volunteer_token": tokens[0], "mission": slug, "capabilities": CAPS})
                    refused = bool(getattr(r, "is_error", False))
                except Exception:
                    refused = True
                for token in tokens:
                    task, _ = data(await c.call_tool("get_mission_task", {"volunteer_token": token, "mission": slug, "capabilities": CAPS, "trial_code": code}))
                    out, _ = data(await c.call_tool("submit_mission_result", {"volunteer_token": token, "task_id": task["task"]["task_id"],
                                                                              "fields": GOOD[0], "passages": GOOD[1], "trial_code": code}))
                return listed, refused, task, out
        listed, refused, task, out = asyncio.run(work())
        self.assertEqual(listed["missions"], [])
        self.assertTrue(refused)
        self.assertTrue(task["is_trial"])
        self.assertEqual(out["result_status"], "mechanically_checked")
        dash = json.loads(call(anon, "/api/dashboard")[1])
        self.assertEqual((dash["submissions"], dash["papers"]), (0, 1))                 # trial answers are not contributions
        status, page, _ = self.post(f"/admin/p/{self.shown}/trial-finish", notes="ok")
        self.assertEqual(status, 200)
        self.assertIn("Trial completed", page)
        page = call(anon, f"/missions/{slug}")[1]
        self.assertIn("Trial", page)
        self.assertIn("Trial result, not public contributions.", page)
        self.post(f"/admin/p/{self.shown}/status", to="approved")
        status, page, _ = self.post(f"/admin/p/{self.shown}/status", to="active")
        self.assertEqual(status, 200)
        page = call(anon, f"/missions/{slug}")[1]
        self.assertIn("Active", page)
        self.assertIn("items accepted", page)

    def test_suggestion_form_limits(self):
        anon, _ = browser()
        _, page, _ = call(anon, "/missions/suggest")
        stamp = re.search(r'name="stamp" value="([^"]+)"', page).group(1)
        form = {"stamp": stamp, "website": "", "source_url": "https://example.org/problem", "task": "Check tables",
                "inputs": "The report", "benefit": "Fewer errors"}
        self.assertEqual(call(anon, "/missions/suggest", form)[0], 429)                                  # sent too quickly
        self.assertEqual(call(anon, "/missions/suggest", {**form, "stamp": "1.bad"})[0], 400)
        time.sleep(4.2)
        self.assertEqual(call(anon, "/missions/suggest", {**form, "source_url": "http://10.0.0.1/"})[0], 400)
        self.assertEqual(call(anon, "/missions/suggest", {**form, "task": "x" * 5000})[0], 400)
        status, page, _ = call(anon, "/missions/suggest", {**form, "website": "https://spam.example"})
        self.assertEqual(status, 200)                                                                    # looks fine, stores nothing
        self.assertNotIn("Check tables", call(self.admin, "/admin")[1])
        for _ in range(3):
            self.assertEqual(call(anon, "/missions/suggest", form)[0], 200)
        self.assertEqual(call(anon, "/missions/suggest", form)[0], 429)                                  # three an hour
        queue = call(self.admin, "/admin")[1]
        self.assertIn("Check tables", queue)
        self.assertNotIn("Check tables", call(anon, "/missions")[1])                                     # never published as is

    def test_robots_and_pilot_tools_unchanged(self):
        anon, _ = browser()
        self.assertIn("Disallow: /admin", call(anon, "/robots.txt")[1])
        self.assertEqual(call(anon, "/api/dashboard")[0], 200)
        self.assertEqual(call(anon, "/projects")[0], 200)


class PreparedCandidateTests(Base):
    def test_prepared_files_load_once_and_stay_unopened(self):
        sys.path.insert(0, str(ROOT / "scripts"))
        import missions as cli
        import contextlib
        import io
        with contextlib.redirect_stdout(io.StringIO()):
            cli.load(self.reg, ROOT / "data" / "missions")
            cli.load(self.reg, ROOT / "data" / "missions")
        projects = self.reg.projects()
        self.assertEqual(len(projects), len(list((ROOT / "data" / "missions").glob("*.json"))))
        for p in projects:
            self.assertIn(p["status"], ("needs_clarification", "ready_for_trial"))     # never shipped as active or completed
            self.assertEqual(self.reg.blockers(p, p["status"]), [])
            self.assertTrue(p["relationship"] and p["access_conditions"] and p["limitations"])
            self.assertEqual(self.reg.open_missions(CAPS), [])
            for item in self.reg.items(p["id"]):
                self.assertIn("Licence reported", item["locator"])
                self.assertTrue(item["source_url"].startswith("https://"))


if __name__ == "__main__":
    unittest.main()
