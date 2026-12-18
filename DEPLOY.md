# Deploy to Fly.io from GitHub

> **How this copy is deployed:** the app `sparetokens` was first created from the Fly.io
> dashboard (Launch an app from GitHub), so steps 1 to 3 below are already done. Fly does
> not redeploy on its own when `main` changes; the GitHub Actions workflow in
> `.github/workflows/fly.yml` does that, and it needs the `FLY_API_TOKEN` secret from
> step 4. A deploy token can also be created in the Fly dashboard under the app's Tokens
> page. The workflow can be started by hand from the repository's Actions tab.

After this one-time setup, every push to the `main` branch on GitHub redeploys the app.

You need the Fly command-line tool (`fly`) once, to create the app and a deploy token.
Install instructions: https://fly.io/docs/flyctl/install/

## 1. Put the code on GitHub

Create a new, empty repository on github.com (no README, no licence), then from this folder:

```
git init -b main
git add .
git commit -m "Spare Tokens coordinator"
git remote add origin https://github.com/<you>/<repo>.git
```

Do not push yet. The first push triggers a deploy, and the next steps have to exist first.

## 2. Create the Fly app

```
fly auth login
fly launch --no-deploy
```

When asked whether to copy the existing `fly.toml`, say yes. When asked whether to tweak
the settings, say yes and give the app a name of your own. The name becomes the address,
`https://<name>.fly.dev`. Check afterwards that `fly.toml` still contains the `[mounts]`
section; the database needs it.

## 3. Set an invite code

Anyone who knows the address can otherwise register as a volunteer. Pick a code and
share it only with people you invite:

```
fly secrets set JOIN_CODE=<a-code-you-choose>
```

## 4. Give GitHub permission to deploy

```
fly tokens create deploy -x 999999h
```

Copy the whole output, including `FlyV1` and the space after it. On GitHub, open the
repository's Settings > Secrets and variables > Actions, choose "New repository secret",
name it `FLY_API_TOKEN`, and paste the token as the value. Treat the token like a
password: do not paste it into chat, email or a file in the repository.

## 5. Push

```
git add fly.toml
git commit -m "Fly app name"
git push -u origin main
```

Watch the deploy under the repository's Actions tab. When it finishes:

- Site: `https://<name>.fly.dev/`
- MCP address for volunteers: `https://<name>.fly.dev/mcp`

## 6. Tell visitors who runs it (optional but recommended)

In `fly.toml`, under `[env]`, set `PUBLIC_URL` to the site's address. Then fill in
`data/operator.toml` with your name, a short bio, a contact address and, if the code is
public, its address, and push. Until a value is filled in, the transparency page and
footer state that it has not been published. None of this is secret.

## 7. Turn on the administrator's review queue (optional)

Research missions are reviewed at `/admin`. Those pages answer "not found" until you set a secret:

```bash
fly secrets set ADMIN_TOKEN="$(openssl rand -base64 24)" --app sparetokens
```

Keep the value in your password manager. To list what the curated sources publish:

```bash
fly ssh console -C "python scripts/missions.py refresh"
```

Nothing found this way is shown or opened to volunteers until you decide so. See [docs/MISSIONS.md](docs/MISSIONS.md).

## Upgrading an existing deployment

Nothing needs to be run by hand. On the first start after an upgrade the server adds the
new columns to the existing database (it never removes or rewrites data), and the start
command withdraws the security-test sample paper from the volunteer queue, so the paper
count drops from 10 to 9. Existing volunteers, tokens and submissions carry over.

The research-missions release adds new tables on first start and loads the prepared
candidate in `data/missions/` as a proposal. It is not open to volunteers.

## Connect a volunteer's assistant

The site's own guide at `https://<name>.fly.dev/join` walks through this. In short: add
`https://<name>.fly.dev/mcp` as a custom connector, then say:

> Join the Spare Tokens project as "my-handle" with invite code <code>. Complete up to 10
> available tasks, then stop.

## Good to know

- The app stops itself when idle and wakes on the next request, so the first request
  after a quiet period takes a few seconds.
- The database is on a Fly volume named `spare_tokens_data`. A volume belongs to one
  machine, so keep the app at one machine (the workflow passes `--ha=false` for this).
- Volumes are not backed up off the machine beyond Fly's snapshots. Download
  `/export.csv` now and then if the data starts to matter.
- To load real papers: build a task file with `scripts/import_europepmc.py`, add it to
  the `data` folder, and add a matching `seed.py` line to the start command in
  the `Dockerfile`.
