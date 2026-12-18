import json

import pytest
from fastapi.testclient import TestClient

from app import database, main
from app.services.crawler import discover


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(database, "DATABASE_PATH", tmp_path / "test.sqlite3")
    with main._jobs_lock:
        main._jobs.clear()
        main._active_jobs.clear()
    with TestClient(main.app) as test_client:
        yield test_client
    with main._jobs_lock:
        main._jobs.clear()
        main._active_jobs.clear()


def test_health_endpoint(client):
    response = client.get("/api/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"


def test_conversion_api_creates_a_tracked_background_job(client, monkeypatch):
    monkeypatch.setattr(main, "validate_url", lambda url: "https://example.com/")
    monkeypatch.setattr(main, "_run_conversion", lambda job_id, payload: None)
    response = client.post("/api/convert", json={"url": "https://example.com"})
    assert response.status_code == 202
    job = response.json()
    assert job["status"] == "processing"
    assert len(job["id"]) == 32
    assert client.get(f"/api/jobs/{job['id']}").json()["original_url"] == "https://example.com/"


def test_scan_and_history_endpoints(client, monkeypatch):
    soup, links, assets = discover(
        '<title>Example</title><link rel="stylesheet" href="/site.css">',
        "https://example.com/",
    )
    monkeypatch.setattr(
        main,
        "crawl",
        lambda url, max_pages, depth: {
            "pages": [{"url": url, "soup": soup, "html": ""}],
            "pages_discovered": 1,
            "assets": sorted(assets),
            "failures": [],
            "skipped": [],
        },
    )
    response = client.post("/api/scan", json={"url": "https://example.com"})
    assert response.status_code == 200
    assert response.json()["pages_discovered"] == 1
    assert response.json()["asset_types"]["stylesheets"] == 1

    with database.connection() as db:
        db.execute(
            "INSERT INTO conversions (id, original_url, title, created_at, archive_status, report_json) VALUES (?, ?, ?, ?, ?, ?)",
            ("job-1", "https://example.com/", "Example", "2026-01-01T00:00:00+00:00", "ready", json.dumps({"pages_downloaded": 1})),
        )
    assert client.get("/api/history").json()["conversions"][0]["id"] == "job-1"
    assert client.get("/api/history/job-1").json()["title"] == "Example"
    assert client.delete("/api/history/job-1").status_code == 204
    assert client.get("/api/history/job-1").status_code == 404


def test_api_returns_clear_errors_for_invalid_and_missing_resources(client):
    response = client.post("/api/scan", json={"url": "file:///etc/passwd"})
    assert response.status_code == 400
    assert "HTTP and HTTPS" in response.json()["detail"]
    assert client.get("/api/history/not-a-job").status_code == 404
