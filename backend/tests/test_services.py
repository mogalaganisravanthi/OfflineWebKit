import socket
import zipfile

import pytest
from bs4 import BeautifulSoup

from app import security
from app.services import crawler
from app.services import fetch as fetch_service
from app.services.offline_builder import rewrite_css, rewrite_html, safe_asset_path, sanitize_svg
from app.services.zip_service import create_archive, safe_archive_name


def test_url_validation_allows_http_and_https_public_hosts(monkeypatch):
    monkeypatch.setattr(
        security.socket,
        "getaddrinfo",
        lambda host, port: [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.34", port))],
    )
    assert security.validate_url("https://example.com") == "https://example.com/"
    assert security.validate_url("http://example.com/path?q=1#fragment") == "http://example.com/path?q=1"


@pytest.mark.parametrize(
    "url",
    [
        "file:///etc/passwd",
        "ftp://example.com",
        "http://127.0.0.1",
        "http://[::1]",
        "http://localhost",
        "http://user:pass@example.com",
        "http://example.com:8080",
    ],
)
def test_url_validation_rejects_unsafe_destinations(url):
    with pytest.raises(security.UnsafeDestination):
        security.validate_url(url)


def test_dns_validation_rejects_private_resolution(monkeypatch):
    monkeypatch.setattr(
        security.socket,
        "getaddrinfo",
        lambda host, port: [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("10.0.0.8", port))],
    )
    with pytest.raises(security.UnsafeDestination, match="Private"):
        security.validate_url("https://public-looking.example")


def test_redirect_target_is_validated_before_the_next_request(monkeypatch):
    class RedirectResponse:
        is_redirect = True
        is_permanent_redirect = False
        headers = {"Location": "http://127.0.0.1/admin"}

        def close(self):
            pass

    class Session:
        trust_env = True
        requests = 0

        def get(self, *args, **kwargs):
            self.requests += 1
            return RedirectResponse()

        def close(self):
            pass

    session = Session()
    monkeypatch.setattr(fetch_service.requests, "Session", lambda: session)

    def validate(url):
        if "127.0.0.1" in url:
            raise security.UnsafeDestination("Private destination.")
        return url

    monkeypatch.setattr(fetch_service, "validate_url", validate)
    with pytest.raises(security.UnsafeDestination):
        fetch_service.fetch("https://example.com")
    assert session.requests == 1


def test_streamed_response_size_is_limited():
    response = FakeResponse(b"12345")
    with pytest.raises(fetch_service.FetchError, match="size limit"):
        fetch_service.read_limited(response, 4)


def test_discovery_finds_internal_links_and_supported_resources():
    html = """
      <a href="/about#team">About</a>
      <img src="../img/logo.svg" srcset="/img/large.png 2x">
      <link rel="stylesheet" href="/styles/site.css">
      <script src="/scripts/app.js"></script>
      <div style="background:url('/img/bg.webp')"></div>
      <style>@import '/styles/extra.css'; .x { background: url('/img/a.png') }</style>
    """
    _, links, assets = crawler.discover(html, "https://example.com/docs/index.html")
    assert links == {"https://example.com/about"}
    assert {
        "https://example.com/img/logo.svg",
        "https://example.com/img/large.png",
        "https://example.com/styles/site.css",
        "https://example.com/scripts/app.js",
        "https://example.com/img/bg.webp",
        "https://example.com/styles/extra.css",
        "https://example.com/img/a.png",
    }.issubset(assets)


class FakeResponse:
    status_code = 200
    headers = {"Content-Type": "text/html; charset=utf-8"}

    def __init__(self, content):
        self.content = content

    def iter_content(self, chunk_size):
        yield self.content

    def close(self):
        pass


def test_crawl_prevents_duplicate_pages(monkeypatch):
    pages = {
        "https://example.com/": b'<a href="/about">About</a><a href="/about#team">Team</a>',
        "https://example.com/about": b"<title>About</title>",
    }
    monkeypatch.setattr(crawler, "validate_url", lambda value: value)
    monkeypatch.setattr(crawler, "allowed_by_robots", lambda url, cache: True)
    monkeypatch.setattr(crawler, "fetch", lambda url: FakeResponse(pages[url]))
    result = crawler.crawl("https://example.com/", max_pages=8, depth=2)
    assert [page["url"] for page in result["pages"]] == list(pages)


def test_html_rewriting_uses_local_assets_and_pages():
    html = '<base href="https://example.com/"><a href="/about#team">About</a><img src="/img/a.png">'
    rewritten = rewrite_html(
        html,
        "https://example.com/",
        "https://example.com/",
        {"https://example.com/img/a.png": "assets/example.com/a.png"},
        {"https://example.com/": "index.html", "https://example.com/about": "about/index.html"},
    )
    assert "<base" not in rewritten
    assert 'href="about/index.html#team"' in rewritten
    assert 'src="assets/example.com/a.png"' in rewritten


def test_html_and_svg_active_content_is_disabled_or_removed():
    rewritten = rewrite_html(
        '<script>alert(1)</script><img src="file:///etc/passwd" onerror="alert(1)">'
        '<a href="javascript:alert(1)">unsafe</a><iframe src="https://evil.example"></iframe>',
        "https://example.com/",
        "https://example.com/",
        {},
        {"https://example.com/": "index.html"},
    )
    assert 'type="application/offlinewebkit-disabled"' in rewritten
    assert "onerror" not in rewritten
    assert "file:///etc/passwd" not in rewritten
    assert "javascript:" not in rewritten
    assert "<iframe" not in rewritten

    svg = sanitize_svg(
        b'<svg xmlns="http://www.w3.org/2000/svg"><script>alert(1)</script>'
        b'<rect onload="alert(1)" fill="url(https://evil.example/x)"/></svg>'
    ).decode()
    assert "<script" not in svg
    assert "onload" not in svg
    assert "evil.example" not in svg


def test_css_rewriting_localizes_collected_urls_and_neutralizes_missing_ones():
    rewritten = rewrite_css(
        'body{background:url("/img/a.png")} @import "https://cdn.example/missing.css";',
        "https://example.com/css/main.css",
        {"https://example.com/img/a.png": "assets/example.com/a.png"},
        "assets/example.com/main.css",
    )
    assert 'url("a.png")' in rewritten
    assert "cdn.example" not in rewritten


def test_asset_paths_are_safe_and_collision_resistant():
    first = safe_asset_path("https://example.com/../../secret.png")
    second = safe_asset_path("https://example.com/other/secret.png")
    assert ".." not in first
    assert first.startswith("assets/example.com/")
    assert first != second


def test_zip_creation_and_path_traversal_protection(tmp_path):
    destination = tmp_path / "snapshot.zip"
    create_archive(destination, {"index.html": b"<h1>Offline</h1>"}, "Read me", {"pages": 1})
    with zipfile.ZipFile(destination) as archive:
        assert set(archive.namelist()) == {"index.html", "README.txt", "conversion-report.json"}
        assert archive.read("index.html") == b"<h1>Offline</h1>"
    for path in ("../escape.txt", "/absolute.txt", "C:/escape.txt", r"..\escape.txt"):
        with pytest.raises(ValueError):
            safe_archive_name(path)
