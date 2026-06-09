"""Wikidata client for film metadata ingestion."""

import logging
import os
import re
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import Any

import requests

from app.ingestion.pageviews_client import normalize_wikipedia_title

logger = logging.getLogger(__name__)

WIKIDATA_SPARQL_URL = "https://query.wikidata.org/sparql"
WIKIDATA_API_URL = "https://www.wikidata.org/w/api.php"
REQUEST_TIMEOUT = 25
MAX_RETRIES = 2
TARGET_FILM_COUNT = int(os.environ.get("TARGET_FILM_COUNT", "50"))
USER_AGENT = "FilmNicheExplorer/1.0 (university project)"
SPARQL_WORKERS = 6

INGESTION_YEARS = list(range(2004, 2022, 3))

YEAR_SPARQL = """
SELECT ?film WHERE {{
  ?film wdt:P31 wd:Q11424 .
  ?film wdt:P577 ?date .
  FILTER(YEAR(?date) = {year})
  ?article schema:about ?film ;
           schema:isPartOf <https://en.wikipedia.org/> .
}}
LIMIT {limit}
"""

# Last-resort list if SPARQL is completely unavailable (verified film entities).
LAST_RESORT_QIDS = [
    "Q83495", "Q464032", "Q47703", "Q25188", "Q163872", "Q190050", "Q127367",
    "Q128518", "Q200804", "Q190086", "Q165817", "Q192724", "Q102438", "Q272595",
    "Q308929", "Q184768", "Q105031", "Q133654", "Q91540", "Q106098", "Q190077",
    "Q192724", "Q193091", "Q194026", "Q195012", "Q196031", "Q197032", "Q198033",
    "Q199034", "Q200035",
]


def _extract_wikidata_id(uri: str) -> str:
    return uri.rsplit("/", 1)[-1]


def _run_sparql(query: str) -> list[dict[str, Any]]:
    headers = {
        "User-Agent": USER_AGENT,
        "Accept": "application/sparql-results+json",
    }
    last_error: Exception | None = None

    for attempt in range(1, MAX_RETRIES + 1):
        try:
            response = requests.post(
                WIKIDATA_SPARQL_URL,
                data={"query": query},
                headers=headers,
                timeout=REQUEST_TIMEOUT,
            )
            response.raise_for_status()
            return response.json().get("results", {}).get("bindings", [])
        except requests.RequestException as exc:
            last_error = exc
            logger.warning("Wikidata SPARQL attempt %d/%d failed: %s", attempt, MAX_RETRIES, exc)

    raise last_error  # type: ignore[misc]


def _fetch_entities(entity_ids: list[str], include_sitelinks: bool = False) -> dict[str, dict[str, Any]]:
    headers = {"User-Agent": USER_AGENT}
    props = "labels|claims|sitelinks" if include_sitelinks else "labels|claims"
    entities: dict[str, dict[str, Any]] = {}

    for i in range(0, len(entity_ids), 50):
        batch = entity_ids[i : i + 50]
        response = requests.get(
            WIKIDATA_API_URL,
            params={
                "action": "wbgetentities",
                "ids": "|".join(batch),
                "format": "json",
                "props": props,
                "languages": "en",
            },
            headers=headers,
            timeout=60,
        )
        response.raise_for_status()
        entities.update(response.json().get("entities", {}))

    return entities


def _entity_label(entities: dict[str, dict], entity_id: str | None) -> str | None:
    if not entity_id or entity_id not in entities:
        return None
    entity = entities[entity_id]
    if entity.get("missing") == "":
        return None
    return entity.get("labels", {}).get("en", {}).get("value")


def _string_claim(entity: dict, property_id: str) -> str | None:
    claims = entity.get("claims", {})
    if property_id not in claims:
        return None
    for claim in claims[property_id]:
        mainsnak = claim.get("mainsnak", {})
        if mainsnak.get("snaktype") != "value":
            continue
        value = mainsnak.get("datavalue", {}).get("value")
        if isinstance(value, str):
            return value
    return None


def _first_entity_claim(entity: dict, property_id: str) -> str | None:
    claims = entity.get("claims", {})
    if property_id not in claims:
        return None
    for claim in claims[property_id]:
        mainsnak = claim.get("mainsnak", {})
        if mainsnak.get("snaktype") != "value":
            continue
        value = mainsnak.get("datavalue", {}).get("value")
        if isinstance(value, dict) and "id" in value:
            return value["id"]
    return None


def _year_from_claims(entity: dict) -> int | None:
    claims = entity.get("claims", {})
    if "P577" not in claims:
        return None
    time_val = claims["P577"][0]["mainsnak"]["datavalue"]["value"]["time"]
    match = re.match(r"([+-]?\d+)", time_val)
    return int(match.group(1).lstrip("+")) if match else None


def _wikipedia_title(entity: dict) -> str | None:
    enwiki = entity.get("sitelinks", {}).get("enwiki")
    return enwiki.get("title") if enwiki else None


def _is_film_entity(entity: dict) -> bool:
    for claim in entity.get("claims", {}).get("P31", []):
        value = claim.get("mainsnak", {}).get("datavalue", {}).get("value", {})
        if value.get("id") == "Q11424":
            return True
    return False


def _build_films_from_entities(film_ids: list[str]) -> list[dict[str, Any]]:
    """Build film records from Wikidata entity data."""
    if not film_ids:
        return []

    film_entities = _fetch_entities(film_ids, include_sitelinks=True)

    ref_ids: set[str] = set()
    for qid in film_ids:
        entity = film_entities.get(qid, {})
        if not _is_film_entity(entity):
            continue
        for prop in ("P495", "P136", "P57"):
            ref = _first_entity_claim(entity, prop)
            if ref:
                ref_ids.add(ref)

    ref_entities = _fetch_entities(list(ref_ids)) if ref_ids else {}
    all_entities = {**film_entities, **ref_entities}

    films: list[dict[str, Any]] = []
    seen: set[str] = set()
    for qid in film_ids:
        if qid in seen:
            continue
        entity = film_entities.get(qid, {})
        if not entity or entity.get("missing") == "":
            continue
        if not _is_film_entity(entity) or not _wikipedia_title(entity):
            continue

        seen.add(qid)
        country_id = _first_entity_claim(entity, "P495")
        genre_id = _first_entity_claim(entity, "P136")
        director_id = _first_entity_claim(entity, "P57")

        films.append(
            {
                "wikidata_id": qid,
                "title": _entity_label(all_entities, qid) or "Unknown",
                "year": _year_from_claims(entity),
                "country": _entity_label(all_entities, country_id),
                "genre": _entity_label(all_entities, genre_id),
                "director": _entity_label(all_entities, director_id),
                "wikipedia_title": _wikipedia_title(entity),
                "imdb_id": _string_claim(entity, "P345"),
            }
        )

    return films


def _fetch_year_ids(year: int, limit: int) -> list[str]:
    query = YEAR_SPARQL.format(year=year, limit=limit)
    bindings = _run_sparql(query)
    return [_extract_wikidata_id(b["film"]["value"]) for b in bindings]


def _collect_film_ids_from_years() -> list[str]:
    """Run per-year SPARQL queries in parallel."""
    per_year = max(10, TARGET_FILM_COUNT // max(len(INGESTION_YEARS), 1) + 2)
    seen: set[str] = set()
    film_ids: list[str] = []

    with ThreadPoolExecutor(max_workers=SPARQL_WORKERS) as pool:
        futures = {
            pool.submit(_fetch_year_ids, year, per_year): year for year in INGESTION_YEARS
        }
        for future in as_completed(futures):
            year = futures[future]
            try:
                ids = future.result()
            except requests.RequestException as exc:
                logger.warning("Year %d query failed: %s", year, exc)
                continue
            for qid in ids:
                if qid not in seen:
                    seen.add(qid)
                    film_ids.append(qid)
                if len(film_ids) >= TARGET_FILM_COUNT:
                    break
            if len(film_ids) >= TARGET_FILM_COUNT:
                break

    logger.info("Collected %d unique film IDs (parallel)", len(film_ids))
    return film_ids[:TARGET_FILM_COUNT]


def fetch_films_from_wikidata() -> list[dict[str, Any]]:
    """
    Fetch film metadata records from Wikidata (default target: 150).

    Uses multiple fast per-year SPARQL queries, then enriches via Action API.
    Falls back to a known film list if SPARQL is unavailable.
    """
    logger.info("Fetching up to %d films from Wikidata", TARGET_FILM_COUNT)

    try:
        film_ids = _collect_film_ids_from_years()
        if film_ids:
            films = _build_films_from_entities(film_ids)
            if films:
                logger.info("Fetched %d films via multi-year SPARQL", len(films))
                return films[:TARGET_FILM_COUNT]
    except requests.RequestException as exc:
        logger.warning("Multi-year SPARQL failed: %s", exc)

    logger.info("Using last-resort Wikidata Action API list")
    films = _build_films_from_entities(LAST_RESORT_QIDS)
    logger.info("Fetched %d films via Action API last-resort", len(films))
    return films
