# API

The development API listens on `http://127.0.0.1:8000`. Interactive OpenAPI docs are available at `/docs`.

## `GET /api/health`

Returns `{ "status": "ok", "service": "OfflineWebKit" }`.

## `POST /api/scan`

Example request:

```json
{
  "url": "https://example.com/",
  "max_pages": 8,
  "depth": 1
}
```

`max_pages` is 1–20 and `depth` is 0–3. Returns discovered page and asset counts, categorized asset counts, plus failed and skipped URLs. Scanning is bounded but synchronous.

## `POST /api/convert`

Accepts the same request shape and returns HTTP `202` with a job ID and `processing` status. The conversion runs as an in-process background task.

## `GET /api/jobs/{job_id}`

Returns status, progress, page and asset counts, archive size, compatibility report and any conversion error. Status is `processing`, `ready`, or `failed`.

## `GET /api/download/{job_id}`

Downloads `offline-site.zip` when the archive is ready. Returns `404` for missing jobs/files and `409` while the archive is not ready.

## `GET /api/history` and `GET /api/history/{job_id}`

List the most recent 50 conversion records or retrieve one record. Reports are JSON objects.

## `DELETE /api/history/{job_id}`

Deletes a saved conversion and its archive. Running jobs cannot be deleted (`409`).

## Error behavior

Invalid or unsafe URL input returns `400`, invalid request fields return `422`, missing records return `404`, concurrent conversion limits return `429`, and not-yet-ready downloads return `409`. API error responses use FastAPI's `detail` field.
