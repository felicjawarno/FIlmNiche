"""Film and ingestion log database access layer."""

import logging
from datetime import datetime, timezone
from typing import Any

from app.database import get_connection

logger = logging.getLogger(__name__)


def _row_to_dict(row) -> dict[str, Any]:
    return dict(row) if row else {}


def get_all_films() -> list[dict[str, Any]]:
    with get_connection() as conn:
        rows = conn.execute("SELECT * FROM films ORDER BY title").fetchall()
        return [_row_to_dict(row) for row in rows]


def get_film_by_id(film_id: int) -> dict[str, Any] | None:
    with get_connection() as conn:
        row = conn.execute("SELECT * FROM films WHERE id = ?", (film_id,)).fetchone()
        return _row_to_dict(row) if row else None


def get_films_by_niche_score(limit: int = 10) -> list[dict[str, Any]]:
    with get_connection() as conn:
        rows = conn.execute(
            "SELECT * FROM films ORDER BY niche_score DESC, title LIMIT ?",
            (limit,),
        ).fetchall()
        return [_row_to_dict(row) for row in rows]


def get_films_by_popularity_score(limit: int = 10) -> list[dict[str, Any]]:
    with get_connection() as conn:
        rows = conn.execute(
            "SELECT * FROM films ORDER BY popularity_score DESC, title LIMIT ?",
            (limit,),
        ).fetchall()
        return [_row_to_dict(row) for row in rows]


def upsert_films(films: list[dict[str, Any]]) -> int:
    """Insert or replace films. Returns number of records saved."""
    count = 0
    with get_connection() as conn:
        for film in films:
            conn.execute(
                """
                INSERT INTO films (
                    wikidata_id, title, year, country, genre, director,
                    wikipedia_title, imdb_id, pageviews, popularity_score, niche_score
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(wikidata_id) DO UPDATE SET
                    title = excluded.title,
                    year = excluded.year,
                    country = excluded.country,
                    genre = excluded.genre,
                    director = excluded.director,
                    wikipedia_title = excluded.wikipedia_title,
                    imdb_id = excluded.imdb_id,
                    pageviews = excluded.pageviews,
                    popularity_score = excluded.popularity_score,
                    niche_score = excluded.niche_score
                """,
                (
                    film.get("wikidata_id"),
                    film.get("title"),
                    film.get("year"),
                    film.get("country"),
                    film.get("genre"),
                    film.get("director"),
                    film.get("wikipedia_title"),
                    film.get("imdb_id"),
                    film.get("pageviews", 0),
                    film.get("popularity_score", 0.0),
                    film.get("niche_score", 0.0),
                ),
            )
            count += 1
        conn.commit()
    logger.info("Saved %d films to database", count)
    return count


def save_ingestion_log(
    source: str,
    status: str,
    records_count: int,
    message: str,
) -> None:
    created_at = datetime.now(timezone.utc).isoformat()
    with get_connection() as conn:
        conn.execute(
            """
            INSERT INTO ingestion_logs (source, status, records_count, message, created_at)
            VALUES (?, ?, ?, ?, ?)
            """,
            (source, status, records_count, message, created_at),
        )
        conn.commit()
    logger.info("Ingestion log saved: source=%s status=%s count=%d", source, status, records_count)


def get_stats() -> dict[str, Any]:
    with get_connection() as conn:
        film_count = conn.execute("SELECT COUNT(*) FROM films").fetchone()[0]
        avg_popularity = conn.execute(
            "SELECT AVG(popularity_score) FROM films"
        ).fetchone()[0]
        avg_niche = conn.execute("SELECT AVG(niche_score) FROM films").fetchone()[0]
        last_log = conn.execute(
            "SELECT * FROM ingestion_logs ORDER BY id DESC LIMIT 1"
        ).fetchone()
        countries = conn.execute(
            "SELECT COUNT(DISTINCT country) FROM films WHERE country IS NOT NULL"
        ).fetchone()[0]
        with_imdb = conn.execute(
            "SELECT COUNT(*) FROM films WHERE imdb_id IS NOT NULL AND imdb_id != ''"
        ).fetchone()[0]
        rows = conn.execute(
            "SELECT country, genre, year, niche_score FROM films"
        ).fetchall()

    from app.processing.niches import group_films_into_niches

    lite = [
        {"country": r[0], "genre": r[1], "year": r[2], "niche_score": r[3]}
        for r in rows
    ]
    niche_group_count = len(group_films_into_niches(lite))

    return {
        "total_films": film_count,
        "average_popularity_score": round(avg_popularity or 0, 4),
        "average_niche_score": round(avg_niche or 0, 4),
        "distinct_countries": countries,
        "niche_groups": niche_group_count,
        "films_with_imdb": with_imdb,
        "last_ingestion": _row_to_dict(last_log) if last_log else None,
    }
