"""Tests for similarity module."""

from app.processing.similarity import calculate_similarity, get_similar_films


def _film(**kwargs):
    defaults = {
        "id": 1,
        "title": "Film A",
        "year": 2000,
        "country": "France",
        "genre": "drama",
        "popularity_score": 0.5,
    }
    defaults.update(kwargs)
    return defaults


def test_same_genre_increases_similarity():
    a = _film(genre="drama")
    b = _film(id=2, genre="drama", country="Germany", year=2010, popularity_score=0.9)
    c = _film(id=3, genre="comedy", country="Germany", year=2010, popularity_score=0.9)

    assert calculate_similarity(a, b) > calculate_similarity(a, c)


def test_same_country_increases_similarity():
    a = _film(country="France", genre="comedy")
    b = _film(id=2, country="France", genre="action", year=2010, popularity_score=0.9)
    c = _film(id=3, country="Germany", genre="action", year=2010, popularity_score=0.9)

    assert calculate_similarity(a, b) > calculate_similarity(a, c)


def test_same_decade_increases_similarity():
    a = _film(year=2005, genre="comedy", country="Germany")
    b = _film(id=2, year=2008, genre="action", country="Germany", popularity_score=0.9)
    c = _film(id=3, year=1995, genre="action", country="Germany", popularity_score=0.9)

    assert calculate_similarity(a, b) > calculate_similarity(a, c)


def test_get_similar_films_returns_sorted_results():
    target = _film(id=1, genre="drama", country="France", year=2000, popularity_score=0.5)
    all_films = [
        target,
        _film(id=2, genre="drama", country="France", year=2003, popularity_score=0.55),
        _film(id=3, genre="comedy", country="Germany", year=1990, popularity_score=0.1),
        _film(id=4, genre="drama", country="France", year=2001, popularity_score=0.48),
        _film(id=5, genre="action", country="Japan", year=2015, popularity_score=0.8),
        _film(id=6, genre="drama", country="France", year=2002, popularity_score=0.52),
    ]

    results = get_similar_films(target, all_films, limit=3)
    assert len(results) == 3
    scores = [r["similarity_score"] for r in results]
    assert scores == sorted(scores, reverse=True)
    assert all(r["id"] != 1 for r in results)
