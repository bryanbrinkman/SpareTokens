"""Finding candidate projects in curated public sources.

Discovery only records what a source lists, as "discovered" entries in the registry. It
never publishes, activates or runs anything. A refresh can be repeated safely: a candidate
already known by its source identifier or its address is not recorded twice.

Retrieval is deliberately modest: a fixed list of sources, one request per source per
refresh, an honest User-Agent, robots.txt respected, a size cap and a timeout.
"""

from __future__ import annotations

import html
import ipaddress
import json
import os
import re
import socket
import time
import urllib.error
import urllib.request
import urllib.robotparser
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urljoin, urlsplit

from .registry import Registry, normalise_url

USER_AGENT = "SpareTokens-discovery/1.0 (volunteer research project; fetches public listings a few times a day)"
MAX_BYTES = 3_000_000
TIMEOUT = 25
SOURCES_FILE = Path(__file__).resolve().parent.parent / "data" / "sources.json"


class FetchError(Exception):
    pass


def _public_host(host: str) -> bool:
    """Refuse addresses on private networks, so a submitted URL cannot reach internal services.

    Where all traffic leaves through a filtering proxy that does the name lookup itself,
    setting DISCOVERY_TRUST_PROXY=1 skips the local lookup. Leave it unset otherwise.
    """
    if os.environ.get("DISCOVERY_TRUST_PROXY") == "1" and os.environ.get("HTTPS_PROXY"):
        return not re.fullmatch(r"[\d.]+|\[?[0-9a-f:]+\]?|localhost", host, re.I)
    try:
        infos = socket.getaddrinfo(host, 443, proto=socket.IPPROTO_TCP)
    except OSError:
        return False
    for info in infos:
        ip = ipaddress.ip_address(info[4][0])
        if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved or ip.is_multicast or ip.is_unspecified:
            return False
    return True


class _NoRedirectOffSite(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        parts = urlsplit(newurl)
        if parts.scheme != "https" or not _public_host(parts.hostname or ""):
            raise FetchError("The page redirected to an address that is not allowed.")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def fetch(url: str, *, accept: str = "text/html,application/json;q=0.9,*/*;q=0.5", check_robots: bool = True,
          check_host: bool = True) -> tuple[str, str]:
    """Fetch one public page. Returns (final address, text). Raises FetchError with a plain reason."""
    parts = urlsplit(url)
    if parts.scheme != "https" or not parts.hostname:
        raise FetchError("Only https addresses can be fetched.")
    if check_host and not _public_host(parts.hostname):
        raise FetchError("That address is not a public internet host.")
    if check_robots:
        robots = urllib.robotparser.RobotFileParser()
        try:
            req = urllib.request.Request(f"https://{parts.netloc}/robots.txt", headers={"User-Agent": USER_AGENT})
            with urllib.request.urlopen(req, timeout=TIMEOUT) as r:
                robots.parse(r.read(200_000).decode("utf-8", "replace").splitlines())
            if not robots.can_fetch(USER_AGENT, url):
                raise FetchError("The site's robots.txt does not permit fetching this page.")
        except urllib.error.HTTPError as e:
            if e.code in (401, 403):
                raise FetchError("The site's robots.txt is not readable, so the page was not fetched.") from None
        except (urllib.error.URLError, OSError):
            pass    # no robots.txt to read; the page request below reports any real outage
    opener = urllib.request.build_opener(_NoRedirectOffSite)
    try:
        req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": accept})
        with opener.open(req, timeout=TIMEOUT) as r:
            raw = r.read(MAX_BYTES + 1)
            if len(raw) > MAX_BYTES:
                raise FetchError("The page is larger than the size limit.")
            charset = r.headers.get_content_charset() or "utf-8"
            return r.geturl(), raw.decode(charset, "replace")
    except urllib.error.HTTPError as e:
        raise FetchError(f"The source answered with HTTP {e.code}.") from None
    except (urllib.error.URLError, OSError, ValueError) as e:
        raise FetchError(f"The source could not be reached ({getattr(e, 'reason', e)}).") from None


class _Page(HTMLParser):
    """Pulls the title, description and links out of a page without running anything in it."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.title, self.meta, self.links = "", {}, []
        self._in_title, self._link, self._skip = False, None, 0

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag in ("script", "style", "noscript"):
            self._skip += 1
        elif tag == "title":
            self._in_title = True
        elif tag == "meta":
            name = (a.get("property") or a.get("name") or "").lower()
            if name and a.get("content"):
                self.meta.setdefault(name, a["content"].strip())
        elif tag == "a" and a.get("href"):
            self._link = [a["href"], ""]

    def handle_endtag(self, tag):
        if tag in ("script", "style", "noscript"):
            self._skip = max(0, self._skip - 1)
        elif tag == "title":
            self._in_title = False
        elif tag == "a" and self._link:
            self.links.append((self._link[0], " ".join(self._link[1].split())))
            self._link = None

    def handle_data(self, data):
        if self._skip:
            return
        if self._in_title:
            self.title += data
        if self._link is not None:
            self._link[1] += data


def parse_page(text: str) -> _Page:
    page = _Page()
    page.feed(text)
    page.title = " ".join(page.title.split())
    return page


def clean(text: str, limit: int = 600) -> str:
    text = " ".join(html.unescape(re.sub(r"<[^>]+>", " ", text or "")).split())
    return text if len(text) <= limit else text[:limit - 1].rsplit(" ", 1)[0] + "…"


# --- adapters -------------------------------------------------------------------------
# Each adapter takes the source's entry from data/sources.json and returns candidates.
# An adapter is only listed here once it has been checked against the live source.
ADAPTERS = {}


def adapter(name):
    def register(fn):
        ADAPTERS[name] = fn
        return fn
    return register


CATEGORY_WORDS = [
    ("neglected_diseases", r"neglected tropical|schistosom|leishmania|chagas|dengue|trachoma|leprosy|helminth|"
                           r"filariasis|onchocerc|malaria|tubercul|rabies"),
    ("clean_water", r"drinking water|water treatment|water quality|water pump|water point|water supply|sanitation|hygiene|\bwash\b|wastewater"),
    ("food_and_hunger", r"food loss|food security|post-?harvest|nutrition|hunger|crop|agricultur|famine|smallholder"),
    ("cancer", r"cancer|tumou?r|oncolog|melanoma|lesion|carcinoma"),
    ("climate_and_environment", r"climate|forest|wildlife|biodiversity|flood|drought|energy|conservation|species|ocean"),
    ("health", r"health|disease|clinical|medical|patient|hospital|diagnos"),
]


def guess_category(text: str) -> str:
    """A first sorting by the words the source itself uses. An administrator can change it."""
    low = (text or "").lower()
    for category, pattern in CATEGORY_WORDS:
        if re.search(pattern, low):
            return category
    return "other"


def _text(fragment: str, limit: int = 600) -> str:
    return clean(fragment, limit)


@adapter("drivendata_listing")
def drivendata_listing(src: dict) -> list[dict]:
    """DrivenData's public competitions page. One card per competition; no API is documented."""
    final, text = fetch(src["url"])
    out = []
    for block in re.split(r'(?=<div class="[^"]*panel-container)', text)[1:]:
        link = re.search(r'<h3[^>]*panel-competition-title[^>]*>\s*<a href="(/competitions/(\d+)/[^"]+)"[^>]*>(.*?)</a>', block, re.S)
        if not link:
            continue
        desc = re.search(r'row-description.*?<p[^>]*>(.*?)<span', block, re.S)
        host = re.search(r'alt="Hosted by ([^"]+)"', block)
        tags = re.findall(r'data-category_([a-z_]+)="1"', block)
        state = "open for entries" if 'data-status_active="1"' in block else "closed" if 'data-status_completed="1"' in block else ""
        title, objective = _text(link.group(3), 160), _text(desc.group(1) if desc else "")
        facts = [f"Listed by DrivenData as {state}." if state else "", f"Hosted by {_text(host.group(1), 80)}." if host else ""]
        out.append({
            "source_ident": link.group(2), "source_url": urljoin(final, link.group(1)), "title": title,
            "source_objective": " ".join(x for x in [objective] + facts if x),
            "category": guess_category(" ".join([title, objective] + tags)),
        })
    if not out:
        raise ValueError("no competitions found")
    return out


@adapter("grand_challenge_listing")
def grand_challenge_listing(src: dict) -> list[dict]:
    """Grand Challenge's public challenges page (first page only).

    The site also has an API, but its robots.txt disallows /api/, so the page is read instead.
    """
    final, text = fetch(src["url"])
    out = []
    for block in text.split('gc-card')[1:]:
        link = re.search(r'class="stretched-link" href="(https://([a-z0-9-]+)\.grand-challenge\.org/)"', block)
        title = re.search(r'<h5[^>]*card-title[^>]*>(.*?)</h5>', block, re.S)
        if not link or not title:
            continue
        desc = re.search(r'data-description="([^"]*)"', block)
        kind = re.search(r'title="([^"]*challenge \(Type \d\))"', block)
        done = "Challenge completed" in block
        name, objective = _text(title.group(1), 160), _text(desc.group(1) if desc else "")
        facts = [f"Listed as: {_text(kind.group(1), 80)}." if kind else "", "Listed as completed." if done else ""]
        out.append({
            "source_ident": link.group(2), "source_url": link.group(1), "title": name,
            "source_objective": " ".join(x for x in [objective] + facts if x),
            "category": guess_category(name + " " + objective + " medical"),
        })
    if not out:
        raise ValueError("no challenges found")
    return out


@adapter("threeie_egm")
def threeie_egm(src: dict) -> list[dict]:
    """3ie's evidence gap maps page: each map's title, address and 3ie's own description."""
    final, text = fetch(src["url"])
    out, seen = [], set()
    pattern = (r'<h2 class="heading-2">\s*<a href="([^"]+)"[^>]*>(.*?)</a>\s*</h2>'
               r'(.*?)(?=<h2 class="heading-2">|$)')
    for url, title, rest in re.findall(pattern, text, re.S):
        url = urljoin(final, html.unescape(url)).replace("http://", "https://")
        if "evidence-gap-map" not in rest.lower() and "/egm" not in url:
            continue
        ident = normalise_url(url)
        if ident in seen:
            continue
        seen.add(ident)
        desc = re.search(r'<div class="description[^"]*">(.*?)</div>', rest, re.S)
        name, objective = _text(title, 160), _text(desc.group(1) if desc else "")
        out.append({"source_ident": ident, "source_url": url, "title": name, "source_objective": objective,
                    "category": guess_category(name + " " + objective)})
    if not out:
        raise ValueError("no evidence gap maps found")
    return out


@adapter("europepmc_search")
def europepmc_search(src: dict) -> list[dict]:
    """Europe PMC's documented REST search (https://europepmc.org/RestfulWebService).

    The query in data/sources.json decides what is listed. Each record carries the licence
    Europe PMC reports, so reuse conditions are recorded from the source rather than assumed.
    """
    from urllib.parse import urlencode
    query = urlencode({"query": src["query"], "format": "json", "resultType": "core",
                       "pageSize": int(src.get("page_size", 25)), "sort": "FIRST_PDATE_D desc"})
    _, text = fetch(f"{src['url']}?{query}", accept="application/json")
    out = []
    for r in json.loads(text)["resultList"]["result"]:
        ident = r.get("pmcid") or r.get("id")
        if not ident or not r.get("title"):
            continue
        licence = (r.get("license") or "").upper()
        url = f"https://europepmc.org/article/{r.get('source', 'MED')}/{r['id']}"
        title = _text(r["title"], 200)
        journal = ((r.get("journalInfo") or {}).get("journal") or {}).get("title", "")
        objective = _text(r.get("abstractText", ""), 600)
        out.append({
            "source_ident": ident, "source_url": url, "title": title, "source_objective": objective,
            "source_org": f"{journal} ({r.get('pubYear', '')}), indexed by Europe PMC" if journal else "Europe PMC",
            "category": guess_category(title + " " + objective),
            "access_conditions": (f"Europe PMC reports this article's licence as {licence}." if licence else
                                  "Europe PMC reports no open licence for this article. Link to it; do not copy its text."),
            "inputs": [{"name": "The article" + (f" (doi:{r['doi']})" if r.get("doi") else ""), "url": url,
                        "access": licence or "no open licence reported"}],
        })
    return out


def manual_candidate(url: str) -> dict:
    """Describe one page an administrator submitted by hand, from its own title and description."""
    final, text = fetch(url)
    page = parse_page(text)
    title = page.meta.get("og:title") or page.title or final
    return {
        "source_key": "manual", "source_ident": normalise_url(final), "source_url": final, "source_kind": "manual",
        "title": clean(title, 160), "source_org": page.meta.get("og:site_name", "") or urlsplit(final).hostname,
        "source_objective": clean(page.meta.get("og:description") or page.meta.get("description", ""), 600),
        "source_checked_at": time.time(), "source_check_ok": True,
    }


def load_sources() -> list[dict]:
    return json.loads(SOURCES_FILE.read_text(encoding="utf-8"))["sources"]


def refresh(registry: Registry, only: str = "", draft=None) -> list[dict]:
    """Fetch every curated source once. Returns one report line per source.

    A source that fails is recorded as failed, with the time; its existing candidates keep
    the date of their last successful check and are not marked as freshly verified.
    """
    from .proposals import draft_proposal
    draft = draft or draft_proposal
    report = []
    for src in load_sources():
        if only and src["key"] != only:
            continue
        fn = ADAPTERS.get(src.get("adapter", ""))
        if fn is None or not src.get("enabled", True):
            report.append({"key": src["key"], "ok": None, "found": 0, "new": 0,
                           "note": src.get("disabled_reason") or "No adapter is enabled for this source. Use manual URL submission."})
            continue
        try:
            found = fn(src)
        except FetchError as e:
            registry.record_source(src["key"], src["name"], src["kind"], src["url"], ok=False, error=str(e))
            report.append({"key": src["key"], "ok": False, "found": 0, "new": 0, "note": str(e)})
            continue
        except Exception as e:      # a changed page layout must not stop the other sources
            note = f"The source's format was not what the adapter expects ({type(e).__name__})."
            registry.record_source(src["key"], src["name"], src["kind"], src["url"], ok=False, error=note)
            report.append({"key": src["key"], "ok": False, "found": 0, "new": 0, "note": note})
            continue
        new = 0
        for c in found:
            c.setdefault("source_key", src["key"])
            c.setdefault("source_kind", src["kind"])
            c.setdefault("source_org", src["name"])
            c.setdefault("source_checked_at", time.time())
            c.update({k: v for k, v in draft(c).items() if k not in c or not c[k]})
            new += registry.upsert_candidate(c, actor="discovery")[1]
        registry.record_source(src["key"], src["name"], src["kind"], src["url"], ok=True, count=len(found))
        report.append({"key": src["key"], "ok": True, "found": len(found), "new": new, "note": ""})
    return report
