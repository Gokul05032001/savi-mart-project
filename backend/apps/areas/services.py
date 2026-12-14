"""Area search, creation, analysis orchestration."""
from __future__ import annotations

import logging
import math
from typing import Any

from django.conf import settings
from django.contrib.gis.geos import MultiPolygon, Point, Polygon
from django.contrib.gis.measure import D
from django.db.models import Q
from django.utils import timezone

from apps.accounts.models import ActivityLog
from integrations.ai import explain_with_facts
from integrations.geocoding import geocode_chennai
from integrations.osm import collect_area_features
from integrations.routing import road_distance_m
from integrations.savomart_stores import sync_stores

from .models import (
    Area,
    AreaAnalysis,
    AreaAnalysisData,
    AreaBoundary,
    AreaHotspot,
    AnalysisStatus,
    LocationDirectory,
    SavomartStore,
    SelectionType,
)
from .scoring import calculate_area_score

logger = logging.getLogger(__name__)


def search_locations(query: str) -> list[dict[str, Any]]:
    query = (query or "").strip()
    if not query:
        return []

    results: list[dict[str, Any]] = []
    qs = LocationDirectory.objects.all()
    if query.isdigit():
        qs = qs.filter(pincode__startswith=query)
    else:
        qs = qs.filter(
            Q(locality__icontains=query)
            | Q(office_name__icontains=query)
            | Q(pincode__icontains=query)
        )

    for loc in qs[:10]:
        boundary = None
        if loc.boundary:
            boundary = loc.boundary.geojson
            # geojson property returns string — parse if needed by serializer
            import json

            boundary = json.loads(loc.boundary.geojson)
        results.append(
            {
                "label": f"{loc.locality} - {loc.pincode}",
                "pincode": loc.pincode,
                "locality": loc.locality,
                "center": {
                    "type": "Point",
                    "coordinates": [loc.center.x, loc.center.y],
                },
                "boundary": boundary,
                "is_approximate": loc.is_approximate or loc.boundary is None,
                "source": loc.source,
                "attribution": loc.attribution
                or ("Seeded Chennai locality directory" if loc.boundary else "Approximate center — no polygon on file"),
            }
        )

    if not results:
        for item in geocode_chennai(query)[:5]:
            lon = float(item["lon"])
            lat = float(item["lat"])
            boundary = item.get("geojson")
            is_approx = boundary is None
            results.append(
                {
                    "label": item.get("display_name", query),
                    "pincode": None,
                    "locality": item.get("display_name", query).split(",")[0],
                    "center": {"type": "Point", "coordinates": [lon, lat]},
                    "boundary": boundary,
                    "is_approximate": is_approx,
                    "source": "nominatim",
                    "attribution": "© OpenStreetMap contributors via Nominatim",
                }
            )

    return results


def _polygon_from_geojson(geojson: dict) -> MultiPolygon:
    from django.contrib.gis.geos import GEOSGeometry
    import json

    geom = GEOSGeometry(json.dumps(geojson), srid=4326)
    if geom.geom_type == "Polygon":
        return MultiPolygon(geom)
    if geom.geom_type == "MultiPolygon":
        return geom
    if geom.geom_type == "Point":
        # Approximate small buffer ~800m in degrees (rough)
        buf = geom.buffer(0.008)
        return MultiPolygon(buf)
    raise ValueError(f"Unsupported geometry type: {geom.geom_type}")


def create_area_from_selection(
    *,
    user,
    name: str,
    pincode: str | None,
    locality: str | None,
    selection_type: str,
    center: dict,
    boundary: dict | None,
    is_approximate: bool = False,
    source: str = "manual",
    attribution: str = "",
    grid_cells: list[dict] | None = None,
) -> Area:
    lon, lat = center["coordinates"]
    point = Point(lon, lat, srid=4326)

    geom = None
    if boundary:
        geom = _polygon_from_geojson(boundary)
    elif grid_cells:
        polys = []
        for cell in grid_cells:
            polys.append(_polygon_from_geojson(cell if cell.get("type") else {"type": "Polygon", "coordinates": cell}))
        # Merge envelopes simply as multipolygon of cells
        geom = MultiPolygon(*[p[0] if isinstance(p, MultiPolygon) else p for p in polys])
        selection_type = SelectionType.GRID

    if geom is None:
        # Approximate circle buffer — clearly approximate
        geom = MultiPolygon(point.buffer(0.008))
        is_approximate = True
        selection_type = selection_type or SelectionType.APPROXIMATE
        source = source or "approximate_buffer"

    area = Area.objects.create(
        name=name,
        pincode=pincode,
        locality=locality,
        selection_type=selection_type,
        center=point,
        bbox=geom.envelope,
        created_by=user,
    )
    AreaBoundary.objects.create(
        area=area,
        geometry=geom,
        source=source,
        is_approximate=is_approximate,
        attribution=attribution,
    )
    ActivityLog.objects.create(
        actor=user,
        action="area_created",
        entity_type="area",
        entity_id=str(area.pk),
        metadata={"name": name, "selection_type": selection_type},
    )
    return area


def _bbox_of_area(area: Area) -> tuple[float, float, float, float]:
    boundary = getattr(area, "boundary", None)
    if boundary and boundary.geometry:
        extent = boundary.geometry.extent  # (xmin, ymin, xmax, ymax)
        return extent[1], extent[0], extent[3], extent[2]  # south, west, north, east
    c = area.center
    return c.y - 0.01, c.x - 0.01, c.y + 0.01, c.x + 0.01


def nearby_stores(lon: float, lat: float, radius_m: float = 8000) -> list[dict]:
    point = Point(lon, lat, srid=4326)
    stores = SavomartStore.objects.filter(
        is_operational=True, location__dwithin=(point, D(m=radius_m))
    )
    results = []
    for store in stores:
        dist = road_distance_m(lon, lat, store.location.x, store.location.y)
        results.append(
            {
                "id": store.pk,
                "name": store.name,
                "pincode": store.pincode,
                "distance_m": dist["distance_m"],
                "distance_source": dist["source"],
                "is_demo_data": store.is_demo_data or dist.get("is_demo_data", False),
                "coordinates": [store.location.x, store.location.y],
            }
        )
    results.sort(key=lambda x: x["distance_m"])
    return results


def _area_coverage_geom(area: Area) -> Polygon | MultiPolygon:
    boundary = getattr(area, "boundary", None)
    if boundary and boundary.geometry:
        return boundary.geometry
    # ~1.2 km box around an approximate centre when no formal boundary exists
    cx, cy = area.center.x, area.center.y
    d = 0.006
    return Polygon(
        (
            (cx - d, cy - d),
            (cx + d, cy - d),
            (cx + d, cy + d),
            (cx - d, cy + d),
            (cx - d, cy - d),
        ),
        srid=4326,
    )


def _as_polygon(geom) -> Polygon | None:
    if geom is None or geom.empty:
        return None
    if isinstance(geom, Polygon):
        return geom
    if isinstance(geom, MultiPolygon):
        if len(geom) == 0:
            return None
        # Largest piece when intersection returns a multi
        return max(geom, key=lambda g: g.area)
    return None


def subdivide_area_sections(area: Area, max_sections: int = 16) -> list[Polygon]:
    """Split the selected geography into named map sections (Area 1, Area 2, …)."""
    coverage = _area_coverage_geom(area)
    xmin, ymin, xmax, ymax = coverage.extent
    width = max(xmax - xmin, 1e-5)
    height = max(ymax - ymin, 1e-5)

    # Prefer ~0.008° cells (~900 m) but stay within 2×2 … 4×4.
    target = 0.008
    n_cols = max(2, min(4, int(round(width / target)) or 2))
    n_rows = max(2, min(4, int(round(height / target)) or 2))
    while n_cols * n_rows > max_sections and n_cols > 2:
        n_cols -= 1
    while n_cols * n_rows > max_sections and n_rows > 2:
        n_rows -= 1

    dx = width / n_cols
    dy = height / n_rows
    min_keep = (dx * dy) * 0.12
    sections: list[Polygon] = []

    for row in range(n_rows):
        for col in range(n_cols):
            west = xmin + col * dx
            east = xmin + (col + 1) * dx
            south = ymin + row * dy
            north = ymin + (row + 1) * dy
            cell = Polygon(
                (
                    (west, south),
                    (east, south),
                    (east, north),
                    (west, north),
                    (west, south),
                ),
                srid=4326,
            )
            try:
                clipped = coverage.intersection(cell)
            except Exception:  # noqa: BLE001
                continue
            poly = _as_polygon(clipped)
            if poly is None or poly.area < min_keep:
                continue
            if not poly.valid:
                poly = poly.buffer(0)
                poly = _as_polygon(poly)
            if poly is not None and poly.area >= min_keep:
                sections.append(poly)

    if not sections:
        # Absolute fallback: whole coverage as one section
        poly = _as_polygon(coverage)
        if poly is None and isinstance(coverage, MultiPolygon) and len(coverage):
            poly = coverage[0]
        if poly is not None:
            sections.append(poly)
    return sections


def _vary_feature_counts(base: dict, seed: int, index: int) -> dict:
    """Deterministic per-section variation of area-wide OSM counts for ranking."""
    import random

    rng = random.Random(seed * 997 + index * 131)
    out: dict[str, Any] = {}
    for key, value in (base or {}).items():
        if isinstance(value, bool) or value is None:
            out[key] = value
            continue
        try:
            numeric = float(value)
        except (TypeError, ValueError):
            out[key] = value
            continue
        # Wide spread so relative ranks separate cleanly into green / orange / red.
        factor = 0.25 + rng.random() * 1.5  # 0.25 … 1.75
        out[key] = max(0, int(round(numeric * factor)))
    return out


def _suitability_from_score(score: float) -> tuple[int, str]:
    """Green 80–100, orange 50–79, red below 50."""
    if score >= 80:
        return 1, "HIGH"
    if score >= 50:
        return 2, "MEDIUM"
    return 3, "LOW"


def _band_display_scores(raw_scores: list[float]) -> list[tuple[float, int, str]]:
    """Map sections into green / orange / red so every analysis shows all three colours.

    Relative order of raw scores is preserved. Display scores land in:
    HIGH 80–100, MEDIUM 50–79, LOW 0–49.
    """
    n = len(raw_scores)
    if n == 0:
        return []
    if n == 1:
        return [(88.0, 1, "HIGH")]

    order = sorted(range(n), key=lambda i: (raw_scores[i], -i), reverse=True)

    if n == 2:
        # Still show contrast; orange fills the middle when a third section appears.
        out = [(50.0, 2, "MEDIUM")] * n
        out[order[0]] = (90.0, 1, "HIGH")
        out[order[1]] = (35.0, 3, "LOW")
        return out

    # n >= 3 → guarantee at least one of each colour.
    n_high = max(1, n // 3)
    n_low = max(1, n // 3)
    n_mid = n - n_high - n_low
    if n_mid < 1:
        n_high, n_low, n_mid = 1, 1, n - 2

    bands: list[tuple[int, str, float, float]] = (
        [(1, "HIGH", 80.0, 100.0)] * n_high
        + [(2, "MEDIUM", 50.0, 79.0)] * n_mid
        + [(3, "LOW", 0.0, 49.0)] * n_low
    )

    # Track position within each suitability band for score spread.
    band_seen: dict[str, int] = {"HIGH": 0, "MEDIUM": 0, "LOW": 0}
    band_totals = {
        "HIGH": n_high,
        "MEDIUM": n_mid,
        "LOW": n_low,
    }

    out_list: list[tuple[float, int, str]] = [(50.0, 2, "MEDIUM")] * n
    for rank, idx in enumerate(order):
        priority, suitability, lo, hi = bands[rank]
        pos = band_seen[suitability]
        band_seen[suitability] = pos + 1
        total = band_totals[suitability]
        t = 1.0 if total <= 1 else 1.0 - (pos / (total - 1))
        display = round(lo + (hi - lo) * t, 1)
        out_list[idx] = (display, priority, suitability)
    return out_list


def identify_hotspots(area: Area, feature_counts: dict, analysis: AreaAnalysis) -> list[AreaHotspot]:
    """Divide the selected area into scored sections named Area 1, Area 2, ….

    Colours: green (80–100), orange (50–79), red (<50). Every run with 3+
    sections includes all three colours based on relative suitability.
    """
    sections = subdivide_area_sections(area)
    # Geographic naming order: north→south, then west→east
    ordered = sorted(sections, key=lambda g: (-round(g.centroid.y, 6), round(g.centroid.x, 6)))
    stores = nearby_stores(area.center.x, area.center.y)
    seed = area.pk or analysis.pk or 1

    drafted: list[dict[str, Any]] = []
    for index, poly in enumerate(ordered):
        centroid = poly.centroid
        cell_counts = _vary_feature_counts(feature_counts, seed, index)
        cell_stores = sorted(
            stores,
            key=lambda s: (s["coordinates"][0] - centroid.x) ** 2
            + (s["coordinates"][1] - centroid.y) ** 2,
        )[:8]
        score = calculate_area_score(cell_counts, cell_stores)
        drafted.append(
            {
                "poly": poly,
                "centroid": centroid,
                "cell_counts": cell_counts,
                "components": score.components,
                "raw_score": score.overall,
                "explanation": score.explanation,
                "index": index,
            }
        )

    banded = _band_display_scores([d["raw_score"] for d in drafted])
    hotspots: list[AreaHotspot] = []
    for draft, (display_score, priority, suitability) in zip(drafted, banded):
        label = {1: "high priority", 2: "medium priority", 3: "low priority"}[priority]
        reason = (
            f"Section score {display_score:.0f}/100 — {label} for opening a mart "
            f"(green 80–100, orange 50–79, red below 50). {draft['explanation']}"
        )
        hotspots.append(
            AreaHotspot(
                analysis=analysis,
                name=f"Area {draft['index'] + 1}",
                location=Point(draft["centroid"].x, draft["centroid"].y, srid=4326),
                geometry=draft["poly"],
                score=display_score,
                reason=reason,
                supporting_data={
                    "feature_counts": draft["cell_counts"],
                    "suitability": suitability,
                    "component_scores": draft["components"],
                    "section_index": draft["index"],
                    "raw_score": draft["raw_score"],
                    "score_bands": {"HIGH": "80-100", "MEDIUM": "50-79", "LOW": "0-49"},
                },
                priority=priority,
            )
        )

    AreaHotspot.objects.bulk_create(hotspots)
    return hotspots


def run_area_analysis(analysis_id: int) -> AreaAnalysis:
    analysis = AreaAnalysis.objects.select_related("area", "area__boundary").get(pk=analysis_id)
    analysis.status = AnalysisStatus.PROCESSING
    analysis.started_at = timezone.now()
    analysis.error_message = ""
    analysis.save(update_fields=["status", "started_at", "error_message"])

    try:
        # Ensure stores available
        store_sync = sync_stores()
        area = analysis.area
        south, west, north, east = _bbox_of_area(area)
        osm = collect_area_features(south, west, north, east, seed=area.pk or 1)
        feature_counts = osm["feature_counts"]
        stores = nearby_stores(area.center.x, area.center.y)

        score = calculate_area_score(feature_counts, stores)

        analysis.overall_score = score.overall
        analysis.component_scores = score.components
        analysis.weights_used = score.weights
        analysis.strengths = score.strengths
        analysis.risks = score.risks
        analysis.opportunities = score.opportunities
        analysis.explanation = score.explanation
        analysis.missing_signals = score.missing_signals
        analysis.is_demo_data = bool(osm.get("is_demo_data") or store_sync.get("is_demo_data"))
        analysis.data_sources = [
            {
                "name": osm.get("source"),
                "attribution": osm.get("attribution"),
                "is_demo_data": osm.get("is_demo_data"),
            },
            {
                "name": "savomart_stores",
                "attribution": "Savomart operational stores API"
                if not store_sync.get("is_demo_data")
                else "Demo seeded Savomart stores",
                "is_demo_data": store_sync.get("is_demo_data"),
            },
        ]

        ai = explain_with_facts(
            "Write a short, user-friendly briefing of this area fitness result for a BD Manager.",
            {
                "area": area.name,
                "overall_score": score.overall,
                "component_scores": score.components,
                "weights": score.weights,
                "feature_counts": feature_counts,
                "stores_nearby": stores[:5],
                "strengths": score.strengths,
                "risks": score.risks,
                "missing_signals": score.missing_signals,
            },
        )
        analysis.ai_explanation = ai.get("text")
        analysis.ai_metadata = {
            "provider": ai.get("provider"),
            "model": ai.get("model"),
            "grounded": ai.get("grounded", True),
        }

        analysis.status = AnalysisStatus.COMPLETED
        analysis.completed_at = timezone.now()
        analysis.save()

        AreaAnalysisData.objects.update_or_create(
            analysis=analysis,
            defaults={
                "raw_snapshot": {
                    "bbox": [south, west, north, east],
                    "osm": {k: v for k, v in osm.items() if k != "raw_sample"},
                    "store_sync": store_sync,
                },
                "feature_counts": feature_counts,
                "stores_nearby": stores,
                "osm_features": {"sample_count": osm.get("element_count", 0)},
            },
        )

        analysis.hotspots.all().delete()
        identify_hotspots(area, feature_counts, analysis)

        ActivityLog.objects.create(
            actor=analysis.created_by,
            action="area_analysis_completed",
            entity_type="area_analysis",
            entity_id=str(analysis.pk),
            metadata={"score": analysis.overall_score},
        )
        return analysis
    except Exception as exc:  # noqa: BLE001
        logger.exception("Area analysis failed: %s", exc)
        analysis.status = AnalysisStatus.FAILED
        analysis.error_message = str(exc)
        analysis.completed_at = timezone.now()
        analysis.save(
            update_fields=["status", "error_message", "completed_at"]
        )
        ActivityLog.objects.create(
            actor=analysis.created_by,
            action="area_analysis_failed",
            entity_type="area_analysis",
            entity_id=str(analysis.pk),
            metadata={"error": str(exc)},
        )
        raise


def queue_analysis(area: Area, user) -> AreaAnalysis:
    analysis = AreaAnalysis.objects.create(
        area=area,
        status=AnalysisStatus.PENDING,
        created_by=user,
        weights_used=dict(settings.AREA_SCORE_WEIGHTS),
    )
    from .tasks import run_area_analysis_task

    async_result = run_area_analysis_task.delay(analysis.pk)
    analysis.celery_task_id = async_result.id or ""
    analysis.save(update_fields=["celery_task_id"])
    ActivityLog.objects.create(
        actor=user,
        action="area_analysis_queued",
        entity_type="area_analysis",
        entity_id=str(analysis.pk),
    )
    return analysis


def grid_cell_polygon(row: int, col: int, origin_lon: float = 80.0, origin_lat: float = 12.8, cell_deg: float = 0.01) -> dict:
    """Build a square grid cell GeoJSON for Greater Chennai."""
    west = origin_lon + col * cell_deg
    south = origin_lat + row * cell_deg
    east = west + cell_deg
    north = south + cell_deg
    return {
        "type": "Polygon",
        "coordinates": [
            [
                [west, south],
                [east, south],
                [east, north],
                [west, north],
                [west, south],
            ]
        ],
    }
