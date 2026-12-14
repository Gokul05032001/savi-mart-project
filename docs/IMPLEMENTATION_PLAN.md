# Savomart SiteScout — Implementation Plan

## Milestones & Phases

| Phase | Scope | Exit criteria |
|-------|-------|---------------|
| 1 | Foundation | `docker compose up --build` works; migrations; demo users; role layouts |
| 2 | M1 Area Intelligence | Pincode search → highlight → analyze → report + hotspots |
| 3 | M2 Scouting | Assign → register property → evaluate → pipeline |
| 4 | M3 Catchments | Request → lanes → survey → review → report + reuse |
| 5 | Final decision | Compare → recommend |
| 6 | Quality | Tests, seed, README, verify clean Docker |

## Phase 1 — Foundation

1. Scaffold `savomart-sitescout/` tree
2. Docker Compose: db (PostGIS), redis, backend, celery_worker, celery_beat, frontend, nginx
3. Django project + apps + GeoDjango settings
4. Custom User + ActivityLog models; migrations
5. Demo login API + seed command skeleton
6. React + Vite + Tailwind + Router + brand theme
7. Role-based layouts and empty dashboards
8. Health checks; `.env.example`; README bootstrap

**Verify:** containers healthy; `/api/users/demo-users/` returns 4 users; frontend loads with role switcher.

## Phase 2 — M1

1. Seed Chennai pincode/locality directory + sample boundaries
2. Location search API (pincode + Nominatim fallback)
3. Leaflet map centered on Chennai; stores layer; layer control
4. Search → zoom + purple/yellow highlight **without** analysis
5. Grid-cell selection tool
6. Integrations: Overpass, Nominatim, OSRM, Savomart stores (with demo fallback)
7. Scoring engine + Celery analysis task
8. Area Fitness Report UI + history + compare
9. Hotspot generation + map markers
10. Status polling + retry

**Verify:** Demo flow steps 1–4 of acceptance criteria.

## Phase 3 — M2

1. Scouting assignment CRUD
2. BD Executive assignment list + map
3. Mobile property form (RHF + Zod) + GPS pin + photos
4. Draft save; duplicate check
5. Auto evaluation on submit (Celery)
6. BD Manager pipeline board + status history
7. Catchment request shortcut from property

**Verify:** Assign → register → evaluate → shortlist.

## Phase 4 — M3

1. SurveyRequest with XOR constraint
2. Survey Manager dashboard
3. Catchment boundary draw + lane tasks
4. Survey Executive mobile survey form + draft
5. Review / correction loop
6. Catchment report consolidation
7. Reuse policy service + UI rationale

**Verify:** Full survey loop + reuse path.

## Phase 5 — Final Decision

1. Property comparison API + UI
2. FinalExpansionRecommendation
3. Decision pack view (PDF export as bonus)

## Phase 6 — Quality & Delivery

1. Backend unit/integration tests for critical workflows
2. Frontend smoke tests for search/selection/forms
3. Full seed script for end-to-end demo
4. Complete README + docs sync
5. Clean `docker compose down -v && up --build` verification
6. Update requirements checklist

## Scoring Weights (Initial)

| Component | Weight |
|-----------|--------|
| Residential potential | 30% |
| Commercial activity | 20% |
| Accessibility | 20% |
| Competition | 15% |
| Proximity to Savomart | 15% |

Configurable via Django settings `AREA_SCORE_WEIGHTS`.

## Risk Mitigations

| Risk | Mitigation |
|------|------------|
| Overpass rate limits | Cache in Redis; backoff; demo snapshot fallback |
| Stores API unreachable | Seeded Chennai stores; `is_demo_data` badge |
| Missing pincode polygons | Approximate center + manual/grid selection |
| Weak mobile network | localStorage draft + sync on submit |
| AI inventing numbers | Prompt + server-side fact injection only |

## Roadmap Order (Non-Negotiable)

Foundation → M1 → M2 → M3 → Final → Polish. Bonus features only after M1–M3 work.
