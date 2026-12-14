# Savomart SiteScout — Architecture

## Overview

Savomart SiteScout is a retail expansion intelligence platform for Chennai. It guides Business Development and Survey teams from area selection → property scouting → catchment validation → final expansion recommendation.

The system is a Docker Compose monolith with clear service boundaries: React SPA, Django/DRF/GeoDjango API, PostgreSQL/PostGIS, Redis, Celery workers, and Nginx for demo/production.

## Core Business Loop

```
BD Manager explores Chennai map
        │
        ▼
Selects pincode / locality / grid cells  ──► Map highlights BEFORE analysis
        │
        ▼
Runs Area Analysis (Celery)  ──► Area Fitness Report + Hotspots
        │
        ▼
Assigns scouting to BD Executive
        │
        ▼
BD Executive registers property (mobile)  ──► Auto property evaluation
        │
        ▼
BD Manager reviews pipeline  ──► Requests catchment study
        │
        ▼
Survey Manager defines catchment + lanes  ──► Assigns Survey Executives
        │
        ▼
Survey Executive submits lane surveys  ──► Manager review / corrections
        │
        ▼
Catchment Report (with reuse when eligible)
        │
        ▼
BD Manager compares properties  ──► Final Expansion Recommendation
```

## High-Level Architecture

```
┌─────────────┐     ┌─────────────┐     ┌──────────────────────────────┐
│   Browser   │────►│    Nginx    │────►│  frontend (Vite/React)       │
│  (desktop / │     │  (prod/demo)│     │  role-based SPA              │
│   mobile)   │     └──────┬──────┘     └──────────────────────────────┘
└─────────────┘            │
                           ▼
                    ┌──────────────┐
                    │   backend    │  Django + DRF + GeoDjango
                    │  (Gunicorn / │  REST + GeoJSON
                    │   runserver) │
                    └──────┬───────┘
           ┌───────────────┼───────────────┐
           ▼               ▼               ▼
    ┌────────────┐  ┌────────────┐  ┌─────────────┐
    │ PostgreSQL │  │   Redis    │  │ Celery      │
    │ + PostGIS  │  │  broker +  │  │ worker/beat │
    │            │  │   cache    │  │             │
    └────────────┘  └────────────┘  └─────────────┘
                           │
                           ▼
              External integrations (backend-only)
              OSM Overpass · Nominatim · OSRM
              Savomart Stores API · LLM provider
```

## Service Responsibilities

| Service | Role |
|---------|------|
| `frontend` | React + Vite SPA; role dashboards; Leaflet maps; forms |
| `backend` | Django REST API, auth/demo roles, GeoDjango models, scoring |
| `db` | PostgreSQL 16 + PostGIS; persistent volume |
| `redis` | Celery broker + result backend + geo cache |
| `celery_worker` | Area analysis, property evaluation, store sync, AI summaries |
| `celery_beat` | Optional scheduled store refresh / cache warm |
| `nginx` | Reverse proxy for production/demo profile |

## Backend App Structure

```
backend/apps/
  accounts/     # Demo users, roles, permissions
  areas/        # Areas, search, analysis, hotspots, scoring
  scouting/     # Scouting assignments
  properties/   # Property registration, evaluation, pipeline
  catchments/   # Catchment requests, boundaries, reuse policy
  surveys/      # Lane tasks, responses, photos, review
  reports/      # Catchment reports, final recommendations
backend/integrations/
  osm/          # Overpass queries + caching
  geocoding/    # Nominatim wrappers
  routing/      # OSRM distance/time
  savomart_stores/  # Operational stores API + demo fallback
  ai/           # Swappable LLM client (explanation only)
```

Business logic lives in services/modules, not in views. Views are thin: validate → call service → serialize.

## Frontend Structure

```
frontend/src/
  app/          # Router, providers, role switcher
  layouts/      # Role-specific shell (sidebar + content)
  components/   # Shared UI (map, badges, tables, forms)
  pages/
    bd-manager/
    bd-executive/
    survey-manager/
    survey-executive/
  services/     # Axios API clients
  hooks/
  types/
```

## Auth & Roles (Demo Mode)

Full auth is intentionally lightweight for the hackathon.

- Four seeded users with roles: `BD_MANAGER`, `BD_EXECUTIVE`, `SURVEY_MANAGER`, `SURVEY_EXECUTIVE`
- Demo login / role switcher sets current user via session or header (`X-Demo-User-Id`)
- Backend permission classes enforce role gates on mutating endpoints
- Frontend navigation is role-filtered but **not** the security boundary

## Geospatial Design

- PostGIS `GeometryField` / `PointField` for boundaries, lanes, stores, properties, survey GPS
- GeoJSON for all map I/O
- Spatial indexes (GIST) on geometry columns
- Area search returns boundary GeoJSON when available; otherwise approximate point + clear label
- Grid-cell selection stores a constructed polygon in CRS EPSG:4326
- Focus bbox: Greater Chennai Metropolitan Area (~12.8–13.3°N, 80.0–80.4°E)

## Background Processing

Expensive work runs in Celery:

1. Create `AreaAnalysis` with status `PENDING`
2. Queue `run_area_analysis` task
3. Task fetches OSM/stores data, scores, writes snapshot, marks `COMPLETED` / `FAILED`
4. Frontend polls `/status/` and shows pending / processing / completed / failed + retry

Same pattern for property evaluation and catchment report consolidation.

## Scoring Philosophy

- Deterministic Python scoring engines (area + property)
- Configurable weights in settings / DB config
- Scores 0–100 with component breakdown
- Missing data → separate indicators; do not invent values or silently zero-penalize without disclosure
- AI only explains calculated results; never invents counts/distances/scores

## Data Provenance

Every analysis/evaluation/report stores:

- `data_sources[]` with attribution
- `raw_snapshot` (immutable JSON of inputs used)
- `is_demo_data` / `missing_signals`
- `calculated_at`

Historical reports never silently mutate when external APIs change.

## Configuration

All secrets and provider keys via `.env` (see `.env.example`):

- Database, Redis, Django `SECRET_KEY`
- `SAVOMART_STORES_API_URL`, `SAVOMART_STORES_TOKEN`
- `LLM_PROVIDER`, `LLM_API_KEY`, `LLM_MODEL`
- `OVERPASS_URL`, `NOMINATIM_URL`, `OSRM_URL`
- Frontend `VITE_API_BASE_URL`

Container-to-container traffic uses Docker service names (`db`, `redis`, `backend`), never `localhost`.

## Deployment Profiles

| Profile | Command | Notes |
|---------|---------|-------|
| Development | `docker compose up --build` | Hot reload Vite + Django runserver |
| Demo / Prod | `docker compose -f docker-compose.yml -f docker-compose.prod.yml up --build -d` | Built frontend + Nginx + Gunicorn |

## Design Decisions

1. **Django + GeoDjango** over FastAPI for PostGIS-first models, admin, and mature GIS tooling.
2. **Monolith Compose** over microservices — one team, one product, demoable in 48h.
3. **Demo auth** — seed users + role switcher; spend time on M1–M3 loop.
4. **Celery for analysis** — Overpass can be slow; UX needs status + retry.
5. **Snapshot storage** — reports are historical artifacts, not live recalculations.
6. **Graceful demo fallbacks** — if Stores API / Overpass fail, seed + label demo data.

## Non-Goals

- Lease management, construction, inventory, store-opening ops
- Production-grade SSO / multi-tenant SaaS
- Fully automated road-segmentation algorithms (manual lane drawing for M3)
