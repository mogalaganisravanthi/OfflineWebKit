import json
import zipfile

from app.services import conversion
from app.services.crawler import discover


class FakeResponse:
    def __init__(self, content, content_type):
        self.content = content
        self.headers = {"Content-Type": content_type}

    def iter_content(self, chunk_size):
        yield self.content

    def close(self):
        pass


def test_conversion_builds_a_navigable_zip_with_report(tmp_path, monkeypatch):
    root = "https://example.com/"
    html = (
        '<html><head><title>Example</title><link rel="stylesheet" href="/site.css"></head>'
        '<body><img src="/a.png"><a href="/about">About</a></body></html>'
    )
    about = '<html><body><h1>About</h1><a href="/">Home</a></body></html>'
    root_soup, _, root_assets = discover(html, root)
    about_soup, _, _ = discover(about, "https://example.com/about")
    pages = [
        {"url": root, "html": html, "soup": root_soup},
        {"url": "https://example.com/about", "html": about, "soup": about_soup},
    ]
    monkeypatch.setattr(conversion, "validate_url", lambda url: url)
    monkeypatch.setattr(
        conversion,
        "crawl",
        lambda *args, **kwargs: {
            "pages": pages,
            "pages_discovered": 2,
            "assets": sorted(root_assets),
            "failures": [],
            "skipped": [],
        },
    )
    monkeypatch.setattr(conversion, "allowed_by_robots", lambda url, cache: True)
    responses = {
        "https://example.com/site.css": FakeResponse(b"body{background:url('/a.png')}", "text/css"),
        "https://example.com/a.png": FakeResponse(b"PNGDATA", "image/png"),
    }
    monkeypatch.setattr(conversion, "fetch", lambda url: responses[url])
    monkeypatch.setattr(conversion, "EXPORT_DIR", tmp_path)

    result = conversion.convert("job-123", root, max_pages=5, depth=1)
    with zipfile.ZipFile(result["archive_path"]) as archive:
        names = archive.namelist()
        assert "index.html" in names
        assert "about/index.html" in names
        assert "README.txt" in names
        report = json.loads(archive.read("conversion-report.json"))
        assert report["pages_discovered"] == 2
        assert report["pages_downloaded"] == 2
        index = archive.read("index.html").decode()
        assert 'href="assets/example.com/site-' in index
        assert 'href="about/index.html"' in index
        assert 'src="assets/example.com/a-' in index
        assert result["assets_downloaded"] == 2
