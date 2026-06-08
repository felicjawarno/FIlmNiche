"""Film similarity calculations."""


def _get_decade(year: int | None) -> int | None:
    if year is None:
        return None
    return (year // 10) * 10


def calculate_similarity(film_a: dict, film_b: dict) -> float:
    """
    Compute similarity between two films.

    +0.4 same genre
    +0.2 same country
    +0.2 same decade
    +0.2 popularity_score difference <= 0.2
    """
    score = 0.0

    genre_a = (film_a.get("genre") or "").strip().lower()
    genre_b = (film_b.get("genre") or "").strip().lower()
    if genre_a and genre_b and genre_a == genre_b:
        score += 0.4

    country_a = (film_a.get("country") or "").strip().lower()
    country_b = (film_b.get("country") or "").strip().lower()
    if country_a and country_b and country_a == country_b:
        score += 0.2

    decade_a = _get_decade(film_a.get("year"))
    decade_b = _get_decade(film_b.get("year"))
    if decade_a is not None and decade_b is not None and decade_a == decade_b:
        score += 0.2

    pop_a = film_a.get("popularity_score") or 0.0
    pop_b = film_b.get("popularity_score") or 0.0
    if abs(pop_a - pop_b) <= 0.2:
        score += 0.2

    return min(score, 1.0)


def get_similar_films(target_film: dict, all_films: list[dict], limit: int = 5) -> list[dict]:
    """Return films most similar to target_film, sorted by similarity descending."""
    target_id = target_film.get("id")
    scored = []
    for film in all_films:
        if film.get("id") == target_id:
            continue
        sim = calculate_similarity(target_film, film)
        if sim > 0:
            entry = dict(film)
            entry["similarity_score"] = sim
            scored.append(entry)

    scored.sort(key=lambda f: f["similarity_score"], reverse=True)
    return scored[:limit]
