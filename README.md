# OfflineWebKit

**Capture the web. Keep it close.** OfflineWebKit turns supported public websites into bounded, downloadable snapshots with local links, a ZIP archive, and an honest compatibility report.

> This is a best-effort archiver, not a complete website mirror. Only archive sites you are permitted to copy. See [Security](docs/SECURITY.md) and [Limitations](docs/LIMITATIONS.md) before deploying or relying on an archive.

## Problem

Useful web content is often unavailable during travel, outages, or limited-connectivity work. Manually saving pages does not preserve their linked resources or a navigable site structure.

## Proposed solution

OfflineWebKit scans a small, same-origin set of pages, downloads supported public resources under explicit limits, rewrites collected references, and packages the result with a conversion report. It checks robots.txt, rejects non-public destinations, and disables active scripts in copied HTML.

## Features

- Validate public HTTP(S) URLs and block localhost, private IPs, credentials and custom ports.
- Scan pages and discover stylesheets, scripts, images, fonts and other supported resources.
- Crawl same-origin pages with configurable depth and a 20-page maximum.
- Respect robots policies, manually validate redirects, limit request/file/archive sizes and cap concurrent conversions.
- Rewrite collected page, HTML resource, and CSS references to local paths.
- Generate ZIPs with `index.html`, saved pages/assets, `README.txt` and `conversion-report.json`.
- Store conversion history and status in SQLite.
- Responsive dashboard with scan, progress, results, download and history views.

## Screenshots

Screenshots have not been captured yet.

- `[Dashboard screenshot placeholder]`
- `[Conversion results screenshot placeholder]`
- `[History screenshot placeholder]`

## Technology stack

- **Frontend:** React 18, Vite, JavaScript, responsive CSS
- **Backend:** Python 3.10+, FastAPI, Requests, BeautifulSoup
- **Persistence / archives:** SQLite, Python `zipfile`
- **Testing:** Pytest, FastAPI TestClient, Vite production build

## Architecture

See [Architecture](docs/ARCHITECTURE.md), [API reference](docs/API.md), and [Security notes](docs/SECURITY.md). The frontend talks to a FastAPI service; SQLite stores job metadata and archives are written under `backend/exports/`.

## Project structure

```text
backend/
  app/
    main.py
    config.py
    database.py
    schemas.py
    security.py
    services/
      conversion.py
      crawler.py
      fetch.py
      offline_builder.py
      policies.py
      zip_service.py
  tests/
frontend/
  src/
    App.jsx
    App.css
    index.css
    services/api.js
docs/
  ARCHITECTURE.md
  API.md
  SECURITY.md
  LIMITATIONS.md
  USER_GUIDE.md
```

## Requirements

- Python 3.10 or later
- Node.js 18 or later and npm

## Setup

From the repository root, prepare the backend environment:

```bash
python -m venv .venv
source .venv/bin/activate
python -m pip install -r backend/requirements.txt
```

On Windows PowerShell, activate with `.venv\Scripts\Activate.ps1`.

Install frontend dependencies:

```bash
cd frontend
npm install
cd ..
```

## Run the application

Open two terminals from the repository root.

Terminal 1 — backend:

```bash
source .venv/bin/activate
cd backend
uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

Terminal 2 — frontend:

```bash
cd frontend
npm run dev
```

Open the Vite URL shown in the terminal (normally `http://localhost:5173`). The Vite development server proxies `/api` requests to `127.0.0.1:8000`. OpenAPI documentation is available at `http://127.0.0.1:8000/docs`.

## API documentation

| Method | Endpoint | Purpose |
|---|---|---|
| `GET` | `/api/health` | Health check |
| `POST` | `/api/scan` | Bounded synchronous scan |
| `POST` | `/api/convert` | Queue a conversion and return a job ID |
| `GET` | `/api/jobs/{job_id}` | Get conversion status and report |
| `GET` | `/api/download/{job_id}` | Download the generated ZIP |
| `GET` | `/api/history` | List recent conversions |
| `GET` | `/api/history/{job_id}` | Get a conversion record |
| `DELETE` | `/api/history/{job_id}` | Delete a completed conversion |

Request limits and response details are in [API.md](docs/API.md).

## Testing

From the repository root:

```bash
PYTHONPATH=backend python -m pytest backend/tests -q
python -m compileall -q backend/app
cd frontend && npm run build
```

Tests use mocked network responses for repeatability; they do not crawl third-party websites.

## Security and limitations

The app validates resolved IP addresses before each request and redirect, checks robots rules, streams size-limited responses, and keeps crawling bounded. DNS can still change between validation and the HTTP client's connection lookup. Production hosting needs an outbound network policy or a validating egress proxy; application checks alone are not a production security boundary.

The background queue is process-local, allows at most two active jobs, and is intended for local development or a small single-instance deployment. No authentication or per-user rate limiting is included. Archives are best-effort snapshots; dynamic pages, forms, APIs, logins, and third-party features may not work offline. Scripts are included as inert files, not executed in copied HTML. See [Security](docs/SECURITY.md), [Limitations](docs/LIMITATIONS.md), and the [User Guide](docs/USER_GUIDE.md).

## Future enhancements

- Durable job queue and multi-worker deployment.
- Configurable, administrator-managed egress proxy with pinned DNS.
- Authentication, per-user quotas, rate limiting, and retention controls.
- Browser-based offline compatibility checks and richer resource diagnostics.
- Automated accessibility review and localization.

## License

Released under the MIT License. See [LICENSE](LICENSE).
