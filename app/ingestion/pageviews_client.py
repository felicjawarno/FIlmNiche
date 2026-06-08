"""Wikimedia Pageviews API client."""

import logging
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timedelta
from typing import Any
from urllib.parse import unquote, urlparse

import requests

logger = logging.getLogger(__name__)

PAGEVIEWS_BASE_URL = "https://wikimedia.org/api/rest_v1/metrics/pageviews/per-article"
REQUEST_TIMEOUT = 15
MAX_WORKERS = 12


def _date_range_last_30_days() -> tuple[str, str]:
    end = datetime.utcnow().date() - timedelta(days=1)
    start = end - timedelta(days=29)
    return start.strftime("%Y%m%d"), end.strftime("%Y%m%d")


def normalize_wikipedia_title(value: str | None) -> str | None:
    """Accept a Wikipedia article title or full en.wikipedia.org URL."""
    if not value:
        return None
    if value.startswith("http"):
        path = urlparse(value).path
        if "/wiki/" in path:
            return unquote(path.split("/wiki/", 1)[1])
        return None
    return value


def fetch_pageviews(wikipedia_title: str) -> int:
    """
    Fetch total pageviews for an English Wikipedia article over the last 30 days.

    Returns 0 if pageviews are unavailable.
    """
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
            logger.debug("No pageviews found for article: %s", wikipedia_title)
            return 0
        response.raise_for_status()
        data: dict[str, Any] = response.json()
        items = data.get("items", [])
        total = sum(item.get("views", 0) for item in items)
        logger.debug("Pageviews for %s: %d", wikipedia_title, total)
        return total
    except requests.RequestException as exc:
        logger.warning("Pageviews unavailable for %s: %s", wikipedia_title, exc)
        return 0


def enrich_films_with_pageviews(films: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Add pageview counts to each film dict (parallel requests)."""
    if not films:
        return films

    logger.info("Fetching pageviews for %d films", len(films))

    def _fetch_for_film(film: dict[str, Any]) -> int:
        title = film.get("wikipedia_title")
        return fetch_pageviews(title) if title else 0

    with ThreadPoolExecutor(max_workers=MAX_WORKERS) as executor:
        futures = {executor.submit(_fetch_for_film, film): film for film in films}
        for future in as_completed(futures):
            film = futures[future]
            try:
                film["pageviews"] = future.result()
            except Exception as exc:
                logger.warning("Pageviews failed for %s: %s", film.get("title"), exc)
                film["pageviews"] = 0

    return films
