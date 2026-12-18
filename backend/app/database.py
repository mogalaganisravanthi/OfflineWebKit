import sqlite3
from contextlib import contextmanager

from .config import DATABASE_PATH


@contextmanager
def connection():
    db = sqlite3.connect(DATABASE_PATH, timeout=15)
    db.row_factory = sqlite3.Row
    try:
        yield db
        db.commit()
    finally:
        db.close()


def initialize_database():
    with connection() as db:
        db.execute(
            """
            CREATE TABLE IF NOT EXISTS conversions (
                id TEXT PRIMARY KEY,
                original_url TEXT NOT NULL,
                title TEXT NOT NULL DEFAULT '',
                created_at TEXT NOT NULL,
                pages_downloaded INTEGER NOT NULL DEFAULT 0,
                assets_downloaded INTEGER NOT NULL DEFAULT 0,
                archive_status TEXT NOT NULL DEFAULT 'processing',
                archive_size INTEGER NOT NULL DEFAULT 0,
                report_json TEXT NOT NULL DEFAULT '{}',
                error TEXT NOT NULL DEFAULT ''
            )
            """
        )
        db.execute(
            """
            UPDATE conversions
            SET archive_status = 'failed',
                error = 'Backend restarted before this conversion finished.'
            WHERE archive_status = 'processing'
            """
        )


def get_conversion(job_id: str):
    with connection() as db:
        row = db.execute("SELECT * FROM conversions WHERE id = ?", (job_id,)).fetchone()
        return dict(row) if row else None


def list_conversions(limit: int = 50):
    with connection() as db:
        rows = db.execute(
            "SELECT * FROM conversions ORDER BY created_at DESC LIMIT ?", (limit,)
        ).fetchall()
        return [dict(row) for row in rows]


def conversion_stats():
    with connection() as db:
        row = db.execute(
            """
            SELECT COUNT(*) AS conversions,
                   COALESCE(SUM(pages_downloaded), 0) AS pages,
                   COALESCE(SUM(assets_downloaded), 0) AS resources
            FROM conversions
            """
        ).fetchone()
        return dict(row)


def delete_conversion(job_id: str):
    with connection() as db:
        cursor = db.execute("DELETE FROM conversions WHERE id = ?", (job_id,))
        return cursor.rowcount > 0
