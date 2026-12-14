from __future__ import annotations

import logging
import math

from django.conf import settings

from integrations.http_utils import cached_json, request_with_retry

logger = logging.getLogger(__name__)


def haversine_m(lon1: float, lat1: float, lon2: float, lat2: float) -> float:
    r = 6371000.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))


def road_distance_m(lon1: float, lat1: float, lon2: float, lat2: float) -> dict:
    """Return road distance via OSRM, falling back to haversine * 1.3."""

    def _fetch():
        url = (
            f"{settings.OSRM_URL.rstrip('/')}/route/v1/driving/"
            f"{lon1},{lat1};{lon2},{lat2}"
        )
        resp = request_with_retry(
            "GET",
            url,
            params={"overview": "false"},
            headers={"User-Agent": settings.GEO_USER_AGENT},
            timeout=15.0,
            retries=2,
        )
        return resp.json()

    try:
        data = cached_json("osrm", _fetch, [lon1, lat1, lon2, lat2])
        routes = data.get("routes") or []
        if routes:
            return {
                "distance_m": routes[0]["distance"],
                "duration_s": routes[0].get("duration"),
                "source": "osrm",
                "is_demo_data": False,
            }
    except Exception as exc:  # noqa: BLE001
        logger.warning("OSRM failed: %s", exc)

    approx = haversine_m(lon1, lat1, lon2, lat2) * 1.3
    return {
        "distance_m": approx,
        "duration_s": None,
        "source": "haversine_fallback",
        "is_demo_data": True,
    }
