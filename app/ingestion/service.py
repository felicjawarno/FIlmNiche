"""Ingestion orchestration."""

import logging
import os
import threading

from app.ingestion import ingest_job
from app.ingestion.pageviews_client import enrich_films_with_pageviews
from app.ingestion.wikidata_client import fetch_films_from_wikidata
from app.processing.scoring import calculate_niche_score, calculate_popularity_score
from app.repositories import film_repository

logger = logging.getLogger(__name__)
SKIP_PAGEVIEWS_DEFAULT = os.environ.get("SKIP_PAGEVIEWS", "").lower() in ("1", "true", "yes")


def _run_ingest(fast: bool) -> None:
    try:
        ingest_job.set_phase("wikidata", "Wikidata — metadane filmów…")
        films = fetch_films_from_wikidata()
        if not films:
            ingest_job.fail("Brak filmów z Wikidata")
            film_repository.save_ingestion_log("wikidata+pageviews", "error", 0, "No films")
            return

        skip_pv = fast or SKIP_PAGEVIEWS_DEFAULT
        if skip_pv:
            ingest_job.set_phase("pageviews", "Pomijam pageviews (tryb szybki)…")
            for film in films:
                film["pageviews"] = 0
        else:
            ingest_job.set_phase("pageviews", f"Pageviews (0/{len(films)})…", total=len(films))

            def on_progress(done: int, total: int, title: str) -> None:
                ingest_job.tick_progress(done, f"Pageviews {done}/{total}")

            films = enrich_films_with_pageviews(films, on_progress=on_progress)

        ingest_job.set_phase("scoring", "Liczenie wyników…")
        pageview_values = [f.get("pageviews", 0) for f in films]
        min_views = min(pageview_values) if pageview_values else 0
        max_views = max(pageview_values) if pageview_values else 0

        for film in films:
            pv = film.get("pageviews", 0)
            film["popularity_score"] = calculate_popularity_score(pv, min_views, max_views)
            film["niche_score"] = calculate_niche_score(pv, min_views, max_views, film.get("country"))

        ingest_job.set_phase("saving", "Zapis do bazy…")
        saved = film_repository.upsert_films(films)
        mode = "fast" if skip_pv else "full"
        film_repository.save_ingestion_log(
            "wikidata+pageviews", "success", saved,
            f"Ingested {saved} films ({mode}, pageviews {min_views}-{max_views})",
        )

        msg = f"Załadowano {saved} filmów"
        if skip_pv:
            msg += " (szybki tryb — bez pageviews)"

        result = {
            "status": "success",
            "films_ingested": saved,
            "pageviews_min": min_views,
            "pageviews_max": max_views,
            "fast_mode": skip_pv,
            "message": msg,
        }
        ingest_job.finish(result)
        logger.info("Ingestion complete: %d films (fast=%s)", saved, skip_pv)

    except Exception as exc:
        logger.exception("Ingestion failed")
        ingest_job.fail(str(exc))
        film_repository.save_ingestion_log("wikidata+pageviews", "error", 0, str(exc))


def start_ingest_background(fast: bool = False) -> dict:
    if ingest_job.is_running():
        return {"status": "running", **ingest_job.get_state()}

    ingest_job.reset(fast_mode=fast)
    thread = threading.Thread(target=_run_ingest, args=(fast,), daemon=True)
    thread.start()
    return {"status": "started", "fast_mode": fast, **ingest_job.get_state()}
