"""Tests for scoring module."""

from app.processing.scoring import (
    calculate_niche_score,
    calculate_popularity_score,
    normalize_pageviews,
)


def test_normalization():
    assert normalize_pageviews(0, 0, 100) == 0.0
    assert normalize_pageviews(100, 0, 100) == 1.0
    assert normalize_pageviews(50, 0, 100) == 0.5
    assert normalize_pageviews(25, 0, 100) == 0.25


def test_normalization_equal_min_max():
    assert normalize_pageviews(10, 10, 10) == 0.5


def test_popularity_score():
    assert calculate_popularity_score(0, 0, 100) == 0.0
    assert calculate_popularity_score(100, 0, 100) == 1.0
    assert calculate_popularity_score(50, 0, 100) == 0.5


def test_niche_score_us_film():
    # High pageviews, US country -> low niche
    score = calculate_niche_score(100, 0, 100, "United States")
    assert score == 0.0


def test_niche_score_non_us_film():
    # Low pageviews, non-US -> high niche
    score = calculate_niche_score(0, 0, 100, "France")
    assert score == 1.0


def test_niche_score_non_us_high_pageviews():
    score = calculate_niche_score(100, 0, 100, "France")
    assert score == 0.3


def test_scores_clamped_to_range():
    pop = calculate_popularity_score(200, 0, 100)
    assert 0.0 <= pop <= 1.0

    niche = calculate_niche_score(200, 0, 100, "France")
    assert 0.0 <= niche <= 1.0

    norm = normalize_pageviews(-50, 0, 100)
    assert 0.0 <= norm <= 1.0
