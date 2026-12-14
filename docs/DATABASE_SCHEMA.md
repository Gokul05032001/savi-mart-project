# Savomart SiteScout — Database Schema

PostgreSQL 16 + PostGIS. All geometry in **EPSG:4326**. Timestamps are timezone-aware UTC.

## Entity Relationship (Logical)

```
User
  │
  ├── Area ◄──── AreaBoundary (1:1 geometry)
  │     ├── AreaAnalysis (many) ── AreaAnalysisData (1:1 raw snapshot)
  │     │         └── AreaHotspot (many)
  │     └── ScoutingAssignment (many) ──► User (BD Executive)
  │
  ├── SavomartStore (points)
  │
  ├── Property ── PropertyPhoto
  │     ├── PropertyEvaluation
  │     ├── PropertyStatusHistory
  │     └── ScoutingAssignment (optional FK)
  │
  ├── SurveyRequest (exactly one of: Area XOR Property)
  │     ├── CatchmentBoundary
  │     ├── SurveyTask ── SurveyResponse ── SurveyPhoto
  │     └── CatchmentReport
  │
  ├── FinalExpansionRecommendation ──► Property
  └── ActivityLog
```

## Models

### 1. User (`accounts.User`)

Extends Django AbstractUser.

| Field | Type | Notes |
|-------|------|-------|
| email | EmailField unique | Primary login identity |
| role | CharField | `BD_MANAGER` / `BD_EXECUTIVE` / `SURVEY_MANAGER` / `SURVEY_EXECUTIVE` |
| display_name | CharField | |
| is_demo | BooleanField | Seeded demo accounts |

### 2. Area (`areas.Area`)

| Field | Type | Notes |
|-------|------|-------|
| name | CharField | Locality or selection label |
| pincode | CharField null | |
| locality | CharField null | |
| selection_type | CharField | `PINCODE` / `LOCALITY` / `GRID` / `MANUAL` / `APPROXIMATE` |
| center | PointField | |
| bbox | PolygonField null | Envelope |
| created_by | FK User | |
| created_at / updated_at | DateTime | |

### 3. AreaBoundary (`areas.AreaBoundary`)

| Field | Type | Notes |
|-------|------|-------|
| area | OneToOne Area | |
| geometry | MultiPolygonField / PolygonField | GIST index |
| source | CharField | `pincode_geojson` / `grid` / `manual` / `nominatim` / `approximate` |
| is_approximate | BooleanField | True when no real polygon |
| attribution | TextField | |

### 4. AreaAnalysis (`areas.AreaAnalysis`)

| Field | Type | Notes |
|-------|------|-------|
| area | FK Area | |
| status | CharField | `PENDING` / `PROCESSING` / `COMPLETED` / `FAILED` |
| overall_score | FloatField null | 0–100 |
| component_scores | JSONField | `{residential, commercial, accessibility, competition, proximity}` |
| weights_used | JSONField | Snapshot of weights |
| strengths / risks / opportunities | JSONField | lists |
| explanation | TextField | Deterministic + optional AI summary |
| ai_explanation | TextField null | |
| ai_metadata | JSONField | provider/model |
| missing_signals | JSONField | |
| data_sources | JSONField | |
| is_demo_data | BooleanField | |
| error_message | TextField | |
| celery_task_id | CharField | |
| started_at / completed_at / created_at | DateTime | |
| created_by | FK User | |

### 5. AreaAnalysisData (`areas.AreaAnalysisData`)

| Field | Type | Notes |
|-------|------|-------|
| analysis | OneToOne AreaAnalysis | |
| raw_snapshot | JSONField | Immutable inputs |
| feature_counts | JSONField | buildings, shops, etc. |
| stores_nearby | JSONField | |
| osm_features | JSONField | condensed |

### 6. AreaHotspot (`areas.AreaHotspot`)

| Field | Type | Notes |
|-------|------|-------|
| analysis | FK AreaAnalysis | |
| name | CharField | |
| location | PointField | |
| reason | TextField | |
| supporting_data | JSONField | |
| priority | PositiveSmallInteger | 1=highest |

### 7. SavomartStore (`areas.SavomartStore`)

| Field | Type | Notes |
|-------|------|-------|
| external_id | CharField unique null | From API |
| name | CharField | |
| address | TextField | |
| pincode | CharField | |
| location | PointField | GIST |
| is_operational | BooleanField | |
| is_demo_data | BooleanField | |
| raw_payload | JSONField | |
| synced_at | DateTime | |

### 8. ScoutingAssignment (`scouting.ScoutingAssignment`)

| Field | Type | Notes |
|-------|------|-------|
| area | FK Area | |
| area_analysis | FK AreaAnalysis null | |
| hotspot | FK AreaHotspot null | |
| assigned_to | FK User | BD Executive |
| assigned_by | FK User | BD Manager |
| priority | CharField | `LOW` / `MEDIUM` / `HIGH` / `URGENT` |
| instructions | TextField | |
| due_date | DateField null | |
| status | CharField | `PENDING` / `IN_PROGRESS` / `COMPLETED` / `CANCELLED` |
| created_at / updated_at | DateTime | |

### 9. Property (`properties.Property`)

| Field | Type | Notes |
|-------|------|-------|
| reference_name | CharField | |
| address | TextField | |
| locality | CharField | |
| pincode | CharField | |
| location | PointField | GIST |
| monthly_rent | DecimalField null | Label mock if seeded |
| building_area_sqft | DecimalField | |
| frontage_ft | DecimalField null | |
| floor | CharField | |
| road_width_ft | DecimalField null | |
| road_accessibility | CharField | |
| parking_available | BooleanField | |
| property_type | CharField | |
| occupancy_status | CharField | `VACANT` / `OCCUPIED` |
| owner_contact | CharField null | |
| comments | TextField | |
| status | CharField | pipeline status |
| is_draft | BooleanField | |
| rent_is_mock | BooleanField | |
| scouting_assignment | FK null | |
| created_by | FK User | |
| created_at / updated_at | DateTime | |

**Pipeline statuses:** `DRAFT`, `SUBMITTED`, `UNDER_REVIEW`, `MORE_INFO_REQUIRED`, `SHORTLISTED`, `CATCHMENT_STUDY_REQUESTED`, `CATCHMENT_STUDY_COMPLETED`, `APPROVED`, `ON_HOLD`, `REJECTED`, `RECOMMENDED_FOR_EXPANSION`

### 10. PropertyPhoto (`properties.PropertyPhoto`)

| Field | Type | Notes |
|-------|------|-------|
| property | FK Property | |
| image | ImageField | media volume |
| caption | CharField | |
| uploaded_at | DateTime | |

### 11. PropertyEvaluation (`properties.PropertyEvaluation`)

| Field | Type | Notes |
|-------|------|-------|
| property | FK Property | |
| score | FloatField | |
| component_scores | JSONField | |
| strengths / risks / opportunities | JSONField | |
| nearby_competition | JSONField | |
| catchment_indicators | JSONField | |
| distance_to_stores | JSONField | |
| recommendation | CharField | |
| explanation | TextField | |
| ai_summary | TextField null | |
| raw_snapshot | JSONField | |
| data_sources | JSONField | |
| is_demo_data | BooleanField | |
| created_at | DateTime | |

### 12. PropertyStatusHistory (`properties.PropertyStatusHistory`)

| Field | Type | Notes |
|-------|------|-------|
| property | FK | |
| previous_status | CharField | |
| new_status | CharField | |
| changed_by | FK User | |
| reason | TextField | |
| created_at | DateTime | |

### 13. SurveyRequest (`catchments.SurveyRequest`)

| Field | Type | Notes |
|-------|------|-------|
| area | FK Area null | Exactly one of area/property |
| property | FK Property null | CheckConstraint |
| purpose | TextField | |
| priority | CharField | |
| instructions | TextField | |
| status | CharField | `PENDING` / `PLANNING` / `IN_PROGRESS` / `COMPLETED` / `CANCELLED` / `REUSED` |
| reuse_of | FK CatchmentReport null | When reusing |
| reuse_rationale | TextField | |
| requested_by | FK User | |
| created_at / updated_at | DateTime | |

**Constraint:** `exactly_one_target` — `(area IS NOT NULL) XOR (property IS NOT NULL)`

### 14. CatchmentBoundary (`catchments.CatchmentBoundary`)

| Field | Type | Notes |
|-------|------|-------|
| survey_request | OneToOne SurveyRequest | |
| geometry | PolygonField / MultiPolygonField | |
| defined_by | FK User | |
| created_at | DateTime | |

### 15. SurveyTask (`surveys.SurveyTask`)

| Field | Type | Notes |
|-------|------|-------|
| survey_request | FK | |
| lane_name | CharField | |
| lane_geometry | PolygonField / LineStringField null | |
| assigned_to | FK User null | Survey Executive |
| assigned_by | FK User | |
| priority | CharField | |
| due_date | DateField null | |
| instructions | TextField | |
| status | CharField | see below |
| created_at / updated_at | DateTime | |

**Statuses:** `PENDING`, `ASSIGNED`, `IN_PROGRESS`, `SUBMITTED`, `UNDER_REVIEW`, `CORRECTION_REQUIRED`, `APPROVED`, `REJECTED`

### 16. SurveyResponse (`surveys.SurveyResponse`)

| Field | Type | Notes |
|-------|------|-------|
| task | OneToOne SurveyTask | |
| gps_location | PointField null | |
| survey_date | DateField | |
| road_type / road_width / road_condition / accessibility | fields | |
| houses_count / apartment_buildings / estimated_households | Integer | |
| grocery_shops / supermarkets / vegetable_shops / pharmacies / other_shops / vacant_commercial | Integer | |
| foot_traffic / vehicle_traffic / parking / public_transport / pedestrian_access | CharField or Integer | |
| notes | TextField | |
| is_draft | BooleanField | |
| review_comment | TextField | |
| reviewed_by | FK User null | |
| reviewed_at | DateTime null | |
| local_draft_key | CharField null | Offline sync id |
| created_at / updated_at / submitted_at | DateTime | |

### 17. SurveyPhoto (`surveys.SurveyPhoto`)

| Field | Type | Notes |
|-------|------|-------|
| response | FK SurveyResponse | |
| image | ImageField | |
| category | CharField | `ROAD` / `BUILDING` / `SHOP` / `TRAFFIC` / `OTHER` |
| caption | CharField | |

### 18. CatchmentReport (`catchments.CatchmentReport`)

| Field | Type | Notes |
|-------|------|-------|
| survey_request | OneToOne | |
| totals | JSONField | houses, apartments, households, shops, etc. |
| traffic_indicators | JSONField | |
| opportunities / risks | JSONField | |
| coverage | JSONField | lanes approved / total |
| data_quality | JSONField | |
| survey_date_range | JSONField | |
| explanation | TextField | |
| ai_summary | TextField null | |
| raw_snapshot | JSONField | |
| created_at | DateTime | |
| generated_by | FK User null | |

### 19. FinalExpansionRecommendation (`reports.FinalExpansionRecommendation`)

| Field | Type | Notes |
|-------|------|-------|
| property | FK Property | |
| area_analysis | FK AreaAnalysis null | |
| property_evaluation | FK PropertyEvaluation null | |
| catchment_report | FK CatchmentReport null | |
| strengths / risks | JSONField | |
| reason | TextField | |
| supporting_evidence | JSONField | |
| cost_details | JSONField | rent etc. |
| decided_by | FK User | |
| status | CharField | `RECOMMENDED_FOR_EXPANSION` |
| created_at | DateTime | |

### 20. ActivityLog (`accounts.ActivityLog`)

| Field | Type | Notes |
|-------|------|-------|
| actor | FK User null | |
| action | CharField | |
| entity_type | CharField | |
| entity_id | CharField | |
| metadata | JSONField | |
| created_at | DateTime | |

## Indexes & Constraints

- GIST on all geometry/point fields used in spatial queries
- Unique `(external_id)` on SavomartStore where not null
- CheckConstraint on SurveyRequest for XOR target
- Indexes on status fields for pipeline dashboards
- Index on Property `(location)` for duplicate proximity queries

## Duplicate Property Detection

When submitting a property, query existing non-draft properties within ~50m (configurable) with similar name/address; return soft warning / block based on policy setting.

## Catchment Reuse Policy (Config)

| Parameter | Default | Meaning |
|-----------|---------|---------|
| `CATCHMENT_REUSE_MAX_AGE_DAYS` | 90 | Freshness window |
| `CATCHMENT_REUSE_MIN_OVERLAP` | 0.6 | Spatial overlap ratio |
| `CATCHMENT_REUSE_MIN_COMPLETENESS` | 0.8 | Required categories filled |

Reuse decisions stored on `SurveyRequest.reuse_of` + `reuse_rationale`.
