"""Group films into trait-based niches (country, genre, decade)."""


def get_decade(year: int | None) -> int | None:
    if year is None:
        return None
    return (year // 10) * 10


def decade_label(decade: int | None) -> str:
    if decade is None:
        return "Unknown era"
    return f"{decade}s"


def build_niche_key(country: str | None, genre: str | None, year: int | None) -> str:
    c = (country or "Unknown").strip()
    g = (genre or "Unknown").strip()
    d = get_decade(year)
    return f"{c}|{g}|{d if d is not None else 'unknown'}"


def build_niche_label(country: str | None, genre: str | None, year: int | None) -> str:
    c = country or "Unknown country"
    g = genre or "Unknown genre"
    return f"{c} · {g} · {decade_label(get_decade(year))}"


def group_films_into_niches(
    films: list[dict],
    min_size: int = 2,
) -> list[dict]:
    """
    Cluster films sharing country, genre, and release decade.

    Returns groups sorted by film count (desc), then average niche score (desc).
    """
    buckets: dict[str, dict] = {}

    for film in films:
        country = film.get("country")
        genre = film.get("genre")
        year = film.get("year")
        key = build_niche_key(country, genre, year)

        if key not in buckets:
            decade = get_decade(year)
            buckets[key] = {
                "id": key,
                "label": build_niche_label(country, genre, year),
                "country": country or "Unknown",
                "genre": genre or "Unknown",
                "decade": decade,
                "decade_label": decade_label(decade),
                "films": [],
            }
        buckets[key]["films"].append(film)

    groups = []
    for group in buckets.values():
        if len(group["films"]) < min_size:
            continue
        scores = [f.get("niche_score") or 0 for f in group["films"]]
        group["film_count"] = len(group["films"])
        group["average_niche_score"] = round(sum(scores) / len(scores), 4)
        group["films"] = sorted(
            group["films"],
            key=lambda f: (f.get("niche_score") or 0, f.get("title") or ""),
            reverse=True,
        )
        groups.append(group)

    groups.sort(
        key=lambda g: (g["film_count"], g["average_niche_score"]),
        reverse=True,
    )
    return groups
