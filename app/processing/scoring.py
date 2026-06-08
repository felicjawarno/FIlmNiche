"""Popularity and niche score calculations."""


def _clamp(value: float, low: float = 0.0, high: float = 1.0) -> float:
    return max(low, min(high, value))


def normalize_pageviews(pageviews: int, min_views: int, max_views: int) -> float:
    """Normalize pageviews to [0, 1] using min-max scaling."""
    if max_views <= min_views:
        return 0.5
    normalized = (pageviews - min_views) / (max_views - min_views)
    return _clamp(normalized)


def calculate_popularity_score(pageviews: int, min_views: int, max_views: int) -> float:
    """Popularity score equals normalized pageviews."""
    return normalize_pageviews(pageviews, min_views, max_views)


def calculate_niche_score(
    pageviews: int,
    min_views: int,
    max_views: int,
    country: str | None,
) -> float:
    """
    Niche score rewards low pageviews and non-US origin.

    niche_score = 0.7 * (1 - normalized_pageviews) + 0.3 * non_us_bonus
    """
    normalized = normalize_pageviews(pageviews, min_views, max_views)
    non_us_bonus = 1.0 if country and country.strip().lower() != "united states" else 0.0
    score = 0.7 * (1.0 - normalized) + 0.3 * non_us_bonus
    return _clamp(score)
