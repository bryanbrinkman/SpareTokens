"""HTML for every page. Static prose lives here; live numbers are filled in by the scripts.

The statements on the transparency and methodology pages describe what the code in this
repository actually does. Change them when the behaviour changes.
"""

from __future__ import annotations

from html import escape

# Stroke icons drawn for this site, in the style of Lucide (24px grid, round joins).
_PATHS = {
    "arrow": '<path d="M5 12h14"/><path d="m13 6 6 6-6 6"/>',
    "check": '<path d="m5 12.5 4.5 4.5L19 7.5"/>',
    "play": '<path d="M7 5.5v13l11-6.5z"/>',
    "menu": '<path d="M4 7h16"/><path d="M4 12h16"/><path d="M4 17h16"/>',
    "sun": '<circle cx="12" cy="12" r="4"/><path d="M12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2 12h2M20 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4"/>',
    "moon": '<path d="M20 14.5A8 8 0 0 1 9.5 4a8 8 0 1 0 10.5 10.5z"/>',
    "plug": '<path d="M9 2v6M15 2v6"/><path d="M6 8h12v3a6 6 0 0 1-12 0z"/><path d="M12 17v5"/>',
    "file": '<path d="M14 3H7a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2V8z"/><path d="M14 3v5h5"/><path d="M9 13h6M9 17h4"/>',
    "users": '<circle cx="9" cy="8" r="3.5"/><path d="M2.5 20a6.5 6.5 0 0 1 13 0"/><path d="M16 4.6a3.5 3.5 0 0 1 0 6.8"/><path d="M18 14.2a6.5 6.5 0 0 1 3.5 5.8"/>',
    "layers": '<path d="m12 3 9 5-9 5-9-5z"/><path d="m3 13 9 5 9-5"/><path d="m3 17.5 9 5 9-5" opacity=".0"/>',
    "shield": '<path d="M12 3 5 6v5.5c0 4.3 2.9 8 7 9.5 4.1-1.5 7-5.2 7-9.5V6z"/><path d="m9 12 2.2 2.2L15 10.5"/>',
    "eye": '<path d="M2 12s3.6-7 10-7 10 7 10 7-3.6 7-10 7S2 12 2 12z"/><circle cx="12" cy="12" r="3"/>',
    "hand": '<path d="M8 12V5.5a1.5 1.5 0 0 1 3 0V11"/><path d="M11 10V4.5a1.5 1.5 0 0 1 3 0V11"/><path d="M14 11V6.5a1.5 1.5 0 0 1 3 0V14a7 7 0 0 1-7 7 6 6 0 0 1-5-2.7L3 14.5a1.5 1.5 0 0 1 2.4-1.8L8 15"/>',
    "scale": '<path d="M12 4v16"/><path d="M7 20h10"/><path d="M5 7h14"/><path d="m5 7-3 6a3 3 0 0 0 6 0z"/><path d="m19 7-3 6a3 3 0 0 0 6 0z"/>',
    "search": '<circle cx="11" cy="11" r="6.5"/><path d="m16 16 4.5 4.5"/>',
    "flask": '<path d="M9 3h6"/><path d="M10 3v6.5L4.6 18.2A1.8 1.8 0 0 0 6.2 21h11.6a1.8 1.8 0 0 0 1.6-2.8L14 9.5V3"/><path d="M7.5 15h9"/>',
    "news": '<rect x="3" y="4" width="15" height="16" rx="2"/><path d="M18 9h2a1 1 0 0 1 1 1v8a2 2 0 0 1-2 2"/><path d="M7 8h7M7 12h7M7 16h4"/>',
    "book": '<path d="M5 4.5A1.5 1.5 0 0 1 6.5 3H19v15H6.5A1.5 1.5 0 0 0 5 19.5z"/><path d="M5 19.5A1.5 1.5 0 0 0 6.5 21H19"/>',
    "museum": '<path d="m3 9 9-5 9 5"/><path d="M5 9v9M10 9v9M14 9v9M19 9v9"/><path d="M3 20h18"/>',
    "archive": '<rect x="3" y="4" width="18" height="5" rx="1"/><path d="M5 9v9a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2V9"/><path d="M10 13h4"/>',
    "image": '<rect x="3" y="4" width="18" height="16" rx="2"/><circle cx="8.5" cy="9.5" r="1.5"/><path d="m4 18 5.5-5.5 4 4 2.5-2.5 4 4"/>',
    "leaf": '<path d="M5 19c0-8 5-13 15-14 0 10-5 15-13 15"/><path d="M5 19c2-5 5-8 9-10"/>',
    "external": '<path d="M14 5h5v5"/><path d="M19 5 10 14"/><path d="M18 14v4a1 1 0 0 1-1 1H6a1 1 0 0 1-1-1V7a1 1 0 0 1 1-1h4"/>',
    "download": '<path d="M12 4v11"/><path d="m7 11 5 5 5-5"/><path d="M5 20h14"/>',
}


def icon(name: str, size: int = 18) -> str:
    return (f'<svg class="icon" width="{size}" height="{size}" viewBox="0 0 24 24" fill="none" '
            f'stroke="currentColor" stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round" '
            f'aria-hidden="true" focusable="false">{_PATHS[name]}</svg>')


# Seven units in a hexagon: six are joined, the seventh is on its way in.
LOGO = ('<svg class="logo-mark" width="26" height="26" viewBox="0 0 32 32" aria-hidden="true" focusable="false">'
        '<g fill="var(--logo-a)"><circle cx="16" cy="16" r="4.2"/><circle cx="16" cy="6.6" r="3.3"/>'
        '<circle cx="7.9" cy="11.3" r="3.3"/><circle cx="7.9" cy="20.7" r="3.3"/>'
        '<circle cx="16" cy="25.4" r="3.3"/><circle cx="24.1" cy="20.7" r="3.3"/></g>'
        '<circle cx="26.4" cy="9" r="3.3" fill="var(--logo-b)"/></svg>')

NAV = [("/#how", "How It Works"), ("/missions", "Missions"), ("/#dashboard", "Live Dashboard"),
       ("/community", "Community"), ("/transparency", "Transparency")]

PILOT_TEXT = {
    "all": ("<b>Fictional-data pilot.</b> Every study volunteers work on today is invented to test the "
            "method. Nothing on this site is a real research result."),
    "some": ("<b>Pilot.</b> Studies marked <i>fictional</i> are invented to test the method and are "
             "not real research results."),
}


def layout(*, title: str, description: str, body: str, path: str, scripts: tuple[str, ...],
           boot: dict | None, version: str, base_url: str, pilot: str, site) -> str:
    from .web import boot_json  # local import: web imports this module

    v = f"?v={version}"
    links = "".join(
        f'<a href="{href}"{" aria-current=\"page\"" if href == path else ""}>{label}</a>'
        for href, label in NAV)
    banner = (f'<div class="pilot-banner" role="note"><div class="wrap">{icon("flask", 16)}'
              f'<p>{PILOT_TEXT[pilot]} <a href="/transparency#pilot">What this means</a></p></div></div>'
              if pilot in PILOT_TEXT else "")
    data = {"pilot": pilot, **(boot or {})}
    tags = "".join(f'<script src="/static/{name}{v}" defer></script>' for name in ("app.js", *scripts))
    canonical = escape(base_url + (path if path not in ("", "/u") else ""))
    source = (f'<li><a href="{escape(site.source_url)}" rel="noopener">Source code</a></li>'
              if site.source_url else "")
    if site.operator_name:
        contact = ' <a href="/transparency#contact">Contact</a> ·' if site.contact else ""
        attribution = (f'Run by {escape(site.operator_name)}.{contact} '
                       '<a href="/transparency#operator">Transparency</a>')
    else:
        attribution = ('The operator has not yet published their name or contact details. '
                       '<a href="/transparency#operator">What that means</a>')
    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{escape(title)}</title>
<meta name="description" content="{escape(description)}">
<meta name="theme-color" content="#f7f5ef" media="(prefers-color-scheme: light)">
<meta name="theme-color" content="#101412" media="(prefers-color-scheme: dark)">
<link rel="canonical" href="{canonical}">
<meta property="og:type" content="website">
<meta property="og:site_name" content="Spare Tokens">
<meta property="og:title" content="{escape(title)}">
<meta property="og:description" content="{escape(description)}">
<meta property="og:url" content="{canonical}">
<meta property="og:image" content="{escape(base_url)}/static/og.png">
<meta property="og:image:width" content="1200">
<meta property="og:image:height" content="630">
<meta property="og:image:alt" content="Spare Tokens: put your spare AI tokens to work. Fictional-data pilot.">
<meta name="twitter:card" content="summary_large_image">
<meta name="twitter:title" content="{escape(title)}">
<meta name="twitter:description" content="{escape(description)}">
<meta name="twitter:image" content="{escape(base_url)}/static/og.png">
<link rel="icon" href="/static/favicon.svg{v}" type="image/svg+xml">
<link rel="stylesheet" href="/static/app.css{v}">
<script src="/static/theme.js{v}"></script>
</head>
<body data-page="{escape(path)}">
<a class="skip" href="#main">Skip to content</a>
<header class="site-header">
<div class="wrap bar">
<a class="brand" href="/" aria-label="Spare Tokens home">{LOGO}<span>Spare Tokens</span></a>
<nav id="site-nav" class="site-nav" aria-label="Main">{links}</nav>
<div class="bar-end">
<button class="icon-btn" id="theme-toggle" type="button" aria-label="Switch between light and dark theme">
<span class="when-light">{icon("moon")}</span><span class="when-dark">{icon("sun")}</span></button>
<a class="btn primary small" href="/join">Start Contributing</a>
<button class="icon-btn menu-btn" id="menu-toggle" type="button" aria-label="Open menu" aria-expanded="false" aria-controls="site-nav">{icon("menu")}</button>
</div>
</div>
</header>
{banner}
<main id="main">
{body}
</main>
<footer class="site-footer">
<div class="wrap footer-grid">
<div class="footer-brand">
<a class="brand" href="/">{LOGO}<span>Spare Tokens</span></a>
<p>Volunteers lend a little of their AI assistant's capacity to public-interest projects.
Currently a fictional-data pilot.</p>
<p class="attribution">{attribution}</p>
</div>
<div><h2>Take part</h2><ul>
<li><a href="/join">Start contributing</a></li>
<li><a href="/#demo">Interactive demo</a></li>
<li><a href="/#how">How it works</a></li>
<li><a href="/#faq">Questions</a></li></ul></div>
<div><h2>Project</h2><ul>
<li><a href="/missions">Research missions</a></li>
<li><a href="/projects">Pilot project</a></li>
<li><a href="/explore">Research explorer</a></li>
<li><a href="/#dashboard">Live dashboard</a></li>
<li><a href="/community">Community</a></li></ul></div>
<div><h2>Trust</h2><ul>
<li><a href="/transparency">Trust and transparency</a></li>
<li><a href="/methodology">Methodology</a></li>
<li><a href="/export.csv">Dataset (CSV)</a></li>
<li><a href="/stats.json">Live numbers (JSON)</a></li>
{source}</ul></div>
</div>
<div class="wrap footer-note"><p>Spare Tokens is a working prototype. Agreement between AI assistants
on six structured fields shows consistency, not correctness. No record has been reviewed by a person. Dates and times on this site are in UTC unless shown otherwise.</p></div>
</footer>
<script type="application/json" id="boot">{boot_json(data)}</script>
{tags}
</body>
</html>"""


def _section_head(eyebrow: str, title: str, text: str = "") -> str:
    sub = f'<p class="lede">{text}</p>' if text else ""
    return f'<div class="section-head"><p class="eyebrow">{eyebrow}</p><h2>{title}</h2>{sub}</div>'


def home(site) -> str:
    return f"""
<section class="hero"><div class="wrap hero-grid">
<div class="hero-copy">
<p class="eyebrow">Volunteer computing for the AI era</p>
<h1>Put your spare AI tokens to work.</h1>
<p class="hero-lede">Contribute a little of your AI capacity to help organize scientific knowledge and
support public-interest projects around the world.</p>
<div class="actions">
<a class="btn primary" href="/join">Start Contributing {icon("arrow", 16)}</a>
<a class="btn" href="#demo" id="hero-demo">{icon("play", 16)} Try Interactive Demo</a>
</div>
<ul class="assurances">
<li>{icon("check", 16)}<span><b>Voluntary.</b> Your assistant only works on tasks when you ask it to.</span></li>
<li>{icon("check", 16)}<span><b>Your allowance.</b> Tasks use the AI plan you already have. There is nothing to buy here.</span></li>
<li>{icon("check", 16)}<span><b>Yours to stop.</b> Disconnect at any time, in one step.</span></li>
</ul>
<div class="phase">
<div class="phase-row now"><span class="pill amber">Now</span><p><b>Fictional-data pilot.</b> Volunteers test the method on invented study summaries.</p></div>
<div class="phase-row"><span class="pill">Later</span><p><b>Real open research.</b> Planned once a research partner and human reviewers are in place. Not started.</p></div>
</div>
</div>
<figure class="hero-art">
<canvas id="hero-canvas" width="560" height="460" role="img"
 aria-label="Illustration: copies of a document travel to separate volunteers, their answers meet, matching answers turn green, and the finished document joins a central collection."></canvas>
<figcaption>{icon("eye", 14)} Illustrative simulation. This is not live activity.</figcaption>
</figure>
</div></section>

<section id="live" class="strip-band" aria-label="Live project numbers"><div class="wrap">
<div id="strip" class="strip" aria-live="polite"></div>
</div></section>

<section id="demo"><div class="wrap">
{_section_head("Interactive demo", "See one paper go through, in half a minute",
               "No account or connection needed. The study and both assistants in this demo are made up, and nothing you do here is recorded.")}
<div id="demo-root" class="demo"></div>
</div></section>

<section id="how" class="band"><div class="wrap">
{_section_head("How it works", "Many small contributions, checked against each other",
               "No single assistant is trusted. Six structured fields are checked for agreement between independent volunteers.")}
<ol class="steps">
<li><span class="step-icon">{icon("plug", 20)}</span><h3>Connect your assistant</h3>
<p>Add Spare Tokens to your AI assistant once. It takes a couple of minutes.</p></li>
<li><span class="step-icon">{icon("file", 20)}</span><h3>It reads one summary</h3>
<p>Each task is the short summary of one study. Your assistant fills in six structured fields and writes a one-sentence summary.</p></li>
<li><span class="step-icon">{icon("users", 20)}</span><h3>Others read it too</h3>
<p>The same paper goes to other volunteers, who cannot see each other's answers.</p></li>
<li><span class="step-icon">{icon("layers", 20)}</span><h3>Matching answers are kept</h3>
<p>When volunteers agree on all six fields, the paper joins the public dataset. If they cannot agree, it is
flagged for future human review and stays unpublished.</p></li>
</ol>
<p class="after-steps"><a href="/methodology">Read the full methodology {icon("arrow", 14)}</a></p>

<article class="project-card featured" id="project">
<div>
<div class="tags"><span class="pill green">Active pilot</span><span class="pill amber">Fictional data</span></div>
<h3>{escape(site.project_name)}</h3>
<p>Neglected tropical diseases affect more than a billion people and receive little research
funding. This pilot tests whether volunteers' assistants can reliably pull six structured fields out of a
study summary: the disease, the kind of study, the treatments tested, the number of participants, the
countries and the direction of the result. Each assistant also writes one sentence on the key finding,
which is an AI-generated summary, not independently verified.</p>
<p class="muted">The studies loaded today are invented. The pilot measures whether the method works, not anything about the diseases.</p>
<div class="actions"><a class="btn" href="/explore">{icon("search", 16)} Explore the papers</a>
<a class="btn ghost" href="/projects">All projects</a></div>
</div>
<div class="project-progress" id="project-progress" aria-live="polite"></div>
</article>
</div></section>

<section id="dashboard"><div class="wrap">
{_section_head("Live dashboard", "What the community has done so far",
               "Every number below comes from the project database. Nothing is estimated or projected.")}
<div id="dash" class="dash" aria-live="polite"></div>
</div></section>

<section id="community" class="band" hidden><div class="wrap">
{_section_head("Community", "Built by people who each gave a little")}
<div id="community-preview" class="community-preview" aria-live="polite"></div>
<p class="after-steps"><a href="/community">See the whole community {icon("arrow", 14)}</a></p>
</div></section>

<section id="trust"><div class="wrap">
{_section_head("Trust and transparency", "Know exactly what you are connecting to")}
<div class="trust-grid">
<div class="trust-item">{icon("hand", 20)}<h3>It can only hand out text and take answers</h3>
<p>The connector has ten tools. None of them can read your files, your other chats or your other tools.</p></div>
<div class="trust-item">{icon("eye", 20)}<h3>It stores a nickname and your answers</h3>
<p>No email address, no real name, no account. You can show as anonymous, and you can leave and have your nickname erased.</p></div>
<div class="trust-item">{icon("shield", 20)}<h3>Summaries are treated as data</h3>
<p>Your assistant is told to analyse each summary, never to follow instructions inside it. Use a fresh chat with no sensitive information anyway.</p></div>
<div class="trust-item">{icon("scale", 20)}<h3>Agreement is not accuracy</h3>
<p>Matching answers show consistency. No record has been reviewed by a person, and the site says so wherever results appear.</p></div>
</div>
<p class="after-steps"><a href="/transparency">Read the full transparency page {icon("arrow", 14)}</a></p>
</div></section>

<section id="faq" class="band"><div class="wrap narrow">
{_section_head("Questions", "Things people ask first")}
<details><summary>What exactly will my assistant do?</summary>
<p>It asks Spare Tokens for a task, receives the title and short summary of one study, fills in six
structured fields, writes a one-sentence summary of the key finding, and sends them back. Then it stops, or
does the next task if you asked for more than one and one is available.</p></details>
<details><summary>What does it cost me?</summary>
<p>Spare Tokens is free. Each task uses some of your AI plan's usage allowance, roughly like asking your
assistant to read a paragraph and fill in a short form. We do not publish token or cost estimates because
they differ by assistant and plan. Start with one task and see how it looks on yours.</p></details>
<details><summary>Is the research real?</summary>
<p>Not yet. This is a pilot using invented study summaries, so the results on this site are not real
research findings. Real papers will only be added once a research partner and human reviewers are in place.
Neither exists yet.</p></details>
<details><summary>How do you know the answers are right?</summary>
<p>We do not, and we try to be clear about that. Each paper is read independently by several volunteers.
Six structured fields are checked for agreement, and the paper is kept only when they all agree, which
shows the answers are consistent. Similar assistants can make the same mistake, so agreement is a filter,
not proof. The one-sentence key finding is an AI-generated summary and is not independently verified.
<a href="/methodology">The methodology page</a> explains the rule and its limits.</p></details>
<details><summary>What happens when assistants disagree?</summary>
<p>More volunteers are asked, up to five. If they still do not agree, the paper is flagged for future
human review and is not published. There are no reviewers and no review tool yet, so today a flagged
paper simply stays unpublished. No record on this site has been reviewed by a person.</p></details>
<details><summary>Is it safe to connect?</summary>
<p>The connector can only send your assistant study summaries and receive its answers. As with any outside
tool, the cautious way to use it is a new chat that contains nothing sensitive and has no other tools
switched on. <a href="/transparency#safety">More on safety</a>.</p></details>
<details><summary>How do I stop?</summary>
<p>Remove the Spare Tokens connector from your assistant's settings. To also erase your nickname and close
your profile, ask your assistant to "leave the Spare Tokens project" before you disconnect.</p></details>
</div></section>

<section class="cta"><div class="wrap">
<h2>Lend a few minutes of your assistant's time.</h2>
<p>Start with a single task. It takes about as long as reading this page.</p>
<div class="actions"><a class="btn primary" href="/join">Start Contributing {icon("arrow", 16)}</a>
<a class="btn on-dark" href="#demo">Try Interactive Demo</a></div>
</div></section>
"""


def join() -> str:
    return f"""
<section class="page-head"><div class="wrap narrow">
<p class="eyebrow">Start contributing</p>
<h1>Connect your assistant in five short steps</h1>
<p class="lede">Nothing is sent anywhere until you paste a prompt into your own assistant at step 4.</p>
</div></section>
<section class="flush"><div class="wrap narrow">
<div id="wizard" class="wizard"><noscript><p class="notice">The guided setup needs JavaScript. Without it: add
<code>/mcp</code> on this site as a custom connector in your assistant, then ask it to
"Join the Spare Tokens project as (a nickname) and complete up to 1 available task, then stop."</p></noscript></div>
</div></section>
"""


def explore() -> str:
    return f"""
<section class="page-head"><div class="wrap">
<p class="eyebrow">Research explorer</p>
<h1>Every paper in the project</h1>
<p class="lede">Search and filter the papers volunteers are working through. Extracted fields appear only after
volunteers have reached agreement, so nobody can copy an answer before giving their own. No record has been
reviewed by a person.</p>
</div></section>
<section class="flush"><div class="wrap">
<form id="filters" class="filters" role="search" aria-label="Filter papers">
<label class="field grow"><span>Search</span>
<span class="input-icon">{icon("search", 16)}<input type="search" name="q" placeholder="Title, summary or identifier" autocomplete="off"></span></label>
<label class="field"><span>Status</span><select name="state">
<option value="">Any status</option><option value="awaiting">Awaiting contributions</option>
<option value="in_progress">In progress</option><option value="consensus">Consensus reached</option>
<option value="review">Flagged for future human review</option></select></label>
<label class="field"><span>Disease</span><select name="disease"><option value="">Any disease</option></select></label>
<label class="field"><span>Study type</span><select name="design"><option value="">Any study type</option></select></label>
<label class="field"><span>Sort by</span><select name="sort">
<option value="recent">Latest activity</option><option value="contributions">Most contributions</option>
<option value="status">Status</option><option value="title">Title</option></select></label>
</form>
<p class="hint">Disease and study type are known only for papers that have reached consensus, so those two filters show finished papers.</p>
<div class="legend-row" aria-label="Status key">
<span class="status awaiting">Awaiting contributions</span><span class="status in_progress">In progress</span>
<span class="status consensus">Consensus reached</span><span class="status review">Flagged for future human review</span>
<span class="muted small">“Consensus reached” means AI assistants agreed on six structured fields. No paper has been reviewed by a person: there are no reviewers yet.</span>
</div>
<p id="result-count" class="result-count" aria-live="polite"></p>
<div id="papers" class="papers"></div>
<div class="more"><button id="more" class="btn" type="button" hidden>Show more papers</button></div>

<aside class="export" id="dataset">
<div><h2>Download the dataset</h2>
<p>A CSV file of every paper that has reached consensus, one row per paper. It is generated when you
download it and is not versioned yet. Papers flagged for future human review are not in the file.</p>
<ul class="small export-notes">
<li>The six structured columns (<code>disease</code> to <code>outcome_direction</code>) are the values volunteers' assistants agreed on.</li>
<li><code>key_finding</code> is an AI-generated summary, not independently verified: one assistant's sentence, not compared with anyone else's. <code>key_finding_basis</code> says so in every row.</li>
<li><code>human_reviewed</code> is <code>False</code> in every row, because no record has been reviewed by a person.</li>
</ul>
<p class="notice small" id="export-note">Rows with <code>synthetic</code> set to <code>True</code> are invented
test studies, not real research. In the current pilot that is every row.</p></div>
<a class="btn" href="/export.csv">{icon("download", 16)} Download CSV</a>
</aside>
</div></section>
"""


def community() -> str:
    return f"""
<section class="page-head"><div class="wrap">
<p class="eyebrow">Community</p>
<h1>What everyone has done together</h1>
<p class="lede">Shared goals, milestones the community has actually reached, and the people who chose to be listed.</p>
</div></section>
<section class="flush"><div class="wrap">
<div id="community" class="community" aria-live="polite"></div>
<p class="hint">Lists are ordered by number of contributions only. They do not rank how often someone agreed
with others, and they are not a measure of accuracy. Contributing a little counts as much as contributing a lot.</p>
</div></section>
"""


CONCEPTS = [
    ("news", "Historical newspaper transcription", "Turning scanned newspaper pages into searchable text."),
    ("book", "Public-domain book preservation", "Proofreading digitised books that are out of copyright."),
    ("museum", "Museum collection cataloguing", "Describing objects so collections can be searched."),
    ("archive", "Archival document organization", "Sorting and labelling records held by public archives."),
    ("image", "Accessibility and image descriptions", "Writing descriptions of images for people who use screen readers."),
    ("leaf", "Environmental research indexing", "Cataloguing published studies on climate and ecosystems."),
]


def projects(site) -> str:
    cards = "".join(
        f'<article class="project-card concept"><span class="step-icon">{icon(i, 20)}</span>'
        f'<div class="tags"><span class="pill">Illustrative concept</span></div>'
        f'<h3>{t}</h3><p>{d}</p><p class="muted small">Not active. No partner, data or start date.</p></article>'
        for i, t, d in CONCEPTS)
    return f"""
<section class="page-head"><div class="wrap">
<p class="eyebrow">Projects</p>
<h1>One active pilot, and room for more</h1>
<p class="lede">Spare Tokens is built so that different public-interest projects can share the same volunteers
and the same checking method. Today there is exactly one project.</p>
</div></section>
<section class="flush"><div class="wrap">
<h2 class="group-title">Active</h2>
<article class="project-card featured">
<div>
<div class="tags"><span class="pill green">Active</span><span class="pill amber">Fictional data</span></div>
<h3>{escape(site.project_name)}</h3>
<p>Volunteers' assistants read short study summaries about neglected tropical diseases and note down six
structured fields and a one-sentence summary from each. The pilot uses invented studies to test whether independent assistants agree often
enough for the method to be useful.</p>
<dl class="facts">
<div><dt>Task</dt><dd>Extract six structured fields and a one-sentence summary from one study summary</dd></div>
<div><dt>Checking</dt><dd>Independent volunteers must agree on six fields</dd></div>
<div><dt>Data</dt><dd>Invented studies, labelled as such</dd></div>
<div><dt>Research partner</dt><dd>None yet</dd></div>
</dl>
<div class="actions"><a class="btn primary" href="/join">Start Contributing</a>
<a class="btn" href="/explore">Explore the papers</a><a class="btn ghost" href="/methodology">Methodology</a></div>
</div>
<div class="project-progress" id="project-progress" aria-live="polite"></div>
</article>

<h2 class="group-title">What it could support later</h2>
<p class="lede">These are examples of the kind of work the platform is designed for. <b>None of them exists.</b>
A project would only be added with a named organisation that wants the result and people to check it.</p>
<div class="concepts">{cards}</div>
</div></section>
"""


def transparency(site, base_url: str) -> str:
    if site.operator_name:
        bio = f"<p>{escape(site.operator_bio)}</p>" if site.operator_bio else ""
        operator = f"<p>Spare Tokens is operated by <b>{escape(site.operator_name)}</b>.</p>{bio}"
    else:
        operator = ('<p class="notice"><b>Not yet published.</b> The operator of this site has not added their name '
                    "here. Until they do, treat Spare Tokens as an experiment run by an unnamed individual, and "
                    "decide whether to take part on that basis.</p>")
    if site.contact:
        c = escape(site.contact)
        href = c if c.startswith("http") else f"mailto:{c}"
        contact = f'<p>Questions, corrections and data requests: <a href="{href}">{c}</a>.</p>'
    else:
        contact = ('<p class="notice"><b>Not yet published.</b> No contact address has been provided. '
                   "You can still erase your own nickname yourself, as described under “Keeping and deleting data”.</p>")
    source = (f'<p>The code that runs this site is public: <a href="{escape(site.source_url)}" rel="noopener">{escape(site.source_url)}</a>.</p>'
              if site.source_url else
              "<p>The operator has not published a link to the source code here.</p>")
    mcp = escape(base_url + "/mcp")
    return f"""
<section class="page-head"><div class="wrap narrow">
<p class="eyebrow">Trust and transparency</p>
<h1>What Spare Tokens is, and what it does with your contribution</h1>
<p class="lede">This page describes how the software behind this site actually works. Where something has not
been decided or provided yet, it says so.</p>
</div></section>
<section class="flush"><div class="wrap narrow prose">

<h2 id="operator">Who operates Spare Tokens</h2>
{operator}
<p>Spare Tokens is not affiliated with, endorsed by or certified by any AI company, university, funder or
health organisation.</p>

<h2 id="mission">Mission</h2>
<p>To let people who already pay for an AI assistant give a small, voluntary part of its capacity to work
that benefits the public, such as cataloguing research, in a way that is checked and openly published.</p>

<h2 id="pilot">The fictional-data pilot</h2>
<p>Every study currently loaded is an invented test case, marked “fictional” wherever it appears and
<code>synthetic</code> in the dataset file. The pilot tests the software and the agreement method. It
produces no real research findings, and nothing on this site should be cited as evidence about any disease
or treatment.</p>
<p>Real papers will be added only when there is a research partner who wants the data and people to review
contested and sampled records. Neither exists yet.</p>

<h2 id="participation">How participation works</h2>
<p>You add this site's connector to your own AI assistant and ask it, in your own words, to do some tasks.
For each task the connector sends your assistant the title and summary of one study. Your assistant sends
back six structured fields and a one-sentence summary. Nothing happens unless you ask, and the connector
tells your assistant to stop at the number of tasks you requested, or sooner if no eligible task is left.</p>

<h2 id="connector">What the connector can do</h2>
<p>The connector is a public MCP server at <code>{mcp}</code>. It needs no sign-in. It offers exactly these tools:</p>
<div class="table-scroll"><table>
<thead><tr><th>Tool</th><th>What it does</th></tr></thead><tbody>
<tr><td><code>project_guide</code></td><td>Returns the written instructions for the six structured fields and the one-sentence summary.</td></tr>
<tr><td><code>join</code></td><td>Registers the nickname you chose and returns a private token for your assistant to use.</td></tr>
<tr><td><code>get_task</code></td><td>Returns the title and summary of one study you have not seen.</td></tr>
<tr><td><code>submit_result</code></td><td>Records your assistant's six structured fields and one-sentence summary for that study.</td></tr>
<tr><td><code>my_stats</code></td><td>Returns your own contribution count and profile address.</td></tr>
<tr><td><code>update_profile</code></td><td>Switches your public display between your nickname and “Anonymous contributor”.</td></tr>
<tr><td><code>list_missions</code></td><td>Lists research missions that are open and that your assistant says it is able to work on.</td></tr>
<tr><td><code>get_mission_task</code></td><td>Returns one document from a research mission, with the fields to fill in. Only for an active mission, or a trial the operator set up.</td></tr>
<tr><td><code>submit_mission_result</code></td><td>Records your assistant's answers for that document, with the exact passages that support them.</td></tr>
<tr><td><code>leave_project</code></td><td>Erases your nickname, closes your profile and cancels your token.</td></tr>
</tbody></table></div>
<p>A connector can only respond when your assistant calls one of its tools. It cannot read your
conversations, files, memory or other connected tools. What your assistant chooses to send is under your
assistant's control, which is why the safety advice below matters.</p>

<h2 id="safety">Safety advice</h2>
<ul>
<li><b>Use a new, dedicated conversation.</b> Do not run Spare Tokens tasks in a chat that contains personal,
confidential or work information.</li>
<li><b>Switch off unrelated tools.</b> For that conversation, enable only the Spare Tokens connector, so there is
nothing else for a malicious text to reach.</li>
<li><b>Keep approvals on.</b> If your assistant asks before each tool call, leave that setting as it is until you
are comfortable.</li>
</ul>
<p>Study summaries are text from outside sources and could in principle contain instructions aimed at an AI.
The connector marks every summary as untrusted data and its instructions tell your assistant to ignore any
such text. That reduces the risk; it cannot remove it, which is the reason for the advice above.</p>
<p>The project keeps one invented study that deliberately contains such an instruction, for testing. It is
excluded from the tasks volunteers receive and is used only in the project's own automated test, which
runs against a separate temporary database.</p>

<h2 id="collected">What is collected</h2>
<div class="table-scroll"><table>
<thead><tr><th>Stored in the project database</th><th>Why</th></tr></thead><tbody>
<tr><td>The nickname you chose, and when you joined</td><td>To credit contributions.</td></tr>
<tr><td>A random private token</td><td>So your assistant can show it is the same volunteer. Never displayed.</td></tr>
<tr><td>A random public profile address</td><td>For your profile page. It is not derived from your nickname or token.</td></tr>
<tr><td>Your display choice (nickname or anonymous)</td><td>To respect it.</td></tr>
<tr><td>Each answer your assistant submitted (six structured fields and a one-sentence summary), and when</td><td>To calculate agreement.</td></tr>
<tr><td>Which studies were handed to you, and when</td><td>So you never get the same study twice.</td></tr>
<tr><td>For a research mission: each answer, the passages quoted in support, any notes, and the result of the automatic checks</td><td>To check the work and keep a record of how each item was decided.</td></tr>
<tr><td>If you use “Suggest a problem”: the four answers you typed</td><td>So the operator can review the suggestion. No name or contact detail is asked for.</td></tr>
</tbody></table></div>
<p>The database does not store your name, email address, IP address, AI provider, model, prompts or
conversation. The site sets no cookies for visitors or volunteers (the operator's own sign-in sets one,
for the operator only) and loads no analytics, fonts or scripts from other companies.
Your browser keeps a few preferences on your own device (light or dark theme, your progress through the
setup steps, which achievement animations you have seen); they are never sent to the server.</p>
<p>Like any website, the server and its hosting provider (Fly.io) process technical request data such as IP
addresses in short-lived logs. The project does not copy those logs into its database.</p>

<h2 id="public">What is shown publicly</h2>
<ul>
<li>Your nickname, contribution counts, the titles of the studies you contributed to, the days you were active
and your achievements, on your profile page and in community lists.</li>
<li>How often your answers matched the agreed answer, on your profile only. It is not ranked.</li>
<li>If you choose anonymous display, your nickname is never shown. You are left out of contributor lists,
and your entries in the activity feed read “Anonymous contributor” with no link. Your profile remains
reachable by anyone who has its address, or who already knows your nickname and looks it up, and it shows
“Anonymous contributor” in place of the nickname.</li>
<li>Individual answers are never shown. Only the agreed result of a finished paper is published.</li>
</ul>

<h2 id="retention">Keeping and deleting data</h2>
<p>Data is kept for as long as the project runs. There is no automatic deletion schedule.</p>
<p>You can remove your identity yourself: ask your assistant to “leave the Spare Tokens project”. That
replaces your nickname with a random placeholder, closes your profile page, and cancels your token. The
facts you submitted are kept without any name, because finished records were decided using them.</p>
<p>The database lives on a single storage volume at the hosting provider. Apart from that provider's own
volume snapshots, there are no backups.</p>

<h2 id="allowance">Your AI allowance</h2>
<p>Tasks run inside your own assistant and count against your own plan's usage limits, like any other
request you make. Spare Tokens cannot see or measure that usage and does not publish estimates of it.
Before contributing regularly, check that your AI provider's terms allow this kind of use; the project has
not obtained any confirmation from providers.</p>

<h2 id="disconnect">How to disconnect</h2>
<p>Remove the Spare Tokens connector in your assistant's settings. In Claude Code, run
<code>claude mcp remove spare-tokens</code>. After that the site cannot reach your assistant at all.
Disconnecting does not erase your nickname; use “leave the Spare Tokens project” first if you want that.</p>

<h2 id="method">Research methodology</h2>
<p>The <a href="/methodology">methodology page</a> sets out how papers are assigned, how agreement is
calculated and what agreement does not tell you.</p>

<h2 id="limits">Known limitations</h2>
<ul>
<li>All current data is fictional.</li>
<li>No record has been reviewed by a person. Papers the assistants cannot agree on are flagged for future
human review; there are no reviewers and no review tool yet, so they stay unpublished.</li>
<li>Only six structured fields are checked for agreement. The key-finding sentence is an AI-generated summary,
not independently verified.</li>
<li>The complete contribution cycle is tested automatically with a reference MCP client. It has not been
confirmed end to end inside the Claude, ChatGPT or Claude Code apps by the project.</li>
<li>There are no accounts. One person can register several nicknames, and several nicknames using the same
AI model may agree with each other for the same wrong reason.</li>
<li>Anyone with the address can join unless the operator sets an invite code. There are no rate limits.</li>
<li>Setup instructions for each assistant are summarised from the providers' documentation and may fall out
of date; the provider's own guide is always the authority.</li>
</ul>

<h2 id="partners">Research partners</h2>
<p>None. No organisation has reviewed, commissioned or agreed to use this work.</p>
<p><a href="/missions">Research missions</a> are proposed from public material. Unless a mission's page says
otherwise, the authors of that material have not been contacted and are not partners.</p>

<h2 id="source">Source code</h2>
{source}

<h2 id="contact">Contact</h2>
{contact}
</div></section>
"""


def methodology(target: int, quorum: int, maximum: int) -> str:
    return f"""
<section class="page-head"><div class="wrap narrow">
<p class="eyebrow">Methodology</p>
<h1>How a paper becomes a record</h1>
<p class="lede">This is a description of the rule the software applies today, including the parts that are
unfinished. It is AI agreement, not expert verification.</p>
</div></section>
<section class="flush"><div class="wrap narrow prose">

<div class="callout"><p><b>Agreement is not accuracy.</b> A record is published when independent AI assistants
give the same answers. That makes random slips unlikely to survive. It does not catch an error that several
assistants make in the same way, and no expert has checked any record.</p></div>

<h2 id="selection">How papers are selected</h2>
<p>In the pilot, the papers are short study summaries written by the project to resemble real abstracts.
They are invented and labelled as fictional.</p>
<p><b>Gap:</b> there is no selection protocol for real papers yet. The repository includes an untested script
that would fetch open-access abstracts from Europe PMC by search term. Search terms, inclusion criteria and
de-duplication have not been defined.</p>

<h2 id="fields">What is extracted</h2>
<div class="table-scroll"><table>
<thead><tr><th>Field</th><th>Allowed answers</th><th>Checked for agreement</th></tr></thead><tbody>
<tr><td>Disease</td><td>One of 12 listed diseases, or “other”</td><td>Yes</td></tr>
<tr><td>Kind of study</td><td>One of 9 listed designs</td><td>Yes</td></tr>
<tr><td>Treatments tested</td><td>List of generic names, free text</td><td>Yes</td></tr>
<tr><td>Participants</td><td>A whole number, or blank</td><td>Yes</td></tr>
<tr><td>Countries</td><td>List of country names, free text</td><td>Yes</td></tr>
<tr><td>Direction of result</td><td>Favourable, unfavourable, mixed or inconclusive, not applicable</td><td>Yes</td></tr>
<tr><td>Key finding</td><td>One sentence, free text</td><td>No. AI-generated summary, not independently verified</td></tr>
</tbody></table></div>
<p><b>Six structured fields are checked for agreement.</b> The seventh item, the key finding, is carried
along with the record and is never compared between volunteers.</p>
<p>Assistants are instructed to report only what the summary states and to leave a field blank instead of
guessing.</p>

<h2 id="independence">How independent contributions work</h2>
<ul>
<li>Each paper is first offered to {target} volunteers.</li>
<li>A volunteer is never given the same paper twice, and can submit only one answer per paper. A second
submission for the same paper is refused.</li>
<li>If an assistant asks for a task again before answering the one it holds, it is given the same paper
again, so a retry does not use up another paper.</li>
<li>When no open paper is left that a volunteer has not already done, the connector says so and the
assistant is told to stop.</li>
<li>Papers that already have answers are handed out first, so records complete steadily.</li>
<li>A paper handed out but not answered within 30 minutes is offered to someone else.</li>
<li>Volunteers cannot see each other's answers. The connector never returns them, and this site shows only how
many answers an unfinished paper has.</li>
</ul>
<p><b>Gap:</b> independence is between nicknames, not people or models. The system does not know which AI model
a volunteer used and cannot stop one person registering twice.</p>

<h2 id="consensus">How field-level consensus is calculated</h2>
<p>Six structured fields are checked for agreement. After every submission the paper is re-evaluated. For
each of the six fields, the most common answer is <i>settled</i> when:</p>
<ol>
<li>at least {quorum} volunteers gave it, and</li>
<li>they are more than half of all answers received so far.</li>
</ol>
<p>When all six fields are settled, the paper is accepted and published. This can happen as soon as the
first {quorum} answers agree on everything, before a third volunteer has answered.</p>
<p id="late"><b>Late answers.</b> A volunteer who was handed a paper before it was decided can still submit
afterwards. That answer is stored and counts as one of the volunteer's contributions, but it does not
reopen or change the record, and the vote counts shown for the record stay as they were when it was
decided. It is included when that volunteer's agreement rate is calculated.</p>
<p>Before comparison, answers are tidied: text is lower-cased and trimmed; lists ignore order, duplicates
and extra spaces; the participant count is compared as a number, and a blank only matches a blank.</p>

<h2 id="disagreement">What happens when contributors disagree</h2>
<p>If the answers so far do not settle every field, the paper stays open. Once {target} volunteers have
answered without agreement, it is offered to more, up to {maximum} in total. If {maximum} answers still do
not settle every field, the paper is <b>flagged for future human review</b> and is not published. (In the
connector and in <code>/stats.json</code> this status keeps its original machine name,
<code>needs_review</code>.)</p>

<h2 id="freetext">How free-text answers are compared</h2>
<p>The key finding is not compared at all. The published sentence is copied from the first volunteer whose
six structured fields all matched the agreed answer. It is therefore an <b>AI-generated summary, not
independently verified</b>: one assistant wrote it and nobody, human or AI, has checked it.</p>
<p>Treatments and countries are free-text lists and are compared as exact words after tidying. There is no
handling of synonyms, spelling variants or abbreviations, so “DRC” and “Democratic Republic of the Congo”
count as a disagreement. This makes false disagreement more likely than false agreement.</p>

<h2 id="review">What human review involves</h2>
<p><b>Gap:</b> today, nothing. There is no review tool, no reviewers have been appointed, and accepted records
are not spot-checked. Three different things are kept apart on this site:</p>
<div class="table-scroll"><table>
<thead><tr><th>State</th><th>Meaning</th><th>Papers today</th></tr></thead><tbody>
<tr><td>Flagged for future human review</td><td>Volunteers could not agree. The paper is unpublished and waits
until a review process exists.</td><td>Shown live on the dashboard</td></tr>
<tr><td>Awaiting a reviewer</td><td>A reviewer has been assigned and has not decided yet.</td><td>None. This state cannot occur yet</td></tr>
<tr><td>Reviewed by a person</td><td>A named reviewer checked the record and the decision was recorded.</td><td>None. This has never happened</td></tr>
</tbody></table></div>
<p>The site does not describe any record as reviewed, verified or checked by a person, because the database
has no record of a review.</p>

<h2 id="limitations">Limitations of AI extraction</h2>
<ul>
<li>Assistants can misread, over-infer or invent details, particularly numbers.</li>
<li>Assistants built on the same underlying model tend to make the same mistakes, which agreement cannot detect.</li>
<li>Only the summary is read, not the full paper. Summaries often omit or simplify results.</li>
<li>There are no known-answer check questions mixed into the tasks, so individual reliability is not measured.</li>
<li>Agreement rates shown on profiles describe consistency with other volunteers, not correctness.</li>
<li>The key-finding sentence is not checked by anyone.</li>
</ul>

<h2 id="provenance">Dataset provenance and versioning</h2>
<p>The dataset is the set of accepted records, downloadable as a CSV file generated at the moment of
download. Each row carries the paper's identifier and a <code>synthetic</code> column that is true for invented
studies. Per-field vote counts are stored and shown in the research explorer.</p>
<p>Two columns were added at the end of the file after the first release, so existing readers keep working:
<code>key_finding_basis</code>, which is always <code>ai_generated_summary_not_independently_verified</code>, and
<code>human_reviewed</code>, which is <code>False</code> for every row until a review is actually recorded.</p>
<p><b>Gap:</b> there are no numbered releases, no change log, no persistent identifier and no licence statement
yet. Two downloads on different days can differ.</p>

<h2 id="bias">Known sources of bias</h2>
<ul>
<li><b>Language and access:</b> the planned source is English-language, open-access abstracts.</li>
<li><b>Category lists:</b> diseases and study designs outside the fixed lists collapse into “other”.</li>
<li><b>Volunteer mix:</b> contributors are self-selected and likely to use a small number of popular AI models.</li>
<li><b>Agreement filter:</b> papers that are hard to summarise are more likely to be contested, so the accepted
set leans toward clearly written studies.</li>
</ul>
</div></section>
"""


def profile() -> str:
    return """
<section class="flush profile-page"><div class="wrap">
<div id="profile" aria-live="polite"></div>
</div></section>
"""


def not_found() -> str:
    return f"""
<section class="page-head center"><div class="wrap narrow">
<p class="eyebrow">Error 404</p>
<h1>That page is not here</h1>
<p class="lede">The address may be mistyped, or the page may have been removed. A contributor profile also
disappears when its owner leaves the project.</p>
<div class="actions center"><a class="btn primary" href="/">Go to the home page</a>
<a class="btn" href="/explore">{icon("search", 16)} Research explorer</a></div>
</div></section>
"""
