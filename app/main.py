"""FastAPI application entry point."""

import logging
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from app.database import init_db
from app.ingestion.service import start_ingest_background
from app.ingestion import ingest_job
from app.processing.niches import build_niche_key, build_niche_label, group_films_into_niches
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
async def ingest_data(fast: bool = True):
    """Start background ingestion. fast=true skips pageviews (~20 s)."""
    return start_ingest_background(fast=fast)


@app.get("/api/ingest/status")
async def ingest_status():
    state = ingest_job.get_state()
    if state.get("running"):
        return state
    if state.get("result"):
        return {**state, **state["result"]}
    return state


@app.get("/api/films")
async def list_films():
    films = film_repository.get_all_films()
    return {"count": len(films), "films": films}


@app.get("/api/films/{film_id}")
async def get_film(film_id: int):
    film = film_repository.get_film_by_id(film_id)
    if not film:
        raise HTTPException(status_code=404, detail=f"Film {film_id} not found")
    film["niche_group"] = {
        "id": build_niche_key(film.get("country"), film.get("genre"), film.get("year")),
        "label": build_niche_label(film.get("country"), film.get("genre"), film.get("year")),
    }
    if film.get("imdb_id"):
        film["imdb_url"] = f"https://www.imdb.com/title/{film['imdb_id']}/"
    return film


@app.get("/api/films/{film_id}/similar")
async def get_similar(film_id: int, limit: int = 5):
    target = film_repository.get_film_by_id(film_id)
    if not target:
        raise HTTPException(status_code=404, detail=f"Film {film_id} not found")
    all_films = film_repository.get_all_films()
    similar = get_similar_films(target, all_films, limit=limit)
    return {"film_id": film_id, "count": len(similar), "similar_films": similar}


@app.get("/api/niches")
async def list_niches(min_size: int = 2, limit: int = 20):
    """Films grouped by shared country, genre, and decade."""
    all_films = film_repository.get_all_films()
    groups = group_films_into_niches(all_films, min_size=min_size)[:limit]
    for group in groups:
        group["films"] = group["films"][:8]
    return {"count": len(groups), "niches": groups}


@app.get("/api/niches/{niche_id:path}/films")
async def niche_films(niche_id: str):
    all_films = film_repository.get_all_films()
    matched = [
        f for f in all_films
        if build_niche_key(f.get("country"), f.get("genre"), f.get("year")) == niche_id
    ]
    if not matched:
        raise HTTPException(status_code=404, detail=f"Niche '{niche_id}' not found")
    return {"niche_id": niche_id, "count": len(matched), "films": matched}


@app.get("/api/rankings/niche")
async def niche_rankings(limit: int = 10):
    films = film_repository.get_films_by_niche_score(limit=limit)
    return {"ranking": "hidden_gems", "count": len(films), "films": films}


@app.get("/api/rankings/mainstream")
async def mainstream_rankings(limit: int = 10):
    films = film_repository.get_films_by_popularity_score(limit=limit)
    return {"ranking": "mainstream", "count": len(films), "films": films}


@app.get("/api/stats")
async def stats():
    return film_repository.get_stats()
