import hashlib
import re
from pathlib import PurePosixPath
from urllib.parse import unquote, urlsplit, urljoin

from bs4 import BeautifulSoup

from .crawler import CSS_IMPORT, CSS_URL


def safe_asset_path(url: str) -> str:
    parsed = urlsplit(url)
    parts = [part for part in unquote(parsed.path).split("/") if part not in {"", ".", ".."}]
    safe_parts = []
    for part in parts:
        part = re.sub(r"[^A-Za-z0-9._-]", "_", part)[:100]
        if part:
            safe_parts.append(part)
    if not safe_parts or not PurePosixPath(safe_parts[-1]).suffix:
        safe_parts.append("resource")
    digest = hashlib.sha256(url.encode()).hexdigest()[:10]
    name = safe_parts[-1]
    safe_parts[-1] = f"{PurePosixPath(name).stem}-{digest}{PurePosixPath(name).suffix}"
    host = re.sub(r"[^A-Za-z0-9._-]", "_", parsed.hostname or "resource")[:100]
    return str(PurePosixPath("assets") / host / PurePosixPath(*safe_parts))


def page_path(url: str, root_url: str) -> str:
    parsed, root = urlsplit(url), urlsplit(root_url)
    path = parsed.path
    if parsed.hostname == root.hostname and path in {"", "/"}:
        path = "/index.html"
    elif path.endswith("/"):
        path += "index.html"
    elif not PurePosixPath(path).suffix:
        path += "/index.html"
    path_parts = [p for p in unquote(path).split("/") if p not in {"", ".", ".."}]
    safe = [re.sub(r"[^A-Za-z0-9._-]", "_", p)[:100] for p in path_parts]
    if parsed.query:
        suffix = hashlib.sha256(parsed.query.encode()).hexdigest()[:8]
        stem, ext = PurePosixPath(safe[-1]).stem, PurePosixPath(safe[-1]).suffix
        safe[-1] = f"{stem}-{suffix}{ext}"
    return str(PurePosixPath(*safe)) if safe else "index.html"


def rewrite_css(content: str, base_url: str, asset_paths: dict[str, str], base_dir: str = ""):
    def local(value):
        if value.strip().startswith("#"):
            return value
        if value.strip().lower().startswith("data:"):
            return value if re.match(
                r"^data:image/(png|jpeg|gif|webp);base64,", value.strip(), re.IGNORECASE
            ) else "about:blank"
        target = urljoin(base_url, value)
        path = asset_paths.get(_canonical(target))
        if not path:
            return "about:blank" if urlsplit(target).scheme in {"http", "https"} else value
        return PurePosixPath(path).relative_to(".") if base_dir == "" else _relative(base_dir, path)

    content = CSS_URL.sub(lambda m: f"url({m.group(1)}{local(m.group(2))}{m.group(1)})", content)

    def rewrite_import(match):
        value = match.group(2)
        if urlsplit(urljoin(base_url, value)).scheme in {"http", "https"} and _canonical(urljoin(base_url, value)) not in asset_paths:
            return ""
        return f"@import {match.group(1)}{local(value)}{match.group(1)}"

    content = CSS_IMPORT.sub(rewrite_import, content)
    return content


def _relative(from_file: str, to_file: str):
    import os
    return os.path.relpath(to_file, str(PurePosixPath(from_file).parent))


def rewrite_html(html: str, page_url: str, root_url: str, asset_paths: dict[str, str], page_paths: dict[str, str]):
    from pathlib import PurePosixPath

    soup = BeautifulSoup(html, "html.parser")
    for base in soup.find_all("base"):
        base.decompose()
    for tag in soup.find_all(["iframe", "object", "embed"]):
        tag.decompose()
    for tag in soup.find_all("meta"):
        if (tag.get("http-equiv") or "").lower() == "refresh":
            tag.decompose()
    for tag in soup.find_all("script"):
        tag["type"] = "application/offlinewebkit-disabled"
    for form in soup.find_all("form"):
        form["action"] = ""
    current_path = page_paths[page_url]

    def relative(target):
        import os
        return os.path.relpath(target, str(PurePosixPath(current_path).parent))

    for tag in soup.find_all(True):
        for attribute in list(tag.attrs):
            lower_attribute = attribute.lower()
            value = tag.get(attribute)
            if lower_attribute.startswith("on") or lower_attribute == "srcdoc":
                del tag[attribute]
            elif lower_attribute in {"action", "formaction"}:
                del tag[attribute]
            elif lower_attribute in {"href", "src", "poster", "xlink:href", "action", "formaction"}:
                if isinstance(value, str) and urlsplit(value.strip()).scheme.lower() not in {
                    "", "http", "https", "mailto", "tel", "data"
                }:
                    del tag[attribute]
                elif isinstance(value, str) and urlsplit(value.strip()).scheme.lower() in {
                    "mailto", "tel"
                } and tag.name != "a":
                    del tag[attribute]
                elif isinstance(value, str) and value.strip().lower().startswith("data:") and not re.match(
                    r"^data:image/(png|jpeg|gif|webp);base64,", value.strip(), re.IGNORECASE
                ):
                    del tag[attribute]
        if tag.name in {"a", "area"} and tag.get("href"):
            target_url = urljoin(page_url, tag["href"])
            parsed_target = urlsplit(target_url)
            target_path = page_paths.get(_canonical(target_url))
            if target_path:
                tag["href"] = relative(target_path) + (f"#{parsed_target.fragment}" if parsed_target.fragment else "")
        for attribute in ("src", "href", "poster"):
            if tag.name in {"a", "area"}:
                continue
            value = tag.get(attribute)
            if not value:
                continue
            if value.strip().startswith("#"):
                continue
            target_url = urljoin(page_url, value)
            target_path = asset_paths.get(_canonical(target_url))
            if target_path:
                tag[attribute] = relative(target_path)
            elif urlsplit(target_url).scheme in {"http", "https"}:
                del tag[attribute]
        if tag.get("srcset"):
            rewritten = []
            for entry in tag["srcset"].split(","):
                bits = entry.strip().split()
                if bits:
                    target_path = asset_paths.get(_canonical(urljoin(page_url, bits[0])))
                    if target_path:
                        bits[0] = relative(target_path)
                        rewritten.append(" ".join(bits))
            if rewritten:
                tag["srcset"] = ", ".join(rewritten)
            else:
                del tag["srcset"]
        if tag.get("style"):
            tag["style"] = rewrite_css(tag["style"], page_url, asset_paths, current_path)
    for style in soup.find_all("style"):
        style.string = rewrite_css(style.get_text(), page_url, asset_paths, current_path)
    return str(soup)


def sanitize_svg(content: bytes) -> bytes:
    soup = BeautifulSoup(content, "html.parser")
    for tag in soup.find_all(["script", "foreignObject", "style"]):
        tag.decompose()
    for tag in soup.find_all(True):
        for attribute in list(tag.attrs):
            value = tag.get(attribute)
            if attribute.lower().startswith("on"):
                del tag[attribute]
            elif attribute.lower() in {"href", "xlink:href"} and isinstance(value, str):
                if not value.startswith("#") and not re.match(
                    r"^data:image/(png|jpeg|gif|webp);base64,", value, re.IGNORECASE
                ):
                    del tag[attribute]
            elif isinstance(value, str) and re.search(r"url\(\s*['\"]?(?:https?:|//|data:)", value, re.IGNORECASE):
                del tag[attribute]
    return str(soup).encode("utf-8")


def _canonical(url: str):
    from urllib.parse import urldefrag, urlsplit, urlunsplit
    clean, _ = urldefrag(url)
    parsed = urlsplit(clean)
    return urlunsplit((parsed.scheme.lower(), parsed.netloc.lower(), parsed.path or "/", parsed.query, ""))
