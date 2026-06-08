"""Tests for FastAPI endpoints."""

import os
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

TEST_DB = str(Path(__file__).parent / "_test.db")
os.environ["DATABASE_PATH"] = TEST_DB

from app.database import init_db  # noqa: E402
from app.main import app  # noqa: E402
from app.repositories import film_repository  # noqa: E402


@pytest.fixture(autouse=True)
def setup_db():
    if Path(TEST_DB).exists():
        Path(TEST_DB).unlink()
    init_db()
    film_repository.upsert_films([
        {
            "wikidata_id": "Q1",
            "title": "Test Film",
            "year": 2000,
            "country": "France",
            "genre": "drama",
            "director": "Test Director",
            "wikipedia_title": "Test_Film",
            "pageviews": 100,
            "popularity_score": 0.5,
            "niche_score": 0.7,
        },
        {
            "wikidata_id": "Q2",
            "title": "Another Film",
            "year": 2005,
            "country": "United States",
            "genre": "action",
            "director": "Other Director",
            "wikipedia_title": "Another_Film",
            "pageviews": 500,
            "popularity_score": 0.9,
            "niche_score": 0.1,
        },
    ])


@pytest.fixture
def client():
    return TestClient(app)


def test_health(client):
    response = client.get("/api/health")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "ok"


def test_list_films(client):
    response = client.get("/api/films")
    assert response.status_code == 200
    data = response.json()
    assert isinstance(data["films"], list)
    assert data["count"] >= 1


def test_niche_rankings(client):
    response = client.get("/api/rankings/niche")
    assert response.status_code == 200
    data = response.json()
    assert isinstance(data["films"], list)
    assert data["ranking"] == "niche"


def test_stats(client):
    response = client.get("/api/stats")
    assert response.status_code == 200
    data = response.json()
    assert "total_films" in data
    assert data["total_films"] >= 1
