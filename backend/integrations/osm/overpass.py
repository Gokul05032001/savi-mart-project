"""Overpass API client for OSM features within a bounding box."""
from __future__ import annotations

import logging
from typing import Any

from django.conf import settings

from integrations.http_utils import cached_json, request_with_retry

logger = logging.getLogger(__name__)


def _bbox_str(south: float, west: float, north: float, east: float) -> str:
    return f"{south},{west},{north},{east}"


def build_query(south: float, west: float, north: float, east: float) -> str:
    bbox = _bbox_str(south, west, north, east)
    return f"""
    [out:json][timeout:60];
    (
      way["building"="residential"]({bbox});
      way["building"="apartments"]({bbox});
      way["building"="house"]({bbox});
      way["building"="commercial"]({bbox});
      way["building"="retail"]({bbox});
      node["shop"="supermarket"]({bbox});
      node["shop"="convenience"]({bbox});
      node["shop"="greengrocer"]({bbox});
      node["shop"="grocery"]({bbox});
      node["shop"="bakery"]({bbox});
      node["amenity"="pharmacy"]({bbox});
      node["amenity"="school"]({bbox});
      node["amenity"="hospital"]({bbox});
      node["amenity"="clinic"]({bbox});
      node["office"]({bbox});
      node["highway"="bus_stop"]({bbox});
      node["railway"="station"]({bbox});
      node["public_transport"]({bbox});
      way["highway"]({bbox});
      node["shop"]({bbox});
    );
    out center tags;
    """


def _count_features(elements: list[dict]) -> dict[str, int]:
    residential = 0
    apartments = 0
    commercial = 0
    grocery = 0
    pharmacies = 0
    schools = 0
    hospitals = 0
    offices = 0
    transit = 0
    roads = 0
    shops = 0

    grocery_shops = {"supermarket", "convenience", "greengrocer", "grocery"}

    for el in elements:
        tags = el.get("tags") or {}
        building = tags.get("building")
        shop = tags.get("shop")
        amenity = tags.get("amenity")
        highway = tags.get("highway")

        if building in ("residential", "house"):
            residential += 1
        elif building == "apartments":
            apartments += 1
        elif building in ("commercial", "retail"):
            commercial += 1

        if shop:
            shops += 1
            if shop in grocery_shops:
                grocery += 1

        if amenity == "pharmacy":
            pharmacies += 1
        if amenity == "school":
            schools += 1
        if amenity in ("hospital", "clinic"):
            hospitals += 1
        if "office" in tags:
            offices += 1
        if highway == "bus_stop" or tags.get("railway") == "station" or "public_transport" in tags:
            transit += 1
        if highway and el.get("type") == "way":
            roads += 1

    return {
        "residential_buildings": residential,
        "apartments": apartments,
        "commercial_shops": commercial + shops,
        "grocery_competitors": grocery,
        "pharmacies": pharmacies,
        "schools": schools,
        "hospitals": hospitals,
        "offices": offices,
        "public_transport": transit,
        "roads": roads,
    }


def fetch_overpass(south: float, west: float, north: float, east: float) -> dict[str, Any]:
    query = build_query(south, west, north, east)

    def _fetch():
        resp = request_with_retry(
            "POST",
            settings.OVERPASS_URL,
            data={"data": query},
            headers={"User-Agent": settings.GEO_USER_AGENT},
            timeout=90.0,
            retries=2,
        )
        return resp.json()

    try:
        data = cached_json(
            "overpass",
            _fetch,
            {"s": south, "w": west, "n": north, "e": east},
        )
        elements = data.get("elements") or []
        counts = _count_features(elements)
        return {
            "ok": True,
            "feature_counts": counts,
            "element_count": len(elements),
            "source": "overpass",
            "attribution": "© OpenStreetMap contributors",
            "is_demo_data": False,
            "raw_sample": elements[:50],
        }
    except Exception as exc:  # noqa: BLE001
        logger.exception("Overpass fetch failed: %s", exc)
        return {
            "ok": False,
            "error": str(exc),
            "feature_counts": {},
            "element_count": 0,
            "source": "overpass",
            "attribution": "© OpenStreetMap contributors",
            "is_demo_data": False,
        }


def demo_feature_counts(seed: int = 1) -> dict[str, Any]:
    """Clearly labelled demo OSM-like counts when Overpass is unavailable."""
    base = 10 + (seed % 7) * 5
    return {
        "ok": True,
        "feature_counts": {
            "residential_buildings": 80 + base,
            "apartments": 12 + seed % 5,
            "commercial_shops": 35 + base // 2,
            "grocery_competitors": 2 + seed % 4,
            "pharmacies": 3,
            "schools": 4,
            "hospitals": 1,
            "offices": 8,
            "public_transport": 6,
            "roads": 40 + base,
        },
        "element_count": 0,
        "source": "demo_seed",
        "attribution": "Demo data — Overpass unavailable",
        "is_demo_data": True,
        "raw_sample": [],
    }


def collect_area_features(south: float, west: float, north: float, east: float, seed: int = 1) -> dict:
    result = fetch_overpass(south, west, north, east)
    if not result.get("ok") or not result.get("feature_counts"):
        demo = demo_feature_counts(seed)
        demo["fallback_error"] = result.get("error")
        return demo
    return result
