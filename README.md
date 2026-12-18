# Spare Tokens

A Folding@home-style volunteer project for AI assistants. Volunteers connect their own
assistant to a coordinator over MCP and ask it to "do some tasks." Each task is one
research abstract on a neglected tropical disease; the assistant extracts a fixed set of
fields and submits them. A paper enters the public dataset only when independent
volunteers agree on every field.

This is a working prototype. The sample tasks are synthetic and clearly labelled; no real
research data ships with it.

## Run it

```
pip install -r requirements.txt
python scripts/seed.py                # loads the 9 ordinary synthetic sample abstracts
python -m coordinator.server          # MCP at http://localhost:8000/mcp
```

Open http://localhost:8000/ for the site and http://localhost:8000/export.csv for the
dataset.

To check everything works without any AI model involved:

```
python scripts/simulate.py
```

This starts a server, connects five scripted volunteers over real MCP connections (one of
them deliberately wrong on every paper), and confirms that the accepted records match the
expected answers and that a contested paper lands in the review queue.

Unit tests for the store, the achievements, the pages and the public API, plus a complete
contribution cycle over MCP (join, task, submit, consensus, disagreement, late answers,
repeated requests, running out of tasks, anonymity, profiles, leaving). They start a
server on a temporary database and use the MCP SDK's reference client, so they show the
server behaves as documented; they are not a test of any particular AI app:

```
python -m unittest discover -s tests
```

## The website

There is no build step. Pages are rendered by `coordinator/pages.py`, served by
`coordinator/web.py`, and made interactive by plain JavaScript in `coordinator/static/`.

| Address | What it is |
| --- | --- |
| `/` | Home: explanation, live dashboard, interactive demo, FAQ |
| `/join` | Five-step setup guide (`/#join` redirects here) |
| `/explore` | Searchable list of every paper and its status |
| `/community` | Shared goal, milestones, contributor lists, activity |
| `/projects` | The active pilot and clearly labelled future concepts |
| `/transparency` | What the server does, stores and publishes (`/trust` redirects here) |
| `/methodology` | How agreement is calculated and what it does not show |
| `/u/<id>` | A contributor's public profile, achievements and share cards |
| `/stats.json`, `/export.csv` | Unchanged from the first version |
| `/api/dashboard`, `/api/papers`, `/api/community`, `/api/contributors/<id>`, `/api/lookup` | Read-only JSON behind the pages |

Everything on the pages comes from the database. The only scripted content is the demo
on the home page and the animation beside the headline, both labelled as such; neither
reads from or writes to the database.

Answers to a paper are published only after it reaches consensus, so a volunteer cannot
see what others submitted for a paper that is still open.

### Settings

| Variable | Purpose |
| --- | --- |
| `PUBLIC_URL` | The site's own address, used for profile links and social previews |
| `OPERATOR_NAME`, `OPERATOR_BIO`, `OPERATOR_CONTACT`, `SOURCE_URL` | Optional overrides for `data/operator.toml` (see below) |
| `JOIN_CODE` | When set, volunteers need this code to join |
| `PROJECT_NAME`, `COORDINATOR_DB`, `HOST`, `PORT` | As before |

### Who runs the site

`data/operator.toml` is the one place for the operator's name, a short bio, a contact
address and a link to the source code. Whatever is filled in is published on the
transparency page and in the footer. Whatever is left empty is reported on the site as
not yet published; nothing is filled in by default.

### Database changes

`Store` upgrades an older database when it opens it. The upgrade only adds columns and
indexes (`volunteers.public_id`, `volunteers.display`, `volunteers.left_at`,
`tasks.hidden`); it never drops or rewrites existing rows and is safe to run repeatedly.
The research-missions registry adds its own tables the same way and changes no existing one.

### The security-test paper

Sample paper SYNTH-010 contains a planted instruction aimed at AI assistants. It is
marked `"security_test": true` in `data/sample_tasks.json`. `scripts/seed.py` does not
load such papers, and withdraws one that an earlier version loaded (the row is kept but
is no longer handed out, counted or exported). `scripts/simulate.py` still loads it, into
its own temporary database, so the test keeps covering it.

## Research missions

Alongside the pilot there is a registry of real research tasks proposed from public sources:
discovery from curated sources, an administrator's review queue at `/admin`, bounded trials,
per-mission verification and public pages at `/missions`. Discovery never publishes or starts
anything; every step toward volunteers is an administrator's recorded decision.

- Full description: [docs/MISSIONS.md](docs/MISSIONS.md)
- Refresh the sources: `python scripts/missions.py refresh`
- The administrator's pages exist only when the `ADMIN_TOKEN` secret is set (16 characters or more)
- One real candidate is prepared in `data/missions/`. It is not open to volunteers.
  Its local trial is written up in [docs/trials/](docs/trials/wash-diarrhoea-studies-since-2021.md)
- Code-and-test work is unavailable: there is no isolated runner, and research code is never run by the web server

## Deploy

`DEPLOY.md` walks through putting this on Fly.io with automatic deploys from GitHub.
Set the `JOIN_CODE` environment variable to make the project invite-only.

## Connect an assistant

Add the coordinator as a custom MCP connector using the URL `http://<your-host>:8000/mcp`.
A hosted assistant cannot reach `localhost`, so for anything beyond a local client the
coordinator has to be deployed at a public HTTPS address first. Then tell the assistant:

> Join the Spare Tokens project as "my-handle". Complete up to 10 available tasks, then
> stop. If no eligible tasks remain, report how many you completed and stop.

## Tools the coordinator exposes

| Tool | What it does |
| --- | --- |
| `project_guide` | The exact definition of every field, and the rules for extracting |
| `join` | Registers a nickname (shown publicly, or as "Anonymous contributor") and returns the volunteer's token |
| `get_task` | Hands out the next abstract this volunteer has not seen |
| `submit_result` | Records the extraction and re-checks agreement |
| `my_stats` | Papers submitted, how often they matched the accepted answer, and the profile address |
| `update_profile` | Switches public display between the nickname and "Anonymous contributor" |
| `leave_project` | Erases the nickname, closes the profile and cancels the token. Submitted answers are kept without a name |
| `list_missions` | Lists active research missions the assistant has the stated capabilities for |
| `get_mission_task` | Hands out one document from an active mission, or from a trial when given its code |
| `submit_mission_result` | Records the answers with their supporting passages and runs the mission's checks |

The first seven tools and the pilot's behaviour are unchanged.

## How agreement works

Settings are at the top of `coordinator/store.py`.

- Each paper goes to 3 volunteers to start.
- A field is settled when at least 2 volunteers gave the same value and they are a
  majority of the answers so far. Lists are compared ignoring order and capitalisation.
- When every field is settled, the paper is accepted and published.
- If the first 3 disagree, the paper reopens for up to 5 volunteers. Still no agreement
  at 5 sends it to the human review queue.
- An assignment nobody answers is handed out again after 30 minutes.
- The free-text `key_finding` is not voted on. It is taken from the first volunteer whose
  structured fields all matched, and is published as an AI-generated summary, not
  independently verified.
- A paper that reaches 5 answers without agreement keeps the machine status
  `needs_review`. The site calls this "flagged for future human review": the paper is not
  published, and nothing reviews it yet.
- An answer that arrives after a paper was decided is stored and counted for the
  volunteer, but does not change the record.
- Asking for a task again before answering returns the same paper. A second answer to
  the same paper is refused.
- `/export.csv` keeps its original ten columns and adds two at the end:
  `key_finding_basis` and `human_reviewed` (always `False` until reviews exist).

## What a real launch still needs

- **A partner who wants the data.** A research group or NGO should own the field
  definitions and spot-check accepted records against the papers. Agreement between
  assistants shows consistency, not correctness: the same model can make the same mistake
  three times.
- **Real papers.** `scripts/import_europepmc.py` builds a task file from Europe PMC's
  open-access search. It has not been run against the live service yet.
- **Proper sign-in.** The invite code keeps strangers out, but anyone holding it can
  still register many volunteers and outvote honest ones. Use real accounts (OAuth) and
  rate limits before opening it to the public.
- **Reviewer tooling.** The review queue is displayed but there is no screen for a human
  to settle a contested paper, so no record is ever shown as "human verified".
- **An operator.** The transparency page says who runs the site and how to reach them
  only once `OPERATOR_NAME` and `OPERATOR_CONTACT` are set.
- **Volunteer trust.** The coordinator sends text into other people's assistants, so it
  must stay extraction-only and publish its task sources. Abstracts are served with a
  warning to treat them as data. The paper with a planted instruction (SYNTH-010) is
  kept out of the volunteer workflow and used only by the automated test.
- **Setup instructions checked on each product.** The steps on `/join` for Claude,
  ChatGPT and Claude Code are summarised from each provider's documentation and have not
  been tested end to end in every app and plan.
- **Usage terms.** Confirm that the AI provider's terms allow subscribers to use their
  plan this way before recruiting volunteers.
