"""FastAPI application entry point."""

import logging
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from app.database import init_db
from app.ingestion.pageviews_client import enrich_films_with_pageviews
from app.ingestion.wikidata_client import fetch_films_from_wikidata
from app.processing.scoring import calculate_niche_score, calculate_popularity_score
from app.processing.similarity import get_similar_films
from app.repositories import film_repository

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger(__name__)

STATIC_DIR = Path(__file__).parent / "static"


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    logger.info("Application started")
    yield
    logger.info("Application shutdown")


app = FastAPI(
    title="Film Niche Explorer",
    description="Discover niche films using Wikidata and Wikimedia Pageviews data.",
    version="1.0.0",
    lifespan=lifespan,
)

app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")


@app.get("/")
async def serve_frontend():
    return FileResponse(STATIC_DIR / "index.html")


@app.get("/api/health")
async def health_check():
    return {"status": "ok", "service": "film-niche-explorer"}


@app.post("/api/ingest")
async def ingest_data():
    """Fetch external data, compute scores, and persist to SQLite."""
    try:
        films = fetch_films_from_wikidata()
        if not films:
            film_repository.save_ingestion_log(
                "wikidata+pageviews", "error", 0, "No films returned from Wikidata"
            )
            raise HTTPException(status_code=502, detail="No films returned from Wikidata")

        films = enrich_films_with_pageviews(films)

        pageview_values = [f.get("pageviews", 0) for f in films]
        min_views = min(pageview_values) if pageview_values else 0
        max_views = max(pageview_values) if pageview_values else 0

        for film in films:
            pv = film.get("pageviews", 0)
            film["popularity_score"] = calculate_popularity_score(pv, min_views, max_views)
            film["niche_score"] = calculate_niche_score(
                pv, min_views, max_views, film.get("country")
            )

        saved = film_repository.upsert_films(films)
        film_repository.save_ingestion_log(
            "wikidata+pageviews",
            "success",
            saved,
            f"Ingested {saved} films (pageviews range: {min_views}-{max_views})",
        )

        return {
            "status": "success",
            "films_ingested": saved,
            "pageviews_min": min_views,
            "pageviews_max": max_views,
            "message": f"Successfully ingested {saved} films",
        }
    except HTTPException:
        raise
    except Exception as exc:
        logger.exception("Ingestion failed: %s", exc)
        film_repository.save_ingestion_log(
            "wikidata+pageviews", "error", 0, str(exc)
        )
        raise HTTPException(status_code=500, detail=f"Ingestion failed: {exc}") from exc


@app.get("/api/films")
async def list_films():
    films = film_repository.get_all_films()
    return {"count": len(films), "films": films}


@app.get("/api/films/{film_id}")
async def get_film(film_id: int):
    film = film_repository.get_film_by_id(film_id)
    if not film:
        raise HTTPException(status_code=404, detail=f"Film {film_id} not found")
    return film


@app.get("/api/films/{film_id}/similar")
async def get_similar(film_id: int, limit: int = 5):
    target = film_repository.get_film_by_id(film_id)
    if not target:
        raise HTTPException(status_code=404, detail=f"Film {film_id} not found")
    all_films = film_repository.get_all_films()
    similar = get_similar_films(target, all_films, limit=limit)
    return {"film_id": film_id, "count": len(similar), "similar_films": similar}


@app.get("/api/rankings/niche")
async def niche_rankings(limit: int = 10):
    films = film_repository.get_films_by_niche_score(limit=limit)
    return {"ranking": "niche", "count": len(films), "films": films}


@app.get("/api/rankings/mainstream")
async def mainstream_rankings(limit: int = 10):
    films = film_repository.get_films_by_popularity_score(limit=limit)
    return {"ranking": "mainstream", "count": len(films), "films": films}


@app.get("/api/stats")
async def stats():
    return film_repository.get_stats()
