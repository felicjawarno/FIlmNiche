"""Wikimedia Pageviews API client."""

import logging
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timedelta
from typing import Any, Callable
from urllib.parse import unquote, urlparse

import requests

logger = logging.getLogger(__name__)

PAGEVIEWS_BASE_URL = "https://wikimedia.org/api/rest_v1/metrics/pageviews/per-article"
REQUEST_TIMEOUT = 6
MAX_WORKERS = 20


def _date_range_last_30_days() -> tuple[str, str]:
    end = datetime.utcnow().date() - timedelta(days=1)
    start = end - timedelta(days=29)
    return start.strftime("%Y%m%d"), end.strftime("%Y%m%d")


def normalize_wikipedia_title(value: str | None) -> str | None:
    if not value:
        return None
    if value.startswith("http"):
        path = urlparse(value).path
        if "/wiki/" in path:
            return unquote(path.split("/wiki/", 1)[1])
        return None
    return value


def fetch_pageviews(wikipedia_title: str) -> int:
    if not wikipedia_title:
        return 0

    title = normalize_wikipedia_title(wikipedia_title) or wikipedia_title
    title = title.replace(" ", "_")
    start_date, end_date = _date_range_last_30_days()
    url = f"{PAGEVIEWS_BASE_URL}/en.wikipedia/all-access/user/{title}/daily/{start_date}/{end_date}"

    try:
        response = requests.get(
            url,
            headers={"User-Agent": "FilmNicheExplorer/1.0 (university project)"},
            timeout=REQUEST_TIMEOUT,
        )
        if response.status_code == 404:
            return 0
        response.raise_for_status()
        items = response.json().get("items", [])
        return sum(item.get("views", 0) for item in items)
    except requests.RequestException:
        return 0


def enrich_films_with_pageviews(
    films: list[dict[str, Any]],
    on_progress: Callable[[int, int, str], None] | None = None,
) -> list[dict[str, Any]]:
    """Add pageview counts (parallel, short timeout per request)."""
    if not films:
        return films

    total = len(films)
    logger.info("Fetching pageviews for %d films (%d workers)", total, MAX_WORKERS)
    done = 0

    def _fetch_for_film(film: dict[str, Any]) -> tuple[dict[str, Any], int]:
        title = film.get("wikipedia_title")
        return film, fetch_pageviews(title) if title else 0

    with ThreadPoolExecutor(max_workers=MAX_WORKERS) as executor:
        futures = [executor.submit(_fetch_for_film, film) for film in films]
        for future in as_completed(futures):
            film, views = future.result()
            film["pageviews"] = views
            done += 1
            if on_progress:
                on_progress(done, total, film.get("title", ""))

    return films
