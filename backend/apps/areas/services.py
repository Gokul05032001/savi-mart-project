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


def identify_hotspots(area: Area, feature_counts: dict, analysis: AreaAnalysis) -> list[AreaHotspot]:
    """Simple hotspot placement: center and offset points with reasons from signals."""
    hotspots = []
    cx, cy = area.center.x, area.center.y
    candidates = [
        (cx, cy, "Core locality centre", 1),
        (cx + 0.004, cy + 0.003, "North-east pocket", 2),
        (cx - 0.004, cy + 0.002, "North-west pocket", 3),
    ]
    reasons_base = []
    if (feature_counts.get("residential_buildings") or 0) >= 50:
        reasons_base.append("residential density signal")
    if (feature_counts.get("commercial_shops") or 0) >= 20:
        reasons_base.append("commercial activity")
    if (feature_counts.get("grocery_competitors") or 0) <= 4:
        reasons_base.append("moderate grocery competition")
    if not reasons_base:
        reasons_base.append("central accessibility within selected boundary")

    for i, (lon, lat, label, priority) in enumerate(candidates):
        # Keep hotspots inside bbox if possible
        reason = f"Recommended for scouting based on {', '.join(reasons_base)}."
        hotspots.append(
            AreaHotspot(
                analysis=analysis,
                name=f"{area.name} — {label}",
                location=Point(lon, lat, srid=4326),
                reason=reason,
                supporting_data={"feature_counts": feature_counts, "offset_index": i},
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
            "Explain this area fitness result for a BD Manager.",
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
