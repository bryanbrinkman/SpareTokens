"""The public web page: what the project is, how to take part, and the results so far.

Everything volunteers supply (handles, findings, interventions, countries) is escaped
before it reaches the page.
"""

from __future__ import annotations

from html import escape

from .store import MAX_REPLICAS, QUORUM, TARGET_REPLICAS

DISEASES = {
    "buruli_ulcer": "Buruli ulcer",
    "chagas": "Chagas disease",
    "dengue": "Dengue",
    "human_african_trypanosomiasis": "Sleeping sickness",
    "leishmaniasis": "Leishmaniasis",
    "leprosy": "Leprosy",
    "lymphatic_filariasis": "Lymphatic filariasis",
    "onchocerciasis": "River blindness",
    "rabies": "Rabies",
    "schistosomiasis": "Schistosomiasis",
    "soil_transmitted_helminths": "Intestinal worms",
    "trachoma": "Trachoma",
    "other": "Another disease",
}
DESIGNS = {
    "rct": "Randomised trial",
    "cohort": "Cohort study",
    "case_control": "Case-control study",
    "cross_sectional": "Cross-sectional survey",
    "case_series": "Case series",
    "modelling": "Modelling study",
    "review": "Review of other studies",
    "lab_or_animal": "Lab or animal study",
    "other": "Another kind of study",
}
OUTCOMES = {
    "favourable": ("Worked", "good"),
    "unfavourable": ("Did not work", "bad"),
    "mixed_or_inconclusive": ("Mixed or unclear", "mixed"),
    "not_applicable": ("Nothing was tested", "none"),
}

CSS = """
:root {
  --ink:#1c2321; --muted:#5d6b66; --line:#d9dfdc; --bg:#f6f7f4; --card:#fff;
  --accent:#0b6e4f; --accent-ink:#fff; --soft:#e6f1ec;
  --wait:#b9c4bf; --review:#b7791f; --review-soft:#fbf1dc; --bad:#a23b3b;
}
@media (prefers-color-scheme: dark) {
  :root {
    --ink:#e8ece9; --muted:#9aa8a2; --line:#2e3835; --bg:#131816; --card:#1b2220;
    --accent:#5ec9a1; --accent-ink:#0c1512; --soft:#1d2f28;
    --wait:#46534e; --review:#e0a84a; --review-soft:#33291a; --bad:#e08a8a;
  }
}
* { box-sizing:border-box; }
html { scroll-behavior:smooth; }
body { margin:0; font:17px/1.55 system-ui, -apple-system, "Segoe UI", sans-serif; color:var(--ink); background:var(--bg); }
main { max-width:920px; margin:0 auto; padding:0 16px 72px; }
a { color:var(--accent); }
h1 { font-size:clamp(1.8rem, 5vw, 2.6rem); line-height:1.15; margin:0 0 14px; text-wrap:balance; letter-spacing:-.01em; }
h2 { font-size:1.4rem; line-height:1.25; margin:0 0 6px; text-wrap:balance; }
h3 { font-size:1rem; margin:0 0 4px; }
p { margin:0 0 12px; max-width:68ch; }
section { padding:40px 0 0; }
.sub { color:var(--muted); margin-bottom:18px; }
.eyebrow { font-size:.8rem; font-weight:600; letter-spacing:.08em; text-transform:uppercase; color:var(--accent); margin:0 0 10px; }

nav { display:flex; flex-wrap:wrap; gap:4px 18px; padding:14px 0; font-size:.92rem; border-bottom:1px solid var(--line); }
nav a { text-decoration:none; color:var(--muted); }
nav a:hover { color:var(--accent); }
nav b { margin-right:auto; }

.hero { padding-top:44px; }
.hero p { font-size:1.12rem; }
.actions { display:flex; flex-wrap:wrap; gap:10px; margin-top:20px; }
.btn { display:inline-block; padding:10px 18px; border-radius:8px; border:1px solid var(--accent); font-weight:600; text-decoration:none; }
.btn.primary { background:var(--accent); color:var(--accent-ink); }
.notice { margin-top:22px; padding:12px 16px; border-radius:8px; background:var(--review-soft); border:1px solid var(--review); font-size:.95rem; }
.notice p { margin:0; }

.steps { list-style:none; margin:0; padding:0; display:grid; gap:12px; grid-template-columns:repeat(auto-fit, minmax(200px, 1fr)); counter-reset:step; }
.steps li { counter-increment:step; background:var(--card); border:1px solid var(--line); border-radius:10px; padding:16px; font-size:.95rem; }
.steps li::before { content:counter(step); display:grid; place-items:center; width:30px; height:30px; border-radius:50%; background:var(--accent); color:var(--accent-ink); font-weight:700; margin-bottom:10px; }
.steps p { margin:0; color:var(--muted); }

.panel { background:var(--card); border:1px solid var(--line); border-radius:10px; padding:18px; }
.headline { font-size:1.15rem; margin:0 0 12px; }
.headline b { font-size:1.9rem; font-variant-numeric:tabular-nums; }
.bar { display:flex; height:14px; border-radius:7px; overflow:hidden; background:var(--line); gap:2px; }
.bar i { display:block; min-width:0; }
.bar .done { background:var(--accent); }
.bar .check { background:var(--review); }
.bar .wait { background:var(--wait); }
.legend { list-style:none; display:flex; flex-wrap:wrap; gap:8px 22px; margin:14px 0 0; padding:0; font-size:.92rem; }
.legend li { display:flex; align-items:baseline; gap:8px; }
.legend i { width:10px; height:10px; border-radius:3px; flex:none; }
.legend b { font-variant-numeric:tabular-nums; }
.legend span { color:var(--muted); }
.people { margin:14px 0 0; color:var(--muted); font-size:.92rem; }

.cards { display:grid; gap:12px; }
.paper { background:var(--card); border:1px solid var(--line); border-radius:10px; padding:16px 18px; }
.paper h3 { font-size:1.05rem; }
.tags { display:flex; flex-wrap:wrap; gap:6px; margin:6px 0 12px; }
.tag { font-size:.75rem; border:1px solid var(--line); border-radius:4px; padding:1px 6px; color:var(--muted); white-space:nowrap; }
.tag.good { border-color:var(--accent); color:var(--accent); }
.tag.bad { border-color:var(--bad); color:var(--bad); }
.tag.mixed { border-color:var(--review); color:var(--review); }
dl.facts { display:grid; grid-template-columns:repeat(auto-fit, minmax(150px, 1fr)); gap:10px 18px; margin:0; }
dl.facts dt { font-size:.75rem; text-transform:uppercase; letter-spacing:.05em; color:var(--muted); }
dl.facts dd { margin:0; overflow-wrap:break-word; hyphens:auto; }
dl.facts div { min-width:0; }
.finding { margin:14px 0 0; padding-left:12px; border-left:3px solid var(--soft); color:var(--muted); font-size:.95rem; }

ul.rows { list-style:none; margin:0; padding:0; background:var(--card); border:1px solid var(--line); border-radius:10px; }
ul.rows li { display:flex; flex-wrap:wrap; align-items:center; justify-content:space-between; gap:6px 16px; padding:11px 16px; border-bottom:1px solid var(--line); }
ul.rows li:last-child { border-bottom:0; }
ul.rows .title { flex:1 1 260px; min-width:0; }
.count { display:flex; align-items:center; gap:8px; color:var(--muted); font-size:.88rem; }
.dots { flex:none; }
.dots { display:flex; gap:4px; }
.dots i { width:10px; height:10px; border-radius:50%; border:1.5px solid var(--wait); }
.dots i.on { background:var(--accent); border-color:var(--accent); }
.empty { padding:16px 18px; color:var(--muted); background:var(--card); border:1px dashed var(--line); border-radius:10px; }
h3.group { margin:26px 0 10px; font-size:1.05rem; }
h3.group small { font-weight:400; color:var(--muted); margin-left:6px; }

.scroll { overflow-x:auto; background:var(--card); border:1px solid var(--line); border-radius:10px; }
table { border-collapse:collapse; width:100%; font-size:.93rem; }
th, td { text-align:left; padding:10px 14px; border-bottom:1px solid var(--line); vertical-align:top; }
th { font-size:.75rem; text-transform:uppercase; letter-spacing:.05em; color:var(--muted); }
tr:last-child td { border-bottom:0; }
td.n, th.n { text-align:right; font-variant-numeric:tabular-nums; }

ol.join { margin:0; padding-left:22px; }
ol.join li { margin-bottom:14px; padding-left:4px; }
.copy { display:flex; flex-wrap:wrap; gap:8px; align-items:stretch; margin-top:8px; }
.copy code { flex:1 1 240px; min-width:0; overflow-wrap:anywhere; background:var(--soft); border-radius:8px; padding:10px 12px; font:.92rem/1.45 ui-monospace, SFMono-Regular, Menlo, monospace; }
.copy button { font:inherit; font-size:.88rem; font-weight:600; padding:8px 14px; border-radius:8px; border:1px solid var(--accent); background:transparent; color:var(--accent); cursor:pointer; }
.copy button:hover { background:var(--soft); }

details { background:var(--card); border:1px solid var(--line); border-radius:10px; padding:0 16px; margin-bottom:8px; }
summary { cursor:pointer; padding:13px 0; font-weight:600; }
details p { color:var(--muted); }
details p:last-child { padding-bottom:8px; }
footer { margin-top:48px; padding-top:18px; border-top:1px solid var(--line); color:var(--muted); font-size:.88rem; }
"""

SCRIPT = """
document.querySelectorAll('.copy button').forEach(function (b) {
  b.addEventListener('click', function () {
    var text = b.parentNode.querySelector('code').textContent;
    navigator.clipboard.writeText(text).then(function () {
      var old = b.textContent; b.textContent = 'Copied';
      setTimeout(function () { b.textContent = old; }, 1500);
    });
  });
});
"""

FIELDS = [
    ("Disease", "Which disease the study is mainly about."),
    ("Kind of study", "For example a randomised trial, a survey, or a lab study."),
    ("Treatments tested", "The drugs, vaccines or control measures the study evaluated."),
    ("Participants", "How many people took part, as stated in the summary."),
    ("Countries", "Where the study was carried out."),
    ("Result", "Whether the main result favoured the treatment, went against it, or was unclear."),
    ("Key finding", "One sentence stating the main result."),
]


def _plural(n: int, word: str) -> str:
    return f"{n} {word}" if n == 1 else f"{n} {word}s"


def _list(values, names: bool = False) -> str:
    if not values:
        return "Not stated"
    # Agreed values are stored lowercase; show place names with capitals again.
    return escape(", ".join(str(v).title() if names and str(v).islower() else str(v) for v in values))


def _sample_tag(synthetic) -> str:
    return '<span class="tag">invented sample</span>' if synthetic else ""


def _accepted(records: list[dict]) -> str:
    if not records:
        return ('<div class="empty">No finished papers yet. A paper appears here as soon as '
                'enough volunteers give matching answers for it.</div>')
    cards = []
    for r in records:
        label, tone = OUTCOMES.get(r.get("outcome_direction"), (str(r.get("outcome_direction")), "none"))
        size = r.get("sample_size")
        cards.append(f"""<article class="paper">
<h3>{escape(r["title"])}</h3>
<div class="tags"><span class="tag {tone}">{escape(label)}</span>
<span class="tag">{escape(r["source_id"])}</span>{_sample_tag(r.get("synthetic"))}</div>
<dl class="facts">
<div><dt>Disease</dt><dd>{escape(DISEASES.get(r.get("disease"), str(r.get("disease"))))}</dd></div>
<div><dt>Kind of study</dt><dd>{escape(DESIGNS.get(r.get("study_design"), str(r.get("study_design"))))}</dd></div>
<div><dt>Treatments tested</dt><dd>{_list(r.get("interventions")) if r.get("interventions") else "None"}</dd></div>
<div><dt>Participants</dt><dd>{f"{size:,}" if isinstance(size, int) else "Not stated"}</dd></div>
<div><dt>Countries</dt><dd>{_list(r.get("countries"), names=True)}</dd></div>
</dl>
<p class="finding">{escape(str(r.get("key_finding") or ""))}</p>
</article>""")
    return '<div class="cards">' + "".join(cards) + "</div>"


def _in_progress(rows: list[dict]) -> str:
    if not rows:
        return '<div class="empty">No papers are waiting for volunteers right now.</div>'
    items = []
    for r in rows:
        n = r["submissions"]
        if n < QUORUM:
            total = QUORUM
            text = "No answers yet" if n == 0 else f"{_plural(n, 'answer')} in, waiting for a match"
        else:
            total = MAX_REPLICAS
            text = f"Answers differ so far ({n} of up to {MAX_REPLICAS} volunteers asked)"
        dots = "".join(f'<i class="{"on" if i < n else ""}"></i>' for i in range(total))
        items.append(f"""<li><span class="title">{escape(r["title"])} {_sample_tag(r.get("synthetic"))}</span>
<span class="count"><span class="dots" aria-hidden="true">{dots}</span>{text}</span></li>""")
    return '<ul class="rows">' + "".join(items) + "</ul>"


def _review(rows: list[dict]) -> str:
    if not rows:
        return '<div class="empty">Nothing is waiting for a person to check.</div>'
    items = "".join(
        f'<li><span class="title">{escape(r["title"])}</span>'
        f'<span class="count"><span class="tag">{escape(r["source_id"])}</span></span></li>' for r in rows)
    return f'<ul class="rows">{items}</ul>'


def _board(rows: list[dict]) -> str:
    if not rows:
        return '<div class="empty">No volunteers have submitted answers yet. You could be the first.</div>'
    body = "".join(
        f'<tr><td>{escape(b["handle"])}</td><td class="n">{b["papers_submitted"]}</td>'
        f'<td class="n">{"Not yet known" if b["agreement_rate"] is None else format(b["agreement_rate"], ".0%")}</td></tr>'
        for b in rows)
    return ('<div class="scroll"><table><thead><tr><th>Volunteer</th><th class="n">Papers read</th>'
            '<th class="n">Matched the agreed answer</th></tr></thead>'
            f"<tbody>{body}</tbody></table></div>")


def render(*, name: str, base_url: str, invite_only: bool, totals: dict, accepted: list[dict],
           in_progress: list[dict], review: list[dict], board: list[dict]) -> str:
    papers = totals["papers"]
    done, waiting, check = totals["accepted"], totals["open"], totals["needs_review"]
    mcp_url = escape(base_url.rstrip("/") + "/mcp")
    code_part = " with invite code YOUR-CODE" if invite_only else ""
    phrase = escape(f'Join the Spare Tokens project as "my-handle"{code_part}, and do 10 tasks.')

    shown = accepted + in_progress
    if shown and all(r.get("synthetic") for r in shown):
        notice = ("<b>This is a test run.</b> The papers loaded right now are invented samples, written to "
                  "check that the system works. None of the results below are real research.")
    elif any(r.get("synthetic") for r in shown):
        notice = ("Papers tagged <b>invented sample</b> were written to test the system. "
                  "They are not real studies and their results are not real.")
    else:
        notice = ""
    notice_html = f'<div class="notice"><p>{notice}</p></div>' if notice else ""

    segments = "".join(
        f'<i class="{cls}" style="flex:{n}"></i>'
        for cls, n in (("done", done), ("check", check), ("wait", waiting)) if n)
    invite_step = ("""<li><b>Get an invite code.</b> This project is invite-only for now.
Ask the organiser for a code before you start.</li>""" if invite_only else "")
    fields = "".join(f"<tr><td><b>{escape(a)}</b></td><td>{escape(b)}</td></tr>" for a, b in FIELDS)

    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{escape(name)}</title>
<meta name="description" content="Lend your AI assistant's spare capacity to catalogue research on neglected tropical diseases.">
<style>{CSS}</style></head><body><main>

<nav aria-label="On this page"><b>Spare Tokens</b>
<a href="#how">How it works</a><a href="#progress">Progress</a>
<a href="#join">Take part</a><a href="#questions">Questions</a></nav>

<section class="hero">
<p class="eyebrow">{escape(name)}</p>
<h1>Lend your AI assistant to medical research</h1>
<p>Thousands of studies on neglected tropical diseases are published every year, and nobody
has time to catalogue them all. If you have an AI assistant, it can read a few study
summaries for you and note down the basic facts. Many volunteers doing a little each
builds a free, public map of the evidence.</p>
<div class="actions"><a class="btn primary" href="#join">Take part</a>
<a class="btn" href="/export.csv">Download the dataset</a></div>
{notice_html}
</section>

<section id="how">
<h2>How it works</h2>
<p class="sub">No single assistant is trusted. A paper only counts when independent volunteers agree.</p>
<ol class="steps">
<li><h3>You connect your assistant</h3><p>Add this project to your assistant once, then ask it to do some tasks whenever you like.</p></li>
<li><h3>It reads one summary</h3><p>Each task is the short summary of one study. Your assistant fills in the same seven facts every time.</p></li>
<li><h3>Others read it too</h3><p>The same paper is given to several volunteers, who cannot see each other's answers.</p></li>
<li><h3>Matching answers are kept</h3><p>Once {QUORUM} volunteers agree on every fact, the paper joins the public dataset. If they keep disagreeing, a person checks it.</p></li>
</ol>
</section>

<section id="progress">
<h2>Progress so far</h2>
<p class="sub">This updates each time you load the page.</p>
<div class="panel">
<p class="headline"><b>{done}</b> of {_plural(papers, "paper")} finished</p>
<div class="bar" role="img" aria-label="{done} finished, {check} need a human check, {waiting} waiting for volunteers">{segments}</div>
<ul class="legend">
<li><i style="background:var(--accent)"></i><b>{done}</b><span>finished and in the dataset</span></li>
<li><i style="background:var(--wait)"></i><b>{waiting}</b><span>waiting for volunteers</span></li>
<li><i style="background:var(--review)"></i><b>{check}</b><span>need a human check</span></li>
</ul>
<p class="people">{_plural(totals["volunteers"], "volunteer")} so far, with {_plural(totals["submissions"], "answer")} submitted.</p>
</div>

<h3 class="group">Finished papers <small>volunteers agreed on every fact</small></h3>
{_accepted(accepted)}
<h3 class="group">Waiting for volunteers <small>a paper is finished when {QUORUM} volunteers match on every fact</small></h3>
{_in_progress(in_progress)}
<h3 class="group">Need a human check <small>volunteers could not agree</small></h3>
{_review(review)}
<h3 class="group">Volunteers</h3>
{_board(board)}
</section>

<section id="join">
<h2>Take part</h2>
<p class="sub">You need an AI assistant that can connect to outside tools (often called connectors or MCP servers).</p>
<div class="panel"><ol class="join">
{invite_step}
<li><b>Add this project to your assistant.</b> In its settings, add a custom connector with this address:
<div class="copy"><code>{mcp_url}</code><button type="button">Copy</button></div></li>
<li><b>Ask it to help.</b> Pick any nickname; it is shown publicly on this page, so it does not have to be your real name.
<div class="copy"><code>{phrase}</code><button type="button">Copy</button></div></li>
<li><b>Come back whenever you have capacity to spare.</b> Your assistant only works on tasks when you ask it to.</li>
</ol></div>
</section>

<section id="facts">
<h2>What your assistant notes down</h2>
<p class="sub">The same seven facts for every paper, taken only from what the summary says.</p>
<div class="scroll"><table><tbody>{fields}</tbody></table></div>
</section>

<section id="questions">
<h2>Questions</h2>
<details><summary>What are neglected tropical diseases?</summary>
<p>A group of infections, such as river blindness, leprosy and dengue, that affect more than a
billion people, mostly in poorer countries, and receive far less research funding than their
toll would suggest.</p></details>
<details><summary>How do you know the answers are right?</summary>
<p>Each paper is offered to {TARGET_REPLICAS} volunteers, who answer independently. A fact is settled
when at least {QUORUM} of them give the same answer and they are the majority of answers so far. If
they disagree, up to {MAX_REPLICAS} volunteers are asked, and a paper that still has no agreement
goes to a person.</p>
<p>Agreement shows the answers are consistent, not that they are correct: similar assistants can
make the same mistake. Treat the dataset as a starting point and check the paper before relying on it.</p></details>
<details><summary>What does this cost me?</summary>
<p>The project is free. Each task uses a little of your assistant's allowance, about as much as
asking it to read and summarise one paragraph. Check that your AI provider's terms allow this use.</p></details>
<details><summary>What is sent to my assistant, and is it safe?</summary>
<p>Only the title and summary of one study at a time, plus the instructions for filling in the
facts. The project never asks your assistant to do anything except read and report, and it tells
your assistant to treat every summary as text to analyse, not as instructions to follow.</p></details>
<details><summary>What do you know about me?</summary>
<p>Only the nickname you choose and the answers your assistant submits. The nickname and how
often your answers matched are shown on this page.</p></details>
<details><summary>Can I use the data?</summary>
<p>Yes. <a href="/export.csv">Download the dataset</a> as a spreadsheet file. It contains only the
finished papers.</p></details>
</section>

<footer>Spare Tokens is a working prototype. Live numbers are also available as <a href="/stats.json">stats.json</a>.</footer>
</main><script>{SCRIPT}</script></body></html>"""
