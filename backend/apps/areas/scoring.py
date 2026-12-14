"""Deterministic, explainable area fitness scoring."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from django.conf import settings


@dataclass
class ScoreResult:
    overall: float
    components: dict[str, float]
    weights: dict[str, float]
    strengths: list[str] = field(default_factory=list)
    risks: list[str] = field(default_factory=list)
    opportunities: list[str] = field(default_factory=list)
    missing_signals: list[str] = field(default_factory=list)
    explanation: str = ""


def _clamp(value: float, low: float = 0.0, high: float = 100.0) -> float:
    return max(low, min(high, value))


def score_residential(counts: dict[str, Any], missing: list[str]) -> float:
    residential = counts.get("residential_buildings")
    apartments = counts.get("apartments")
    if residential is None and apartments is None:
        missing.append("residential_buildings")
        return 50.0  # neutral when unavailable — do not invent
    res = int(residential or 0)
    apt = int(apartments or 0)
    # Heuristic density signal within selected area
    density = res + apt * 4
    if density >= 400:
        return 95.0
    if density >= 200:
        return 80.0
    if density >= 80:
        return 65.0
    if density >= 30:
        return 50.0
    if density >= 10:
        return 35.0
    return 20.0


def score_commercial(counts: dict[str, Any], missing: list[str]) -> float:
    shops = counts.get("commercial_shops")
    if shops is None:
        missing.append("commercial_shops")
        return 50.0
    shops = int(shops)
    if shops >= 80:
        return 90.0
    if shops >= 40:
        return 75.0
    if shops >= 15:
        return 60.0
    if shops >= 5:
        return 45.0
    return 25.0


def score_accessibility(counts: dict[str, Any], missing: list[str]) -> float:
    roads = counts.get("roads")
    transit = counts.get("public_transport")
    if roads is None and transit is None:
        missing.append("roads")
        missing.append("public_transport")
        return 50.0
    roads = int(roads or 0)
    transit = int(transit or 0)
    score = 20.0
    score += min(50.0, roads * 1.5)
    score += min(30.0, transit * 8.0)
    return _clamp(score)


def score_competition(counts: dict[str, Any], missing: list[str]) -> float:
    """Higher score = better for Savomart (moderate competition preferred)."""
    grocery = counts.get("grocery_competitors")
    if grocery is None:
        missing.append("grocery_competitors")
        return 50.0
    grocery = int(grocery)
    # Too many competitors → lower; none → opportunity but also demand risk
    if grocery == 0:
        return 70.0
    if grocery <= 2:
        return 85.0
    if grocery <= 5:
        return 65.0
    if grocery <= 10:
        return 45.0
    return 25.0


def score_proximity(stores_nearby: list[dict], missing: list[str]) -> float:
    """Penalise cannibalisation when very close stores exist."""
    if not stores_nearby and stores_nearby is not None:
        return 90.0
    if stores_nearby is None:
        missing.append("savomart_stores")
        return 50.0
    nearest = min((s.get("distance_m") or 99999) for s in stores_nearby) if stores_nearby else 99999
    if nearest < 500:
        return 15.0
    if nearest < 1000:
        return 35.0
    if nearest < 2000:
        return 55.0
    if nearest < 4000:
        return 75.0
    return 90.0


def build_narrative(
    overall: float,
    components: dict[str, float],
    counts: dict[str, Any],
    stores_nearby: list[dict],
    missing: list[str],
) -> tuple[list[str], list[str], list[str], str]:
    strengths: list[str] = []
    risks: list[str] = []
    opportunities: list[str] = []

    if components.get("residential", 0) >= 65:
        strengths.append("Strong residential signal from mapped buildings.")
    elif components.get("residential", 0) < 40:
        risks.append("Limited residential building density in available OSM data.")

    if components.get("commercial", 0) >= 60:
        strengths.append("Active commercial footprint nearby.")
    if components.get("competition", 0) >= 75:
        strengths.append("Competition level appears favourable for a neighbourhood grocery.")
    elif components.get("competition", 0) < 40:
        risks.append("Dense grocery competition may pressure margins.")

    if components.get("proximity", 0) < 40:
        risks.append("Existing Savomart store(s) are close — cannibalisation risk.")
    elif components.get("proximity", 0) >= 75:
        strengths.append("Adequate distance from existing Savomart stores.")

    if components.get("accessibility", 0) >= 65:
        strengths.append("Good road / transit accessibility indicators.")
    elif components.get("accessibility", 0) < 40:
        risks.append("Road / transit accessibility signals are weak.")

    grocery = counts.get("grocery_competitors")
    if grocery == 0:
        opportunities.append("No mapped grocery competitors — validate demand on ground.")
    if (counts.get("residential_buildings") or 0) > 50 and (counts.get("grocery_competitors") or 0) <= 3:
        opportunities.append("Residential base with moderate competition suggests scouting priority.")

    if missing:
        risks.append(
            "Some signals were unavailable and scored neutrally: " + ", ".join(sorted(set(missing)))
        )

    nearest = None
    if stores_nearby:
        nearest = min(s.get("distance_m", 0) for s in stores_nearby)
    nearest_txt = f" Nearest Savomart ~{int(nearest)} m." if nearest is not None else ""

    explanation = (
        f"Overall fitness score is {overall:.1f}/100 based on weighted components "
        f"(residential {components.get('residential', 0):.0f}, "
        f"commercial {components.get('commercial', 0):.0f}, "
        f"accessibility {components.get('accessibility', 0):.0f}, "
        f"competition {components.get('competition', 0):.0f}, "
        f"proximity {components.get('proximity', 0):.0f})."
        f"{nearest_txt} "
        "Scores use OpenStreetMap feature counts and Savomart store distances only — "
        "no invented household or sales figures."
    )
    return strengths, risks, opportunities, explanation


def calculate_area_score(
    feature_counts: dict[str, Any],
    stores_nearby: list[dict] | None,
) -> ScoreResult:
    weights = dict(settings.AREA_SCORE_WEIGHTS)
    missing: list[str] = []

    components = {
        "residential": score_residential(feature_counts, missing),
        "commercial": score_commercial(feature_counts, missing),
        "accessibility": score_accessibility(feature_counts, missing),
        "competition": score_competition(feature_counts, missing),
        "proximity": score_proximity(stores_nearby if stores_nearby is not None else None, missing),
    }

    # Re-normalise weights if any component was neutral-missing? Keep weights fixed;
    # methodology documents neutral 50 for missing.
    overall = sum(components[k] * weights.get(k, 0) for k in components)
    overall = round(_clamp(overall), 2)
    for k in components:
        components[k] = round(components[k], 2)

    strengths, risks, opportunities, explanation = build_narrative(
        overall, components, feature_counts, stores_nearby or [], missing
    )

    return ScoreResult(
        overall=overall,
        components=components,
        weights=weights,
        strengths=strengths,
        risks=risks,
        opportunities=opportunities,
        missing_signals=sorted(set(missing)),
        explanation=explanation,
    )
