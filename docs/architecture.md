# Film Niche Explorer — Architecture Documentation

## C4 Context Diagram

```mermaid
C4Context
    title System Context — Film Niche Explorer

    Person(user, "User", "Explores niche and mainstream films")
    System(fne, "Film Niche Explorer", "Web app for film discovery with niche scoring")
    System_Ext(wikidata, "Wikidata SPARQL API", "Structured film metadata")
    System_Ext(pageviews, "Wikimedia Pageviews API", "Wikipedia article traffic data")

    Rel(user, fne, "Uses", "HTTPS")
    Rel(fne, wikidata, "Fetches film metadata", "HTTPS/SPARQL")
    Rel(fne, pageviews, "Fetches pageview counts", "HTTPS/REST")
```

## C4 Container Diagram

```mermaid
C4Container
    title Container Diagram — Film Niche Explorer

    Person(user, "User", "Browser user")

    Container_Boundary(fne, "Film Niche Explorer") {
        Container(frontend, "Frontend", "HTML/CSS/JS", "Single-page UI served at /")
        Container(api, "Backend API", "FastAPI / Python", "REST endpoints and orchestration")
        Container(ingestion, "Ingestion Layer", "Python", "Wikidata and Pageviews clients")
        Container(processing, "Processing Layer", "Python", "Scoring and similarity logic")
        Container(db, "Database", "SQLite", "films and ingestion_logs tables")
    }

    System_Ext(wikidata, "Wikidata SPARQL API")
    System_Ext(pageviews, "Wikimedia Pageviews API")

    Rel(user, frontend, "Views and interacts")
    Rel(frontend, api, "JSON/REST", "HTTPS")
    Rel(api, ingestion, "Triggers on POST /api/ingest")
    Rel(ingestion, wikidata, "SPARQL query")
    Rel(ingestion, pageviews, "REST requests")
    Rel(api, processing, "Score and similarity calculations")
    Rel(api, db, "Read/write via repository")
    Rel(ingestion, processing, "Raw data for scoring")
```

## Layer Descriptions

### External Data Sources

Two free, public APIs provide all external data:

- **Wikidata SPARQL** returns ~50 films with Wikidata ID, title, year, country, genre, director, and English Wikipedia article title.
- **Wikimedia Pageviews** returns daily view counts for each Wikipedia article over the last 30 days.

If either source fails for a single record, the system logs a warning and continues with defaults (e.g. pageviews = 0).

### Ingestion Layer (`app/ingestion/`)

- `wikidata_client.py` — executes the SPARQL query and parses JSON bindings into film dicts.
- `pageviews_client.py` — fetches pageview totals per Wikipedia title.

Triggered by `POST /api/ingest` in the backend.

### Processing Layer (`app/processing/`)

- `scoring.py` — normalizes pageviews and computes popularity_score and niche_score.
- `similarity.py` — compares films on genre, country, decade, and popularity proximity.

Pure functions with no I/O, making them easy to unit test.

### Database Layer (`app/database.py`, `app/repositories/`)

SQLite with two tables:

- **films** — stored film records with computed scores.
- **ingestion_logs** — audit trail of each ingestion run.

The repository pattern (`film_repository.py`) isolates SQL from the API layer. Raw `sqlite3` is used directly — no ORM.

### Backend API (`app/main.py`)

FastAPI application exposing REST endpoints, serving static frontend files, and orchestrating ingestion. Swagger documentation is auto-generated at `/docs`.

### Frontend (`app/static/`)

Vanilla HTML/CSS/JS single-page interface. No build tools or frameworks. Communicates with the backend via fetch API.

### Docker Runtime

Three compose files:

- `docker-compose.yml` — development with volume mount and hot reload.
- `docker-compose.test.yml` — runs pytest in an isolated container.
- `docker-compose.prod.yml` — production-like run without reload.

## Data Flow

```mermaid
sequenceDiagram
    participant U as User
    participant F as Frontend
    participant A as FastAPI
    participant W as Wikidata Client
    participant P as Pageviews Client
    participant S as Scoring
    participant R as Repository
    participant D as SQLite

    U->>F: Click "Load data"
    F->>A: POST /api/ingest
    A->>W: fetch_films_from_wikidata()
    W-->>A: ~50 film records
    A->>P: enrich_films_with_pageviews()
    P-->>A: films with pageview counts
    A->>S: calculate scores (min/max normalization)
    S-->>A: popularity_score, niche_score per film
    A->>R: upsert_films()
    R->>D: INSERT/UPDATE films
    A->>R: save_ingestion_log()
    R->>D: INSERT ingestion_logs
    A-->>F: JSON summary
    F->>A: GET /api/films, /api/rankings/*
    A->>R: query films
    R->>D: SELECT
    A-->>F: JSON film lists
    F-->>U: Render UI
```

## Scoring Explanation

**Normalization** uses min-max scaling across the ingested batch:

```
normalized = (pageviews - min_views) / (max_views - min_views)
```

**Popularity score** equals the normalized pageview value (higher = more mainstream).

**Niche score** rewards obscurity and non-US origin:

```
niche_score = 0.7 × (1 - normalized_pageviews) + 0.3 × non_us_bonus
```

Where `non_us_bonus = 1` if country ≠ "United States", else `0`.

All scores are clamped to `[0, 1]`.

## Similarity Explanation

Pairwise similarity between two films:

| Criterion | Weight |
|-----------|--------|
| Same genre | +0.4 |
| Same country | +0.2 |
| Same decade (year ÷ 10 × 10) | +0.2 |
| Popularity score difference ≤ 0.2 | +0.2 |

Maximum score is 1.0. `get_similar_films()` excludes the target film, sorts by score descending, and returns the top N matches.

## Logging and Debugging

Python's standard `logging` module is configured in `app/main.py` at INFO level. Ingestion clients log warnings for failed pageview lookups; the API logs errors with stack traces on ingestion failure.

Ingestion history is persisted in the `ingestion_logs` table and exposed via `GET /api/stats`.
