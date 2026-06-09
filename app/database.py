"""SQLite database initialization and connection management."""

import logging
import os
import sqlite3
from pathlib import Path

logger = logging.getLogger(__name__)

DEFAULT_DB_PATH = os.environ.get("DATABASE_PATH", "data/films.db")


def get_db_path() -> str:
    return DEFAULT_DB_PATH


def get_connection() -> sqlite3.Connection:
    db_path = get_db_path()
    Path(db_path).parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_db() -> None:
    """Create database tables if they do not exist."""
    logger.info("Initializing database at %s", get_db_path())
    with get_connection() as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS films (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                wikidata_id TEXT UNIQUE,
                title TEXT,
                year INTEGER,
                country TEXT,
                genre TEXT,
                director TEXT,
                wikipedia_title TEXT,
                imdb_id TEXT,
                pageviews INTEGER DEFAULT 0,
                popularity_score REAL DEFAULT 0,
                niche_score REAL DEFAULT 0
            );

            CREATE TABLE IF NOT EXISTS ingestion_logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                source TEXT,
                status TEXT,
                records_count INTEGER,
                message TEXT,
                created_at TEXT
            );
            """
        )
        columns = {row[1] for row in conn.execute("PRAGMA table_info(films)").fetchall()}
        if "imdb_id" not in columns:
            conn.execute("ALTER TABLE films ADD COLUMN imdb_id TEXT")
        conn.commit()
    logger.info("Database initialized successfully")
