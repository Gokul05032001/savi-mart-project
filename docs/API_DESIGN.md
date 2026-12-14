# Savomart SiteScout — API Design

Base URL (dev): `http://localhost:8000/api/`  
Base URL (Docker demo via Nginx): `http://localhost/api/`

All responses are JSON. Geospatial payloads use GeoJSON.  
Pagination: DRF page number pagination (`?page=&page_size=`).  
Filtering / search / ordering via `django-filter` where noted.

## Authentication (Demo)

- `GET /api/users/demo-users/` — list demo accounts
- `POST /api/users/demo-login/` — `{ "email": "bdmanager@savomart.demo" }` → sets session / returns user + token
- `GET /api/users/me/` — current user
- Optional header: `X-Demo-User-Id: <uuid>` for SPA role switcher

Role permissions enforced via DRF permission classes.

---

## Accounts

| Method | Path | Roles | Description |
|--------|------|-------|-------------|
| GET | `/api/users/` | Manager roles | List users (filter by role) |
| GET | `/api/users/demo-users/` | Public | Demo accounts |
| POST | `/api/users/demo-login/` | Public | Demo login |
| GET | `/api/users/me/` | Authenticated | Current user |

---

## Areas

| Method | Path | Roles | Description |
|--------|------|-------|-------------|
| GET | `/api/areas/search/?q=` | BD Manager | Pincode / locality search. Returns matches with optional boundary GeoJSON. **Does not start analysis.** |
| GET | `/api/areas/` | BD Manager | List saved areas |
| POST | `/api/areas/` | BD Manager | Create area from search selection, grid cells, or drawn polygon |
| GET | `/api/areas/{id}/` | BD Manager | Area detail + boundary |
| POST | `/api/areas/analyze/` | BD Manager | `{ area_id }` → create PENDING analysis, queue Celery |
| GET | `/api/areas/analyses/` | BD Manager | List analyses (filter, order) |
| GET | `/api/areas/analyses/{id}/` | BD Manager | Full report + hotspots + snapshot metadata |
| GET | `/api/areas/analyses/{id}/status/` | BD Manager | Lightweight status poll |
| POST | `/api/areas/analyses/{id}/retry/` | BD Manager | Re-queue failed analysis |
| POST | `/api/areas/compare/` | BD Manager | `{ analysis_ids: [] }` side-by-side scores |
| GET | `/api/areas/hotspots/?analysis_id=` | BD Manager | Hotspots for an analysis |
| GET | `/api/stores/` | BD Manager | Savomart stores (GeoJSON features) |

### Search response shape

```json
{
  "results": [
    {
      "label": "Velachery - 600042",
      "pincode": "600042",
      "locality": "Velachery",
      "center": {"type": "Point", "coordinates": [80.2209, 12.9750]},
      "boundary": {"type": "Polygon", "coordinates": [...]},
      "is_approximate": false,
      "source": "pincode_geojson",
      "attribution": "..."
    }
  ]
}
```

If polygon unavailable: `boundary: null`, `is_approximate: true`, center from directory/Nominatim.

---

## Scouting

| Method | Path | Roles | Description |
|--------|------|-------|-------------|
| POST | `/api/scouting/assignments/` | BD Manager | Create assignment |
| GET | `/api/scouting/assignments/` | BD Manager | All assignments |
| GET | `/api/scouting/my-assignments/` | BD Executive | Assigned to me |
| GET | `/api/scouting/assignments/{id}/` | Both | Detail |
| PATCH | `/api/scouting/assignments/{id}/` | Both | Update status / notes |

---

## Properties

| Method | Path | Roles | Description |
|--------|------|-------|-------------|
| POST | `/api/properties/` | BD Executive | Create draft or submit |
| GET | `/api/properties/` | Manager / own exec | List / filter by status |
| GET | `/api/properties/{id}/` | Relevant roles | Detail + photos + latest evaluation |
| PATCH | `/api/properties/{id}/` | BD Executive (own draft) | Update draft |
| POST | `/api/properties/{id}/submit/` | BD Executive | Submit → queue evaluation |
| POST | `/api/properties/{id}/photos/` | BD Executive | Multipart upload |
| POST | `/api/properties/{id}/evaluate/` | BD Manager / system | Force re-evaluate |
| POST | `/api/properties/{id}/status/` | BD Manager | `{ status, reason }` + history |
| GET | `/api/properties/{id}/history/` | BD Manager | Status history |
| POST | `/api/properties/{id}/catchment-request/` | BD Manager | Shortcut create SurveyRequest |
| GET | `/api/properties/compare/?ids=` | BD Manager | Comparison payload |
| POST | `/api/properties/check-duplicate/` | BD Executive | Proximity + details check |

---

## Catchments

| Method | Path | Roles | Description |
|--------|------|-------|-------------|
| POST | `/api/catchments/requests/` | BD Manager | `{ area_id XOR property_id, ... }` |
| GET | `/api/catchments/requests/` | Survey Mgr / BD Mgr | List |
| GET | `/api/catchments/requests/{id}/` | Survey Mgr / BD Mgr | Detail + reuse suggestion |
| POST | `/api/catchments/requests/{id}/boundary/` | Survey Manager | Set catchment GeoJSON |
| POST | `/api/catchments/requests/{id}/reuse/` | Survey Manager | Accept reuse of existing report |
| POST | `/api/catchments/requests/{id}/generate-report/` | Survey Manager | Consolidate approved lanes |

---

## Surveys

| Method | Path | Roles | Description |
|--------|------|-------|-------------|
| POST | `/api/surveys/tasks/` | Survey Manager | Create lane task |
| GET | `/api/surveys/tasks/` | Survey Manager | Filter by request/status |
| GET | `/api/surveys/my-tasks/` | Survey Executive | My assignments |
| PATCH | `/api/surveys/tasks/{id}/` | Survey Manager | Reassign / priority |
| POST | `/api/surveys/responses/` | Survey Executive | Create/update draft |
| PATCH | `/api/surveys/responses/{id}/` | Survey Executive | Save draft fields |
| POST | `/api/surveys/responses/{id}/photos/` | Survey Executive | Upload |
| POST | `/api/surveys/responses/{id}/submit/` | Survey Executive | Submit for review |
| POST | `/api/surveys/responses/{id}/review/` | Survey Manager | `{ decision, comment }` approve / correction / reject |

---

## Reports

| Method | Path | Roles | Description |
|--------|------|-------|-------------|
| GET | `/api/reports/catchments/{id}/` | BD Mgr / Survey Mgr | Catchment report |
| GET | `/api/reports/properties/{id}/decision/` | BD Manager | Decision pack data |
| POST | `/api/reports/properties/{id}/recommend/` | BD Manager | Final expansion recommendation |
| GET | `/api/reports/recommendations/` | BD Manager | List recommendations |

---

## AI (supporting)

| Method | Path | Roles | Description |
|--------|------|-------|-------------|
| POST | `/api/ai/explain/` | BD Manager | `{ type, entity_id }` grounded explanation |
| POST | `/api/ai/chat/` | BD Manager | Bonus conversational analyst |

Rules: backend injects calculated facts only; model cannot invent metrics.

---

## Activity

| Method | Path | Roles | Description |
|--------|------|-------|-------------|
| GET | `/api/activity/` | Authenticated | Recent activity feed |

---

## Error Format

```json
{
  "detail": "Human readable message",
  "code": "validation_error",
  "errors": {"field": ["message"]}
}
```

HTTP codes: 400 validation, 403 permission, 404 not found, 409 conflict (duplicates), 502/503 external upstream (with graceful fallbacks where applicable).

---

## API Docs

- DRF browsable API in development
- OpenAPI via `drf-spectacular` at `/api/schema/` and `/api/docs/`
