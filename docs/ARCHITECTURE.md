# Architecture

OfflineWebKit is a small React/Vite client backed by a FastAPI service. The UI submits scan and conversion requests to the API; SQLite stores conversion metadata, and the backend writes completed ZIP files under `backend/exports/<conversion-id>/`.

## Conversion flow

1. Pydantic checks page-count and crawl-depth limits. `security.validate_url` accepts HTTP(S), rejects credentials and nonstandard ports, resolves hostnames, and rejects any non-public address.
2. The crawler fetches robots rules, scans a bounded same-origin page queue, parses HTML with BeautifulSoup, and collects supported resource references.
3. The converter fetches at most 500 resources under per-resource, per-job and wall-clock limits. Every request and redirect target goes through URL/IP validation. Robots rules are checked for pages and assets.
4. The builder assigns safe archive paths, rewrites collected links and resource references, and disables executable scripts and active HTML behaviors in the saved documents.
5. A ZIP containing the local `index.html`, assets, README and compatibility report is written. SQLite records its title, status, counts, report and size.

## Main components

- `frontend/src/App.jsx`: responsive dashboard, converter, history and explanation views.
- `frontend/src/services/api.js`: API client and readable request errors.
- `backend/app/main.py`: REST routes and bounded in-process background task handling.
- `backend/app/security.py`: protocol, hostname, DNS and IP validation.
- `backend/app/services/crawler.py`: bounded crawl and HTML resource discovery.
- `backend/app/services/conversion.py`: resource retrieval, rewriting and archive orchestration.
- `backend/app/services/offline_builder.py`: safe paths and offline HTML/CSS transformations.
- `backend/app/services/zip_service.py`: ZIP output path checks and metadata files.
- `backend/app/database.py`: SQLite persistence.

The background queue is intentionally in-process and allows at most two active conversions. It is suitable for local development and small deployments, not a distributed job system.
