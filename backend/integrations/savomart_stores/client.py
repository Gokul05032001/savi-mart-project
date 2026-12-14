"""Savomart operational stores API + demo fallback."""
from __future__ import annotations

import logging
from typing import Any

from django.conf import settings
from django.contrib.gis.geos import Point
from django.utils import timezone

from integrations.http_utils import request_with_retry

logger = logging.getLogger(__name__)

# Clearly labelled demo Chennai store locations (approx) used when API is unreachable.
DEMO_STORES = [
    {"external_id": "demo-adyar", "name": "Savomart Adyar (Demo)", "address": "Adyar, Chennai", "pincode": "600020", "lon": 80.2570, "lat": 13.0012},
    {"external_id": "demo-velachery", "name": "Savomart Velachery (Demo)", "address": "Velachery, Chennai", "pincode": "600042", "lon": 80.2205, "lat": 12.9756},
    {"external_id": "demo-anna-nagar", "name": "Savomart Anna Nagar (Demo)", "address": "Anna Nagar, Chennai", "pincode": "600040", "lon": 80.2100, "lat": 13.0850},
    {"external_id": "demo-tambaram", "name": "Savomart Tambaram (Demo)", "address": "Tambaram, Chennai", "pincode": "600045", "lon": 80.1270, "lat": 12.9249},
    {"external_id": "demo-porur", "name": "Savomart Porur (Demo)", "address": "Porur, Chennai", "pincode": "600116", "lon": 80.1560, "lat": 13.0380},
    {"external_id": "demo-t-nagar", "name": "Savomart T. Nagar (Demo)", "address": "T. Nagar, Chennai", "pincode": "600017", "lon": 80.2330, "lat": 13.0418},
    {"external_id": "demo-perambur", "name": "Savomart Perambur (Demo)", "address": "Perambur, Chennai", "pincode": "600011", "lon": 80.2440, "lat": 13.1140},
    {"external_id": "demo-omr", "name": "Savomart OMR Sholinganallur (Demo)", "address": "Sholinganallur, Chennai", "pincode": "600119", "lon": 80.2270, "lat": 12.9000},
]


def _extract_coords(item: dict, _depth: int = 0) -> tuple[float, float] | None:
    if not isinstance(item, dict) or _depth > 5:
        return None
    for lon_k, lat_k in (
        ("longitude", "latitude"),
        ("lon", "lat"),
        ("lng", "lat"),
        ("long", "lat"),
    ):
        if lon_k in item and lat_k in item:
            try:
                return float(item[lon_k]), float(item[lat_k])
            except (TypeError, ValueError):
                return None
    loc = item.get("location") or item.get("geo")
    if isinstance(loc, dict) and loc and loc is not item:
        return _extract_coords(loc, _depth + 1)
    return None


def fetch_live_stores() -> list[dict[str, Any]]:
    headers = {
        "X-cron-token": settings.SAVOMART_STORES_TOKEN,
        "User-Agent": settings.GEO_USER_AGENT,
    }
    resp = request_with_retry(
        "GET",
        settings.SAVOMART_STORES_API_URL,
        headers=headers,
        timeout=30.0,
        retries=2,
    )
    payload = resp.json()
    if isinstance(payload, dict):
        for key in ("data", "results", "stores", "items"):
            if key in payload and isinstance(payload[key], list):
                return payload[key]
        return [payload]
    if isinstance(payload, list):
        return payload
    return []


def sync_stores() -> dict[str, Any]:
    from apps.areas.models import SavomartStore

    used_demo = False
    items: list[dict] = []
    try:
        items = fetch_live_stores()
        if not items:
            raise RuntimeError("Empty store list from API")
    except Exception as exc:  # noqa: BLE001
        logger.warning("Savomart stores API unavailable: %s", exc)
        if not settings.SAVOMART_STORES_USE_DEMO_FALLBACK:
            raise
        used_demo = True
        items = DEMO_STORES

    upserted = 0
    for item in items:
        if used_demo:
            lon, lat = item["lon"], item["lat"]
            external_id = item["external_id"]
            name = item["name"]
            address = item.get("address", "")
            pincode = item.get("pincode", "")
        else:
            coords = _extract_coords(item)
            if not coords:
                continue
            lon, lat = coords
            external_id = str(
                item.get("id")
                or item.get("store_id")
                or item.get("code")
                or f"{lon},{lat}"
            )
            name = item.get("name") or item.get("store_name") or f"Store {external_id}"
            address = item.get("address") or item.get("full_address") or ""
            pincode = str(item.get("pincode") or item.get("pin_code") or "")

        SavomartStore.objects.update_or_create(
            external_id=external_id,
            defaults={
                "name": name,
                "address": address,
                "pincode": pincode,
                "location": Point(lon, lat, srid=4326),
                "is_operational": True,
                "is_demo_data": used_demo,
                "raw_payload": item,
                "synced_at": timezone.now(),
            },
        )
        upserted += 1

    return {"upserted": upserted, "is_demo_data": used_demo}
