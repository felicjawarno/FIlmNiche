"""Wikidata client for film metadata ingestion."""

import logging
import os
import re
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import Any

import requests

from app.processing.niches import build_niche_key, get_decade, select_films_for_ingestion

logger = logging.getLogger(__name__)

WIKIDATA_SPARQL_URL = "https://query.wikidata.org/sparql"
WIKIDATA_API_URL = "https://www.wikidata.org/w/api.php"
REQUEST_TIMEOUT = 35
MAX_RETRIES = 3
TARGET_FILM_COUNT = int(os.environ.get("TARGET_FILM_COUNT", "150"))
USER_AGENT = "FilmNicheExplorer/1.0 (university project; contact: university project)"
SPARQL_WORKERS = 3
ID_POOL_CAP = int(os.environ.get("WIKIDATA_ID_POOL", "280"))
NICHE_SIBLING_QUERIES = int(os.environ.get("NICHE_SIBLING_QUERIES", "20"))
FILMS_PER_NICHE_FETCH = 6

# Well-known films grouped to seed country+genre+decade niches before random SPARQL.
CURATED_NICHE_PACKS: list[list[str]] = [
    # United States · romantic comedy film · 2000s
    ["Q59931", "Q41315", "Q223028"],
    # United Kingdom · thriller film · 2000s
    ["Q25188", "Q190050", "Q189447"],
    # United States · action film · 2000s
    ["Q164106", "Q106239", "Q132649"],
    # United States · war film · 2000s
    ["Q32433", "Q307704", "Q212145"],
    # Denmark · drama film · 2000s
    ["Q2595589", "Q406876"],
    # France · drama film · 2000s
    ["Q1145369", "Q1197913", "Q511731"],
    # India · romance film · 1990s
    ["Q487883", "Q725682", "Q3344492"],
    # France · comedy film · 2010s
    ["Q849108", "Q3070862"],
    # United States · fantasy film · 2000s
    ["Q39183", "Q163872", "Q464032"],
    # Japan · drama film · 2010s
    ["Q11284355", "Q496437"],
]

DECADE_RANGES = [(1970, 1979), (1980, 1989), (1990, 1999), (2000, 2009), (2010, 2019)]

DECADE_SPARQL = """
SELECT ?film WHERE {{
  ?film wdt:P31 wd:Q11424 .
  ?film wdt:P577 ?date .
  FILTER(YEAR(?date) >= {start} && YEAR(?date) <= {end})
  ?article schema:about ?film ;
           schema:isPartOf <https://en.wikipedia.org/> .
}}
ORDER BY ?film
OFFSET {offset}
LIMIT {limit}
"""

NICHE_SPARQL = """
SELECT ?film WHERE {{
  ?film wdt:P31 wd:Q11424 .
  ?film wdt:P495 wd:{country} .
  ?film wdt:P136 wd:{genre} .
  ?film wdt:P577 ?date .
  FILTER(YEAR(?date) >= {year_start} && YEAR(?date) <= {year_end})
  ?article schema:about ?film ;
           schema:isPartOf <https://en.wikipedia.org/> .
}}
LIMIT {limit}
"""

LAST_RESORT_QIDS = [
    "Q83495", "Q464032", "Q47703", "Q25188", "Q163872", "Q190050", "Q127367",
    "Q128518", "Q200804", "Q190086", "Q165817", "Q192724", "Q102438", "Q272595",
    "Q308929", "Q184768", "Q105031", "Q133654", "Q91540", "Q106098", "Q190077",
    "Q193091", "Q194026", "Q195012", "Q196031", "Q197032", "Q198033", "Q199034",
    "Q200035", "Q59931", "Q41315", "Q223028", "Q487883", "Q849108",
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
            if response.status_code == 429:
                time.sleep(2 * attempt)
                continue
            response.raise_for_status()
            return response.json().get("results", {}).get("bindings", [])
        except requests.RequestException as exc:
            last_error = exc
            logger.warning("Wikidata SPARQL attempt %d/%d failed: %s", attempt, MAX_RETRIES, exc)
            time.sleep(attempt)

    raise last_error  # type: ignore[misc]


def _fetch_entities(entity_ids: list[str], include_sitelinks: bool = False) -> dict[str, dict[str, Any]]:
    headers = {"User-Agent": USER_AGENT}
    props = "labels|claims|sitelinks" if include_sitelinks else "labels|claims"
    entities: dict[str, dict[str, Any]] = {}

    for i in range(0, len(entity_ids), 50):
        batch = entity_ids[i : i + 50]
        for attempt in range(1, MAX_RETRIES + 1):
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
            if response.status_code == 429:
                time.sleep(2 * attempt)
                continue
            response.raise_for_status()
            entities.update(response.json().get("entities", {}))
            break
        else:
            response.raise_for_status()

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
                "country_qid": country_id,
                "genre_qid": genre_id,
            }
        )

    return films


def _curated_seed_ids() -> list[str]:
    seen: set[str] = set()
    ordered: list[str] = []
    for pack in CURATED_NICHE_PACKS:
        for qid in pack:
            if qid not in seen:
                seen.add(qid)
                ordered.append(qid)
    return ordered


def _fetch_decade_ids(start: int, end: int, limit: int, offset: int) -> list[str]:
    query = DECADE_SPARQL.format(start=start, end=end, limit=limit, offset=offset)
    bindings = _run_sparql(query)
    return [_extract_wikidata_id(b["film"]["value"]) for b in bindings]


def _fetch_niche_sibling_ids(
    country_qid: str,
    genre_qid: str,
    decade: int,
    limit: int = FILMS_PER_NICHE_FETCH,
) -> list[str]:
    query = NICHE_SPARQL.format(
        country=country_qid,
        genre=genre_qid,
        year_start=decade,
        year_end=decade + 9,
        limit=limit,
    )
    bindings = _run_sparql(query)
    return [_extract_wikidata_id(b["film"]["value"]) for b in bindings]


def _collect_film_ids_from_decades() -> list[str]:
    """Five decade-range SPARQL queries (lighter on Wikidata than per-year)."""
    per_decade = max(40, ID_POOL_CAP // max(len(DECADE_RANGES), 1))
    seen: set[str] = set()
    film_ids: list[str] = []

    with ThreadPoolExecutor(max_workers=SPARQL_WORKERS) as pool:
        futures = [
            pool.submit(_fetch_decade_ids, start, end, per_decade, (start % 30) * 5)
            for start, end in DECADE_RANGES
        ]
        for future in as_completed(futures):
            try:
                ids = future.result()
            except requests.RequestException as exc:
                logger.warning("Decade query failed: %s", exc)
                continue
            for qid in ids:
                if qid not in seen:
                    seen.add(qid)
                    film_ids.append(qid)

    logger.info("Collected %d IDs from decade SPARQL (cap %d)", len(film_ids), ID_POOL_CAP)
    return film_ids[:ID_POOL_CAP]


def _niche_bucket_counts(films: list[dict]) -> dict[str, int]:
    counts: dict[str, int] = {}
    for film in films:
        key = build_niche_key(film.get("country"), film.get("genre"), film.get("year"))
        counts[key] = counts.get(key, 0) + 1
    return counts


def _top_up_niche_siblings(films: list[dict]) -> list[dict]:
    """For lone films, fetch Wikidata siblings in the same country+genre+decade."""
    counts = _niche_bucket_counts(films)
    existing = {f["wikidata_id"] for f in films if f.get("wikidata_id")}
    tasks: list[tuple[str, str, int]] = []
    seen_tasks: set[str] = set()

    for film in films:
        key = build_niche_key(film.get("country"), film.get("genre"), film.get("year"))
        if counts.get(key, 0) != 1:
            continue
        if not (film.get("country_qid") and film.get("genre_qid") and film.get("year")):
            continue
        decade = get_decade(film["year"])
        if decade is None:
            continue
        task_key = f"{film['country_qid']}|{film['genre_qid']}|{decade}"
        if task_key in seen_tasks:
            continue
        seen_tasks.add(task_key)
        tasks.append((film["country_qid"], film["genre_qid"], decade))
        if len(tasks) >= NICHE_SIBLING_QUERIES:
            break

    new_ids: list[str] = []
    for country, genre, decade in tasks:
        try:
            ids = _fetch_niche_sibling_ids(country, genre, decade)
            for qid in ids:
                if qid not in existing:
                    new_ids.append(qid)
                    existing.add(qid)
        except requests.RequestException as exc:
            logger.warning("Niche sibling query failed: %s", exc)
        time.sleep(0.6)

    if not new_ids:
        return films

    logger.info("Adding %d niche sibling candidates", len(new_ids))
    films.extend(_build_films_from_entities(new_ids))
    return films


def _merge_films(*lists: list[dict]) -> list[dict]:
    merged: list[dict] = []
    seen: set[str] = set()
    for films in lists:
        for film in films:
            qid = film.get("wikidata_id")
            if qid and qid not in seen:
                seen.add(qid)
                merged.append(film)
    return merged


def fetch_films_from_wikidata() -> list[dict[str, Any]]:
    """
    Fetch films biased toward country+genre+decade niches:
    curated seed packs → decade SPARQL pool → sibling top-up → selection.
    """
    logger.info("Fetching up to %d films (niche-aware)", TARGET_FILM_COUNT)

    try:
        seed = _build_films_from_entities(_curated_seed_ids())
        pool_ids = _collect_film_ids_from_decades()
        known = {f["wikidata_id"] for f in seed}
        pool = _build_films_from_entities([q for q in pool_ids if q not in known])

        films = _merge_films(seed, pool)
        before = sum(1 for c in _niche_bucket_counts(films).values() if c >= 2)
        films = _top_up_niche_siblings(films)
        after = sum(1 for c in _niche_bucket_counts(films).values() if c >= 2)
        films = select_films_for_ingestion(films, TARGET_FILM_COUNT)

        logger.info(
            "Niche-aware fetch: %d films, multi-film niches %d→%d",
            len(films), before, after,
        )
        if films:
            return films
    except requests.RequestException as exc:
        logger.warning("Niche-aware fetch failed: %s", exc)

    logger.info("Using last-resort Wikidata list")
    return _build_films_from_entities(LAST_RESORT_QIDS)[:TARGET_FILM_COUNT]
