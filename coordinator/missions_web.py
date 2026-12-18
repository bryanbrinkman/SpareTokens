"""Public pages for research missions: the list by cause, one page per mission, and the
"Suggest a problem" form. Only projects an administrator has made public appear here."""

from __future__ import annotations

import hashlib
import hmac
import json
import secrets
import time
from html import escape as e
from urllib.parse import urlsplit

from starlette.requests import Request
from starlette.responses import Response

from . import verify
from .admin import client_ip, read_form, when
from .pages import icon
from .registry import CAPABILITIES, CATEGORIES, SOURCE_KINDS, STATUSES, TRACKS, Registry, RegistryError

STAGES = {
    "proposed": ("Proposed", "amber", "Under review. Not open for contributions, and it may never be."),
    "practice": ("Practice", "amber", "An exercise or benchmark. Results are not humanitarian impact."),
    "active": ("Active", "green", "Open for contributions."),
    "completed": ("Completed", "green", "The defined deliverable is finished."),
    "closed": ("Closed", "", "No longer running."),
}
SUGGEST_LIMITS = {"source_url": 500, "task": 1200, "inputs": 1200, "benefit": 1200}
PER_IP_PER_HOUR, PER_DAY, MIN_SECONDS = 3, 60, 4
_form_key = secrets.token_bytes(32)
_recent: dict[str, list[float]] = {}
_today: list[float] = []


def day(ts) -> str:
    return time.strftime("%d %b %Y", time.gmtime(ts)) if ts else "never"


def pill(p: dict) -> str:
    label, tone, _ = STAGES[p["stage"]]
    return f'<span class="pill {tone}">{label}</span>'


def source_line(p: dict) -> str:
    if not p["source_checked_at"]:
        return "The source address has not been checked by this site."
    if p["source_check_ok"]:
        return f"Source last checked {day(p['source_checked_at'])}."
    return f"The source could not be reached when last checked, on {day(p['source_checked_at'])}. The details here may be out of date."


def card(p: dict) -> str:
    return f"""<article class="project-card mission-card">
<div class="tags">{pill(p)}<span class="pill">{e(STATUSES[p["status"]])}</span><span class="pill">{e(TRACKS[p["track"]])}</span></div>
<h3><a href="/missions/{e(p["slug"])}">{e(p["title"])}</a></h3>
<p>{e(p["question"] or "The task has not been defined yet.")}</p>
<p class="muted small">Source: {e(p["source_org"] or "not recorded")} · {e(SOURCE_KINDS[p["source_kind"]])} · {source_line(p)}</p>
</article>"""


def index(registry: Registry, site, pilot: dict) -> str:
    visible = registry.projects(public_only=True)
    groups = ""
    for key, label in CATEGORIES.items():
        rows = [p for p in visible if p["category"] == key]
        extra = ""
        if key == "neglected_diseases":      # the existing pilot keeps its place and its disclosures
            extra = f"""<article class="project-card mission-card">
<div class="tags"><span class="pill amber">Practice</span><span class="pill green">Open for contributions</span><span class="pill amber">Fictional data</span><span class="pill">Read and check</span></div>
<h3><a href="/projects">{e(site.project_name)}</a></h3>
<p>The fictional-data pilot. Volunteers' assistants extract six structured fields and a one-sentence summary from invented study summaries, to test the method.</p>
<p class="muted small">{pilot["accepted"]} of {pilot["papers"]} papers at consensus · {pilot["submissions"]} contributions · every study is invented, so nothing here is a research result.
<a href="/join">Start contributing</a> · <a href="/explore">Explore the papers</a></p></article>"""
        if rows or extra:
            groups += f'<h2 class="group-title" id="{key}">{e(label)}</h2><div class="missions">{extra}{"".join(card(p) for p in rows)}</div>'
    none = "" if visible else ('<p class="notice">No mission beyond the pilot has been published yet. Candidates found in public sources are '
                               "reviewed by the operator, and trialled on a small scale, before they appear here.</p>")
    legend = "".join(f'<li><span class="pill {tone}">{label}</span> {e(text)}</li>' for label, tone, text in STAGES.values() if label != "Closed")
    return f"""
<section class="page-head"><div class="wrap">
<p class="eyebrow">Research missions</p>
<h1>Well-defined work, sourced from public research</h1>
<p class="lede">Each mission is a narrow, checkable task drawn from a public source. A mission page says what the task is, how
results are checked, and where the source's own aims end and Spare Tokens' smaller task begins. Hoped-for usefulness is
labelled as hoped for.</p>
</div></section>
<section class="flush"><div class="wrap">
<ul class="stage-legend">{legend}</ul>
{none}{groups}
<aside class="export" id="suggest">
<div><h2>Know a problem that fits?</h2>
<p>If a public source describes work that could be split into small, checkable reading tasks, tell the operator.
Suggestions are read by a person and are never published automatically.</p></div>
<a class="btn" href="/missions/suggest">Suggest a problem</a>
</aside>
</div></section>"""


def detail(registry: Registry, p: dict) -> str:
    label, tone, stage_note = STAGES[p["stage"]]
    counts = registry.item_counts(p["id"])
    inputs = "".join(
        f'<li>{f"""<a href="{e(i["url"])}" rel="noopener">{e(i.get("name", i["url"]))}</a>""" if i.get("url") else e(i.get("name", ""))}'
        f'{" · " + e(i["kind"]) if i.get("kind") else ""}{" · " + e(i["access"]) if i.get("access") else ""}</li>' for i in p["inputs"]) \
        or "<li>None recorded yet.</li>"
    caps = "".join(f"<li>{e(CAPABILITIES[c])}</li>" for c in p["capabilities"]) or "<li>Not decided yet.</li>"
    methods = "".join(f'<li><b>{e(verify.METHODS[m]["label"])}.</b> {e(verify.METHODS[m]["description"])}'
                      f'{"" if verify.METHODS[m]["available"] else " <i>Not available on this site yet.</i>"}</li>' for m in p["verification"]) \
        or "<li>Not decided yet.</li>"
    fields = "".join(f'<tr><td>{e(f.get("label", f["name"]))}</td><td>{e(f["type"])}{": " + e(", ".join(f["options"])) if f.get("options") else ""}</td>'
                     f'<td>{"Yes" if f.get("needs_passage") else "No"}</td><td>{"Yes" if f.get("compare", True) and f["type"] != "text" else "No"}</td></tr>'
                     for f in p["output_schema"])
    acc = p["acceptance"]
    rule = (f"An item is accepted when at least {acc['replicas']} answers have passed the mechanical checks and, on every compared field, "
            f"one answer was given by at least {acc['quorum']} volunteers and by more than half of them. After {acc['max_replicas']} answers "
            "without that, the item is flagged for future human review and is not published. No accepted output has been reviewed by a person.")
    trials = ""
    for t in registry.trials(p["id"], finished=True):
        s = t["summary"]
        trials += f"""<div class="callout"><p><b>Trial result, not public contributions.</b> Finished {day(t["finished_at"])}:
{s["answers_received"]} answer(s) on {s["items_in_trial"]} item(s) from {s["volunteers"]} assistant(s). {e(s["assessment"])}</p>
{f'<p class="small">{e(t["notes"])}</p>' if t["notes"] else ""}</div>"""
    accepted = [i for i in registry.items(p["id"]) if i["status"] == "accepted"][:25]
    outs = "".join(f'<li><b>{e(i["title"])}</b> <span class="muted small">{e(i["ident"])}</span><br><code>{e(json.dumps(i["outcome"], ensure_ascii=False))}</code></li>' for i in accepted)
    progress = ""
    if p["stage"] in ("active", "completed") or counts["results"]:
        pct = round(100 * counts["accepted"] / counts["total"]) if counts["total"] else 0
        progress = f"""<h2 id="progress">Progress toward the deliverable</h2>
<p><b class="num">{counts["accepted"]}</b> of <b class="num">{counts["total"]}</b> items accepted · {counts["flagged"]} flagged for future human review · {counts["results"]} answers received.</p>
<div class="meter" role="img" aria-label="{pct}% of items accepted"><i style="width:{pct}%"></i></div>
<h3>Accepted outputs</h3><ul class="outputs">{outs or "<li>None yet.</li>"}</ul>
<h3>Unresolved</h3><p>{counts["flagged"]} item(s) could not be agreed and are unpublished. {counts["open"]} item(s) are still open.</p>"""
    else:
        progress = '<h2 id="progress">Progress toward the deliverable</h2><p>None. This mission is not open for contributions, and no public work has been done on it.</p>'
    history = "".join(f'<li><span class="muted small">{day(h["at"])}</span> {e(STATUSES.get(h["to_status"], h["to_status"]))}</li>'
                      for h in registry.history(p["id"]) if h["to_status"])
    practice = f'<p class="notice"><b>Practice project.</b> {e(p["practice_note"] or "This is an exercise. Its results do not represent humanitarian impact.")}</p>' if p["practice"] else ""
    text = lambda v, missing="Not established yet.": e(v) if v else f'<span class="muted">{missing}</span>'
    return f"""
<section class="page-head"><div class="wrap narrow">
<p class="eyebrow"><a href="/missions">Research missions</a> · {e(CATEGORIES[p["category"]])}</p>
<h1>{e(p["title"])}</h1>
<div class="tags"><span class="pill {tone}">{label}</span><span class="pill">{e(STATUSES[p["status"]])}</span><span class="pill">{e(TRACKS[p["track"]])}</span></div>
<p class="lede">{e(stage_note)}</p>
</div></section>
<section class="flush"><div class="wrap narrow prose">
{practice}
<h2 id="challenge">The larger challenge</h2><p>{text(p["challenge"])}</p>
<h2 id="task">The task volunteers would help complete</h2><p>{text(p["question"], "The task has not been defined yet.")}</p>
<p><b>Expected output:</b> {text(p["output_format"])}</p>
<h2 id="why">Why the output might be useful</h2>
<p>{text(p["relevance"])}</p>
<p class="muted small">This is a hoped-for use, not a demonstrated outcome. Nothing on this page claims that the work has helped anyone.</p>
<p><b>Intended users:</b> {text(p["intended_users"])}</p>
<h2 id="source">The original source</h2>
<p>{f'<a href="{e(p["source_url"])}" rel="noopener">{e(p["source_url"])}</a>' if p["source_url"] else "No address recorded."} · {e(p["source_org"])} · {e(SOURCE_KINDS[p["source_kind"]])}</p>
<p><b>The source's own objective:</b> {text(p["source_objective"], "Not recorded.")}</p>
<p><b>Relationship with the source's authors:</b> {text(p["relationship"], "None. This project was found in public material. The source's authors have not been contacted, and have not reviewed, requested or endorsed it.")}</p>
<p class="muted small">{source_line(p)} First recorded {day(p["discovered_at"])}.</p>
<h2 id="inputs">Documents, code and data</h2><ul>{inputs}</ul>
<p><b>Access and reuse conditions:</b> {text(p["access_conditions"])}</p>
<h2 id="capabilities">What an assistant needs to be able to do</h2><ul>{caps}</ul>
<h2 id="checks">How results are checked</h2><ul>{methods}</ul>
{f'<div class="table-scroll"><table><thead><tr><th>Field</th><th>Answer</th><th>Needs a quoted passage</th><th>Compared between volunteers</th></tr></thead><tbody>{fields}</tbody></table></div><p>{rule}</p>' if fields else ""}
{trials}
{progress}
<h2 id="limits">Known limitations</h2><p>{text(p["limitations"])}</p>
<p><b>Estimated workload:</b> {text(p["workload_estimate"], "No estimate.")} {f'<span class="muted">Basis: {e(p["workload_basis"])}</span>' if p["workload_basis"] else ""}</p>
<h2 id="status">Status history</h2><ul>{history}</ul>
</div></section>"""


def suggest_form(stamp: str, values: dict | None = None, error: str = "") -> str:
    v = values or {}
    val = lambda k: e(v.get(k, ""))
    err = f'<p class="err" role="alert">{e(error)}</p>' if error else ""
    return f"""
<section class="page-head"><div class="wrap narrow">
<p class="eyebrow"><a href="/missions">Research missions</a></p>
<h1>Suggest a problem</h1>
<p class="lede">Point the operator to a public source describing work that could be divided into small, checkable tasks.
A person reads every suggestion. Nothing you send is published, and nothing starts automatically.</p>
</div></section>
<section class="flush"><div class="wrap narrow">
<form method="post" action="/missions/suggest" class="card panel admin-form suggest-form">
{err}
<label class="field"><span>Source address (a public https page)</span><input type="url" name="source_url" required maxlength="{SUGGEST_LIMITS["source_url"]}" placeholder="https://" value="{val("source_url")}"></label>
<label class="field"><span>Proposed task</span><textarea name="task" rows="3" required maxlength="{SUGGEST_LIMITS["task"]}">{val("task")}</textarea><small class="muted">What exactly would a volunteer's assistant read and produce?</small></label>
<label class="field"><span>Available inputs</span><textarea name="inputs" rows="3" required maxlength="{SUGGEST_LIMITS["inputs"]}">{val("inputs")}</textarea><small class="muted">Which documents or data are public, and under what conditions?</small></label>
<label class="field"><span>Intended benefit</span><textarea name="benefit" rows="3" required maxlength="{SUGGEST_LIMITS["benefit"]}">{val("benefit")}</textarea><small class="muted">Who could use the result, and for what?</small></label>
<label class="field hp" aria-hidden="true"><span>Leave this empty</span><input type="text" name="website" tabindex="-1" autocomplete="off"></label>
<input type="hidden" name="stamp" value="{stamp}">
<p class="muted small">Do not include personal or confidential information. Only these four answers and the time are stored; no name, email or address is kept.</p>
<button class="btn primary" type="submit">Send suggestion</button>
</form></div></section>"""


THANKS = """
<section class="page-head center"><div class="wrap narrow"><p class="eyebrow">Research missions</p>
<h1>Thank you. Your suggestion was received.</h1>
<p class="lede">A person will read it. It is not published, and it does not become a mission unless the operator reviews the source and a small trial works.</p>
<div class="actions center"><a class="btn primary" href="/missions">Back to research missions</a></div></div></section>"""


def register(mcp, registry: Registry, site, page, pilot_totals) -> None:
    def stamp() -> str:
        now = str(int(time.time()))
        return now + "." + hmac.new(_form_key, now.encode(), hashlib.sha256).hexdigest()[:24]

    def stamp_age(value: str) -> float | None:
        ts, _, mac = value.partition(".")
        if ts.isdigit() and hmac.compare_digest(mac, hmac.new(_form_key, ts.encode(), hashlib.sha256).hexdigest()[:24]):
            return time.time() - int(ts)
        return None

    @mcp.custom_route("/missions", methods=["GET"])
    async def missions(request: Request) -> Response:
        return page(request, "Research missions: Spare Tokens",
                    index(registry, site, pilot_totals()), path="/missions",
                    description="Narrow, checkable research tasks sourced from public material, organised by humanitarian cause.")

    @mcp.custom_route("/missions/suggest", methods=["GET", "POST"])
    async def suggest(request: Request) -> Response:
        title = "Suggest a problem: Spare Tokens"
        if request.method == "GET":
            return page(request, title, suggest_form(stamp()), path="/missions/suggest")
        try:
            form = {k: v[0].strip() for k, v in (await read_form(request, 20_000)).items()}
        except RegistryError:
            return page(request, title, suggest_form(stamp(), error="That form is too large."), status=413)
        values = {k: form.get(k, "") for k in SUGGEST_LIMITS}
        retry = lambda msg, status=400: page(request, title, suggest_form(stamp(), values, msg), status=status)
        if form.get("website"):                       # filled only by automated form-fillers
            return page(request, title, THANKS)       # look successful, store nothing
        age = stamp_age(form.get("stamp", ""))
        if age is None or age > 6 * 3600:
            return retry("This form had expired. Please send it again.")
        if age < MIN_SECONDS:
            return retry("That was sent too quickly. Please check your answers and send again.", 429)
        for key, limit in SUGGEST_LIMITS.items():
            if not values[key]:
                return retry("Please fill in all four answers.")
            if len(values[key]) > limit:
                return retry(f"One of the answers is longer than {limit} characters.")
        parts = urlsplit(values["source_url"])
        if parts.scheme != "https" or "." not in (parts.hostname or ""):
            return retry("The source address must be a public https address.")
        now, ip = time.time(), hashlib.sha256(_form_key + client_ip(request).encode()).hexdigest()
        mine = [t for t in _recent.get(ip, []) if t > now - 3600]
        _today[:] = [t for t in _today if t > now - 86400]
        if len(mine) >= PER_IP_PER_HOUR or len(_today) >= PER_DAY:
            return retry("Too many suggestions have been sent recently. Please try again later.", 429)
        _recent[ip] = mine + [now]
        _today.append(now)
        registry.add_suggestion(values["source_url"], values["task"], values["inputs"], values["benefit"])
        return page(request, title, THANKS)

    @mcp.custom_route("/missions/{slug}", methods=["GET"])
    async def mission(request: Request) -> Response:
        p = registry.project(request.path_params["slug"])
        if p is None or not p["visible"]:
            return page(request, "Page not found: Spare Tokens", None, status=404)
        return page(request, f"{p['title']}: Spare Tokens research mission", detail(registry, p), path=f"/missions/{p['slug']}",
                    description=(p["question"] or p["title"])[:200])
