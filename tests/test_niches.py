"""Tests for trait-based niche grouping."""

from app.processing.niches import build_niche_key, group_films_into_niches, select_films_for_ingestion


def _film(**kwargs):
    defaults = {
        "id": 1,
        "wikidata_id": "Q1",
        "title": "Film A",
        "year": 2005,
        "country": "France",
        "genre": "drama",
        "niche_score": 0.8,
    }
    defaults.update(kwargs)
    return defaults


def test_build_niche_key():
    assert build_niche_key("France", "drama", 2005) == "France|drama|2000"


def test_groups_by_shared_traits():
    films = [
        _film(id=1, title="A", year=2003, country="France", genre="drama"),
        _film(id=2, title="B", year=2007, country="France", genre="drama"),
        _film(id=3, title="C", year=2005, country="United States", genre="action"),
        _film(id=4, title="D", year=2008, country="United States", genre="action"),
    ]
    groups = group_films_into_niches(films, min_size=2)
    assert len(groups) == 2
    assert groups[0]["film_count"] == 2
    assert groups[0]["country"] == "France"
    assert groups[0]["genre"] == "drama"
    assert groups[0]["decade"] == 2000


def test_single_film_not_a_group():
    films = [
        _film(id=1, country="Poland", genre="horror", year=2010),
        _film(id=2, country="France", genre="drama", year=2001),
        _film(id=3, country="France", genre="drama", year=2008),
    ]
    groups = group_films_into_niches(films, min_size=2)
    assert len(groups) == 1
    assert groups[0]["label"] == "France · drama · 2000s"


def test_select_films_prioritizes_multi_film_niches():
    films = [
        _film(wikidata_id="Q1", country="France", genre="drama", year=2003),
        _film(wikidata_id="Q2", country="France", genre="drama", year=2007),
        _film(wikidata_id="Q3", country="Poland", genre="horror", year=2010),
        _film(wikidata_id="Q4", country="Japan", genre="action", year=2011),
    ]
    selected = select_films_for_ingestion(films, target=3)
    ids = {f["wikidata_id"] for f in selected}
    assert ids == {"Q1", "Q2", "Q3"} or ids == {"Q1", "Q2", "Q4"}
    assert "Q1" in ids and "Q2" in ids
