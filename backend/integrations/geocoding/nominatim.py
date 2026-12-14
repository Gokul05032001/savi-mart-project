from __future__ import annotations

import logging
from typing import Any

from django.conf import settings

from integrations.http_utils import cached_json, request_with_retry

logger = logging.getLogger(__name__)


def geocode_chennai(query: str) -> list[dict[str, Any]]:
    """Search Nominatim limited to Chennai bbox."""
    west, south, east, north = settings.CHENNAI_BBOX

    def _fetch():
        resp = request_with_retry(
            "GET",
            f"{settings.NOMINATIM_URL.rstrip('/')}/search",
            params={
                "q": f"{query}, Chennai, Tamil Nadu, India",
                "format": "json",
                "limit": 5,
                "polygon_geojson": 1,
                "viewbox": f"{west},{north},{east},{south}",
                "bounded": 1,
            },
            headers={"User-Agent": settings.GEO_USER_AGENT},
            timeout=20.0,
            retries=2,
        )
        return resp.json()

    try:
        results = cached_json("nominatim_search", _fetch, query.lower().strip())
        return results if isinstance(results, list) else []
    except Exception as exc:  # noqa: BLE001
        logger.warning("Nominatim search failed: %s", exc)
        return []


def reverse_geocode(lon: float, lat: float) -> dict[str, Any] | None:
    def _fetch():
        resp = request_with_retry(
            "GET",
            f"{settings.NOMINATIM_URL.rstrip('/')}/reverse",
            params={"lon": lon, "lat": lat, "format": "json"},
            headers={"User-Agent": settings.GEO_USER_AGENT},
            timeout=20.0,
            retries=2,
        )
        return resp.json()

    try:
        return cached_json("nominatim_reverse", _fetch, {"lon": lon, "lat": lat})
    except Exception as exc:  # noqa: BLE001
        logger.warning("Nominatim reverse failed: %s", exc)
        return None
