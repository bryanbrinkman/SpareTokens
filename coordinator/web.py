"""The public website: pages, JSON for the live parts, static files and the dataset export.

Pages are plain HTML shells; anything live is fetched from the JSON routes below by the
scripts in coordinator/static. Nothing here writes to the database.
"""

from __future__ import annotations

import csv
import gzip
import hashlib
import io
import json
import mimetypes
import re
from dataclasses import dataclass
from html import escape
from pathlib import Path

from starlette.requests import Request
from starlette.responses import JSONResponse, RedirectResponse, Response

from . import pages
from .achievements import FOUNDING_LIMIT, achievements, next_up
from .store import MAX_REPLICAS, QUORUM, TARGET_REPLICAS, Store

STATIC = Path(__file__).parent / "static"
CSV_COLUMNS = ["source_id", "title", "disease", "study_design", "interventions",
               "sample_size", "countries", "outcome_direction", "key_finding", "synthetic",
               # Added after the first release, always at the end so older readers keep working.
               "key_finding_basis", "human_reviewed"]
# The six structured fields are agreed by vote; the key finding is one assistant's sentence.
KEY_FINDING_BASIS = "ai_generated_summary_not_independently_verified"

# Scripts and styles come only from this site, so text supplied by volunteers can never run.
SECURITY_HEADERS = {
    "Content-Security-Policy": (
        "default-src 'self'; img-src 'self' data: blob:; style-src 'self' 'unsafe-inline'; "
        "script-src 'self'; base-uri 'none'; form-action 'self'; frame-ancestors 'none'"),
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "strict-origin-when-cross-origin",
}


@dataclass
class Site:
    project_name: str
    invite_only: bool = False
    public_url: str = ""
    operator_name: str = ""
    operator_bio: str = ""
    contact: str = ""
    source_url: str = ""


def _static_version() -> str:
    digest = hashlib.sha256()
    for path in sorted(STATIC.rglob("*")):
        if path.is_file():
            digest.update(path.read_bytes())
    return digest.hexdigest()[:10]


def _send(request: Request, body: str | bytes, media: str, status: int = 200,
          headers: dict | None = None) -> Response:
    raw = body.encode() if isinstance(body, str) else body
    out = dict(headers or {})
    out["Vary"] = "Accept-Encoding"
    if len(raw) > 1024 and "gzip" in request.headers.get("accept-encoding", ""):
        raw = gzip.compress(raw, 6)
        out["Content-Encoding"] = "gzip"
    return Response(raw, status_code=status, media_type=media, headers=out)


def _base_url(request: Request, site: Site) -> str:
    """The public address of this server, as the visitor's browser sees it."""
    if site.public_url:
        return site.public_url
    host = request.headers.get("host", request.url.netloc)
    scheme = request.headers.get("x-forwarded-proto", request.url.scheme).split(",")[0].strip()
    return f"{scheme}://{host}"


def _int(value: str | None, default: int) -> int:
    try:
        return int(value) if value is not None else default
    except ValueError:
        return default


def register(mcp, store: Store, site: Site, registry=None, admin_token: str = "") -> None:
    version = _static_version()

    def pilot_state() -> str:
        """'all', 'some' or 'none' of the papers volunteers can see are fictional."""
        t = store.dashboard()
        if t["papers"] and t["fictional_papers"] == t["papers"]:
            return "all"
        return "some" if t["fictional_papers"] else "none"

    def page(request: Request, *, title: str, description: str, body: str, path: str,
             scripts: tuple[str, ...] = (), boot: dict | None = None, status: int = 200) -> Response:
        html = pages.layout(
            title=title, description=description, body=body, path=path, scripts=scripts,
            boot=boot, version=version, base_url=_base_url(request, site),
            pilot=pilot_state(), site=site)
        return _send(request, html, "text/html; charset=utf-8", status,
                     {**SECURITY_HEADERS, "Cache-Control": "no-cache"})

    def json_response(data, status: int = 200) -> JSONResponse:
        return JSONResponse(data, status_code=status, headers={"Cache-Control": "no-store"})

    def with_achievements(profile: dict) -> dict:
        items = achievements(profile)
        return {**profile, "achievements": items, "next_achievement": next_up(items),
                "founding_limit": FOUNDING_LIMIT}

    # --- pages --------------------------------------------------------------
    @mcp.custom_route("/", methods=["GET"])
    async def home(request: Request) -> Response:
        return page(
            request, path="/", title="Spare Tokens: put your spare AI tokens to work",
            description=("Contribute a little of your AI capacity to help organize scientific "
                         "knowledge and support public-interest projects. Currently a fictional-data pilot."),
            body=pages.home(site), scripts=("hero.js", "dashboard.js", "demo.js", "home.js"),
            boot={"dashboard": store.dashboard()})

    @mcp.custom_route("/join", methods=["GET"])
    async def join_page(request: Request) -> Response:
        base = _base_url(request, site)
        return page(
            request, path="/join", title="Start contributing: Spare Tokens",
            description="Connect your AI assistant to Spare Tokens in a few guided steps.",
            body=pages.join(), scripts=("join.js",),
            boot={"mcp_url": base + "/mcp", "invite_only": site.invite_only, "site": base,
                  "pilot": pilot_state()})

    @mcp.custom_route("/explore", methods=["GET"])
    async def explore_page(request: Request) -> Response:
        return page(
            request, path="/explore", title="Research explorer: Spare Tokens",
            description="Search every paper in the current Spare Tokens project and see its review status.",
            body=pages.explore(), scripts=("explore.js",))

    @mcp.custom_route("/community", methods=["GET"])
    async def community_page(request: Request) -> Response:
        return page(
            request, path="/community", title="Community: Spare Tokens",
            description="Contributors, shared milestones and recent activity on Spare Tokens.",
            body=pages.community(), scripts=("dashboard.js", "community.js"))

    @mcp.custom_route("/projects", methods=["GET"])
    async def projects_page(request: Request) -> Response:
        return page(
            request, path="/projects", title="Projects: Spare Tokens",
            description="The active Spare Tokens pilot, and the kinds of public-interest projects it could support later.",
            body=pages.projects(site), scripts=("dashboard.js", "projects.js"),
            boot={"dashboard": store.dashboard()})

    @mcp.custom_route("/transparency", methods=["GET"])
    async def transparency_page(request: Request) -> Response:
        return page(
            request, path="/transparency", title="Trust and transparency: Spare Tokens",
            description="Who runs Spare Tokens, what the connector can do, what is collected and what is shown publicly.",
            body=pages.transparency(site, _base_url(request, site)))

    @mcp.custom_route("/trust", methods=["GET"])
    async def trust_redirect(request: Request) -> Response:
        return RedirectResponse("/transparency", status_code=308)

    @mcp.custom_route("/methodology", methods=["GET"])
    async def methodology_page(request: Request) -> Response:
        return page(
            request, path="/methodology", title="Methodology: Spare Tokens",
            description="How papers are assigned, how agreement is calculated, and what agreement does and does not show.",
            body=pages.methodology(TARGET_REPLICAS, QUORUM, MAX_REPLICAS))

    @mcp.custom_route("/u/{public_id}", methods=["GET"])
    async def profile_page(request: Request) -> Response:
        public_id = request.path_params["public_id"]
        profile = store.profile(public_id) if re.fullmatch(r"[A-Za-z0-9_-]{6,40}", public_id) else None
        if profile is None:
            return not_found(request)
        name = profile["name"]
        return page(
            request, path="/u", title=f"{name}: Spare Tokens contributor",
            description=f"{name} has made {profile['contributions']} contributions to Spare Tokens.",
            body=pages.profile(), scripts=("share.js", "profile.js"),
            boot={"profile": with_achievements(profile), "site": _base_url(request, site),
                  "project": site.project_name})

    def not_found(request: Request) -> Response:
        return page(request, path="", title="Page not found: Spare Tokens",
                    description="That page does not exist.", body=pages.not_found(), status=404)

    # --- JSON for the live parts of the site ---------------------------------
    @mcp.custom_route("/stats.json", methods=["GET"])
    async def stats_json(request: Request) -> JSONResponse:
        return JSONResponse(store.totals())

    @mcp.custom_route("/api/dashboard", methods=["GET"])
    async def api_dashboard(request: Request) -> JSONResponse:
        return json_response(store.dashboard())

    @mcp.custom_route("/api/papers", methods=["GET"])
    async def api_papers(request: Request) -> JSONResponse:
        q = request.query_params
        return json_response(store.search_papers(
            q=q.get("q", "")[:120], disease=q.get("disease", "")[:60], design=q.get("design", "")[:60],
            state=q.get("state", "")[:20], sort=q.get("sort", "recent")[:20],
            offset=_int(q.get("offset"), 0), limit=_int(q.get("limit"), 12)))

    @mcp.custom_route("/api/community", methods=["GET"])
    async def api_community(request: Request) -> JSONResponse:
        period = request.query_params.get("period", "all")
        if period not in ("week", "month", "all"):
            period = "all"
        t = store.totals()
        return json_response({
            "period": period,
            "leaderboard": store.leaderboard(period),
            "milestones": store.milestones(),
            "goal": {"papers": t["papers"], "accepted": t["accepted"]},
            "contributions": t["submissions"],
            "available_now": store.available_for(None),
            "activity": store.activity(10),
        })

    @mcp.custom_route("/api/contributors/{public_id}", methods=["GET"])
    async def api_contributor(request: Request) -> JSONResponse:
        public_id = request.path_params["public_id"]
        profile = store.profile(public_id) if re.fullmatch(r"[A-Za-z0-9_-]{6,40}", public_id) else None
        if profile is None:
            return json_response({"error": "No contributor has that profile address."}, 404)
        return json_response(with_achievements(profile))

    @mcp.custom_route("/api/lookup", methods=["GET"])
    async def api_lookup(request: Request) -> JSONResponse:
        """Confirm a contribution arrived: the public record for a nickname, if it exists."""
        handle = request.query_params.get("handle", "")[:60]
        public_id = store.lookup(handle) if handle.strip() else None
        if public_id is None:
            return json_response({"found": False})
        p = store.profile(public_id)
        return json_response({"found": True, "profile": {
            k: p[k] for k in ("id", "name", "anonymous", "contributions", "consensus",
                              "awaiting", "in_review", "last_contribution_at", "available")}})

    # --- dataset --------------------------------------------------------------
    @mcp.custom_route("/export.csv", methods=["GET"])
    async def export_csv(request: Request) -> Response:
        buf = io.StringIO()
        writer = csv.DictWriter(buf, fieldnames=CSV_COLUMNS, extrasaction="ignore")
        writer.writeheader()
        for r in store.accepted_records():
            row = dict(r, interventions="; ".join(r["interventions"]), countries="; ".join(r["countries"]),
                       key_finding_basis=KEY_FINDING_BASIS, human_reviewed=False)
            # Stop spreadsheet apps from treating volunteer-supplied text as a formula.
            for k, val in row.items():
                if isinstance(val, str) and val[:1] in "=+-@":
                    row[k] = "'" + val
            writer.writerow(row)
        return Response(buf.getvalue(), media_type="text/csv",
                        headers={"Content-Disposition": "attachment; filename=dataset.csv"})

    # --- static files and housekeeping -----------------------------------------
    @mcp.custom_route("/static/{path:path}", methods=["GET"])
    async def static_file(request: Request) -> Response:
        target = (STATIC / request.path_params["path"]).resolve()
        if STATIC.resolve() not in target.parents or not target.is_file():
            return not_found(request)
        media = mimetypes.guess_type(target.name)[0] or "application/octet-stream"
        if media.startswith("text/") or media in ("application/javascript", "image/svg+xml"):
            media += "; charset=utf-8"
        # Every reference carries ?v=<hash of all static files>, so a long cache is safe.
        cache = "public, max-age=31536000, immutable" if request.query_params.get("v") else "public, max-age=300"
        return _send(request, target.read_bytes(), media,
                     headers={"Cache-Control": cache, "X-Content-Type-Options": "nosniff"})

    @mcp.custom_route("/favicon.ico", methods=["GET"])
    async def favicon(request: Request) -> Response:
        return RedirectResponse(f"/static/favicon.svg?v={version}", status_code=308)

    @mcp.custom_route("/robots.txt", methods=["GET"])
    async def robots(request: Request) -> Response:
        base = _base_url(request, site)
        return Response(f"User-agent: *\nAllow: /\nDisallow: /api/\nDisallow: /admin\nSitemap: {base}/sitemap.xml\n",
                        media_type="text/plain")

    @mcp.custom_route("/sitemap.xml", methods=["GET"])
    async def sitemap(request: Request) -> Response:
        base = escape(_base_url(request, site))
        urls = "".join(f"<url><loc>{base}{p}</loc></url>" for p in (
            "/", "/join", "/explore", "/missions", "/projects", "/community", "/transparency", "/methodology"))
        return Response('<?xml version="1.0" encoding="UTF-8"?>'
                        f'<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">{urls}</urlset>',
                        media_type="application/xml")

    # Registered last, and after the MCP endpoint, so it only sees addresses nothing else claims.
    # --- research missions and their administration ---------------------------
    if registry is not None:
        from . import admin, missions_web

        def simple_page(request: Request, title: str, body: str | None, status: int = 200, *, path: str = "",
                        description: str = "", private: bool = False) -> Response:
            if body is None:
                return not_found(request)
            response = page(request, title=title, description=description or title, body=body, path=path, status=status)
            if private:      # administrator pages are never cached or indexed
                response.headers["Cache-Control"] = "no-store"
                response.headers["X-Robots-Tag"] = "noindex, nofollow"
            return response

        missions_web.register(mcp, registry, site, simple_page, store.totals)
        admin.register(mcp, registry, admin_token,
                       lambda request, title, body, status=200: simple_page(request, title, body, status, private=True))

    @mcp.custom_route("/{rest:path}", methods=["GET"])
    async def anything_else(request: Request) -> Response:
        if request.url.path.startswith("/api/"):
            return json_response({"error": "Not found."}, 404)
        return not_found(request)


def boot_json(data: dict) -> str:
    """JSON that is safe to place inside a <script type="application/json"> element."""
    return json.dumps(data).replace("<", "\\u003c").replace(">", "\\u003e").replace("&", "\\u0026")
