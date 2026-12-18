import re
import time
from collections import deque
from urllib.parse import urldefrag, urljoin, urlsplit, urlunsplit

from bs4 import BeautifulSoup

from ..config import MAX_ASSET_BYTES, MAX_DEPTH, MAX_JOB_BYTES, MAX_PAGES
from ..security import UnsafeDestination, same_origin, validate_url
from .fetch import FetchError, close_response, fetch, read_limited
from .policies import allowed_by_robots

RESOURCE_ATTRS = {
    "img": ("src",),
    "script": ("src",),
    "source": ("src",),
    "video": ("src", "poster"),
    "audio": ("src",),
    "iframe": ("src",),
    "embed": ("src",),
    "input": ("src",),
    "link": ("href",),
}
CSS_URL = re.compile(r"url\(\s*(['\"]?)(.*?)\1\s*\)", re.IGNORECASE)
CSS_IMPORT = re.compile(r"@import\s+(['\"])(.*?)\1", re.IGNORECASE)
MAX_LINKS_PER_PAGE = 2000
MAX_DISCOVERED_PAGES = 2000
MAX_DISCOVERED_ASSETS = 500


def canonical_url(url: str) -> str:
    url, _ = urldefrag(url)
    parsed = urlsplit(url)
    path = parsed.path or "/"
    return urlunsplit((parsed.scheme.lower(), parsed.netloc.lower(), path, parsed.query, ""))


def discover(document: str, page_url: str):
    soup = BeautifulSoup(document, "html.parser")
    links, assets = set(), set()
    for anchor in soup.find_all(["a", "area"], href=True):
        candidate = urljoin(page_url, anchor["href"].strip())
        if urlsplit(candidate).scheme in {"http", "https"}:
            if len(links) < MAX_LINKS_PER_PAGE:
                links.add(canonical_url(candidate))
    for tag in soup.find_all(True):
        for attribute in RESOURCE_ATTRS.get(tag.name, ()):
            value = tag.get(attribute)
            if tag.name == "link" and not set(tag.get("rel", [])).intersection(
                {"stylesheet", "icon", "preload", "modulepreload", "manifest"}
            ):
                continue
            if value and not value.strip().startswith(("data:", "javascript:", "#")):
                candidate = urljoin(page_url, value.strip())
                if urlsplit(candidate).scheme in {"http", "https"}:
                    if len(assets) < MAX_DISCOVERED_ASSETS:
                        assets.add(canonical_url(candidate))
        if tag.get("srcset"):
            for entry in tag["srcset"].split(","):
                value = entry.strip().split()[0] if entry.strip() else ""
                if value:
                    candidate = urljoin(page_url, value)
                    if urlsplit(candidate).scheme in {"http", "https"}:
                        if len(assets) < MAX_DISCOVERED_ASSETS:
                            assets.add(canonical_url(candidate))
        for css in [tag.get("style", "")]:
            for match in CSS_URL.findall(css):
                candidate = urljoin(page_url, match[1])
                if urlsplit(candidate).scheme in {"http", "https"}:
                    if len(assets) < MAX_DISCOVERED_ASSETS:
                        assets.add(canonical_url(candidate))
    for style in soup.find_all("style"):
        css_text = style.get_text()
        for match in CSS_URL.findall(css_text):
            candidate = urljoin(page_url, match[1])
            if urlsplit(candidate).scheme in {"http", "https"}:
                if len(assets) < MAX_DISCOVERED_ASSETS:
                    assets.add(canonical_url(candidate))
        for match in CSS_IMPORT.findall(css_text):
            candidate = urljoin(page_url, match[1])
            if urlsplit(candidate).scheme in {"http", "https"}:
                if len(assets) < MAX_DISCOVERED_ASSETS:
                    assets.add(canonical_url(candidate))
    return soup, links, assets


def crawl(start_url: str, max_pages: int, depth: int, progress=None, deadline=None):
    start_url = validate_url(start_url)
    max_pages = min(max_pages, MAX_PAGES)
    depth = min(depth, MAX_DEPTH)
    queue = deque([(canonical_url(start_url), 0)])
    discovered_pages = {canonical_url(start_url)}
    seen_pages, pages, assets = set(), [], set()
    failures, skipped = [], []
    deadline = deadline or (time.monotonic() + 120)
    total_page_bytes = 0
    robots_cache = {}
    while queue and len(pages) < max_pages:
        if time.monotonic() > deadline:
            skipped.append("Stopped at the 120-second conversion time limit.")
            break
        page_url, page_depth = queue.popleft()
        if page_url in seen_pages:
            continue
        seen_pages.add(page_url)
        try:
            if not allowed_by_robots(page_url, robots_cache):
                skipped.append(f"Disallowed by robots.txt: {page_url}")
                continue
            response = fetch(page_url)
            content_type = response.headers.get("Content-Type", "").lower()
            if "text/html" not in content_type and "application/xhtml+xml" not in content_type:
                skipped.append(f"Skipped non-HTML page: {page_url}")
                close_response(response)
                continue
            try:
                content = read_limited(response, MAX_ASSET_BYTES)
            except FetchError as exc:
                skipped.append(f"Skipped oversized page: {page_url} ({exc})")
                continue
            if total_page_bytes + len(content) > MAX_JOB_BYTES:
                skipped.append(f"Stopped at the {MAX_JOB_BYTES // (1024 * 1024)} MB conversion size limit.")
                break
            total_page_bytes += len(content)
            html = content.decode("utf-8", errors="replace")
            soup, found_links, found_assets = discover(html, page_url)
            pages.append({"url": page_url, "html": html, "soup": soup})
            assets.update(found_assets)
            if page_depth < depth:
                for link in sorted(found_links):
                    if not same_origin(start_url, link):
                        continue
                    if link not in discovered_pages:
                        if len(discovered_pages) >= MAX_DISCOVERED_PAGES:
                            skipped.append("Stopped discovery at the 2,000-page safety limit.")
                            break
                        discovered_pages.add(link)
                        queue.append((link, page_depth + 1))
            if len(assets | found_assets) > MAX_DISCOVERED_ASSETS:
                skipped.append("Stopped discovering resources at the 500-resource limit.")
            assets.update(sorted(found_assets)[: max(0, MAX_DISCOVERED_ASSETS - len(assets))])
            if progress:
                progress(len(pages), min(94, 10 + int(55 * len(pages) / max_pages)))
        except (FetchError, UnsafeDestination, UnicodeError) as exc:
            failures.append({"url": page_url, "reason": str(exc)})
    if queue and len(pages) >= max_pages:
        skipped.append(f"Crawl stopped at the {max_pages}-page limit.")
    return {
        "pages": pages,
        "pages_discovered": len(discovered_pages),
        "assets": sorted(assets),
        "failures": failures,
        "skipped": skipped,
    }
