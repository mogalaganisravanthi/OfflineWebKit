from pathlib import Path

BASE_DIR = Path(__file__).resolve().parents[1]
EXPORT_DIR = BASE_DIR / "exports"
DATABASE_PATH = BASE_DIR / "offlinewebkit.db"
MAX_PAGES = 20
MAX_DEPTH = 3
MAX_ASSET_BYTES = 8 * 1024 * 1024
MAX_JOB_BYTES = 40 * 1024 * 1024
REQUEST_TIMEOUT = (5, 10)
MAX_REDIRECTS = 5
USER_AGENT = "OfflineWebKit/1.0 (+https://github.com/mogalaganisravanthi/OfflineWebKit)"
EXPORT_DIR.mkdir(parents=True, exist_ok=True)
