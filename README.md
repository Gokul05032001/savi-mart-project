# Savomart SiteScout

Retail expansion intelligence for **Savomart** in **Chennai**. SiteScout helps BD and Survey teams go from *which area?* → *which property?* → *is the catchment right?* → *final expansion recommendation*.

Brand colours: **#782B90** (purple) · **#FFF200** (yellow).

---

## 1. Project overview

SiteScout is a Docker-first full-stack application:

- **Frontend:** React + TypeScript + Vite + Tailwind + React Leaflet
- **Backend:** Django + DRF + GeoDjango + Celery
- **Database:** PostgreSQL + PostGIS
- **Cache / broker:** Redis

See `docs/ARCHITECTURE.md` for the full design.

## 2. Business problem

Today, BD executives drive around Chennai spotting vacant shops by judgement, then rent and catchment are checked later. That is slow and hard to scale. SiteScout flips the loop: data points teams to promising areas first, then carries every property from sighting to decision with survey teams in the same workflow.

## 3. Features

- Interactive Chennai map with pincode / locality search and **highlight-before-analysis**
- Grid-cell and manual area selection
- Celery-backed Area Fitness Reports with explainable scores and hotspots
- Scouting assignments and mobile property registration
- Automatic property evaluation + pipeline with status history
- Catchment requests, lane tasks, survey capture, review, reports
- Catchment data reuse policy
- Property comparison and final expansion recommendation
- Demo role switcher (four personas)

## 4. User roles & login

Real email/password login (JWT). Each user only sees the dashboard for their role. There is no role switcher.

| Role | Seeded email | Password | Focus |
|------|--------------|----------|--------|
| Administrator | `admin@savomart.local` | `password` | Create / disable / delete users |
| BD Manager | `bd.manager@savomart.local` | `password` | Areas, pipeline, recommendations |
| BD Executive | `bd.executive@savomart.local` | `password` | Field property registration |
| Survey Manager | `survey.manager@savomart.local` | `password` | Catchment planning & review |
| Survey Executive | `survey.executive@savomart.local` | `password` | Lane-level surveys |

Administrators manage the four operational roles from **Admin → Users**. Seeded operational accounts exist so the sample workflow has FKs; you can delete them and create your own.

## 5. Architecture

```
Browser → frontend (Vite) → backend (Django/DRF/GeoDjango)
                              ├─ PostgreSQL/PostGIS
                              ├─ Redis
                              └─ Celery worker / beat
External (backend-only): Overpass, Nominatim, OSRM, Savomart Stores API, LLM
```

Details: [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md)

## 6. Technology stack and justifications

| Choice | Why |
|--------|-----|
| Django + GeoDjango | First-class PostGIS models, admin, mature GIS |
| DRF + DRF-GIS | Consistent REST + GeoJSON |
| Celery + Redis | Long-running Overpass / scoring without blocking HTTP |
| React + Vite | Fast DX; role-based SPA |
| Leaflet + OSM | Free, accurate enough for Chennai demo |
| Docker Compose | One-command reproducible demo |

## 7. Docker setup (primary)

**Prerequisites:** Docker Desktop / Engine with Compose v2.

```bash
cd savomart-sitescout
cp .env.example .env
docker compose up --build -d
```

Services:

| Service | Port |
|---------|------|
| Frontend (dev) | http://localhost:5173 |
| Backend API | http://localhost:8000 |
| API docs | http://localhost:8000/api/docs/ |
| Health | http://localhost:8000/health/ |
| Postgres | localhost:5432 |
| Redis | localhost:6379 |

Useful commands:

```bash
# Logs
docker compose logs -f backend celery_worker frontend

# Migrations (also run automatically on backend start)
docker compose exec backend python manage.py migrate

# Re-seed demo data
docker compose exec backend python manage.py seed_demo_data

# Tests
docker compose exec backend pytest

# Stop
docker compose down

# Reset DB + media volumes
docker compose down -v
```

### Demo / production profile (Nginx)

```bash
docker compose -f docker-compose.yml -f docker-compose.prod.yml up --build -d
# App: http://localhost
```

## 8. Local setup (without full Docker)

Not recommended for GIS (needs PostGIS + GDAL). Prefer Docker. If developing frontend only:

```bash
cd frontend
npm install
npm run dev
```

Point `VITE_API_BASE_URL` at a running backend.

## 9. Demo credentials

See section 4. Open the app → pick a demo user on the login screen, or use the in-app **role switcher**.

### Suggested 3–5 minute demo script

1. Login as BD Manager → Area Intelligence → search `600042`
2. Confirm map highlight **before** analysis → **Save area** → **Run Area Analysis**
3. Open report + hotspots → **Assign scouting** to BD Executive
4. Switch to BD Executive → register a property (mobile width) → submit
5. BD Manager → shortlist → request catchment
6. Survey Manager → set boundary → create lanes → assign Survey Executive
7. Survey Executive → submit lane survey
8. Survey Manager → approve → generate catchment report
9. BD Manager → Compare → **Recommend for expansion**

## 10. API documentation

- OpenAPI UI: `/api/docs/`
- Schema: `/api/schema/`
- Design notes: [`docs/API_DESIGN.md`](docs/API_DESIGN.md)

Auth for demo: header `X-Demo-User-Id: <user id>` after selecting a demo user.

## 11. Database schema

PostGIS-backed models documented in [`docs/DATABASE_SCHEMA.md`](docs/DATABASE_SCHEMA.md).

## 12. Data sources and processing

| Source | Use |
|--------|-----|
| OpenStreetMap via Overpass | Buildings, shops, amenities, roads |
| Nominatim | Geocoding fallback |
| OSRM | Road distances (haversine×1.3 fallback) |
| Seeded pincode directory | Fast Chennai search + demo polygons |
| Savomart Stores API | Operational store proximity |
| Census / OGD / Bhuvan | Referenced for future enrichment; not required for demo loop |

**Caching:** Redis geo cache with TTL. **Attribution** stored on analyses. Failures fall back to **clearly labelled demo data**.

## 13. Scoring methodology

Configurable weights (defaults):

- Residential 30% · Commercial 20% · Accessibility 20% · Competition 15% · Proximity 15%

Missing signals score **neutral 50** and are listed in `missing_signals` — we do not invent counts. See `backend/apps/areas/scoring.py`.

## 14. AI integration and grounding

- Provider via `LLM_PROVIDER` / `LLM_API_KEY` / `LLM_MODEL` (default `none` → deterministic text)
- AI **explains** calculated JSON only; never invents metrics
- Keys stay on the backend

## 15. Data limitations

- Seeded pincode polygons are **approximate demo squares**, not official Survey of India boundaries
- Overpass coverage varies by neighbourhood
- Rents in seed data are **mock** and labelled
- Stores API may be unreachable → demo stores with `is_demo_data=True`

## 16. Design decisions and trade-offs

- Demo auth instead of full SSO (hackathon time)
- Manual lane drawing / simple strip split vs automated road segmentation
- Snapshot storage so historical reports do not silently change
- Monolith Compose over microservices

## 17. Known issues

- First boot runs `makemigrations` inside the container (convenient for demo; pin migrations in git for production)
- Large Overpass queries can be slow or rate-limited
- Frontend bundle is large (Leaflet + charts); acceptable for demo

## 18. Future improvements

- Official India pincode GeoJSON ingestion
- Offline-first survey sync queue
- PDF decision pack export
- Conversational analyst grounded in saved data
- CI pipeline + cloud demo deploy

## 19. AI tools used

Built with **Cursor** (Composer / agent) for architecture, scaffolding, and iterative implementation. AI was used to accelerate boilerplate and UI wiring; scoring, constraints, and workflow design were specified explicitly and kept deterministic in Python.

## 20. AI chat / session references

Session notes and exports live in [`ai-sessions/`](ai-sessions/). This Cursor project conversation is the primary build log.

## 21. Video demo link

_Add Google Drive link here after recording (Anyone with the link can view)._

**Recording tips:** 3–5 minutes covering the demo script in section 9; briefly show Docker architecture and explainable scoring.

---

## Requirements tracking

See [`docs/REQUIREMENTS_CHECKLIST.md`](docs/REQUIREMENTS_CHECKLIST.md) and [`docs/IMPLEMENTATION_PLAN.md`](docs/IMPLEMENTATION_PLAN.md).

## License / ownership

Hackathon submission for Savomart / Ebono. Not for production use without further hardening.
