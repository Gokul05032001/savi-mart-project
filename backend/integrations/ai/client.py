"""Swappable LLM client — explains calculated facts only; never invents numbers."""
from __future__ import annotations

import json
import logging
from typing import Any

import requests
from django.conf import settings

logger = logging.getLogger(__name__)

SYSTEM_PROMPT = (
    "You are a friendly retail expansion advisor for Savomart SiteScout in Chennai. "
    "Write 3 to 5 short sentences for a Business Development Manager. "
    "Use ONLY the JSON facts provided — never invent household counts, shop counts, "
    "distances, rents, or scores. Do not use bullet points or paste JSON. "
    "Write natural paragraphs that explain the overall score, what helps or hurts, "
    "and a clear next step for scouting."
)


def explain_with_facts(task: str, facts: dict[str, Any]) -> dict[str, Any]:
    provider = (settings.LLM_PROVIDER or "none").lower()
    if provider in ("", "none", "off"):
        return {
            "text": _friendly_summary(task, facts),
            "provider": "deterministic",
            "model": None,
            "grounded": True,
        }

    if not settings.LLM_API_KEY:
        return {
            "text": _friendly_summary(task, facts),
            "provider": "deterministic_fallback",
            "model": None,
            "grounded": True,
            "note": "LLM_API_KEY not configured",
        }

    try:
        if provider in ("openai", "compatible"):
            text = _openai_compatible(task, facts)
        else:
            return {
                "text": _friendly_summary(task, facts),
                "provider": "deterministic_fallback",
                "model": settings.LLM_MODEL or None,
                "grounded": True,
                "note": f"Unsupported LLM_PROVIDER={provider}",
            }
        return {
            "text": text.strip(),
            "provider": provider,
            "model": settings.LLM_MODEL,
            "grounded": True,
        }
    except Exception as exc:  # noqa: BLE001
        logger.warning("LLM call failed: %s", exc)
        return {
            "text": _friendly_summary(task, facts),
            "provider": "deterministic_fallback",
            "model": settings.LLM_MODEL or None,
            "grounded": True,
            "error": str(exc),
        }


def looks_like_raw_json_dump(text: str | None) -> bool:
    if not text:
        return True
    t = text.strip()
    return (
        "Explanation grounded in calculated data" in t
        or t.lstrip().startswith("{")
        or '"overall_score"' in t
        or '"component_scores"' in t
    )


def briefing_from_analysis(analysis) -> str:
    """Build a sentence-style briefing from a saved AreaAnalysis (+ optional data)."""
    data = getattr(analysis, "data", None)
    facts = {
        "area": analysis.area.name if getattr(analysis, "area", None) else "This area",
        "overall_score": analysis.overall_score,
        "component_scores": analysis.component_scores or {},
        "weights": analysis.weights_used or {},
        "feature_counts": getattr(data, "feature_counts", None) or {},
        "stores_nearby": (getattr(data, "stores_nearby", None) or [])[:5],
        "strengths": analysis.strengths or [],
        "risks": analysis.risks or [],
        "missing_signals": analysis.missing_signals or [],
    }
    return explain_with_facts(
        "Write a short, user-friendly briefing of this area fitness result for a BD Manager.",
        facts,
    )["text"]


def _band_phrase(score: float | None) -> str:
    if score is None:
        return "has not been scored yet"
    if score >= 80:
        return "looks strong for a new Savomart"
    if score >= 50:
        return "is mixed and needs careful on-ground checks"
    return "looks weak for a new Savomart right now"


def _friendly_summary(task: str, facts: dict[str, Any]) -> str:
    """Continuous sentences for BD Managers — never dump JSON or bullet lists."""
    _ = task
    area = facts.get("area") or "This area"
    overall = facts.get("overall_score")
    components = facts.get("component_scores") or {}
    weights = facts.get("weights") or {}
    strengths = [str(s).rstrip(".") for s in (facts.get("strengths") or []) if s]
    risks = [str(r).rstrip(".") for r in (facts.get("risks") or []) if r]
    missing = [str(m).replace("_", " ") for m in (facts.get("missing_signals") or []) if m]
    stores = facts.get("stores_nearby") or []
    features = facts.get("feature_counts") or {}

    try:
        overall_n = float(overall) if overall is not None else None
    except (TypeError, ValueError):
        overall_n = None

    ranked: list[tuple[str, float]] = []
    for key, value in components.items():
        try:
            ranked.append((str(key).replace("_", " "), float(value)))
        except (TypeError, ValueError):
            continue
    ranked.sort(key=lambda kv: kv[1], reverse=True)

    parts: list[str] = []

    if overall_n is not None:
        parts.append(
            f"{area} scores {overall_n:.0f} out of 100, which {_band_phrase(overall_n)}."
        )
    else:
        parts.append(f"Here is a plain-language read of the fitness result for {area}.")

    if ranked:
        best_name, best_score = ranked[0]
        worst_name, worst_score = ranked[-1]
        best_w = weights.get(best_name.replace(" ", "_"), weights.get(ranked[0][0].replace(" ", "_")))
        # weights keys are original with underscores
        best_key = next((k for k, v in components.items() if float(v) == best_score), None)
        worst_key = next((k for k, v in components.items() if float(v) == worst_score and k != best_key), None)
        best_w = weights.get(best_key) if best_key else None
        worst_w = weights.get(worst_key) if worst_key else None
        best_share = f", which carries about {round(float(best_w) * 100):.0f}% of the overall score" if best_w is not None else ""
        worst_share = f" (about {round(float(worst_w) * 100):.0f}% of the overall score)" if worst_w is not None else ""
        if worst_name != best_name:
            parts.append(
                f"The strongest factor is {best_name} at {best_score:.0f}{best_share}, "
                f"while {worst_name} is the weakest at {worst_score:.0f}{worst_share}."
            )
        else:
            parts.append(f"The main scored factor is {best_name} at {best_score:.0f}{best_share}.")

        mid = [f"{name} at {score:.0f}" for name, score in ranked[1:-1]] if len(ranked) > 2 else []
        if mid:
            if len(mid) == 1:
                parts.append(f"In between, {mid[0]} also shapes the result.")
            else:
                parts.append(
                    "Other factors sit in between: "
                    + ", ".join(mid[:-1])
                    + f", and {mid[-1]}."
                )

    res = features.get("residential_buildings")
    shops = features.get("commercial_shops")
    roads = features.get("roads")
    grocery = features.get("grocery_competitors")
    map_bits: list[str] = []
    if res is not None:
        map_bits.append(
            "almost no residential buildings showing in the map data"
            if int(res or 0) == 0
            else f"about {int(res)} residential buildings in the map data"
        )
    if shops is not None:
        map_bits.append(
            "very little commercial shop activity mapped"
            if int(shops or 0) < 5
            else f"about {int(shops)} commercial shops mapped"
        )
    if roads is not None:
        map_bits.append(
            "limited road coverage mapped"
            if int(roads or 0) <= 1
            else f"{int(roads)} road features mapped for access"
        )
    if grocery is not None and int(grocery or 0) > 0:
        map_bits.append(f"{int(grocery)} grocery competitors nearby")
    elif grocery is not None:
        map_bits.append("limited grocery competition nearby")

    if map_bits:
        if len(map_bits) == 1:
            parts.append(f"Available map signals show {map_bits[0]}.")
        else:
            parts.append(
                "Available map signals show "
                + ", ".join(map_bits[:-1])
                + f", and {map_bits[-1]}."
            )

    if stores:
        nearest = stores[0]
        name = nearest.get("name") or "an existing Savomart store"
        dist = nearest.get("distance_m")
        if isinstance(dist, (int, float)):
            parts.append(f"The nearest Savomart reference point is {name}, about {dist / 1000:.1f} km away.")
        else:
            parts.append(f"The nearest Savomart reference point is {name}.")
    else:
        parts.append("No Savomart stores were found nearby in the current store list.")

    if strengths:
        if len(strengths) == 1:
            parts.append(f"One clear strength is {strengths[0][0].lower() + strengths[0][1:]}.")
        else:
            parts.append(
                "Key strengths include "
                + "; ".join(s[0].lower() + s[1:] for s in strengths[:3])
                + "."
            )

    if risks:
        if len(risks) == 1:
            parts.append(f"The main risk to watch is {risks[0][0].lower() + risks[0][1:]}.")
        else:
            parts.append(
                "Risks to watch include "
                + "; ".join(r[0].lower() + r[1:] for r in risks[:3])
                + "."
            )

    if missing:
        parts.append(
            "Some signals were unavailable and were scored neutrally: "
            + ", ".join(missing)
            + "."
        )

    if overall_n is not None and overall_n < 50:
        parts.append(
            "Next, use the colour-coded map and start physical scouting on the green sections "
            "(score 80–100), treat orange sections as a second look, and deprioritise red sections."
        )
    elif overall_n is not None and overall_n < 80:
        parts.append(
            "Next, ask BD executives to verify footfall and shop mix on the green map sections first, "
            "then review the orange sections before shortlisting sites."
        )
    else:
        parts.append(
            "Next, assign BD executives to the green sections first so they can confirm rent, access, "
            "and catchment on site."
        )

    return " ".join(parts)


def _openai_compatible(task: str, facts: dict[str, Any]) -> str:
    base = (settings.LLM_BASE_URL or "https://api.openai.com/v1").rstrip("/")
    payload = {
        "model": settings.LLM_MODEL or "gpt-4o-mini",
        "messages": [
            {"role": "system", "content": SYSTEM_PROMPT},
            {
                "role": "user",
                "content": (
                    f"{task}\n\n"
                    "Reply in plain sentences only. Do not paste the JSON.\n"
                    f"FACTS:\n{json.dumps(facts, default=str)}"
                ),
            },
        ],
        "temperature": 0.3,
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
