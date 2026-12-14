"""Shared HTTP helpers with timeout, retry and caching."""
from __future__ import annotations

import hashlib
import json
import logging
import time
from typing import Any

import requests
from django.conf import settings
from django.core.cache import cache

logger = logging.getLogger(__name__)


def _cache_key(prefix: str, payload: Any) -> str:
    raw = json.dumps(payload, sort_keys=True, default=str)
    digest = hashlib.sha256(raw.encode()).hexdigest()[:32]
    return f"geo:{prefix}:{digest}"


def request_with_retry(
    method: str,
    url: str,
    *,
    params: dict | None = None,
    data: Any = None,
    headers: dict | None = None,
    timeout: float = 30.0,
    retries: int = 3,
    backoff: float = 1.5,
    cache_prefix: str | None = None,
    cache_ttl: int | None = None,
) -> requests.Response:
    cache_ttl = cache_ttl if cache_ttl is not None else settings.GEO_CACHE_TTL_SECONDS
    if cache_prefix:
        key = _cache_key(cache_prefix, {"url": url, "params": params, "data": str(data)[:2000]})
        cached = cache.get(key)
        if cached is not None:
            # Reconstruct a minimal response-like object via SimpleNamespace if needed —
            # callers that need JSON should use cached_json instead.
            pass

    last_exc: Exception | None = None
    for attempt in range(retries):
        try:
            resp = requests.request(
                method,
                url,
                params=params,
                data=data,
                headers=headers,
                timeout=timeout,
            )
            if resp.status_code in (429, 502, 503, 504) and attempt < retries - 1:
                time.sleep(backoff * (attempt + 1))
                continue
            resp.raise_for_status()
            return resp
        except Exception as exc:  # noqa: BLE001
            last_exc = exc
            logger.warning("HTTP %s %s failed attempt %s: %s", method, url, attempt + 1, exc)
            time.sleep(backoff * (attempt + 1))
    raise RuntimeError(f"Request failed after {retries} attempts: {last_exc}")


def cached_json(
    prefix: str,
    fetcher,
    payload_key: Any,
    ttl: int | None = None,
) -> Any:
    key = _cache_key(prefix, payload_key)
    cached = cache.get(key)
    if cached is not None:
        return cached
    data = fetcher()
    cache.set(key, data, ttl or settings.GEO_CACHE_TTL_SECONDS)
    return data
