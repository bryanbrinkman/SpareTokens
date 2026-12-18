"""The administrator's review queue. Server-rendered forms, no scripts.

Access needs the ADMIN_TOKEN secret. Without that secret set, every address here answers
"not found", so the controls do not exist for ordinary visitors. Signing in sets a signed,
HttpOnly, SameSite=Strict cookie; every form also carries a token tied to that cookie.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import time
from html import escape as e
from urllib.parse import parse_qs

from starlette.requests import Request
from starlette.responses import RedirectResponse, Response

from . import discovery, verify
from .proposals import QUESTIONS, get_drafter
from .registry import (CAPABILITIES, CATEGORIES, SOURCE_KINDS, STATUSES, SUPPORTED_CAPABILITIES, TRACKS, TRANSITIONS,
                       TRIAL_LIMITS, Registry, RegistryError)

SESSION_SECONDS = 8 * 3600
MAX_BODY = 400_000
_attempts: dict[str, list[float]] = {}


def client_ip(request: Request) -> str:
    return request.headers.get("fly-client-ip") or (request.client.host if request.client else "unknown")


async def read_form(request: Request, limit: int = MAX_BODY) -> dict[str, list[str]]:
    body = await request.body()
    if len(body) > limit:
        raise RegistryError("That form is too large.")
    return parse_qs(body.decode("utf-8", "replace"), keep_blank_values=True)


def when(ts) -> str:
    return time.strftime("%d %b %Y %H:%M UTC", time.gmtime(ts)) if ts else "never"


def register(mcp, registry: Registry, token: str, page) -> None:
    """`page(request, title, body, status)` renders inside the site layout."""
    enabled = len(token) >= 16
    key = hashlib.sha256(b"spare-tokens-admin:" + token.encode()).digest()

    def sign(value: str) -> str:
        return hmac.new(key, value.encode(), hashlib.sha256).hexdigest()

    def session(request: Request) -> str | None:
        raw = request.cookies.get("st_admin", "")
        expiry, _, mac = raw.partition(".")
        if enabled and expiry.isdigit() and int(expiry) > time.time() and hmac.compare_digest(mac, sign(expiry)):
            return raw
        return None

    def csrf(cookie: str) -> str:
        return sign("csrf:" + cookie)[:40]

    def missing(request: Request) -> Response:
        return page(request, "Page not found: Spare Tokens", NOT_FOUND, 404)

    def shell(request: Request, cookie: str, title: str, body: str, notice: str = "", status: int = 200) -> Response:
        note = f'<p class="notice" role="status">{e(notice)}</p>' if notice else ""
        bar = (f'<form method="post" action="/admin/logout" class="admin-bar"><a href="/admin">Review queue</a>'
               f'<input type="hidden" name="csrf" value="{csrf(cookie)}"><button class="btn small" type="submit">Sign out</button></form>')
        html = f'<section class="page-head"><div class="wrap"><p class="eyebrow">Administration</p><h1>{e(title)}</h1>{bar}{note}</div></section>' \
               f'<section class="flush"><div class="wrap admin">{body}</div></section>'
        return page(request, title + ": Spare Tokens admin", html, status)

    def guarded(handler):
        """Sign-in required; for POST, the form token must match the session."""
        async def wrapper(request: Request) -> Response:
            if not enabled:
                return missing(request)
            cookie = session(request)
            if cookie is None:
                return RedirectResponse("/admin", 303) if request.method == "POST" else login_page(request)
            form = {}
            if request.method == "POST":
                try:
                    form = await read_form(request)
                except RegistryError as err:
                    return shell(request, cookie, "Not accepted", f"<p>{e(str(err))}</p>", status=413)
                if not hmac.compare_digest(form.get("csrf", [""])[0], csrf(cookie)):
                    return shell(request, cookie, "Not accepted", "<p>That form had expired. Go back, reload and try again.</p>", status=403)
            return await handler(request, cookie, {k: v[0] for k, v in form.items()}, form)
        return wrapper

    def login_page(request: Request, error: str = "", status: int = 200) -> Response:
        err = f'<p class="err" role="alert">{e(error)}</p>' if error else ""
        return page(request, "Administrator sign-in: Spare Tokens", f"""
<section class="page-head"><div class="wrap narrow"><p class="eyebrow">Administration</p><h1>Administrator sign-in</h1>
<p class="lede">For the project's operator only. Volunteers do not need to sign in anywhere.</p></div></section>
<section class="flush"><div class="wrap narrow"><form method="post" action="/admin/login" class="card panel admin-form">
<label class="field"><span>Administrator token</span><input type="password" name="token" autocomplete="current-password" required></label>
{err}<button class="btn primary" type="submit">Sign in</button></form></div></section>""", status)

    @mcp.custom_route("/admin/login", methods=["POST"])
    async def login(request: Request) -> Response:
        if not enabled:
            return missing(request)
        ip, now = client_ip(request), time.time()
        recent = [t for t in _attempts.get(ip, []) if t > now - 600]
        if len(recent) >= 8:
            return login_page(request, "Too many attempts. Wait ten minutes.", 429)
        try:
            form = await read_form(request, 4000)
        except RegistryError:
            return login_page(request, "Sign-in failed.", 400)
        if not hmac.compare_digest(form.get("token", [""])[0].encode(), token.encode()):
            _attempts[ip] = recent + [now]
            return login_page(request, "That token is not correct.", 401)
        expiry = str(int(now + SESSION_SECONDS))
        response = RedirectResponse("/admin", 303)
        secure = request.headers.get("x-forwarded-proto", request.url.scheme).startswith("https")
        response.set_cookie("st_admin", f"{expiry}.{sign(expiry)}", max_age=SESSION_SECONDS, httponly=True,
                            samesite="strict", secure=secure, path="/admin")
        return response

    @mcp.custom_route("/admin/logout", methods=["POST"])
    @guarded
    async def logout(request, cookie, f, _):
        response = RedirectResponse("/", 303)
        response.delete_cookie("st_admin", path="/admin")
        return response

    # --- the queue ---------------------------------------------------------------------
    def queue_body(cookie: str) -> str:
        token_field = f'<input type="hidden" name="csrf" value="{csrf(cookie)}">'
        groups = []
        projects = registry.projects()
        for status, label in STATUSES.items():
            rows = [p for p in projects if p["status"] == status]
            if not rows:
                continue
            items = "".join(
                f'<li><a href="/admin/p/{p["id"]}">{e(p["title"])}</a> <span class="muted small">{e(CATEGORIES[p["category"]])} · '
                f'{e(p["source_org"] or SOURCE_KINDS[p["source_kind"]])} · {"shown publicly" if p["visible"] else "not public"}'
                f'{" · " + str(len(p["flags"])) + " flag(s)" if p["flags"] else ""}</span></li>' for p in rows)
            groups.append(f'<h2>{e(label)} <span class="muted small">({len(rows)})</span></h2><ul class="admin-list">{items}</ul>')
        known = {s["key"]: s for s in registry.sources()}
        srows = ""
        for src in discovery.load_sources():
            rec = known.get(src["key"], {})
            adapter_on = src.get("adapter") in discovery.ADAPTERS and src.get("enabled", True)
            state = ("No automatic retrieval: " + e(src.get("disabled_reason", "use manual submission."))) if not adapter_on else \
                (f'Failed {when(rec.get("last_attempt_at"))}: {e(rec.get("last_error") or "")} Last success: {when(rec.get("last_success_at"))}.'
                 if rec.get("last_error") else f'Last retrieved {when(rec.get("last_success_at"))}, {rec.get("last_count", 0)} listed.'
                 if rec.get("last_success_at") else "Not retrieved yet.")
            srows += f'<tr><td><a href="{e(src["url"])}" rel="noopener">{e(src["name"])}</a></td><td>{e(SOURCE_KINDS[src["kind"]])}</td><td>{state}</td></tr>'
        sug = "".join(
            f'<li><p><a href="{e(s["source_url"])}" rel="noopener nofollow">{e(s["source_url"])}</a> <span class="muted small">{when(s["at"])}</span></p>'
            f'<p><b>Task:</b> {e(s["task"])}</p><p><b>Inputs:</b> {e(s["inputs"])}</p><p><b>Benefit:</b> {e(s["benefit"])}</p>'
            f'<form method="post" action="/admin/suggestion/{s["id"]}" class="inline-form">{token_field}'
            f'<button class="btn small" name="do" value="record">Record as a discovered project</button> '
            f'<button class="btn small" name="do" value="dismiss">Dismiss</button></form></li>' for s in registry.suggestions())
        return f"""
<div class="admin-actions">
<form method="post" action="/admin/refresh" class="card panel admin-form">{token_field}
<h2>Refresh sources</h2><p class="muted small">Fetches each curated source once and records anything new as “Discovered”. Nothing is published or started.</p>
<button class="btn" type="submit">Refresh now</button></form>
<form method="post" action="/admin/submit-url" class="card panel admin-form">{token_field}
<h2>Add a source by address</h2>
<label class="field"><span>Public https address</span><input type="url" name="url" required maxlength="500" placeholder="https://"></label>
<button class="btn" type="submit">Fetch and record</button></form>
</div>
{"".join(groups) or '<p class="muted">The registry is empty. Refresh the sources or add an address.</p>'}
<h2>Sources</h2><div class="table-scroll"><table><thead><tr><th>Source</th><th>Kind</th><th>Retrieval</th></tr></thead><tbody>{srows}</tbody></table></div>
<h2>Suggestions from visitors <span class="muted small">({len(registry.suggestions())} new)</span></h2>
<ul class="admin-list suggestions">{sug or '<li class="muted">None waiting.</li>'}</ul>"""

    @mcp.custom_route("/admin", methods=["GET"])
    @guarded
    async def queue(request, cookie, f, _):
        return shell(request, cookie, "Review queue", queue_body(cookie))

    @mcp.custom_route("/admin/refresh", methods=["POST"])
    @guarded
    async def refresh(request, cookie, f, _):
        report = discovery.refresh(registry, draft=get_drafter())
        lines = "; ".join(f'{r["key"]}: ' + ("failed, " + r["note"] if r["ok"] is False else r["note"] if r["ok"] is None
                                              else f'{r["found"]} listed, {r["new"]} new') for r in report)
        return shell(request, cookie, "Review queue", queue_body(cookie), "Refresh finished. " + lines)

    @mcp.custom_route("/admin/submit-url", methods=["POST"])
    @guarded
    async def submit_url(request, cookie, f, _):
        try:
            c = discovery.manual_candidate(f.get("url", "").strip())
            c.update({k: v for k, v in get_drafter()(c).items() if not c.get(k)})
            pid, new = registry.upsert_candidate(c, actor="admin")
        except discovery.FetchError as err:
            return shell(request, cookie, "Review queue", queue_body(cookie), f"Not recorded. {err}")
        return RedirectResponse(f"/admin/p/{pid}?{'new' if new else 'known'}=1", 303)

    @mcp.custom_route("/admin/suggestion/{sid:int}", methods=["POST"])
    @guarded
    async def suggestion(request, cookie, f, _):
        sid = request.path_params["sid"]
        match = [s for s in registry.suggestions() if s["id"] == sid]
        if not match:
            return RedirectResponse("/admin", 303)
        s = match[0]
        if f.get("do") == "record":
            pid, _new = registry.upsert_candidate({
                "title": "Suggestion: " + s["task"][:80], "source_url": s["source_url"], "source_kind": "suggestion",
                "source_key": "suggestion", "source_ident": str(sid), "question": s["task"],
                "relevance": "As stated by the person who suggested it (not verified): " + s["benefit"],
                "inputs": [{"name": "As described by the suggester (not verified): " + s["inputs"], "url": ""}],
                "history_note": "Recorded from a visitor's suggestion. None of its statements has been verified."}, actor="admin")
            registry.resolve_suggestion(sid, "recorded", pid)
            return RedirectResponse(f"/admin/p/{pid}", 303)
        registry.resolve_suggestion(sid, "dismissed")
        return RedirectResponse("/admin", 303)

    # --- one project ---------------------------------------------------------------------
    def project_body(p: dict, cookie: str) -> str:
        t = f'<input type="hidden" name="csrf" value="{csrf(cookie)}">'
        pid = p["id"]

        def text(name, label, rows=2, hint=""):
            h = f'<small class="muted">{e(hint)}</small>' if hint else ""
            return f'<label class="field"><span>{e(label)}</span><textarea name="{name}" rows="{rows}">{e(p[name])}</textarea>{h}</label>'

        def select(name, label, options):
            opts = "".join(f'<option value="{k}"{" selected" if p[name] == k else ""}>{e(v)}</option>' for k, v in options.items())
            return f'<label class="field"><span>{e(label)}</span><select name="{name}">{opts}</select></label>'

        def checks(name, options, note=lambda k: ""):
            return "".join(f'<label class="check"><input type="checkbox" name="{name}" value="{k}"{" checked" if k in p[name] else ""}>'
                           f'<span>{e(v if isinstance(v, str) else v["label"])}{note(k)}</span></label>' for k, v in options.items())

        answers = p["proposal"].get("answers", {})
        prop = "".join(
            f'<dt>{e(q)}</dt><dd>{e(answers.get(k, {}).get("text", "Not drafted."))}'
            + "".join(f' <a class="small" href="{e(u)}" rel="noopener">[source]</a>' for u in answers.get(k, {}).get("sources", []) if u) + "</dd>"
            for k, q in QUESTIONS)
        flags = "".join(f'<li>{e(fl["note"])}</li>' for fl in p["flags"])
        check = ("Source reachable when last checked, " + when(p["source_checked_at"]) if p["source_check_ok"] else
                 "Source could NOT be reached when last checked, " + when(p["source_checked_at"]) + ". " + e(p["source_check_note"] or "")
                 ) if p["source_checked_at"] else "The source has not been checked by this server."
        moves = ""
        for target in sorted(TRANSITIONS[p["status"]]):
            why = registry.blockers(p, target)
            moves += (f'<button class="btn small" name="to" value="{target}"{" disabled" if why else ""}>{e(STATUSES[target])}</button>'
                      + (f'<small class="muted blocker">{e(STATUSES[target])}: {e(" ".join(why))}</small>' if why else ""))
        counts = registry.item_counts(pid)
        trials = registry.trials(pid)
        open_trial = next((x for x in trials if x["finished_at"] is None), None)
        trial_html = ""
        if open_trial:
            trial_html = f"""<div class="notice"><p><b>A trial is open</b> until {when(open_trial["expires_at"])}
({len(open_trial["item_ids"])} item(s), at most {open_trial["limits"]["max_results"]} answer(s)). Give this code only to the assistant(s) doing the trial:</p>
<p><code>{e(open_trial["code"])}</code></p>
<p class="small">Prompt: “Use the Spare Tokens connector. Join as (a nickname), then work on the mission <code>{e(p["slug"])}</code> with trial code
<code>{e(open_trial["code"])}</code> until no task remains.” Trial answers are kept apart from public counts.</p>
<form method="post" action="/admin/p/{pid}/trial-finish" class="admin-form">{t}
<label class="field"><span>Your own notes on the trial (kept with it)</span><textarea name="notes" rows="2"></textarea></label>
<button class="btn" type="submit">Finish the trial and write its summary</button></form></div>"""
        elif p["status"] == "ready_for_trial":
            lim = TRIAL_LIMITS
            trial_html = f"""<form method="post" action="/admin/p/{pid}/trial-start" class="admin-form inline-grid">{t}
<label class="field"><span>Items ({lim["max_items"][0]}–{lim["max_items"][1]})</span><input type="number" name="max_items" value="5" min="{lim["max_items"][0]}" max="{lim["max_items"][1]}"></label>
<label class="field"><span>Answers at most ({lim["max_results"][0]}–{lim["max_results"][1]})</span><input type="number" name="max_results" value="15" min="1" max="{lim["max_results"][1]}"></label>
<label class="field"><span>Minutes ({lim["minutes"][0]}–{lim["minutes"][1]})</span><input type="number" name="minutes" value="120" min="{lim["minutes"][0]}" max="{lim["minutes"][1]}"></label>
<button class="btn" type="submit">Start a bounded trial</button></form>"""
        for tr in [x for x in trials if x["finished_at"]]:
            s = tr["summary"]
            ref = (f'{s["reference"]["fields_matched"]} of {s["reference"]["fields_compared"]} fields matched reference answers' if s["reference"] else "no reference answers")
            timing = (f'median {s["timing"]["median_seconds"]} s per answer, {s["timing"]["total_seconds"]} s in total' if s["timing"] else "no timing recorded")
            outs = "".join(
                f'<tr><td>{r["item_id"]}</td><td>{e(r["status"])}</td><td><code>{e(json.dumps(r["fields"], ensure_ascii=False))}</code></td>'
                f'<td>{e("; ".join(r["checks"]["problems"]) or "passed")}</td></tr>' for r in registry.results(pid, trial_id=tr["id"]))
            trial_html += f"""<details class="card panel"><summary>Trial finished {when(tr["finished_at"])}: {s["answers_received"]} answer(s) on {s["items_in_trial"]} item(s)</summary>
<p>{e(s["assessment"])}</p>
<ul><li>{s["answers_failing_checks"]} answer(s) failed mechanical checks; {s["field_disagreements"]} recorded field disagreement(s).</li>
<li>{s["items_agreed"]} item(s) agreed, {s["items_without_agreement"]} without agreement, {s["items_with_enough_answers"]} with enough answers.</li>
<li>Reference: {ref}. Timing: {timing}.</li><li>{e(s["resources"])}</li></ul>
{f'<p><b>Administrator notes:</b> {e(tr["notes"])}</p>' if tr["notes"] else ""}
<div class="table-scroll"><table><thead><tr><th>Item</th><th>Status</th><th>Output</th><th>Checks</th></tr></thead><tbody>{outs}</tbody></table></div></details>"""
        history = "".join(f'<li><span class="muted small">{when(h["at"])} · {e(h["actor"])}</span> {e(h["action"])}'
                          + (f' <b>{e(STATUSES.get(h["from_status"], h["from_status"] or "—"))} → {e(STATUSES.get(h["to_status"], h["to_status"]))}</b>' if h["to_status"] else "")
                          + (f': {e(h["note"])}' if h["note"] else "") + "</li>" for h in registry.history(pid))
        audit = "".join(f'<li><span class="muted small">{when(a["at"])} · {e(a["actor"])}{" · trial" if a["trial_id"] else ""}</span> {e(a["event"])} '
                        f'<code>{e(json.dumps(a["detail"], ensure_ascii=False)[:300])}</code></li>' for a in registry.audit(pid, limit=60))
        unavailable = lambda k: "" if verify.METHODS[k]["available"] else f' <small class="muted">(unavailable: {e(verify.METHODS[k]["missing"])})</small>'
        cap_note = lambda k: "" if k in SUPPORTED_CAPABILITIES else ' <small class="muted">(not supported here)</small>'
        return f"""
<p><span class="status {'consensus' if p['status'] in ('active', 'completed', 'approved') else 'review' if p['status'] in ('rejected', 'needs_clarification') else 'in_progress'}">{e(STATUSES[p["status"]])}</span>
<span class="muted small"> {"Shown on the public site" if p["visible"] else "Not shown on the public site"} · discovered {when(p["discovered_at"])}</span>
{f' · <a href="/missions/{e(p["slug"])}">public page</a>' if p["visible"] else ""}</p>

<h2>Source evidence</h2>
<p><a href="{e(p["source_url"])}" rel="noopener">{e(p["source_url"] or "No address recorded")}</a> · {e(p["source_org"])} · {e(SOURCE_KINDS[p["source_kind"]])}</p>
<p class="{"muted small" if p["source_check_ok"] else "notice"}">{check}</p>
<p><b>The source's own objective:</b> {e(p["source_objective"] or "Not recorded.")}</p>
{f'<ul class="notice">{flags}</ul>' if flags else ""}

<h2>Drafted proposal <span class="muted small">({e(p["proposal"].get("drafted_by", "not drafted"))})</span></h2>
<dl class="admin-dl">{prop}</dl>

<h2>Move it</h2>
<form method="post" action="/admin/p/{pid}/status" class="admin-form">{t}
<label class="field"><span>Reason or note (required to reject or to ask for clarification)</span><textarea name="note" rows="2"></textarea></label>
<div class="moves">{moves or '<span class="muted">No further moves from this status.</span>'}</div></form>
<form method="post" action="/admin/p/{pid}/public" class="admin-form">{t}
<button class="btn small" name="public" value="{0 if p["public"] else 1}">{"Hide from the public site" if p["public"] else "Show on the public site as a proposal"}</button>
<small class="muted">Active, paused and completed projects are always shown.</small></form>

<h2>Trial</h2>
<p class="muted small">{counts["total"]} work item(s) loaded. A trial uses the first items, with limits fixed before it starts.</p>
{trial_html or '<p class="muted">A trial can start once the project is “Ready for trial”.</p>'}

<h2>Scope</h2>
<form method="post" action="/admin/p/{pid}/edit" class="admin-form">{t}
{text("title", "Title", 1)}{select("category", "Humanitarian category", CATEGORIES)}{select("source_kind", "Kind of source", SOURCE_KINDS)}
{text("source_url", "Original source address", 1)}{text("source_org", "Source organisation", 1)}
{text("source_objective", "The source's own objective", 3, "What the source set out to do, in its words. Not Spare Tokens' task.")}
{text("challenge", "The larger challenge", 3)}
{text("question", "The narrowly defined question for volunteers", 3)}
{text("relevance", "Why the output might be useful (hoped for, not demonstrated)", 3)}
{text("intended_users", "Intended users of the output", 2)}
{text("relationship", "Actual relationship with the source's authors", 2, "Say “None” if there is none.")}
{text("access_conditions", "Data access and reuse conditions", 3)}
{select("track", "Capability track", TRACKS)}
<fieldset><legend>Required assistant capabilities</legend>{checks("capabilities", CAPABILITIES, cap_note)}</fieldset>
{text("output_format", "Expected output format", 2)}
<fieldset><legend>Verification methods</legend>{checks("verification", verify.METHODS, unavailable)}</fieldset>
{text("limitations", "Known limitations", 3)}
{text("workload_estimate", "Estimated workload", 2)}{text("workload_basis", "What the estimate is based on", 2, "Say whether it comes from a trial or is a guess.")}
<label class="check"><input type="checkbox" name="practice" value="1"{" checked" if p["practice"] else ""}><span>Practice project (a benchmark or exercise, not humanitarian impact)</span></label>
{text("practice_note", "Practice note shown publicly", 2)}
<label class="field"><span>Available documents, code and datasets (JSON list of name, url, kind, access)</span><textarea name="inputs" rows="5" class="mono">{e(json.dumps(p["inputs"], indent=1, ensure_ascii=False))}</textarea></label>
<label class="field"><span>Field list (JSON: name, type, label, options, required, needs_passage, compare)</span><textarea name="output_schema" rows="8" class="mono">{e(json.dumps(p["output_schema"], indent=1, ensure_ascii=False))}</textarea></label>
<label class="field"><span>Acceptance rule (JSON: replicas, quorum, max_replicas)</span><textarea name="acceptance" rows="2" class="mono">{e(json.dumps(p["acceptance"]))}</textarea></label>
<label class="field"><span>Note for the review history</span><input type="text" name="note" maxlength="300"></label>
<button class="btn primary" type="submit">Save the scope</button></form>

<h2>Work items</h2>
<p class="muted small">{counts["total"]} loaded: {counts["accepted"]} accepted, {counts["flagged"]} flagged, {counts["open"]} open. Only load text whose reuse conditions permit it.</p>
<form method="post" action="/admin/p/{pid}/items" class="admin-form">{t}
<label class="field"><span>Add items (JSON list of ident, title, text, source_url, locator, optional reference)</span><textarea name="items" rows="5" class="mono"></textarea></label>
<button class="btn" type="submit">Load items</button></form>

<h2>Review history</h2><ul class="admin-list">{history}</ul>
<h2>Audit trail <span class="muted small">(latest 60)</span></h2><ul class="admin-list">{audit or '<li class="muted">No work recorded.</li>'}</ul>"""

    def project_page(request, cookie, pid: int, notice: str = "", status: int = 200) -> Response:
        p = registry.project(pid)
        if p is None:
            return shell(request, cookie, "No such project", '<p><a href="/admin">Back to the queue</a></p>', status=404)
        return shell(request, cookie, p["title"], project_body(p, cookie), notice, status)

    def action(path: str):
        def wrap(fn):
            @mcp.custom_route(path, methods=["POST"])
            @guarded
            async def handler(request, cookie, f, multi):
                pid = request.path_params["pid"]
                try:
                    notice = fn(pid, f, multi) or "Saved."
                except RegistryError as err:
                    return project_page(request, cookie, pid, "Not done. " + str(err), 400)
                except (json.JSONDecodeError, TypeError, KeyError):
                    return project_page(request, cookie, pid, "Not done. One of the JSON boxes is not valid JSON of the expected shape.", 400)
                return project_page(request, cookie, pid, notice)
            return handler
        return wrap

    @mcp.custom_route("/admin/p/{pid:int}", methods=["GET"])
    @guarded
    async def project(request, cookie, f, _):
        q = request.query_params
        note = "Recorded as a new discovered project." if "new" in q else "That address was already in the registry." if "known" in q else ""
        return project_page(request, cookie, request.path_params["pid"], note)

    @action("/admin/p/{pid:int}/edit")
    def edit(pid, f, multi):
        changes = {k: f[k] for k in f if k not in ("csrf", "note", "inputs", "output_schema", "acceptance", "capabilities", "verification")}
        changes.update(inputs=json.loads(f.get("inputs") or "[]"), output_schema=json.loads(f.get("output_schema") or "[]"),
                       acceptance={k: int(v) for k, v in json.loads(f.get("acceptance") or "{}").items()},
                       capabilities=multi.get("capabilities", []), verification=multi.get("verification", []), practice="practice" in f)
        registry.edit(pid, changes, "admin", f.get("note", ""))

    @action("/admin/p/{pid:int}/status")
    def status(pid, f, multi):
        p = registry.transition(pid, f.get("to", ""), "admin", f.get("note", ""))
        return f"Status is now “{STATUSES[p['status']]}”."

    @action("/admin/p/{pid:int}/public")
    def public(pid, f, multi):
        registry.edit(pid, {"public": f.get("public") == "1"}, "admin")

    @action("/admin/p/{pid:int}/items")
    def items(pid, f, multi):
        return f"Loaded {registry.add_items(pid, json.loads(f.get('items') or '[]'), 'admin')} new item(s)."

    @action("/admin/p/{pid:int}/trial-start")
    def trial_start(pid, f, multi):
        registry.start_trial(pid, f, "admin")
        return "Trial started. Its code is shown below."

    @action("/admin/p/{pid:int}/trial-finish")
    def trial_finish(pid, f, multi):
        open_trials = registry.trials(pid, finished=False)
        if not open_trials:
            raise RegistryError("No trial is open.")
        registry.finish_trial(open_trials[0]["id"], "admin", f.get("notes", ""))
        return "Trial finished. Its summary is below."


NOT_FOUND = """<section class="page-head center"><div class="wrap narrow"><p class="eyebrow">Error 404</p>
<h1>That page is not here</h1><div class="actions center"><a class="btn primary" href="/">Go to the home page</a></div></div></section>"""
