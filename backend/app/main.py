import json
import logging
import sqlite3
import threading
import uuid
from contextlib import asynccontextmanager
from datetime import datetime, timezone

from fastapi import BackgroundTasks, FastAPI, HTTPException, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse

from . import database
from .config import EXPORT_DIR
from .schemas import ConvertRequest, JobResponse, ScanRequest
from .security import UnsafeDestination, validate_url
from .services.conversion import convert
from .services.crawler import crawl

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("offlinewebkit")


@asynccontextmanager
async def lifespan(_app):
    database.initialize_database()
    yield


app = FastAPI(title="OfflineWebKit API", version="1.0.0", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_credentials=False,
    allow_methods=["GET", "POST", "DELETE"],
    allow_headers=["Content-Type"],
)

_jobs: dict[str, dict] = {}
_jobs_lock = threading.Lock()
_active_jobs: set[str] = set()


def _set_progress(job_id: str, progress: int, pages_progress: int, message: str):
    with _jobs_lock:
        _jobs[job_id] = {
            "progress": progress,
            "pages_progress": pages_progress,
            "message": message,
        }


def _run_conversion(job_id: str, payload: ConvertRequest):
    try:
        result = convert(
            job_id, payload.url, payload.max_pages, payload.depth,
            lambda progress, pages_progress, message: _set_progress(
                job_id, progress, pages_progress, message
            ),
        )
        with database.connection() as db:
            db.execute(
                """
                UPDATE conversions
                SET title = ?, pages_downloaded = ?, assets_downloaded = ?,
                    archive_status = 'ready', archive_size = ?, report_json = ?
                WHERE id = ?
                """,
                (
                    result["title"], result["pages_downloaded"], result["assets_downloaded"],
                    result["archive_size"], json.dumps(result["report"]), job_id,
                ),
            )
        _set_progress(job_id, 100, 100, "Your offline archive is ready.")
    except Exception as exc:
        logger.exception("Conversion %s failed", job_id)
        with database.connection() as db:
            db.execute(
                "UPDATE conversions SET archive_status = 'failed', error = ? WHERE id = ?",
                (str(exc)[:500], job_id),
            )
        _set_progress(job_id, 100, 0, "Conversion failed.")
    finally:
        with _jobs_lock:
            _active_jobs.discard(job_id)
            _jobs.pop(job_id, None)


def _job_response(row: dict) -> JobResponse:
    with _jobs_lock:
        progress = _jobs.get(row["id"], {})
    return JobResponse(
        id=row["id"],
        status=row["archive_status"],
        progress=progress.get("progress", 100 if row["archive_status"] in {"ready", "failed"} else 0),
        message=progress.get("message", ""),
        original_url=row["original_url"],
        title=row["title"],
        pages_downloaded=row["pages_downloaded"],
        assets_downloaded=row["assets_downloaded"],
        archive_size=row["archive_size"],
        report=json.loads(row["report_json"] or "{}"),
        error=row["error"],
    )


def _validate_request_url(url: str):
    try:
        return validate_url(url)
    except UnsafeDestination as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.get("/api/health")
def health():
    return {"status": "ok", "service": "OfflineWebKit"}


@app.post("/api/scan")
def scan(payload: ScanRequest):
    url = _validate_request_url(payload.url)
    try:
        result = crawl(url, payload.max_pages, payload.depth)
    except UnsafeDestination as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {
        "url": url,
        "pages_discovered": result["pages_discovered"],
        "pages": [{"url": page["url"], "title": page["soup"].title.get_text(strip=True) if page["soup"].title else ""} for page in result["pages"]],
        "assets_discovered": len(result["assets"]),
        "asset_types": _asset_counts(result["assets"]),
        "failed_resources": result["failures"],
        "skipped_resources": result["skipped"],
    }


def _asset_counts(urls):
    counts = {"stylesheets": 0, "scripts": 0, "images": 0, "fonts": 0, "other": 0}
    for url in urls:
        path = url.split("?", 1)[0].lower()
        if path.endswith(".css"):
            key = "stylesheets"
        elif path.endswith((".js", ".mjs")):
            key = "scripts"
        elif path.endswith((".png", ".jpg", ".jpeg", ".gif", ".svg", ".webp", ".ico")):
            key = "images"
        elif path.endswith((".woff", ".woff2", ".ttf", ".otf")):
            key = "fonts"
        else:
            key = "other"
        counts[key] += 1
    return counts


@app.post("/api/convert", response_model=JobResponse, status_code=202)
def create_conversion(payload: ConvertRequest, background_tasks: BackgroundTasks):
    url = _validate_request_url(payload.url)
    job_id = uuid.uuid4().hex
    created_at = datetime.now(timezone.utc).isoformat()
    with _jobs_lock:
        if len(_active_jobs) >= 2:
            raise HTTPException(status_code=429, detail="Two conversions are already running. Try again shortly.")
        _active_jobs.add(job_id)
    try:
        with database.connection() as db:
            db.execute(
                "INSERT INTO conversions (id, original_url, created_at, archive_status) VALUES (?, ?, ?, 'processing')",
                (job_id, url, created_at),
            )
    except sqlite3.Error as exc:
        with _jobs_lock:
            _active_jobs.discard(job_id)
        logger.exception("Could not save conversion %s", job_id)
        raise HTTPException(status_code=503, detail="Unable to save this conversion right now.") from exc
    normalized = payload.model_copy(update={"url": url})
    _set_progress(job_id, 0, 0, "Queued for conversion…")
    background_tasks.add_task(_run_conversion, job_id, normalized)
    return JobResponse(id=job_id, status="processing", progress=0, message="Queued for conversion…", original_url=url)


@app.get("/api/jobs/{job_id}", response_model=JobResponse)
def get_job(job_id: str):
    row = database.get_conversion(job_id)
    if not row:
        raise HTTPException(status_code=404, detail="Conversion not found.")
    return _job_response(row)


@app.get("/api/download/{job_id}")
def download(job_id: str):
    row = database.get_conversion(job_id)
    if not row:
        raise HTTPException(status_code=404, detail="Conversion not found.")
    if row["archive_status"] != "ready":
        raise HTTPException(status_code=409, detail="The archive is not ready yet.")
    archive_path = (EXPORT_DIR / job_id / "offline-site.zip").resolve()
    if not archive_path.is_relative_to(EXPORT_DIR.resolve()) or not archive_path.is_file():
        raise HTTPException(status_code=404, detail="The archive file is missing.")
    return FileResponse(archive_path, media_type="application/zip", filename="offline-site.zip")


@app.get("/api/history")
def history():
    rows = database.list_conversions()
    return {
        "conversions": [_job_response(row).model_dump() for row in rows],
        "totals": database.conversion_stats(),
    }


@app.get("/api/history/{job_id}")
def history_detail(job_id: str):
    row = database.get_conversion(job_id)
    if not row:
        raise HTTPException(status_code=404, detail="Conversion not found.")
    return _job_response(row)


@app.delete("/api/history/{job_id}", status_code=204)
def delete_history(job_id: str):
    row = database.get_conversion(job_id)
    if not row:
        raise HTTPException(status_code=404, detail="Conversion not found.")
    if row["archive_status"] == "processing":
        raise HTTPException(status_code=409, detail="A conversion cannot be removed while it is running.")
    archive_dir = (EXPORT_DIR / job_id).resolve()
    if archive_dir.is_relative_to(EXPORT_DIR.resolve()) and archive_dir.exists():
        import shutil
        shutil.rmtree(archive_dir)
    database.delete_conversion(job_id)
    with _jobs_lock:
        _jobs.pop(job_id, None)
    return Response(status_code=204)
