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
python scripts/seed.py                # loads the 10 synthetic sample abstracts
python -m coordinator.server          # MCP at http://localhost:8000/mcp
```

Open http://localhost:8000/ for the results page and http://localhost:8000/export.csv for
the dataset.

To check everything works without any AI model involved:

```
python scripts/simulate.py
```

This starts a server, connects five scripted volunteers over real MCP connections (one of
them deliberately wrong on every paper), and confirms that the accepted records match the
expected answers and that a contested paper lands in the review queue.

## Deploy

`DEPLOY.md` walks through putting this on Fly.io with automatic deploys from GitHub.
Set the `JOIN_CODE` environment variable to make the project invite-only.

## Connect an assistant

Add the coordinator as a custom MCP connector using the URL `http://<your-host>:8000/mcp`.
A hosted assistant cannot reach `localhost`, so for anything beyond a local client the
coordinator has to be deployed at a public HTTPS address first. Then tell the assistant:

> Join the Spare Tokens project as "my-handle" and do 10 tasks.

## Tools the coordinator exposes

| Tool | What it does |
| --- | --- |
| `project_guide` | The exact definition of every field, and the rules for extracting |
| `join` | Registers a display name and returns the volunteer's token |
| `get_task` | Hands out the next abstract this volunteer has not seen |
| `submit_result` | Records the extraction and re-checks agreement |
| `my_stats` | Papers submitted and how often they matched the accepted answer |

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
  structured fields all matched.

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
  to settle a contested paper.
- **Volunteer trust.** The coordinator sends text into other people's assistants, so it
  must stay extraction-only and publish its task sources. Abstracts are served with a
  warning to treat them as data; sample paper SYNTH-010 contains a planted instruction to
  test that volunteers' assistants ignore it.
- **Usage terms.** Confirm that the AI provider's terms allow subscribers to use their
  plan this way before recruiting volunteers.
