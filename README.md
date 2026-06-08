# Film Niche Explorer

A university mini-project for discovering niche films by combining structured metadata from Wikidata with popularity signals from Wikimedia Pageviews.

## Project Goal

Build a layered information system that ingests film data from two external sources, processes it into popularity and niche scores, stores it in SQLite, and exposes the results through a REST API and a simple web frontend.

## Data Sources

1. **Wikidata SPARQL API** — film metadata (title, year, country, genre, director, Wikipedia article title)
2. **Wikimedia Pageviews API** — 30-day Wikipedia pageview counts as a popularity proxy

## Architecture Overview

```
External APIs → Ingestion → Processing → SQLite → REST API → Frontend
```

See [docs/architecture.md](docs/architecture.md) for C4 diagrams and layer descriptions.

## Features

- One-click data ingestion from Wikidata + Pageviews
- Popularity and niche score computation
- Film similarity recommendations (genre, country, decade, popularity)
- Niche and mainstream rankings
- Swagger API documentation at `/docs`
- Docker-based runtime for dev, test, and production

## API Endpoints

| Method | Endpoint | Description |
|--------|----------|-------------|
| GET | `/api/health` | Health check |
| POST | `/api/ingest` | Fetch external data, compute scores, save to DB |
| GET | `/api/films` | List all films |
| GET | `/api/films/{id}` | Get film details |
| GET | `/api/films/{id}/similar` | Get similar films |
| GET | `/api/rankings/niche` | Top niche films |
| GET | `/api/rankings/mainstream` | Top mainstream films |
| GET | `/api/stats` | Database statistics |

Interactive docs: [http://localhost:8000/docs](http://localhost:8000/docs)

## Run Locally

```bash
python -m venv venv
source venv/bin/activate        # Windows: venv\Scripts\activate
pip install -r requirements.txt
mkdir -p data
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

Open [http://localhost:8000](http://localhost:8000) in your browser.

## Run with Docker

**Development** (hot reload, source mounted):

```bash
docker compose up --build
```

**Production-like** (no reload):

```bash
docker compose -f docker-compose.prod.yml up --build -d
```

**Tests**:

```bash
docker compose -f docker-compose.test.yml up --build --abort-on-container-exit
```

## Run Tests

```bash
pytest tests/ -v
```

Or via Docker (see above).

## Run Performance Test

Start the app first, then:

```bash
python performance/perf_test.py
```

This sends 100 requests each to `/api/health` and `/api/films` and prints timing statistics.

## Technology Choices

| Choice | Justification |
|--------|---------------|
| **Python + FastAPI** | Rapid development, automatic OpenAPI/Swagger docs, async-ready |
| **SQLite + sqlite3** | Zero-config embedded database, ideal for a demo project |
| **requests** | Simple, well-known HTTP client for external APIs |
| **Vanilla HTML/CSS/JS** | No build step, easy to demo, meets frontend requirement |
| **Docker** | Reproducible runtime across machines |
| **pytest** | Standard Python testing framework |
| **Mermaid** | Diagrams in markdown without external tools |

No SQLAlchemy, React, PostgreSQL, or paid APIs — keeping the stack minimal and deadline-friendly.

## Demo Scenario

1. Start the app (`docker compose up` or uvicorn locally).
2. Open [http://localhost:8000](http://localhost:8000).
3. Click **Load data** — this calls `POST /api/ingest`, fetching ~50 films from Wikidata and their pageviews.
4. Browse the film list, niche rankings, and mainstream rankings.
5. Click a film to see details and similar film recommendations.
6. Visit [http://localhost:8000/docs](http://localhost:8000/docs) for interactive API documentation.

## Project Structure

```
app/
  main.py              # FastAPI app and endpoints
  database.py          # SQLite setup
  ingestion/           # External API clients
  processing/          # Scoring and similarity
  repositories/        # Database access
  static/              # Frontend
tests/                 # Unit and API tests
performance/           # Performance benchmark
docs/                  # Architecture documentation
```
