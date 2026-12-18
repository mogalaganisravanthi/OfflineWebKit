import mimetypes
import time
from urllib.parse import urljoin, urlsplit

from ..config import EXPORT_DIR, MAX_ASSET_BYTES, MAX_JOB_BYTES
from ..security import UnsafeDestination, validate_url
from .crawler import CSS_IMPORT, CSS_URL, canonical_url, crawl
from .fetch import FetchError, close_response, fetch, read_limited
from .offline_builder import page_path, rewrite_css, rewrite_html, safe_asset_path, sanitize_svg
from .policies import allowed_by_robots
from .zip_service import create_archive

ALLOWED_TYPES = (
    "text/css",
    "text/javascript",
    "application/javascript",
    "image/",
    "font/",
    "application/font",
    "application/wasm",
    "audio/",
    "video/",
    "application/manifest+json",
)


def _is_supported(url: str, content_type: str) -> bool:
    mime = content_type.split(";", 1)[0].strip().lower()
    if mime == "text/html" or mime.startswith("application/xhtml"):
        return False
    return mime.startswith(ALLOWED_TYPES) or mimetypes.guess_type(urlsplit(url).path)[0] in {
        "text/css", "text/javascript", "application/javascript",
        "image/png", "image/jpeg", "image/gif", "image/webp", "image/svg+xml",
        "image/x-icon", "font/woff", "font/woff2", "font/ttf", "font/otf",
        "audio/mpeg", "video/mp4",
    }


def _css_references(content: bytes, url: str):
    text = content.decode("utf-8", errors="replace")
    values = [match[1] for match in CSS_URL.findall(text)]
    values.extend(match[1] for match in CSS_IMPORT.findall(text))
    for value in values:
        target = urljoin(url, value.strip())
        if urlsplit(target).scheme in {"http", "https"}:
            yield canonical_url(target)


def convert(job_id: str, original_url: str, max_pages: int, depth: int, progress=None):
    original_url = validate_url(original_url)
    if progress:
        progress(0, 5, "Checking robots rules and scanning pages…")
    deadline = time.monotonic() + 120
    scan = crawl(
        original_url,
        max_pages,
        depth,
        progress=lambda pages, pct: progress(pct, pct, f"Scanning pages… {pages} visited")
        if progress else None,
        deadline=deadline,
    )
    pages = scan["pages"]
    asset_queue = list(scan["assets"])
    assets, asset_paths, failures, skipped = {}, {}, list(scan["failures"]), list(scan["skipped"])
    policy_cache = {}
    total_bytes = sum(len(page["html"].encode("utf-8")) for page in pages)
    processed = set()

    while asset_queue and len(processed) < 500:
        if time.monotonic() > deadline:
            skipped.append("Stopped at the 120-second conversion time limit.")
            break
        url = asset_queue.pop(0)
        url = canonical_url(url)
        if url in processed:
            continue
        processed.add(url)
        if progress:
            pct = 65 + min(25, int(25 * len(processed) / max(1, len(processed) + len(asset_queue))))
            progress(min(95, pct), 10 + int(55 * len(pages) / max(1, max_pages)), "Downloading supported resources…")
        try:
            url = validate_url(url)
            if not allowed_by_robots(url, policy_cache):
                skipped.append(f"Resource disallowed by robots.txt: {url}")
                continue
            response = fetch(url)
            content_type = response.headers.get("Content-Type", "")
            if not _is_supported(url, content_type):
                close_response(response)
                skipped.append(f"Unsupported resource type: {url}")
                continue
            data = read_limited(response, MAX_ASSET_BYTES)
            if content_type.split(";", 1)[0].strip().lower() == "image/svg+xml" or urlsplit(url).path.lower().endswith(".svg"):
                data = sanitize_svg(data)
            if total_bytes + len(data) > MAX_JOB_BYTES:
                skipped.append(f"Stopped at the {MAX_JOB_BYTES // (1024 * 1024)} MB conversion size limit.")
                break
            total_bytes += len(data)
            assets[url] = data
            asset_paths[url] = safe_asset_path(url)
            if content_type.lower().startswith("text/css") or urlsplit(url).path.lower().endswith(".css"):
                for nested in _css_references(data, url):
                    if nested not in processed and len(processed) + len(asset_queue) < 500:
                        asset_queue.append(nested)
        except (FetchError, UnsafeDestination) as exc:
            failures.append({"url": url, "reason": str(exc)})

    page_paths = {}
    used_paths = {"index.html"}
    for page in pages:
        key = canonical_url(page["url"])
        if key == canonical_url(original_url):
            page_paths[key] = "index.html"
            continue
        candidate = page_path(key, original_url)
        if candidate in used_paths:
            from hashlib import sha256
            from pathlib import PurePosixPath
            path = PurePosixPath(candidate)
            candidate = str(path.with_name(f"{path.stem}-{sha256(key.encode()).hexdigest()[:8]}{path.suffix}"))
        used_paths.add(candidate)
        page_paths[key] = candidate
    files = {}
    for page in pages:
        key = canonical_url(page["url"])
        files[page_paths[key]] = rewrite_html(
            page["html"], key, canonical_url(original_url), asset_paths, page_paths
        ).encode("utf-8")
    for url, data in assets.items():
        path = asset_paths[url]
        if urlsplit(url).path.lower().endswith(".css"):
            data = rewrite_css(data.decode("utf-8", errors="replace"), url, asset_paths, path).encode("utf-8")
        files[path] = data

    if "index.html" not in files:
        raise FetchError("The starting page could not be downloaded.")
    title = ""
    for page in pages:
        if canonical_url(page["url"]) == canonical_url(original_url):
            title_tag = page["soup"].find("title")
            title = title_tag.get_text(" ", strip=True)[:200] if title_tag else ""
            break
    report = {
        "original_url": original_url,
        "pages_discovered": scan["pages_discovered"],
        "pages_downloaded": len(pages),
        "assets_downloaded": len(assets),
        "failed_resources": failures,
        "skipped_resources": skipped,
        "archive_size_bytes": 0,
        "features_may_require_internet": [
            "Server-rendered forms, APIs, authentication, and dynamic content may not work offline.",
            "Third-party embeds, streaming media, service workers, and runtime network calls may require internet access.",
        ],
        "limitations": [
            "Offline behavior depends on the source site and browser; compatibility has not been fully verified.",
            "Only discovered same-origin pages and supported public resources are included.",
            "Scripts are included as files but disabled in saved HTML; active event handlers, remote embeds, and uncollected remote resources are removed.",
        ],
    }
    readme = (
        "OfflineWebKit snapshot\n\n"
        f"Source: {original_url}\n"
        f"Saved pages: {len(pages)}\nSaved assets: {len(assets)}\n\n"
        "This archive is a best-effort snapshot. Review the conversion report and source-site terms "
        "before use. JavaScript and HTML came from the source website; inspect them before opening "
        "the snapshot if you do not trust that source.\n"
    )
    export_folder = EXPORT_DIR / job_id
    export_folder.mkdir(parents=True, exist_ok=True)
    archive_path = export_folder / "offline-site.zip"
    create_archive(archive_path, files, readme, report)
    report["archive_size_bytes"] = archive_path.stat().st_size
    create_archive(archive_path, files, readme, report)
    if progress:
        progress(100, 100, "Your offline archive is ready.")
    return {
        "title": title or urlsplit(original_url).hostname or "Offline website",
        "pages_downloaded": len(pages),
        "assets_downloaded": len(assets),
        "archive_size": archive_path.stat().st_size,
        "archive_path": str(archive_path),
        "report": report,
    }
