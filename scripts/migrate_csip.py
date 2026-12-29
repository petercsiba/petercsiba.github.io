#!/usr/bin/env python3
"""Migrate Peter Csiba's archived csip.sk site to dependency-free HTML.

The crawler is deliberately sequential, cached, and conservative with Internet
Archive requests. The generated site itself has no runtime dependencies.
"""

from __future__ import annotations

import argparse
import gzip
import hashlib
import html
import json
import mimetypes
import os
from pathlib import Path
import re
import sys
import time
import unicodedata
from urllib.error import HTTPError, URLError
from urllib.parse import parse_qs, quote, unquote, urljoin, urlparse, urlunparse
from urllib.request import Request, urlopen

try:
    from bs4 import BeautifulSoup, Tag
except ImportError as exc:
    raise SystemExit(
        "Install the migration-only dependency first; see scripts/README.md."
    ) from exc

ROOT = Path(__file__).resolve().parent.parent
CACHE = ROOT / ".cache" / "csip"
PAGE_CACHE = CACHE / "pages"
POSTS_INVENTORY = CACHE / "posts-inventory.json"
LEGACY_INVENTORY = CACHE / "legacy-inventory.json"
ASSET_MAP_FILE = CACHE / "asset-map.json"
FAILURES_FILE = CACHE / "failures.json"
PENDING_FILE = ROOT / "scripts" / "csip-pending-media.json"
REPORT_FILE = ROOT / "scripts" / "csip-migration-report.md"
FEATURED = {
    "path": "featured/its-a-people-problem-not-a-tech-problem/",
    "title": "It’s a people problem, not a tech problem.",
    "source": "scripts/featured-interview.txt",
    "links": [
        ("[YouTube]", "https://www.youtube.com/watch?v=spuVLGlbors"),
        ("[Apple Podcasts]", "https://podcasts.apple.com/gb/podcast/s3-e2-its-a-people-problem-not-a-tech-problem/id1734000908?i=1000787141266"),
        ("[Spotify]", "https://open.spotify.com/episode/38Fx1qDvfHBo91ec4wzY3E?si=48674658a0064eb5"),
        ("[LinkedIn]", "https://www.linkedin.com/feed/update/urn:li:activity:7542654600387145730/"),
    ],
}

ARCHIVE_TIMESTAMP = "20251018231518"
ARCHIVE_PREFIX = "https://web.archive.org/web/"
BASE_URL = "http://www.csip.sk/"
SITE_URL = "https://www.petercsiba.com"
LATEST_POST = BASE_URL + "2017/12/16/ako-dalej-po-troch-rokoch-v-pupku-technologii/"
EXPECTED_POSTS = 88
DELAY = float(os.environ.get("CSIP_DELAY", "1.5"))
MAX_RETRIES = int(os.environ.get("CSIP_MAX_RETRIES", "6"))
USER_AGENT = "PeterCsibaPersonalArchive/1.0 (owner-requested static migration)"
DATED_URL = re.compile(r"^https?://(?:www\.)?csip\.sk/(\d{4})/(\d{2})/(\d{2})/([^/]+)/?$")
IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".gif", ".webp", ".svg"}
FILE_EXTENSIONS = {".pdf", ".zip", ".doc", ".docx", ".ppt", ".pptx", ".xls", ".xlsx", ".txt", ".csv", ".tex", ".tar", ".gz", ".rar", ".7z"}

# Standalone pages need editorial dates because WordPress pages did not expose
# useful publication metadata. Approximate dates are intentionally displayed as
# approximate rather than presented as exact publication days.
LEGACY = [
    {"path": "projekty/", "source": "projekty/", "title": "Projekty ~2010", "kind": "Project index", "index": False},
    {"path": "projekty/gsvm/", "source": "projekty/gsvm/", "title": "GSVM", "kind": "Project", "date": "2010", "sort_date": "2010-07-01"},
    {"path": "projekty/halma-simple/", "source": "projekty/halma-simple/", "title": "Halma Simple", "kind": "Project", "date": "2010", "sort_date": "2010-07-01"},
    {"path": "projekty/infected-hex-remake/", "source": "projekty/infected-hex-remake/", "title": "Infected Hex remake", "kind": "Project", "date": "2011", "sort_date": "2011-07-01"},
    {"path": "projekty/neural-networks/", "source": "projekty/neural-networks/", "title": "Neural Networks", "kind": "Studies", "date": "2011", "sort_date": "2011-03-31"},
    {"path": "projekty/particle-wars/", "source": "projekty/particle-wars/", "title": "Particle Wars", "kind": "Project", "date": "2009", "sort_date": "2009-07-01"},
    {"path": "projekty/particle-system/", "source": "?page_id=77", "title": "Particle System", "kind": "Project", "date": "2009", "sort_date": "2009-07-01"},
    {"path": "projekty/webove-aplikacie/", "source": "?page_id=224", "title": "Webové aplikácie", "kind": "Project index", "index": False},
    {"path": "projekty/csip-termin/", "source": "?page_id=228", "title": "Csip – Termíny", "kind": "Project", "date": "2010", "sort_date": "2010-08-06"},
    {"path": "projekty/karikatury/", "source": "?page_id=250", "title": "Karikatúry.sk", "kind": "Project", "date": "2010", "sort_date": "2010-08-21"},
    {"path": "projekty/tvorba-rts-strategie/", "source": "projekty/tvorba-rts-strategie/", "title": "RTS Strategy – Beyond the Skies", "kind": "Project", "date": "2010", "sort_date": "2010-07-01"},
    {"path": "projekty/tazup-file-sharing-protocol-with-client-application/", "source": "projekty/tazup-file-sharing-protocol-with-client-application/", "title": "Tazup – File sharing protocol with client application", "kind": "Project", "date": "2011", "sort_date": "2011-07-01"},
    {"path": "projekty/unsupervised-parsing-on-wsj-10-replicating-results-of-dennis-05/", "source": "projekty/unsupervised-parsing-on-wsj-10-replicating-results-of-dennis-05/", "title": "Unsupervised parsing on WSJ-10", "kind": "Studies", "date": "Apr 2013", "sort_date": "2013-04-30"},
    {"path": "studium/", "source": "studium/", "title": "Štúdium < 2013", "kind": "Studies", "date": "2011", "sort_date": "2011-07-01"},
    {"path": "studium/diplomova-praca/", "source": "studium/diplomova-praca/", "title": "Master Thesis – Bidirectional Neural Networks", "kind": "Studies", "date": "Jun 2014", "sort_date": "2014-06-30"},
    {"path": "studium/bakalarska-praca-anonymne-siete/", "source": "studium/bakalarska-praca-anonymne-siete/", "title": "Bakalárska práca – Anonymné siete", "kind": "Studies", "date": "Jun 2012", "sort_date": "2012-06-30"},
    {"path": "studium/fmfi-uk-1-semester/", "source": "?page_id=271", "title": "FMFI UK – 1. semester – Predmety", "kind": "Studies", "date": "2009", "sort_date": "2009-12-31"},
    {"path": "studium/fmfi-uk-2-semester/", "source": "?page_id=301", "title": "FMFI UK – 2. semester – Predmety", "kind": "Studies", "date": "2010", "sort_date": "2010-06-30"},
    {"path": "studium/fmfi-uk-3-semester/", "source": "?page_id=528", "title": "FMFI UK – 3. semester – Predmety", "kind": "Studies", "date": "2010", "sort_date": "2010-12-31"},
    {"path": "studium/fmfi-uk-2-rocnik/", "source": "studium/fmfi-uk-2-rocnik-predmety-a-ucitelia/", "title": "FMFI UK – 2. ročník – Predmety a učitelia", "kind": "Studies", "date": "2011", "sort_date": "2011-07-01"},
    {"path": "studium/poznamky-k-predmetom/", "source": "?page_id=635", "title": "Poznámky k predmetom", "kind": "Studies", "date": "2011", "sort_date": "2011-07-01"},
]

MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
ARCHIVE_MONTHS = [
    "2017/12", "2017/11", "2017/07", "2017/06", "2017/01",
    "2016/07", "2016/03", "2016/02", "2015/12", "2015/10",
    "2015/06", "2015/04", "2015/02", "2014/12", "2014/11",
    "2014/10", "2014/01", "2013/04", "2012/08", "2012/05",
    "2012/04", "2012/03", "2012/02", "2012/01", "2011/11",
    "2011/10", "2011/09", "2011/08", "2011/07", "2011/06",
    "2011/05", "2011/03", "2011/02", "2010/10", "2010/09",
    "2010/08", "2010/07", "2010/05", "2010/03", "2009/07",
]
_last_request = 0.0


def log(message: str) -> None:
    print(message, flush=True)


def read_json(path: Path, default):
    if not path.exists():
        return default
    return json.loads(path.read_text(encoding="utf-8"))


def write_json(path: Path, value) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    temporary.replace(path)


def normalize_original(url: str, base: str = BASE_URL) -> str:
    """Remove Wayback replay wrappers and canonicalize csip.sk URLs."""
    url = html.unescape(url.strip())
    match = re.match(r"https?://web\.archive\.org/web/\d+(?:[a-z]{2}_)?/(.+)$", url)
    if match:
        url = match.group(1)
    url = urljoin(base, url)
    parsed = urlparse(url)
    if parsed.hostname in {"csip.sk", "www.csip.sk"}:
        parsed = parsed._replace(scheme="http", netloc="www.csip.sk")
    return urlunparse(parsed)


def archive_url(original: str) -> str:
    return f"{ARCHIVE_PREFIX}{ARCHIVE_TIMESTAMP}id_/{original}"


def output_path(original: str) -> str | None:
    match = DATED_URL.match(original)
    if match:
        year, month, day, slug = match.groups()
        return f"{year}/{month}/{day}/{slugify(unquote(slug))}/"
    parsed = urlparse(original)
    if parsed.hostname == "www.csip.sk" and not parsed.query:
        return parsed.path.lstrip("/")
    return None


def slugify(value: str) -> str:
    value = unicodedata.normalize("NFKD", value).encode("ascii", "ignore").decode("ascii")
    value = re.sub(r"[^a-zA-Z0-9]+", "-", value.lower()).strip("-")
    return value or "entry"


def cache_path(original: str) -> Path:
    digest = hashlib.sha256(original.encode("utf-8")).hexdigest()
    return PAGE_CACHE / f"{digest}.html"


def decompress_payload(payload: bytes) -> bytes:
    # Some Wayback responses are gzip-compressed even without urllib requesting
    # or automatically decoding compression.
    return gzip.decompress(payload) if payload.startswith(b"\x1f\x8b") else payload


def fetch_bytes(original: str, *, use_cache: bool = True) -> tuple[bytes, str]:
    """Fetch one archived resource with caching, throttling, and backoff."""
    global _last_request
    original = normalize_original(original)
    cached = cache_path(original)
    metadata = cached.with_suffix(".json")
    if use_cache and cached.exists():
        return decompress_payload(cached.read_bytes()), read_json(metadata, {}).get("archive_url", archive_url(original))

    retryable = {403, 408, 409, 425, 429, 500, 502, 503, 504}
    for attempt in range(MAX_RETRIES):
        elapsed = time.monotonic() - _last_request
        if elapsed < DELAY:
            time.sleep(DELAY - elapsed)
        request = Request(archive_url(original), headers={"User-Agent": USER_AGENT})
        try:
            with urlopen(request, timeout=90) as response:
                payload = decompress_payload(response.read())
                final_url = response.geturl()
                content_type = response.headers.get("Content-Type", "")
                status = response.status
            _last_request = time.monotonic()
            if status != 200:
                raise HTTPError(archive_url(original), status, str(status), {}, None)
            if b"<title>Wayback Machine</title>" in payload[:5000] and b"404" in payload[:5000]:
                raise HTTPError(archive_url(original), 404, "Wayback capture not found", {}, None)
            cached.parent.mkdir(parents=True, exist_ok=True)
            cached.write_bytes(payload)
            write_json(metadata, {"original_url": original, "archive_url": final_url, "content_type": content_type})
            return payload, final_url
        except HTTPError as exc:
            _last_request = time.monotonic()
            if exc.code == 404:
                raise
            if exc.code not in retryable or attempt == MAX_RETRIES - 1:
                raise
            retry_after = exc.headers.get("Retry-After") if exc.headers else None
            wait = float(retry_after) if retry_after and retry_after.isdigit() else min(120, 5 * (2 ** attempt))
            log(f"    HTTP {exc.code}; waiting {wait:.0f}s before retry {attempt + 2}/{MAX_RETRIES}")
            time.sleep(wait)
        except (URLError, TimeoutError, ConnectionError) as exc:
            _last_request = time.monotonic()
            if attempt == MAX_RETRIES - 1:
                raise
            wait = min(120, 5 * (2 ** attempt))
            log(f"    {type(exc).__name__}; waiting {wait:.0f}s before retry {attempt + 2}/{MAX_RETRIES}")
            time.sleep(wait)
    raise RuntimeError(f"Unable to fetch {original}")


def soup_for(original: str) -> BeautifulSoup:
    payload, _ = fetch_bytes(original)
    return BeautifulSoup(payload, "html.parser")


def find_previous(soup: BeautifulSoup) -> str | None:
    navigation = soup.select_one(".post-navigation") or soup
    link = navigation.select_one("a[rel='prev']") or navigation.select_one(".nav-previous a")
    return normalize_original(link.get("href")) if link and link.get("href") else None


def parse_post(source_url: str, soup: BeautifulSoup) -> dict:
    article = soup.select_one("article.type-post") or soup.select_one(".post")
    if not article:
        raise ValueError(f"No post found at {source_url}")
    title_node = article.select_one(".entry-title") or article.find(["h1", "h2"])
    time_node = article.select_one("time.published") or article.select_one("time")
    if not title_node:
        raise ValueError(f"No post title found at {source_url}")
    title = title_node.get_text(" ", strip=True)
    date = time_node.get("datetime", "")[:10] if time_node else ""
    match = DATED_URL.match(source_url)
    if not date and match:
        date = "-".join(match.groups()[:3])
    if not date:
        raise ValueError(f"No publication date found at {source_url}")
    canonical = source_url
    canonical_node = soup.select_one("link[rel='canonical']")
    if canonical_node and DATED_URL.match(normalize_original(canonical_node.get("href", ""))):
        canonical = normalize_original(canonical_node.get("href"))
    if not DATED_URL.match(canonical):
        slug = match.group(4) if match else slugify(title)
        canonical = BASE_URL + date.replace("-", "/") + "/" + slug + "/"
    post_id = ""
    article_id = article.get("id", "")
    if article_id.startswith("post-"):
        post_id = article_id.removeprefix("post-")
    categories = [node.get_text(" ", strip=True) for node in article.select(".cat-links a")]
    return {
        "source_url": source_url,
        "original_url": canonical,
        "path": output_path(canonical),
        "title": title,
        "date": date[:10],
        "sort_date": date[:10],
        "kind": "Blog",
        "post_id": post_id,
        "categories": categories,
        "index": True,
    }


def article_permalink(article: Tag) -> str | None:
    title = article.select_one(".entry-title a") or article.select_one("h1 a") or article.select_one("h2 a")
    return normalize_original(title.get("href")) if title and title.get("href") else None


def monthly_post(current: str) -> tuple[dict, BeautifulSoup, str | None]:
    """Recover a missing individual permalink from its monthly archive."""
    match = DATED_URL.match(current)
    if not match:
        raise ValueError(f"Not a dated permalink: {current}")
    month = "/".join(match.groups()[:2])
    month_url = BASE_URL + month + "/"
    soup = soup_for(month_url)
    articles = soup.select("article.type-post") or soup.select(".post")
    selected = None
    for article in articles:
        if article_permalink(article) == current:
            selected = article
            break
    if not selected:
        raise ValueError(f"Post {current} not found in {month_url}")
    entry = parse_post(current, BeautifulSoup(str(selected), "html.parser"))
    entry["content_url"] = month_url

    # A legacy query permalink sometimes has a complete older capture even when
    # the modern pretty permalink was never archived.
    if entry.get("post_id"):
        legacy_url = BASE_URL + "?p=" + entry["post_id"]
        try:
            legacy_soup = soup_for(legacy_url)
            legacy_content = content_for(entry, legacy_soup)
            if len(legacy_content.get_text(" ", strip=True)) >= len(selected.get_text(" ", strip=True)) * 0.8:
                entry["content_url"] = legacy_url
        except Exception as exc:
            log(f"    legacy capture unavailable; using monthly archive ({exc})")

    previous = None
    position = articles.index(selected)
    if position + 1 < len(articles):
        previous = article_permalink(articles[position + 1])
    else:
        month_position = ARCHIVE_MONTHS.index(month)
        if month_position + 1 < len(ARCHIVE_MONTHS):
            next_month_url = BASE_URL + ARCHIVE_MONTHS[month_position + 1] + "/"
            next_soup = soup_for(next_month_url)
            next_articles = next_soup.select("article.type-post") or next_soup.select(".post")
            if next_articles:
                previous = article_permalink(next_articles[0])
    return entry, soup, previous


def repair_truncated_posts(entries: list[dict]) -> None:
    """Replace monthly excerpts with full text from older query archives."""
    changed = False
    for entry in entries:
        content = content_for(entry, page_soup(entry))
        if not content.select_one(".more-link"):
            continue
        month = entry["date"][:7].replace("-", "")
        alternate = BASE_URL + "?m=" + month
        log(f"    repairing truncated post: {entry['title']}")
        try:
            soup = soup_for(alternate)
            candidate = content_for(entry, soup)
            old_length = len(content.get_text(" ", strip=True))
            new_length = len(candidate.get_text(" ", strip=True))
            if not candidate.select_one(".more-link") and new_length > old_length:
                entry["content_url"] = alternate
                entry.pop("truncated", None)
                changed = True
                log(f"    recovered full text ({old_length} -> {new_length} characters)")
            else:
                entry["truncated"] = True
                changed = True
                log("    alternate capture is also truncated; retaining monthly excerpt for review")
        except Exception as exc:
            entry["truncated"] = True
            changed = True
            log(f"    alternate monthly capture unavailable: {exc}")
    if changed:
        write_json(POSTS_INVENTORY, entries)


def crawl_posts() -> list[dict]:
    entries = read_json(POSTS_INVENTORY, [])
    by_source = {entry["source_url"]: entry for entry in entries}
    current = entries[-1]["source_url"] if entries else LATEST_POST
    if entries:
        if "next_url" in entries[-1]:
            previous = entries[-1]["next_url"]
        else:
            previous = find_previous(soup_for(current))
        if not previous:
            repair_truncated_posts(entries)
            log(f"Post inventory already complete at {len(entries)} entries")
            return entries
        current = previous
    while current:
        if current in by_source:
            log(f"Post navigation loop detected at {current}")
            break
        log(f"[{len(entries) + 1:02d}/{EXPECTED_POSTS}] {current}")
        try:
            soup = soup_for(current)
            entry = parse_post(current, soup)
            previous = find_previous(soup)
        except HTTPError as exc:
            if exc.code != 404:
                raise
            log("    pretty permalink unavailable; trying legacy and monthly captures")
            failures = read_json(FAILURES_FILE, [])
            failures.append({"url": current, "error": "Individual capture unavailable; monthly/legacy fallback used", "stage": "post-fallback"})
            write_json(FAILURES_FILE, failures)
            entry, soup, previous = monthly_post(current)
        except Exception as exc:
            write_json(FAILURES_FILE, read_json(FAILURES_FILE, []) + [{"url": current, "error": str(exc), "stage": "post"}])
            raise
        entry["next_url"] = previous
        entries.append(entry)
        by_source[current] = entry
        write_json(POSTS_INVENTORY, entries)
        current = previous
    repair_truncated_posts(entries)
    log(f"Recovered {len(entries)} dated posts")
    if len(entries) != EXPECTED_POSTS:
        log(f"WARNING: expected {EXPECTED_POSTS}; inventory needs review")
    return entries


def crawl_legacy() -> list[dict]:
    entries = read_json(LEGACY_INVENTORY, [])
    by_path = {entry["path"]: entry for entry in entries}
    for number, config in enumerate(LEGACY, 1):
        path = config["path"]
        if path in by_path:
            continue
        source = urljoin(BASE_URL, config["source"])
        log(f"[legacy {number:02d}/{len(LEGACY)}] {source}")
        try:
            soup = soup_for(source)
            article = soup.select_one("article.type-page") or soup.select_one("article") or soup.select_one(".post")
            content = article.select_one(".entry-content") if article else soup.select_one(".entry-content")
            if not content:
                content = soup.select_one(".entry") or soup.select_one("#content")
            if not content or len(content.get_text(" ", strip=True)) < 10:
                raise ValueError("No substantial page content found")
            entry = dict(config)
            entry.update({"source_url": source, "index": config.get("index", True)})
            entries.append(entry)
            by_path[path] = entry
            write_json(LEGACY_INVENTORY, entries)
        except Exception as exc:
            failures = read_json(FAILURES_FILE, [])
            failures.append({"url": source, "path": path, "error": str(exc), "stage": "legacy"})
            write_json(FAILURES_FILE, failures)
            log(f"    FAILED: {exc}")
    return entries


def page_soup(entry: dict) -> BeautifulSoup:
    return soup_for(entry.get("content_url", entry["source_url"]))


def content_for(entry: dict, soup: BeautifulSoup) -> Tag:
    article = soup.find("article", id="post-" + entry["post_id"]) if entry.get("post_id") else None
    if not article and entry["kind"] == "Blog":
        article = soup.select_one("article.type-post") or soup.select_one(".post")
    elif not article:
        article = soup.select_one("article.type-page") or soup.select_one("article") or soup.select_one(".post")
    content = article.select_one(".entry-content") if article else None
    if not content:
        content = soup.select_one(".entry-content") or soup.select_one(".entry")
    if not content:
        raise ValueError(f"No content found for {entry['source_url']}")
    # Work on a detached copy so the source document remains available for links.
    return BeautifulSoup(str(content), "html.parser").find(True)


def clean_content(content: Tag) -> None:
    selectors = [
        "script", "style", "noscript", ".more-link", ".sharedaddy", ".sd-sharing",
        ".sociable", ".sociable-hacks", ".addtoany", ".comments", ".commentlist",
        "#respond", ".navigation", ".post-navigation", ".entry-footer", ".author-info",
        ".wpadvert", ".printfriendly", "iframe[src*='printfriendly']", "iframe[src*='csip.sk']",
    ]
    for selector in selectors:
        for node in content.select(selector):
            node.decompose()
    for node in content.find_all(True):
        for attribute in list(node.attrs):
            if attribute.startswith("on") or attribute in {"style", "class"}:
                del node.attrs[attribute]
    for text_node in list(content.find_all(string=True)):
        if text_node.strip() in {'.author-info', '.entry-footer'}:
            text_node.extract()
    # Empty WordPress spacer paragraphs add substantial noise on long posts.
    for paragraph in list(content.find_all("p")):
        if not paragraph.get_text(" ", strip=True) and not paragraph.find(["img", "iframe", "video", "audio"]):
            paragraph.decompose()


def internal_aliases(entries: list[dict]) -> dict[str, str]:
    aliases = {}

    def add(url: str, path: str) -> None:
        normalized = normalize_original(url)
        aliases[normalized] = path
        parsed = urlparse(normalized)
        if parsed.hostname == "www.csip.sk" and not parsed.query:
            aliases[normalized.rstrip("/")] = path
            aliases[normalized.rstrip("/") + "/"] = path

    for entry in entries:
        path = "/" + entry["path"]
        add(entry["source_url"], path)
        if "original_url" in entry:
            add(entry["original_url"], path)
        if entry.get("post_id"):
            add(BASE_URL + "?p=" + entry["post_id"], path)
        parsed = urlparse(entry["source_url"])
        if parsed.query:
            add(BASE_URL + "?" + parsed.query, path)
    for page_id, path in {
        "2": "/#about",
        "3": "/projekty/gsvm/",
        "53": "/projekty/",
        "56": "/projekty/particle-wars/",
        "77": "/projekty/particle-system/",
        "95": "/2010/05/01/gsvm-panorama/",
        "100": "/2010/05/20/3d-model/",
        "224": "/projekty/webove-aplikacie/",
        "228": "/projekty/csip-termin/",
        "250": "/projekty/karikatury/",
        "269": "/studium/",
        "271": "/studium/fmfi-uk-1-semester/",
        "287": "/projekty/halma-simple/",
        "301": "/studium/fmfi-uk-2-semester/",
        "322": "/projekty/tvorba-rts-strategie/",
        "421": "/projekty/infected-hex-remake/",
        "497": "/projekty/neural-networks/",
        "518": "/projekty/tazup-file-sharing-protocol-with-client-application/",
        "528": "/studium/fmfi-uk-3-semester/",
        "635": "/studium/poznamky-k-predmetom/",
        "660": "/studium/fmfi-uk-2-rocnik/",
        "680": "/#archive",
    }.items():
        add(f"{BASE_URL}?page_id={page_id}", path)
    for source, path in {
        "projekty/gsvm/3d-model/": "/2010/05/20/3d-model/",
        "projekty/gsvm/panorama/": "/2010/05/01/gsvm-panorama/",
        "studium/fmfi-uk-%e2%80%93-1-semester-%e2%80%93-predmety/": "/studium/fmfi-uk-1-semester/",
        "studium/fmfi-uk-%e2%80%93-2-semester-%e2%80%93-predmety/": "/studium/fmfi-uk-2-semester/",
        "studium/fmfi-uk-%e2%80%93-3-semester-%e2%80%93-predmety/": "/studium/fmfi-uk-3-semester/",
        "studium/fmfi-uk-–-1-semester-–-predmety/": "/studium/fmfi-uk-1-semester/",
        "studium/fmfi-uk-–-2-semester-–-predmety/": "/studium/fmfi-uk-2-semester/",
        "studium/fmfi-uk-–-3-semester-–-predmety/": "/studium/fmfi-uk-3-semester/",
    }.items():
        add(urljoin(BASE_URL, source), path)
    add(BASE_URL, "/")
    add(BASE_URL + "clanky/", "/#archive")
    add(BASE_URL + "about/", "/#about")
    return aliases


def asset_destination(original: str, content_type: str, *, image: bool) -> str:
    parsed = urlparse(original)
    name = Path(parsed.path).name or "asset"
    name = re.sub(r"[^a-zA-Z0-9._-]", "-", name)
    stem = Path(name).stem[:100]
    extension = Path(name).suffix.lower()
    if not extension or len(extension) > 8:
        extension = mimetypes.guess_extension(content_type.split(";")[0]) or (".jpg" if image else ".bin")
        name = stem + extension
    match = re.search(r"/(?:wp-content/)?uploads/(.+)$", parsed.path)
    if match and parsed.hostname == "www.csip.sk":
        relative = match.group(1)
        parent = str(Path(relative).parent)
        folder = "images/csip" if image else "files/csip"
        return f"{folder}/{parent}/{name}" if parent != "." else f"{folder}/{name}"
    digest = hashlib.sha256(original.encode("utf-8")).hexdigest()[:12]
    folder = "images/csip/external" if image else "files/csip/external"
    return f"{folder}/{digest}-{name}"


def valid_asset(payload: bytes, content_type: str, *, image: bool) -> bool:
    if not payload:
        return False
    lowered = payload[:200].lstrip().lower()
    if lowered.startswith(b"<!doctype html") or lowered.startswith(b"<html"):
        return False
    if image:
        return content_type.startswith("image/") or payload.startswith((b"\xff\xd8", b"\x89PNG", b"GIF8", b"<svg", b"<?xml"))
    return True


def download_asset(original: str, *, image: bool, asset_map: dict, failures: list) -> str | None:
    original = normalize_original(original)
    key = ("image:" if image else "file:") + original
    if key in asset_map:
        return asset_map[key] or None
    try:
        payload, _ = fetch_bytes(original)
        metadata = read_json(cache_path(original).with_suffix(".json"), {})
        content_type = metadata.get("content_type", "")
        if not valid_asset(payload, content_type, image=image):
            raise ValueError(f"Unexpected asset content type {content_type!r}")
        if len(payload) > 75 * 1024 * 1024:
            raise ValueError(f"Asset exceeds 75 MiB ({len(payload)} bytes)")
        destination = asset_destination(original, content_type, image=image)
        target = ROOT / destination
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(payload)
        asset_map[key] = "/" + destination
        log(f"    asset {destination} ({len(payload) // 1024} KiB)")
    except Exception as exc:
        asset_map[key] = None
        failures.append({"url": original, "error": str(exc), "stage": "image" if image else "file"})
        log(f"    ASSET FAILED {original}: {exc}")
    write_json(ASSET_MAP_FILE, asset_map)
    write_json(FAILURES_FILE, failures)
    return asset_map[key]


def image_candidates(node: Tag, source_base: str) -> list[str]:
    candidates = []
    parent = node.parent if node.parent and node.parent.name == "a" else None
    if parent and parent.get("href"):
        href = normalize_original(parent.get("href"), source_base)
        if Path(urlparse(href).path).suffix.lower() in IMAGE_EXTENSIONS:
            candidates.append(href)
    src = normalize_original(node.get("src", ""), source_base)
    # Prefer the unsized WordPress original over its generated thumbnail.
    candidates.append(re.sub(r"-\d+x\d+(?=\.[a-zA-Z]{3,4}$)", "", src))
    srcset = node.get("srcset", "")
    variants = []
    for variant in srcset.split(","):
        pieces = variant.strip().split()
        if not pieces:
            continue
        width = int(pieces[1].rstrip("w")) if len(pieces) > 1 and pieces[1].endswith("w") and pieces[1][:-1].isdigit() else 0
        variants.append((width, normalize_original(pieces[0], source_base)))
    candidates.extend(url for _, url in sorted(variants, reverse=True))
    candidates.append(src)
    return list(dict.fromkeys(candidate for candidate in candidates if candidate))


def pending_image_record(entry: dict, image: Tag, source_base: str) -> dict:
    figure = image.find_parent("figure")
    caption_node = figure.find("figcaption") if figure else None
    if not caption_node and image.parent:
        caption_node = image.parent.find_next_sibling("figcaption")
    return {
        "page": "/" + entry["path"],
        "title": entry["title"],
        "image_url": normalize_original(image.get("src", ""), source_base),
        "candidates": image_candidates(image, source_base),
        "alt": image.get("alt") or image.get("title") or "",
        "caption": caption_node.get_text(" ", strip=True) if caption_node else "",
    }


def defer_assets(content: Tag, entry: dict, source_base: str, pending: dict) -> None:
    """Keep text clean while cataloguing media for a later recovery pass."""
    initial_images = len(pending["images"])
    for image in list(content.find_all("img")):
        pending["images"].append(pending_image_record(entry, image, source_base))
        image.decompose()
    for figure in list(content.find_all("figure")):
        if not figure.get_text(" ", strip=True) and not figure.find(["img", "iframe"]):
            figure.decompose()
    for link in list(content.find_all("a", href=True)):
        original = normalize_original(link["href"], source_base)
        extension = Path(urlparse(original).path).suffix.lower()
        if extension in IMAGE_EXTENSIONS:
            link.unwrap()
        elif extension in FILE_EXTENSIONS and urlparse(original).hostname == "www.csip.sk":
            pending["documents"].append({
                "page": "/" + entry["path"],
                "title": entry["title"],
                "text": link.get_text(" ", strip=True),
                "url": original,
            })
            link.unwrap()
    deferred = len(pending["images"]) - initial_images
    if deferred:
        note = BeautifulSoup(
            f'<p class="media-note"><em>Media note: {deferred} original image(s) are catalogued for a later recovery pass.</em></p>',
            "html.parser",
        )
        content.append(note.p)


def process_assets(content: Tag, asset_map: dict, failures: list, source_base: str, pending: dict, entry: dict) -> None:
    for image in list(content.find_all("img")):
        candidates = image_candidates(image, source_base)
        local = None
        for candidate in candidates:
            local = download_asset(candidate, image=True, asset_map=asset_map, failures=failures)
            if local:
                break
        alt = image.get("alt") or image.get("title") or "Archived photograph"
        if local:
            image["src"] = local
            image["alt"] = alt
            image["loading"] = "lazy"
            image["decoding"] = "async"
            parent = image.parent
            if parent and parent.name == "a":
                parent_url = normalize_original(parent.get("href", ""), source_base)
                if Path(urlparse(parent_url).path).suffix.lower() in IMAGE_EXTENSIONS or urlparse(parent_url).hostname == "www.csip.sk":
                    parent["href"] = local
        else:
            pending["images"].append(pending_image_record(entry, image, source_base))
            replacement = BeautifulSoup(f'<p class="missing-media">Image unavailable in the archive: {html.escape(alt)}</p>', "html.parser").p
            image.replace_with(replacement)
        for attribute in ["srcset", "sizes", "title"]:
            if image.has_attr(attribute):
                del image.attrs[attribute]

    for link in list(content.find_all("a", href=True)):
        if not link["href"] or link["href"].startswith(("#", "mailto:", "tel:", "skype:", "javascript:", "data:")):
            continue
        original = normalize_original(link["href"], source_base)
        extension = Path(urlparse(original).path).suffix.lower()
        if extension in IMAGE_EXTENSIONS:
            key = "image:" + original
            if key in asset_map and asset_map[key]:
                link["href"] = asset_map[key]
        elif extension in FILE_EXTENSIONS and urlparse(original).hostname == "www.csip.sk":
            local = download_asset(original, image=False, asset_map=asset_map, failures=failures)
            if local:
                link["href"] = local
            else:
                pending["documents"].append({
                    "page": "/" + entry["path"], "title": entry["title"],
                    "text": link.get_text(" ", strip=True), "url": original,
                })
                link.unwrap()


def rewrite_links(content: Tag, aliases: dict[str, str], asset_map: dict, source_base: str) -> None:
    for node in content.find_all(["a", "iframe", "video", "audio", "source"], src=True) + content.find_all("a", href=True):
        attribute = "href" if node.name == "a" else "src"
        raw = node.get(attribute, "")
        if not raw or raw.startswith(("#", "mailto:", "tel:", "skype:", "javascript:", "data:")):
            continue
        if not re.match(r"^[a-zA-Z][a-zA-Z0-9+.-]*:", raw) and re.match(
            r"^(?:www\.)?[a-zA-Z0-9-]+\.(?:sk|cz|com|org|net)(?:/|$)", raw
        ):
            raw = "http://" + raw
        original = normalize_original(raw, source_base)
        without_fragment = original.split("#", 1)[0]
        fragment = original[len(without_fragment):]
        if without_fragment in aliases:
            node[attribute] = aliases[without_fragment] + fragment
            continue
        for key in ("image:" + without_fragment, "file:" + without_fragment):
            if key in asset_map and asset_map[key]:
                node[attribute] = asset_map[key] + fragment
                break
        else:
            node[attribute] = original


def unwrap_legacy_links(content: Tag, entry: dict, pending: dict) -> None:
    """Do not publish dead csip.sk links; keep their text and catalogue them."""
    for link in list(content.find_all("a", href=True)):
        parsed = urlparse(link["href"])
        if parsed.hostname in {"csip.sk", "www.csip.sk"}:
            pending["legacy_links"].append({
                "page": "/" + entry["path"],
                "title": entry["title"],
                "text": link.get_text(" ", strip=True),
                "url": link["href"],
            })
            link.unwrap()


def language_for(entry: dict, content: Tag) -> str:
    text = (entry["title"] + " " + content.get_text(" ", strip=True)[:3000]).lower()
    slovak = len(re.findall(r"\b(?:som|som|ako|ktor[ýéá]|práca|roku|bolo|bylo|sme|nie|pred|viac|tento|táto|môj|moja|je|na|sa|po|pre|ale)\b", text))
    english = len(re.findall(r"\b(?:the|and|this|that|with|from|have|was|were|project|network|learning|how|why|for|are|you)\b", text))
    return "sk" if slovak > english else "en"


def formatted_date(entry: dict) -> str:
    value = entry.get("date", "")
    if re.match(r"^\d{4}-\d{2}-\d{2}$", value):
        year, month, day = int(value[:4]), int(value[5:7]), int(value[8:10])
        return f"{MONTHS[month - 1]} {day}, {year}"
    return value


def header_markup(assets: str = "") -> str:
    return f"""  <header class="site-header">
    <div class="shell-wide header-row">
      <a class="site-name" href="/"><img class="header-avatar" src="{assets}images/peter-profile-bobab-circle.webp" alt=""><span>Peter Csiba</span></a>
      <div class="header-tools">
        <nav aria-label="Main navigation">
          <a href="/featured/its-a-people-problem-not-a-tech-problem/">⭐ Featured</a>
          <a href="/#thinking">Thinking</a>
          <a href="/#archive">Archive</a>
          <a href="https://blog.petercsiba.com/">Current writing</a>
        </nav>
        <div class="social-links header-social" aria-label="Social links">
          <a href="https://github.com/petercsiba" aria-label="GitHub"><img src="{assets}images/github.svg" alt=""></a>
          <a href="https://www.linkedin.com/in/peter-csiba/" aria-label="LinkedIn"><img src="{assets}images/linkedin.svg" alt=""></a>
          <a href="https://x.com/peter_csiba" aria-label="X"><img src="{assets}images/x-logo.svg" alt=""></a>
        </div>
      </div>
    </div>
    <div class="shell-wide"><p class="header-topics">Ruminates on creating systems, startup careers, family office and home improvement</p></div>
  </header>"""


def footer_markup() -> str:
    return """  <footer class="site-footer">
    <div class="shell-wide footer-inner">
      <span>© Peter Csiba</span>
      <div class="footer-links">
        <a href="/#archive">Archive</a>
        <a href="https://blog.petercsiba.com/">Current writing</a>
        <a href="https://github.com/petercsiba">GitHub</a>
        <a href="https://www.linkedin.com/in/peter-csiba/">LinkedIn</a>
      </div>
    </div>
  </footer>"""


def archive_years(entries: list[dict]) -> list[str]:
    return sorted({entry["sort_date"][:4] for entry in entries if entry.get("index", True)}, reverse=True)


def asset_prefix(entry: dict) -> str:
    """Relative prefix from a generated page back to the repository root."""
    depth = len(entry["path"].strip("/").split("/"))
    return "../" * depth


def page_html(entry: dict, content: Tag, language: str, all_entries: list[dict]) -> str:
    title = entry["title"]
    assets = asset_prefix(entry)
    date_label = formatted_date(entry)
    description = content.get_text(" ", strip=True)[:240]
    content_html = "\n".join(str(child) for child in content.contents)
    kind = "Writing" if entry["kind"] == "Blog" else entry["kind"]
    year = entry.get("sort_date", entry.get("date", "2010"))[:4]
    related = [
        item for item in all_entries
        if item.get("index", True) and item["sort_date"][:4] == year and item["path"] != entry["path"]
    ]
    related.sort(key=lambda item: (item["sort_date"], item["title"]), reverse=True)
    related_items = "\n".join(
        f'          <li><a href="/{item["path"]}">{html.escape(item["title"])}</a></li>'
        for item in related[:5]
    )
    if not related_items:
        related_items = '          <li><a href="/#archive">Browse the full archive</a></li>'
    year_items = " · ".join(
        f'<a href="/#year-{item}">{item}</a>' for item in archive_years(all_entries)
    )
    return f"""<!doctype html>
<html lang="{language}">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>{html.escape(title)} | Peter Csiba</title>
  <meta name="description" content="{html.escape(description, quote=True)}">
  <link rel="canonical" href="{SITE_URL}/{entry['path']}">
  <link rel="icon" type="image/svg+xml" href="{assets}images/favicon-pc.svg">
  <link rel="stylesheet" href="{assets}style.css">
</head>
<body>
{header_markup(assets)}
  <main class="shell-wide page-main">
    <nav class="breadcrumbs" aria-label="Breadcrumb">
      <a href="/">Home</a><span>›</span><a href="/#year-{year}">{year}</a><span>›</span><span>{html.escape(kind)}</span>
    </nav>
    <div class="article-layout">
      <article class="article-main">
        <header class="entry-header">
          <p class="entry-meta"><span class="kind-label">{html.escape(kind)}</span> · <time>{html.escape(date_label)}</time></p>
          <h1>{html.escape(title)}</h1>
        </header>
        <div class="entry-content">
{content_html}
        </div>
        <div class="article-end">
          <span></span>
          <p><strong>Published</strong> {html.escape(date_label)} on csip.sk</p>
        </div>
      </article>
      <aside class="article-aside" aria-label="Related information">
        <div class="aside-card author-card">
          <img src="{assets}images/peter-profile-bobab-circle.webp" alt="Peter Csiba">
          <p><strong>Peter Csiba</strong> — software engineer, builder, and occasional writer.</p>
          <p><a href="https://blog.petercsiba.com/">Current writing on Unsupervised Journey →</a></p>
        </div>
        <div class="aside-card">
          <h2>From {year}</h2>
          <ul>
{related_items}
          </ul>
        </div>
        <div class="aside-card archive-links">
          <h2>Archive years</h2>
          <p>{year_items}</p>
          <p><a href="/projekty/">Projects</a> · <a href="/studium/">Studies</a></p>
        </div>
      </aside>
    </div>
  </main>
{footer_markup()}
</body>
</html>
"""


RECENT_START = "<!-- recent-writing:start -->"
RECENT_END = "<!-- recent-writing:end -->"


def extract_recent_writing(page: str) -> str:
    for start_token, end_token in [
        (RECENT_START, RECENT_END),
        ("<!-- linkedin-archive:start -->", "<!-- linkedin-archive:end -->"),
    ]:
        if start_token in page and end_token in page:
            begin = page.index(start_token)
            finish = page.index(end_token, begin) + len(end_token)
            block = page[begin:finish]
            return block.replace("<!-- linkedin-archive:start -->", RECENT_START).replace("<!-- linkedin-archive:end -->", RECENT_END)
    return RECENT_START + "\n" + RECENT_END


def render_index(entries: list[dict], recent_writing: str | None = None) -> str:
    indexed = [
        entry for entry in entries
        if entry.get("index", True) and 2009 <= int(entry["sort_date"][:4]) <= 2017
    ]
    indexed.sort(key=lambda entry: (entry["sort_date"], entry["title"]), reverse=True)
    groups = []
    current_year = None
    for entry in indexed:
        year = entry["sort_date"][:4]
        if year != current_year:
            if current_year is not None:
                groups.append("      </ol>\n    </section>")
            groups.append(f'    <section class="archive-year" id="year-{year}">\n      <h3>{year}</h3>\n      <ol class="archive-list">')
            current_year = year
        if entry["kind"] == "Blog":
            month = MONTHS[int(entry["sort_date"][5:7]) - 1]
            date_label = f"{int(entry['sort_date'][8:10])} {month}"
            kind_label = ""
        else:
            date_label = entry.get("date", year)
            kind_label = f'<span class="entry-kind">{html.escape(entry["kind"])}</span>'
        source_label = '<span class="entry-source">csip.sk</span>'
        groups.append(
            f'        <li><a href="/{entry["path"]}">{html.escape(entry["title"])}</a>'
            f'<span class="entry-date">{kind_label}{source_label}{html.escape(date_label)}</span></li>'
        )
    if current_year is not None:
        groups.append("      </ol>\n    </section>")
    archive = "\n".join(groups)

    if recent_writing is None:
        recent_writing = RECENT_START + "\n" + RECENT_END
    recent_years = sorted({int(year) for year in re.findall(r'id="year-(\d{4})"', recent_writing)}, reverse=True)
    recent_year_links = " ".join(f'<a href="#year-{year}">{year}</a>' for year in recent_years)
    archive_year_links = " ".join(
        f'<a href="#year-{year}">{year}</a>' for year in archive_years(indexed)
    )
    post_count = sum(1 for entry in indexed if entry["kind"] == "Blog")
    return f"""<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Peter Csiba</title>
  <meta name="description" content="Peter Csiba's writing, studies, software projects, and travel notes from 2009 onward.">
  <meta name="theme-color" content="#ffffff">
  <link rel="canonical" href="{SITE_URL}/">
  <link rel="icon" type="image/svg+xml" href="images/favicon-pc.svg">
  <link rel="stylesheet" href="style.css">
</head>
<body>
{header_markup("")}
  <main class="shell-narrow home-main">
{featured_card_html()}
    <section id="thinking" class="archive thinking-archive">
      <div class="archive-heading">
        <h2>Thinking by Artisanal Writing</h2>
        <p>Essays, notes, and longer thoughts from recent years, newest first.</p>
        <nav class="year-nav" aria-label="Jump to recent writing year"><!-- recent-year-nav:start -->{recent_year_links}<!-- recent-year-nav:end --></nav>
      </div>
{recent_writing}
    </section>

    <section id="archive" class="archive">
      <div class="archive-heading">
        <p class="eyebrow">csip.sk · 2009–2017</p>
        <h2>Archive</h2>
        <p>{post_count} blog posts plus projects and studies in Slovak and English, newest first.</p>
        <nav class="year-nav" aria-label="Jump to archive year">{archive_year_links}</nav>
      </div>
{archive}
    </section>
  </main>
{footer_markup()}
</body>
</html>
"""


def write_legacy_redirect(path: str, target: str, title: str) -> None:
    destination = ROOT / path / "index.html"
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text(f"""<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <meta http-equiv="refresh" content="0; url={html.escape(target, quote=True)}">
  <link rel="canonical" href="{SITE_URL}{target}">
  <title>{html.escape(title)} | Peter Csiba</title>
  <link rel="stylesheet" href="../style.css">
</head>
<body><main class="shell-narrow" style="padding-top:48px"><p><a href="{html.escape(target, quote=True)}">Continue to {html.escape(title)} →</a></p></main></body>
</html>
""", encoding="utf-8")


STYLE = """/* Lethain-inspired clarity with Peter's blue/orange personal accents. */
:root {
  color-scheme: light;
  --ink: #333;
  --ink-strong: #1f2937;
  --muted: #6b7280;
  --link: #1772d0;
  --accent: #f09228;
  --blue: #2459d6;
  --gold: #e0a800;
  --mute: #6b7280;
  --c1: #2459d6;
  --c2: #7d9ff0;
  --c3: #bfd0f6;
  --c4: #e0a800;
  --c5: #f4d36a;
  --c6: #e3e8f1;
  --lane1: #bfd0f6;
  --lane2: #f4d36a;
  --lane3: #e3e8f1;
  --lane4: #2459d6;
  --line: #e5e7eb;
  --soft: #f6f7f9;
  --tint: #f1f7fd;
  --font-sans: "Avenir Next", Avenir, -apple-system, BlinkMacSystemFont, "Segoe UI", Helvetica, Arial, sans-serif;
  --font-serif: Athelas, Georgia, "Times New Roman", serif;
}
*, *::before, *::after { box-sizing: border-box; }
html { line-height: 1.15; -webkit-text-size-adjust: 100%; scroll-behavior: smooth; }
body { margin: 0; color: var(--ink); background: #fff; font-family: var(--font-sans); font-size: 16px; line-height: 1.6; }
img { border-style: none; }
a { color: var(--link); text-decoration-thickness: 1px; text-underline-offset: 2px; transition: color .15s ease-in; }
a:hover { color: var(--accent); text-decoration: none; }
a:focus-visible { outline: 2px solid var(--accent); outline-offset: 3px; }
.shell-wide { width: min(calc(100% - 48px), 1024px); margin-inline: auto; }
.shell-narrow { width: min(calc(100% - 48px), 768px); margin-inline: auto; }
.site-header { padding: 24px 0 16px; background: #fff; border-bottom: 1px solid #f0f1f3; }
.header-row { display: flex; align-items: center; justify-content: space-between; gap: 24px; }
.site-name { display: inline-flex; align-items: center; gap: 13px; color: var(--ink-strong); font-family: var(--font-serif); font-size: 32px; font-weight: 400; text-decoration: none; letter-spacing: -.015em; }
.site-name:hover { color: var(--link); }
.site-header nav { display: flex; flex-wrap: wrap; gap: 8px 26px; }
.site-header nav a { color: var(--ink-strong); font-size: 15px; text-decoration: none; }
.site-header nav a:hover { color: var(--link); }
.header-avatar { width: 48px; height: 48px; border-radius: 50%; object-fit: cover; }
.header-tools { display: flex; flex-wrap: wrap; align-items: center; gap: 14px 22px; }
.header-social { display: flex; align-items: center; gap: 10px; }
.header-social img { width: 20px; height: 20px; }
.header-topics { margin: 10px 0 0 61px; color: var(--muted); font-size: 15px; line-height: 1.5; }
.home-main { padding-top: 44px; }
.hero { display: flex; align-items: flex-start; gap: 26px; padding: 28px 32px; margin-bottom: 56px; background: linear-gradient(120deg, #f5f9fe 0%, #fff 70%); border: 1px solid #e5edf7; border-left: 4px solid var(--link); border-radius: 8px; }
.hero-portrait { flex: none; width: 112px; height: 112px; border-radius: 50%; object-fit: cover; box-shadow: 0 0 0 5px #fff, 0 0 0 6px #dfe7f1; }
.hero-copy { min-width: 0; }
.eyebrow { margin: 0 0 6px; color: var(--link); font-size: 12px; font-weight: 600; letter-spacing: .09em; text-transform: uppercase; }
.hero h1 { margin: 0 0 14px; color: var(--ink-strong); font-family: var(--font-serif); font-size: 36px; font-weight: 400; line-height: 1.2; letter-spacing: -.01em; }
.hero p { margin: 0 0 12px; line-height: 1.6; }
.profile-line { color: var(--link); font-size: 14px; font-weight: 600; }
.hero .tagline { color: var(--muted); font-size: 14px; }
.social-links { display: flex; flex-wrap: wrap; align-items: center; gap: 13px; margin-top: 16px; }
.social-links a:not(.contact-note) { display: inline-flex; opacity: .78; transition: opacity .15s ease-in, transform .15s ease-in; }
.social-links a:not(.contact-note):hover { opacity: 1; transform: translateY(-1px); }
.social-links img { display: block; width: 23px; height: 23px; object-fit: contain; }
.contact-note { margin-left: auto; color: var(--muted); font-size: 13px; text-decoration: none; }
.contact-note:hover { color: var(--accent); }
.archive-heading { padding-bottom: 22px; margin-bottom: 4px; border-bottom: 2px solid var(--ink-strong); }
.archive-heading h2 { margin: 0 0 8px; color: var(--ink-strong); font-family: var(--font-serif); font-size: 32px; font-weight: 400; line-height: 1.2; }
.archive-heading p:not(.eyebrow) { margin: 0; color: var(--muted); font-size: 14px; }
.year-nav { display: flex; flex-wrap: wrap; gap: 6px 8px; margin-top: 16px; }
.year-nav a { display: inline-block; padding: 3px 10px; color: var(--ink); background: var(--soft); border-radius: 4px; font-size: 13px; text-decoration: none; }
.year-nav a:hover { color: #fff; background: var(--link); }
.archive-year { display: grid; grid-template-columns: 70px minmax(0, 1fr); gap: 24px; padding: 26px 0 20px; border-bottom: 1px solid var(--line); scroll-margin-top: 20px; }
.archive-year h3 { margin: 5px 0 0; color: var(--muted); font-size: 16px; font-weight: 600; }
.archive-list { list-style: none; padding: 0; margin: 0; }
.archive-list li { display: flex; justify-content: space-between; align-items: baseline; gap: 20px; padding: 5px 0; line-height: 1.5; }
.archive-list li > a { flex: 1; color: var(--ink-strong); font-size: 16px; text-decoration: none; }
.archive-list li > a:hover { color: var(--link); text-decoration: underline; }
.entry-date { flex: none; color: var(--muted); font-size: 13px; white-space: nowrap; }
.entry-kind { display: inline-block; margin-right: 7px; padding: 1px 6px; color: var(--link); background: var(--tint); border-radius: 4px; font-size: 11px; line-height: 1.4; }
.entry-source { display: inline-block; margin-right: 7px; padding: 1px 6px; color: #555; background: #eef1f4; border-radius: 4px; font-size: 11px; font-weight: 500; line-height: 1.4; }
.page-main { padding-top: 28px; }
.breadcrumbs { display: flex; flex-wrap: wrap; gap: 8px; align-items: center; margin-bottom: 34px; color: var(--muted); font-size: 13px; }
.breadcrumbs a { color: var(--muted); text-decoration: none; }
.breadcrumbs a:hover { color: var(--link); }
.article-layout { display: grid; grid-template-columns: minmax(0, 1fr) 260px; gap: 56px; align-items: start; }
.article-main { min-width: 0; }
.entry-header { padding-bottom: 28px; margin-bottom: 32px; border-bottom: 1px solid var(--line); }
.entry-meta { margin: 0 0 14px; color: var(--muted); font-size: 14px; }
.kind-label { color: var(--link); font-weight: 600; }
.entry-header h1 { margin: 0; color: var(--ink-strong); font-family: var(--font-serif); font-size: clamp(34px, 5vw, 46px); font-weight: 400; line-height: 1.15; letter-spacing: -.015em; overflow-wrap: break-word; }
.entry-content { font-family: Georgia, "Times New Roman", serif; font-size: 18px; line-height: 1.68; overflow-wrap: break-word; }
.entry-content p, .entry-content ul, .entry-content ol, .entry-content blockquote, .entry-content table { margin: 0 0 1.3em; }
.entry-content a { color: var(--link); text-decoration: underline; }
.entry-content a:hover { color: var(--accent); text-decoration: none; }
.entry-content h2, .entry-content h3, .entry-content h4 { color: var(--ink-strong); font-family: var(--font-sans); line-height: 1.3; margin: 1.8em 0 .65em; }
.entry-content h2 { font-size: 27px; }
.entry-content h3 { font-size: 23px; }
.entry-content h4 { font-size: 19px; }
.entry-content li { margin-bottom: .35em; }
.entry-content ul, .entry-content ol { padding-left: 1.4em; }
.entry-content img { display: block; max-width: 100%; height: auto; margin: 24px auto 10px; border-radius: 4px; }
.entry-content figure { margin: 30px 0; }
.entry-content figure img { margin-top: 0; }
.entry-content figcaption { color: var(--muted); font-family: var(--font-sans); font-size: 14px; line-height: 1.45; text-align: center; }
.entry-content iframe { display: block; max-width: 100%; margin: 26px auto; border: 0; border-radius: 6px; aspect-ratio: 16 / 9; height: auto; width: 100%; }
.entry-content blockquote { padding: 12px 22px; margin-left: 0; background: #fafafa; border-left: 3px solid var(--accent); color: #444; }
.entry-content pre { overflow-x: auto; padding: 16px 18px; background: var(--soft); border: 1px solid var(--line); border-radius: 6px; font-size: 15px; line-height: 1.5; }
.entry-content code { font-family: Consolas, Monaco, monospace; font-size: .88em; background: var(--soft); border-radius: 3px; padding: .1em .3em; }
.entry-content pre code { background: none; padding: 0; }
.entry-content table { display: block; max-width: 100%; overflow-x: auto; border-collapse: collapse; font-family: var(--font-sans); font-size: 15px; }
.entry-content th, .entry-content td { padding: 8px 12px; border: 1px solid var(--line); vertical-align: top; text-align: left; }
.entry-content th { background: var(--soft); font-weight: 600; }
.entry-content hr { border: 0; height: 1px; margin: 40px 0; background: linear-gradient(to right, transparent, #ccc, transparent); }
.entry-content .fig { margin: 24px 0; padding: 16px 18px; background: #fff; border: 1px solid var(--line); border-radius: 8px; }
.entry-content .fig h4 { margin: 0 0 10px; font-size: 16px; }
#chart { display: block; width: 100%; height: auto; }
.entry-content .legend { display: flex; flex-wrap: wrap; gap: 6px 14px; margin-top: 10px; font-family: var(--font-sans); font-size: 13px; color: var(--muted); }
.entry-content .legend span::before { content: ""; display: inline-block; width: 11px; height: 11px; margin-right: 5px; vertical-align: -1px; background: var(--c); border-radius: 2px; }
.entry-content .dots { display: flex; flex-wrap: wrap; align-items: center; gap: 16px; }
.entry-content .dots .p { display: flex; flex-wrap: wrap; gap: 6px; }
.entry-content .dots i { display: block; width: 22px; height: 22px; background: var(--blue); border-radius: 50%; }
.entry-content .dots .one i { background: var(--ink); }
.entry-content .arrow { color: var(--muted); font-size: 22px; }
.entry-content .mini { display: grid; grid-template-columns: 6.5em 1fr 2em; align-items: center; gap: 8px; margin: 6px 0; font-family: var(--font-sans); font-size: 14px; }
.entry-content .mini > div { height: 14px; background: var(--blue); border-radius: 2px; }
.entry-content .mini > div.d { background: var(--c6); }
.entry-content .trend { margin: 0 0 16px; padding: 12px 14px; background: var(--soft); border-radius: 6px; font-family: var(--font-sans); font-size: 15px; line-height: 1.55; }
.entry-content .trend b { display: block; margin-bottom: 4px; }
.entry-content .score { color: var(--link); font-weight: 700; }
.entry-content .surprise { padding: 12px 14px; background: #fff6cf; border-radius: 6px; }
.entry-content p.meta { color: var(--muted); font-family: var(--font-sans); font-size: 14px; }
.missing-media, .archive-note, .media-note { padding: 14px 16px; margin: 24px 0; color: #6b5b45; background: #fffaf2; border-left: 3px solid var(--accent); border-radius: 4px; font-family: var(--font-sans); font-size: 14px; line-height: 1.5; }
.article-end { margin-top: 48px; padding-top: 22px; border-top: 1px solid var(--line); color: var(--muted); font-size: 14px; }
.article-end span { display: block; width: 44px; height: 3px; margin-bottom: 12px; background: var(--link); }
.article-end p { margin: 0; }
.article-aside { position: sticky; top: 24px; font-size: 14px; line-height: 1.5; }
.aside-card { padding: 20px; margin-bottom: 18px; background: var(--soft); border: 1px solid #eceef1; border-radius: 8px; }
.aside-card h2 { margin: 0 0 12px; color: var(--ink-strong); font-size: 14px; font-weight: 600; }
.aside-card p { margin: 0 0 10px; }
.aside-card p:last-child { margin-bottom: 0; }
.aside-card ul { list-style: none; padding: 0; margin: 0; }
.aside-card li { margin-bottom: 9px; }
.aside-card li:last-child { margin-bottom: 0; }
.aside-card a { color: var(--link); text-decoration: none; }
.aside-card a:hover { color: var(--accent); text-decoration: underline; }
.author-card { text-align: left; }
.author-card img { width: 52px; height: 52px; margin: 0 0 12px; border-radius: 50%; object-fit: cover; }
.archive-links p { overflow-wrap: break-word; line-height: 1.9; }
.site-footer { margin-top: 72px; padding: 26px 0; color: #666; background: var(--soft); border-top: 1px solid var(--line); font-size: 14px; }
.footer-inner { display: flex; flex-wrap: wrap; justify-content: space-between; align-items: center; gap: 12px 24px; }
.footer-links { display: flex; flex-wrap: wrap; gap: 8px 22px; }
.footer-links a { color: #666; text-decoration: none; }
.footer-links a:hover { color: var(--accent); }
.featured-strip { margin-bottom: 42px; padding: 22px 0 26px; border-top: 3px double var(--ink-strong); border-bottom: 3px double var(--ink-strong); }
.featured-label { margin: 0 0 8px; color: var(--link); font-size: 12px; font-weight: 700; letter-spacing: .09em; text-transform: uppercase; }
.featured-star { color: var(--accent); }
.featured-strip h2 { margin: 0 0 12px; color: var(--ink-strong); font-family: var(--font-serif); font-size: clamp(29px, 4vw, 38px); font-weight: 400; line-height: 1.18; letter-spacing: -.015em; }
.featured-strip h2 a { color: var(--ink-strong); text-decoration: none; }
.featured-strip h2 a:hover { color: var(--link); text-decoration: underline; }
.featured-standfirst { margin: 0 0 14px; font-family: Georgia, "Times New Roman", serif; font-size: 17px; line-height: 1.6; }
.featured-links { margin: 0; color: var(--muted); font-size: 13px; line-height: 1.8; }
.featured-links a { color: var(--link); text-decoration: none; }
.featured-links a:hover { color: var(--accent); text-decoration: underline; }
.interview-page { padding-top: 34px; }
.interview-masthead { padding: 16px 0 28px; text-align: center; border-bottom: 3px double var(--ink-strong); }
.interview-kicker { margin: 0 0 10px; color: var(--link); font-size: 12px; font-weight: 700; letter-spacing: .11em; text-transform: uppercase; }
.interview-masthead-name { margin: 0; color: var(--muted); font-size: 13px; letter-spacing: .16em; text-transform: uppercase; }
.interview-masthead h1 { margin: 16px auto 12px; max-width: 900px; color: var(--ink-strong); font-family: var(--font-serif); font-size: clamp(38px, 6vw, 62px); font-weight: 400; line-height: 1.08; letter-spacing: -.02em; }
.interview-standfirst { margin: 0 auto 22px; max-width: 720px; font-family: var(--font-sans); font-size: 19px; line-height: 1.6; color: #444; }
.interview-byline { display: flex; flex-wrap: wrap; justify-content: space-between; gap: 10px 24px; padding-top: 16px; border-top: 1px solid var(--line); color: var(--muted); font-size: 13px; }
.interview-episode-links a { color: var(--link); text-decoration: none; }
.interview-episode-links a:hover { color: var(--accent); text-decoration: underline; }
.interview-embed { margin: 28px auto 34px; max-width: 860px; aspect-ratio: 16 / 9; }
.interview-embed iframe { width: 100%; height: 100%; display: block; border: 0; border-radius: 6px; }
.interview-body { margin: 36px auto 44px; max-width: 768px; font-family: var(--font-sans); font-size: 18px; line-height: 1.72; }
.interview-body p { margin: 0 0 1.25em; }
.interview-body h2 { margin: 40px 0 20px; padding-top: 20px; color: var(--ink-strong); border-top: 1px solid var(--line); font-family: var(--font-sans); font-size: 25px; font-weight: 600; line-height: 1.3; letter-spacing: 0; }
.interview-body .trust-callout { margin: 40px 0 8px; padding: 22px 24px; background: #f1f7fd; border-left: 4px solid var(--link); border-radius: 6px; color: var(--ink-strong); font-family: var(--font-sans); font-size: 21px; font-weight: 600; line-height: 1.5; }
.interview-question { margin-top: 28px; color: var(--ink-strong); font-family: var(--font-sans); font-size: 19px; font-weight: 600; line-height: 1.5; break-after: avoid; }
.question-mark { margin-right: 6px; color: var(--accent); }
.speaker { color: var(--link); font-family: var(--font-sans); font-size: .88em; font-weight: 700; letter-spacing: .03em; text-transform: uppercase; }
@media (max-width: 900px) {
  .article-layout { grid-template-columns: minmax(0, 1fr); gap: 36px; }
  .article-aside { position: static; display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 16px; }
  .aside-card { margin-bottom: 0; }
  .archive-links { grid-column: 1 / -1; }
}
@media (max-width: 640px) {
  .shell-wide, .shell-narrow { width: min(calc(100% - 28px), 768px); }
  .site-header { padding-top: 18px; }
  .header-row { align-items: flex-start; flex-direction: column; gap: 12px; }
  .site-name { font-size: 28px; }
  .header-topics { margin-left: 0; }
  .home-main { padding-top: 26px; }
  .hero { flex-direction: column; gap: 22px; padding: 22px 20px; margin-bottom: 40px; }
  .hero-portrait { width: 86px; height: 86px; }
  .hero h1 { font-size: 32px; }
  .contact-note { margin-left: 0; }
  .archive-year { grid-template-columns: 1fr; gap: 8px; padding: 20px 0 14px; }
  .archive-year h3 { margin: 0; font-size: 14px; }
  .archive-list li { flex-direction: column; gap: 2px; padding: 7px 0; }
  .entry-date { white-space: normal; }
  .entry-kind { margin-left: 0; }
  .entry-header h1 { font-size: 33px; }
  .entry-content { font-size: 17px; }
  .article-aside { grid-template-columns: 1fr; }
  .archive-links { grid-column: auto; }
  .featured-strip h2 { font-size: 29px; }
  .interview-masthead h1 { font-size: 35px; }
  .interview-standfirst { font-size: 18px; }
  .interview-body { font-size: 17px; }
  .interview-question { font-size: 18px; }
  .interview-byline { flex-direction: column; }
}
@media print {
  .site-header nav, .article-aside, .breadcrumbs, .site-footer { display: none; }
  .article-layout { display: block; }
}
"""

def featured_blocks() -> list[str]:
    """Parse the newspaper interview source into paragraphs, headings, and Q&A."""
    source = (ROOT / FEATURED["source"]).read_text(encoding="utf-8")
    blocks = []
    current = []

    def flush() -> None:
        if current:
            blocks.append(" ".join(current))
            current.clear()

    for line in source.splitlines():
        stripped = line.strip()
        if stripped.startswith("## "):
            flush()
            blocks.append("## " + stripped[3:].strip())
        elif not stripped:
            flush()
        else:
            current.append(stripped)
    flush()
    return blocks


def featured_links_html() -> str:
    return " · ".join(
        f'<a href="{html.escape(url, quote=True)}" target="_blank" rel="noopener noreferrer">{label}</a>'
        for label, url in FEATURED["links"]
    )


def featured_body_html() -> str:
    speaker = re.compile(r"^(Peter Csiba|Csiba):\s*(.+)$")
    parts = []
    first_paragraph = True
    for block in featured_blocks()[2:]:
        if block.startswith("## "):
            parts.append(f"<h2>{html.escape(block[3:])}</h2>")
            continue
        match = speaker.match(block)
        if match:
            parts.append(
                f'<p class="interview-answer"><span class="speaker">{html.escape(match.group(1))}:</span> '
                f'{html.escape(match.group(2))}</p>'
            )
            continue
        if block.endswith("?"):
            parts.append(
                f'<p class="interview-question"><span class="question-mark" aria-hidden="true">Q.</span> '
                f'{html.escape(block)}</p>'
            )
            continue
        if block.startswith("Trust is not a feature"):
            parts.append(f'<p class="trust-callout">{html.escape(block)}</p>')
            continue
        css_class = ' class="lead-paragraph"' if first_paragraph else ""
        parts.append(f"<p{css_class}>{html.escape(block)}</p>")
        first_paragraph = False
    return "\n".join(parts)


def featured_card_html() -> str:
    standfirst = html.escape(featured_blocks()[0])
    return f"""    <section class="featured-strip" aria-labelledby="featured-heading">
      <p class="featured-label"><span class="featured-star" aria-hidden="true">⭐</span> Featured interview · Transformational Blueprints <span class="entry-source">Podcast</span></p>
      <h2 id="featured-heading"><a href="/{FEATURED['path']}">{html.escape(FEATURED['title'])}</a></h2>
      <p class="featured-standfirst">{standfirst}</p>
      <p class="featured-links">As told to Mario · <a href="/{FEATURED['path']}">Read the interview →</a> · {featured_links_html()}</p>
    </section>"""


def write_featured() -> None:
    assets = "../" * len(FEATURED["path"].strip("/").split("/"))
    standfirst = html.escape(featured_blocks()[0])
    body = featured_body_html()
    target = ROOT / FEATURED["path"] / "index.html"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(f"""<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>{html.escape(FEATURED['title'])} | Peter Csiba</title>
  <meta name="description" content="{standfirst}">
  <link rel="canonical" href="{SITE_URL}/{FEATURED['path']}">
  <link rel="icon" type="image/svg+xml" href="{assets}images/favicon-pc.svg">
  <link rel="stylesheet" href="{assets}style.css">
</head>
<body>
{header_markup(assets)}
  <main class="shell-wide interview-page">
    <section class="interview-masthead">
      <p class="interview-kicker"><span class="featured-star" aria-hidden="true">⭐</span> Featured interview · Transformational Blueprints</p>
      <p class="interview-masthead-name">Peter Csiba · As told to Mario</p>
      <h1>{html.escape(FEATURED['title'])}</h1>
      <p class="interview-standfirst">{standfirst}</p>
      <p class="interview-byline"><span>{html.escape(featured_blocks()[1])}</span><span class="interview-episode-links">{featured_links_html()}</span></p>
    </section>
    <div class="interview-embed">
      <iframe src="https://www.youtube-nocookie.com/embed/spuVLGlbors" title="It’s a people problem, not a tech problem — Transformational Blueprints" loading="lazy" allow="accelerometer; autoplay; clipboard-write; encrypted-media; gyroscope; picture-in-picture; web-share" allowfullscreen referrerpolicy="strict-origin-when-cross-origin"></iframe>
    </div>
    <article class="interview-body">
{body}
    </article>
    <div class="article-end published-footer">
      <span></span>
      <p><strong>Published</strong> on Transformational Blueprints · Podcast</p>
    </div>
    <p class="back-link"><a href="/#archive">← All writing and projects</a></p>
  </main>
{footer_markup()}
</body>
</html>
""", encoding="utf-8")

    redirect = ROOT / "featured" / "index.html"
    redirect.parent.mkdir(parents=True, exist_ok=True)
    redirect.write_text(f"""<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <meta http-equiv="refresh" content="0; url=its-a-people-problem-not-a-tech-problem/index.html">
  <link rel="canonical" href="{SITE_URL}/{FEATURED['path']}">
  <title>{html.escape(FEATURED['title'])} | Peter Csiba</title>
  <link rel="stylesheet" href="../style.css">
</head>
<body><main class="shell-narrow" style="padding-top:48px"><p><a href="its-a-people-problem-not-a-tech-problem/index.html">Continue to {html.escape(FEATURED['title'])} →</a></p></main></body>
</html>
""", encoding="utf-8")


def build(skip_assets: bool = False) -> list[dict]:
    posts = read_json(POSTS_INVENTORY, [])
    for entry in posts:
        if entry.get("original_url") and output_path(entry["original_url"]):
            entry["path"] = output_path(entry["original_url"])
    write_json(POSTS_INVENTORY, posts)
    legacy = read_json(LEGACY_INVENTORY, [])
    entries = posts + legacy
    if not posts:
        raise SystemExit("No post inventory; run crawl first")
    aliases = internal_aliases(entries)
    asset_map = read_json(ASSET_MAP_FILE, {})
    failures = read_json(FAILURES_FILE, [])
    pending = {
        "images": [],
        "documents": [],
        "legacy_links": [],
        "excerpts": [
            {"page": "/" + entry["path"], "title": entry["title"], "source_url": entry["source_url"]}
            for entry in entries if entry.get("truncated")
        ],
    }
    generated = []
    for number, entry in enumerate(entries, 1):
        log(f"[build {number:02d}/{len(entries)}] {entry['path']}")
        soup = page_soup(entry)
        content = content_for(entry, soup)
        clean_content(content)
        if entry.get("truncated"):
            note = BeautifulSoup(
                '<p class="archive-note"><em>Archive note: only this excerpt survived in the available Internet Archive captures; the remainder of the original post could not be recovered.</em></p>',
                "html.parser",
            )
            content.append(note.p)
        if skip_assets:
            defer_assets(content, entry, entry["source_url"], pending)
        else:
            process_assets(content, asset_map, failures, entry["source_url"], pending, entry)
        rewrite_links(content, aliases, asset_map, entry["source_url"])
        unwrap_legacy_links(content, entry, pending)
        language = language_for(entry, content)
        target = ROOT / entry["path"] / "index.html"
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(page_html(entry, content, language, entries), encoding="utf-8")
        generated.append(entry)
    existing_index = (ROOT / "index.html").read_text(encoding="utf-8")
    (ROOT / "index.html").write_text(render_index(generated, extract_recent_writing(existing_index)), encoding="utf-8")
    (ROOT / "style.css").write_text(STYLE, encoding="utf-8")
    write_legacy_redirect("clanky", "/#archive", "the writing archive")
    write_legacy_redirect("about", "/#about", "About Peter")
    write_featured()
    failures = [failure for failure in failures if failure.get("stage") not in {"post", "legacy"}]
    write_json(ASSET_MAP_FILE, asset_map)
    write_json(FAILURES_FILE, failures)
    write_json(PENDING_FILE, pending)
    generate_report(generated, asset_map, failures)
    return generated


def generate_report(entries: list[dict], asset_map: dict, failures: list) -> None:
    posts = [entry for entry in entries if entry["kind"] == "Blog"]
    legacy = [entry for entry in entries if entry["kind"] != "Blog"]
    downloaded = sum(1 for value in asset_map.values() if value)
    pending = read_json(PENDING_FILE, {"images": [], "documents": [], "legacy_links": [], "excerpts": []})
    lines = [
        "# csip.sk migration report",
        "",
        "Generated by `scripts/migrate_csip.py`. Raw archive responses are cached in the gitignored `.cache/csip/` directory.",
        "",
        f"- Dated posts: **{len(posts)} / {EXPECTED_POSTS}**",
        f"- Legacy/project/study pages generated: **{len(legacy)} / {len(LEGACY)}**",
        f"- Unique assets recovered in the partial media pass (also available locally): **{downloaded}**",
        f"- Recorded failures (including intermediate image fallbacks): **{len(failures)}**",
        f"- Deferred images catalogued for later recovery: **{len(pending['images'])}**",
        f"- Deferred documents catalogued for later recovery: **{len(pending['documents'])}**",
        f"- Legacy links unwrapped with text preserved: **{len(pending['legacy_links'])}**",
        f"- Posts surviving only as excerpts (also shown on their pages): **{len(pending['excerpts'])}**",
        "",
        "The complete per-article recovery inventory is in [`csip-pending-media.json`](csip-pending-media.json).",
        "",
        "## Editorial dates",
        "",
        "Standalone pages use curated dates because WordPress did not expose meaningful page-publication metadata. Year-only dates are approximate. The master thesis is placed in June 2014 and the bachelor thesis in June 2012.",
        "",
        "## Failures and fallbacks",
        "",
        "A failed full-size image may have been recovered through a smaller archived variant; inspect the generated page and asset map before treating every line below as missing media.",
        "",
    ]
    if failures:
        lines.extend(f"- `{failure.get('stage', 'unknown')}`: {failure['url']} — {failure['error']}" for failure in failures)
    else:
        lines.append("No fetch failures recorded.")
    truncated = [entry for entry in entries if entry.get("truncated")]
    lines.extend(["", "## Truncated posts", ""])
    if truncated:
        lines.extend(f"- {entry['title']} — {entry['source_url']}" for entry in truncated)
    else:
        lines.append("No known truncated posts remain.")
    lines.extend([
        "",
        "## Intentionally excluded",
        "",
        "Comments, WordPress widgets, tag clouds, obsolete About/contact details, analytics, and Wayback chrome are not migrated. External albums and videos remain external links or embeds.",
        "",
    ])
    REPORT_FILE.write_text("\n".join(lines), encoding="utf-8")


def audit() -> bool:
    entries = read_json(POSTS_INVENTORY, []) + read_json(LEGACY_INVENTORY, [])
    pages = {ROOT / entry["path"] / "index.html" for entry in entries}
    pages.update(ROOT.glob("20*/**/index.html"))
    pages.update([
        ROOT / "index.html",
        ROOT / FEATURED["path"] / "index.html",
        ROOT / "featured" / "index.html",
        ROOT / "about" / "index.html",
        ROOT / "clanky" / "index.html",
    ])
    errors = []
    for target in sorted(pages):
        if not target.exists():
            errors.append(f"Missing generated page: {target.relative_to(ROOT)}")
            continue
        raw_html = target.read_text(encoding="utf-8")
        soup = BeautifulSoup(raw_html, "html.parser")
        if "data/linkedin/posts.json" in raw_html:
            errors.append(f"Ledger file exposed in page: {target.relative_to(ROOT)}")
        if "linkedin-to-blog.py" in raw_html and soup.select_one(".entry-content"):
            body_text = soup.select_one(".entry-content").get_text("\n")
            if re.search(r"(?m)^\s*\*\s", body_text) or "***" in body_text:
                errors.append(f"Unrendered Markdown bullet/separator in {target.relative_to(ROOT)}")
        for link in soup.find_all("link", href=True):
            value = link["href"]
            if value.startswith(("http://", "https://", "//")):
                continue
            local = ROOT / value.lstrip("/") if value.startswith("/") else (target.parent / value).resolve()
            if not local.exists():
                errors.append(f"Broken stylesheet/icon reference: {target.relative_to(ROOT)} -> {value}")
        for node in soup.find_all(["a", "img", "iframe"]):
            attribute = "href" if node.name == "a" else "src"
            value = node.get(attribute, "") or ""
            if value.startswith("https://web.archive.org/"):
                errors.append(f"Wayback dependency: {target.relative_to(ROOT)} -> {value}")
            if urlparse(value).hostname in {"csip.sk", "www.csip.sk"}:
                errors.append(f"Unresolved legacy link: {target.relative_to(ROOT)} -> {value}")
            if value.startswith("/") and not value.startswith("//"):
                path = value.split("#")[0].split("?")[0]
                if not path:
                    continue
                local = ROOT / path.lstrip("/")
                if path.endswith("/"):
                    local = local / "index.html"
                if not local.exists():
                    errors.append(f"Broken local link: {target.relative_to(ROOT)} -> {value}")
            elif value and not value.startswith(("#", "mailto:", "tel:", "skype:", "javascript:", "data:", "http://", "https://", "//")):
                local = (target.parent / value.split("#")[0].split("?")[0]).resolve()
                if not local.exists():
                    errors.append(f"Broken relative reference: {target.relative_to(ROOT)} -> {value}")
    post_entries = read_json(POSTS_INVENTORY, [])
    post_count = len(post_entries)
    if post_count != EXPECTED_POSTS:
        errors.append(f"Expected {EXPECTED_POSTS} posts, found {post_count}")
    for entry in post_entries:
        if entry.get("truncated"):
            log(f"WARNING: excerpt only, explicitly marked on generated page: {entry['source_url']}")
    for required in ["index.html", "style.css", "CNAME", "lets-chat", "quiz"]:
        if not (ROOT / required).exists():
            errors.append(f"Existing required path missing: {required}")
    if errors:
        log("AUDIT FAILED")
        for error in errors:
            log("- " + error)
        return False
    log(f"AUDIT OK: {len(pages)} generated pages; local links resolve; no Wayback asset dependencies")
    return True


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=["crawl", "crawl-posts", "crawl-legacy", "build", "audit", "all"])
    parser.add_argument("--text-only", action="store_true", help="Generate text and catalogue media without downloading it")
    args = parser.parse_args()
    CACHE.mkdir(parents=True, exist_ok=True)
    if args.command in {"crawl", "crawl-posts", "all"}:
        crawl_posts()
    if args.command in {"crawl", "crawl-legacy", "all"}:
        crawl_legacy()
    if args.command in {"build", "all"}:
        build(skip_assets=args.text_only)
    if args.command in {"audit", "all"}:
        if not audit():
            raise SystemExit(1)


if __name__ == "__main__":
    main()
