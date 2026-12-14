"""Swappable LLM client — explains calculated facts only; never invents numbers."""
from __future__ import annotations

import json
import logging
from typing import Any

import requests
from django.conf import settings

logger = logging.getLogger(__name__)

SYSTEM_PROMPT = (
    "You are an analyst for Savomart SiteScout, a retail expansion tool for Chennai. "
    "You MUST only restate and explain the JSON facts provided. "
    "Never invent household counts, shop counts, distances, rents, or scores. "
    "If a value is missing, say it is unavailable. Keep the tone professional and concise."
)


def explain_with_facts(task: str, facts: dict[str, Any]) -> dict[str, Any]:
    provider = (settings.LLM_PROVIDER or "none").lower()
    if provider in ("", "none", "off"):
        return {
            "text": _deterministic_summary(task, facts),
            "provider": "deterministic",
            "model": None,
            "grounded": True,
        }

    if not settings.LLM_API_KEY:
        return {
            "text": _deterministic_summary(task, facts),
            "provider": "deterministic_fallback",
            "model": None,
            "grounded": True,
            "note": "LLM_API_KEY not configured",
        }

    try:
        if provider in ("openai", "compatible"):
            text = _openai_compatible(task, facts)
        else:
            text = _deterministic_summary(task, facts)
            return {
                "text": text,
                "provider": "deterministic_fallback",
                "model": settings.LLM_MODEL or None,
                "grounded": True,
                "note": f"Unsupported LLM_PROVIDER={provider}",
            }
        return {
            "text": text,
            "provider": provider,
            "model": settings.LLM_MODEL,
            "grounded": True,
        }
    except Exception as exc:  # noqa: BLE001
        logger.warning("LLM call failed: %s", exc)
        return {
            "text": _deterministic_summary(task, facts),
            "provider": "deterministic_fallback",
            "model": settings.LLM_MODEL or None,
            "grounded": True,
            "error": str(exc),
        }


def _deterministic_summary(task: str, facts: dict[str, Any]) -> str:
    return (
        f"{task}\n\n"
        "Explanation grounded in calculated data only:\n"
        f"{json.dumps(facts, indent=2, default=str)}"
    )


def _openai_compatible(task: str, facts: dict[str, Any]) -> str:
    base = (settings.LLM_BASE_URL or "https://api.openai.com/v1").rstrip("/")
    payload = {
        "model": settings.LLM_MODEL or "gpt-4o-mini",
        "messages": [
            {"role": "system", "content": SYSTEM_PROMPT},
            {
                "role": "user",
                "content": f"{task}\n\nFACTS JSON:\n{json.dumps(facts, default=str)}",
            },
        ],
        "temperature": 0.2,
    }
    resp = requests.post(
        f"{base}/chat/completions",
        headers={
            "Authorization": f"Bearer {settings.LLM_API_KEY}",
            "Content-Type": "application/json",
        },
        json=payload,
        timeout=60,
    )
    resp.raise_for_status()
    data = resp.json()
    return data["choices"][0]["message"]["content"]
