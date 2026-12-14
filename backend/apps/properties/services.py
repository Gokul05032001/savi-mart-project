"""Business logic for properties: duplicates, evaluation scoring, pipeline status."""
import logging
import math
import re
from difflib import SequenceMatcher

from django.apps import apps
from django.conf import settings
from django.contrib.gis.db.models.functions import Distance
from django.contrib.gis.geos import Point
from django.contrib.gis.measure import D
from django.core.exceptions import FieldError
from django.db import transaction
from rest_framework.exceptions import APIException, PermissionDenied, ValidationError

from apps.accounts.models import ActivityLog, Role

from .models import (
    OccupancyStatus,
    Property,
    PropertyEvaluation,
    PropertyStatus,
    PropertyStatusHistory,
)

logger = logging.getLogger(__name__)

S = PropertyStatus


class Conflict(APIException):
    status_code = 409
    default_detail = "Conflict."
    default_code = "conflict"


# --------------------------------------------------------------------------- #
# Pipeline
# --------------------------------------------------------------------------- #
TRANSITIONS = {
    S.DRAFT: {S.SUBMITTED},
    S.SUBMITTED: {S.UNDER_REVIEW, S.MORE_INFO_REQUIRED, S.SHORTLISTED, S.REJECTED, S.ON_HOLD},
    S.UNDER_REVIEW: {
        S.MORE_INFO_REQUIRED,
        S.SHORTLISTED,
        S.REJECTED,
        S.ON_HOLD,
        S.CATCHMENT_STUDY_REQUESTED,
    },
    S.MORE_INFO_REQUIRED: {S.SUBMITTED, S.UNDER_REVIEW, S.REJECTED, S.ON_HOLD},
    S.SHORTLISTED: {
        S.UNDER_REVIEW,
        S.CATCHMENT_STUDY_REQUESTED,
        S.APPROVED,
        S.ON_HOLD,
        S.REJECTED,
        S.RECOMMENDED_FOR_EXPANSION,
    },
    S.CATCHMENT_STUDY_REQUESTED: {
        S.CATCHMENT_STUDY_COMPLETED,
        S.SHORTLISTED,
        S.ON_HOLD,
        S.REJECTED,
    },
    S.CATCHMENT_STUDY_COMPLETED: {
        S.SHORTLISTED,
        S.CATCHMENT_STUDY_REQUESTED,
        S.APPROVED,
        S.ON_HOLD,
        S.REJECTED,
        S.RECOMMENDED_FOR_EXPANSION,
    },
    S.APPROVED: {
        S.CATCHMENT_STUDY_REQUESTED,
        S.RECOMMENDED_FOR_EXPANSION,
        S.ON_HOLD,
        S.REJECTED,
    },
    S.ON_HOLD: {S.UNDER_REVIEW, S.SHORTLISTED, S.REJECTED},
    S.REJECTED: {S.UNDER_REVIEW},
    S.RECOMMENDED_FOR_EXPANSION: {S.ON_HOLD},
}

# Statuses a BD Manager may set through POST /properties/{id}/status/.
# Submission, catchment study states and final recommendation have dedicated flows.
MANAGER_SETTABLE = {
    S.UNDER_REVIEW,
    S.MORE_INFO_REQUIRED,
    S.SHORTLISTED,
    S.APPROVED,
    S.ON_HOLD,
    S.REJECTED,
}
REASON_REQUIRED = {S.MORE_INFO_REQUIRED, S.REJECTED, S.ON_HOLD}

# Executive may edit / upload photos while the property is in one of these states.
EXECUTIVE_EDITABLE = {S.DRAFT, S.MORE_INFO_REQUIRED}
EXECUTIVE_PHOTO_STATES = {S.DRAFT, S.MORE_INFO_REQUIRED, S.SUBMITTED}

# Statuses from which a catchment study may be requested.
CATCHMENT_REQUESTABLE = {
    S.UNDER_REVIEW,
    S.SHORTLISTED,
    S.APPROVED,
    S.CATCHMENT_STUDY_COMPLETED,
}
RECOMMENDABLE = {S.SHORTLISTED, S.CATCHMENT_STUDY_COMPLETED, S.APPROVED}


def allowed_next_statuses(status):
    return sorted(s.value for s in TRANSITIONS.get(status, set()) if s in MANAGER_SETTABLE)


def log_activity(actor, action, entity_type, entity_id, **metadata):
    return ActivityLog.objects.create(
        actor=actor if getattr(actor, "pk", None) else None,
        action=action,
        entity_type=entity_type,
        entity_id=str(entity_id),
        metadata=metadata,
    )


@transaction.atomic
def change_status(prop, new_status, actor, reason="", enforce=True):
    """Move a property through the pipeline and record PropertyStatusHistory."""
    new_status = S(new_status)
    previous = prop.status
    if new_status == previous:
        raise ValidationError({"status": f"Property is already {previous}."})
    if enforce and new_status not in TRANSITIONS.get(S(previous), set()):
        raise ValidationError({"status": f"Cannot move property from {previous} to {new_status}."})
    prop.status = new_status
    prop.is_draft = new_status == S.DRAFT
    prop.save(update_fields=["status", "is_draft", "updated_at"])
    history = PropertyStatusHistory.objects.create(
        property=prop,
        previous_status=previous,
        new_status=new_status,
        changed_by=actor if getattr(actor, "pk", None) else None,
        reason=reason or "",
    )
    log_activity(
        actor,
        "property_status_changed",
        "property",
        prop.pk,
        previous_status=previous,
        new_status=new_status,
        reason=reason or "",
    )
    return history


def manager_change_status(prop, new_status, actor, reason=""):
    if actor.role != Role.BD_MANAGER:
        raise PermissionDenied("Only a BD Manager can change the property status.")
    if new_status == S.RECOMMENDED_FOR_EXPANSION:
        raise ValidationError(
            {"status": "Use POST /api/reports/properties/{id}/recommend/ for final recommendation."}
        )
    if new_status in (S.CATCHMENT_STUDY_REQUESTED, S.CATCHMENT_STUDY_COMPLETED):
        raise ValidationError(
            {"status": "Catchment study states are driven by the catchment request workflow."}
        )
    if new_status not in MANAGER_SETTABLE:
        raise ValidationError({"status": f"Status {new_status} cannot be set manually."})
    if prop.is_draft:
        raise ValidationError({"status": "Draft properties have not been submitted yet."})
    if new_status in REASON_REQUIRED and not (reason or "").strip():
        raise ValidationError({"reason": f"A reason is required when moving to {new_status}."})
    return change_status(prop, new_status, actor, reason)


# --------------------------------------------------------------------------- #
# Geometry helpers
# --------------------------------------------------------------------------- #
def point_from_lat_lng(lat, lng):
    return Point(float(lng), float(lat), srid=4326)


def haversine_m(lat1, lon1, lat2, lon2):
    r = 6371008.8
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dphi = p2 - p1
    dlmb = math.radians(lon2 - lon1)
    a = math.sin(dphi / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dlmb / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))


def _f(value, default=None):
    if value is None:
        return default
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


# --------------------------------------------------------------------------- #
# Duplicate detection
# --------------------------------------------------------------------------- #
_NOISE = re.compile(r"[^a-z0-9 ]+")


def _norm(text):
    return re.sub(r"\s+", " ", _NOISE.sub(" ", (text or "").lower())).strip()


def _ratio(a, b):
    a, b = _norm(a), _norm(b)
    if not a or not b:
        return 0.0
    return round(SequenceMatcher(None, a, b).ratio(), 3)


def duplicate_radius_m():
    return float(getattr(settings, "PROPERTY_DUPLICATE_RADIUS_M", 50))


def find_duplicates(location, reference_name="", address="", exclude_id=None, radius_m=None):
    """Existing non-draft properties within the radius (D.dwithin), scored by text similarity.

    ``is_likely_duplicate`` is True when the property is inside the radius and either
    the name/address is similar or it is practically at the same spot.
    """
    radius = float(radius_m or duplicate_radius_m())
    threshold = float(getattr(settings, "PROPERTY_DUPLICATE_SIMILARITY", 0.7))
    same_spot_m = radius * 0.2
    qs = (
        Property.objects.filter(is_draft=False, location__dwithin=(location, D(m=radius)))
        .annotate(distance=Distance("location", location))
        .order_by("distance")
    )
    if exclude_id:
        qs = qs.exclude(pk=exclude_id)
    matches = []
    for other in qs[:20]:
        distance_m = round(other.distance.m, 1)
        name_sim = _ratio(reference_name, other.reference_name)
        addr_sim = _ratio(address, other.address)
        similarity = max(name_sim, addr_sim)
        matches.append(
            {
                "id": other.pk,
                "reference_name": other.reference_name,
                "address": other.address,
                "status": other.status,
                "distance_m": distance_m,
                "name_similarity": name_sim,
                "address_similarity": addr_sim,
                "similarity": similarity,
                "is_likely_duplicate": similarity >= threshold or distance_m <= same_spot_m,
            }
        )
    return matches


def duplicate_check_payload(location, reference_name="", address="", exclude_id=None):
    matches = find_duplicates(location, reference_name, address, exclude_id)
    policy = str(getattr(settings, "PROPERTY_DUPLICATE_POLICY", "warn")).lower()
    likely = [m for m in matches if m["is_likely_duplicate"]]
    return {
        "radius_m": duplicate_radius_m(),
        "policy": policy,
        "has_nearby": bool(matches),
        "has_likely_duplicate": bool(likely),
        "blocking": bool(likely) and policy == "block",
        "matches": matches,
    }


# --------------------------------------------------------------------------- #
# Create / update / submit
# --------------------------------------------------------------------------- #
def validate_for_submission(prop):
    errors = {}
    if not (prop.reference_name or "").strip():
        errors["reference_name"] = "Reference name is required."
    for field in ("address", "locality"):
        if not (getattr(prop, field) or "").strip():
            errors[field] = f"{field.capitalize()} is required to submit."
    if not re.fullmatch(r"\d{6}", (prop.pincode or "").strip()):
        errors["pincode"] = "A valid 6-digit pincode is required to submit."
    if prop.building_area_sqft is None or prop.building_area_sqft <= 0:
        errors["building_area_sqft"] = "Building area must be greater than zero."
    if prop.location is None:
        errors["location"] = "Location is required."
    if errors:
        raise ValidationError(errors)


def create_property(actor, data, submit=False, confirm_duplicate=False):
    """Create a draft. When ``submit`` is set the draft is kept even if submission
    fails (e.g. duplicate warning), so the executive does not lose their data."""
    from apps.scouting.services import start_assignment_if_pending

    with transaction.atomic():
        prop = Property.objects.create(created_by=actor, status=S.DRAFT, is_draft=True, **data)
        PropertyStatusHistory.objects.create(
            property=prop,
            previous_status="",
            new_status=S.DRAFT,
            changed_by=actor,
            reason="Created",
        )
        log_activity(actor, "property_created", "property", prop.pk, name=prop.reference_name)
        if prop.scouting_assignment_id:
            start_assignment_if_pending(prop.scouting_assignment, actor)
    if submit:
        try:
            submit_property(prop, actor, confirm_duplicate=confirm_duplicate)
        except APIException as exc:
            # Surface the draft id so the client can resume instead of re-creating.
            if isinstance(exc.detail, dict):
                exc.detail["property_id"] = prop.pk
            raise
    return prop


def update_property(prop, actor, data):
    if actor.role != Role.BD_EXECUTIVE or prop.created_by_id != actor.pk:
        raise PermissionDenied("You can only edit your own properties.")
    if prop.status not in EXECUTIVE_EDITABLE:
        raise ValidationError(
            {"detail": f"Property can only be edited while in {', '.join(sorted(EXECUTIVE_EDITABLE))}."}
        )
    for field, value in data.items():
        setattr(prop, field, value)
    prop.save()
    log_activity(actor, "property_updated", "property", prop.pk, fields=sorted(data))
    return prop


@transaction.atomic
def delete_property(prop, actor):
    """BD Manager can delete any non-draft property; executives can delete their own drafts."""
    if actor.role == Role.BD_MANAGER:
        if prop.is_draft:
            raise ValidationError({"detail": "Draft properties are owned by the executive who created them."})
    elif actor.role == Role.BD_EXECUTIVE:
        if prop.created_by_id != actor.pk:
            raise PermissionDenied("You can only delete your own properties.")
        if prop.status not in EXECUTIVE_EDITABLE:
            raise ValidationError(
                {"detail": f"Only draft / more-info properties can be deleted by an executive (status is {prop.status})."}
            )
    else:
        raise PermissionDenied("You do not have permission to delete properties.")

    prop_id = prop.pk
    name = prop.reference_name
    status_before = prop.status
    prop.delete()
    log_activity(
        actor,
        "property_deleted",
        "property",
        prop_id,
        name=name,
        previous_status=status_before,
    )
    return prop_id


def submit_property(prop, actor, confirm_duplicate=False):
    """Validate, run duplicate policy, move to SUBMITTED, then evaluate."""
    if actor.role != Role.BD_EXECUTIVE or prop.created_by_id != actor.pk:
        raise PermissionDenied("You can only submit your own properties.")
    if prop.status not in EXECUTIVE_EDITABLE:
        raise ValidationError({"detail": f"A property in status {prop.status} cannot be submitted."})
    validate_for_submission(prop)

    check = duplicate_check_payload(prop.location, prop.reference_name, prop.address, exclude_id=prop.pk)
    if check["has_likely_duplicate"] and (check["blocking"] or not confirm_duplicate):
        raise Conflict(
            {
                "detail": "A similar property is already registered nearby."
                + ("" if check["blocking"] else " Re-submit with confirm_duplicate=true to proceed."),
                "code": "duplicate_property",
                "duplicates": check["matches"],
                "policy": check["policy"],
            }
        )

    with transaction.atomic():
        change_status(prop, S.SUBMITTED, actor, "Submitted by BD Executive")
        if check["has_likely_duplicate"]:
            log_activity(
                actor,
                "property_duplicate_confirmed",
                "property",
                prop.pk,
                duplicate_ids=[m["id"] for m in check["matches"] if m["is_likely_duplicate"]],
            )
        log_activity(actor, "property_submitted", "property", prop.pk)
    queue_evaluation(prop, actor)
    return prop


def queue_evaluation(prop, actor=None):
    """Evaluate synchronously by default; queue Celery when PROPERTY_EVALUATION_ASYNC is on."""
    actor_id = getattr(actor, "pk", None)
    if getattr(settings, "PROPERTY_EVALUATION_ASYNC", False):
        from .tasks import evaluate_property as evaluate_task

        try:
            transaction.on_commit(lambda: evaluate_task.delay(prop.pk, actor_id))
            return None
        except Exception:  # broker down -> fall back to inline evaluation
            logger.exception("Could not queue evaluation for property %s; running inline", prop.pk)
    try:
        return evaluate_property(prop, actor=actor)
    except Exception:
        logger.exception("Inline evaluation failed for property %s", prop.pk)
        return None


# --------------------------------------------------------------------------- #
# Evaluation
# --------------------------------------------------------------------------- #
DEFAULT_WEIGHTS = {
    "rent_affordability": 0.18,
    "size_fit": 0.10,
    "frontage": 0.08,
    "road_access": 0.12,
    "parking": 0.08,
    "store_spacing": 0.14,
    "area_potential": 0.20,
    "catchment_demand": 0.10,
}

RENT_PER_SQFT = [(30, 100), (60, 85), (100, 60), (150, 35), (250, 10)]
SIZE_SQFT = [(300, 10), (800, 40), (1500, 80), (2000, 100), (4000, 100), (6000, 70), (10000, 40)]
FRONTAGE_FT = [(0, 10), (10, 35), (20, 65), (30, 85), (40, 100)]
ROAD_WIDTH_FT = [(0, 10), (10, 35), (20, 60), (30, 80), (40, 100)]
STORE_SPACING_KM = [(0, 10), (0.3, 15), (1, 55), (2, 85), (4, 100), (8, 75), (15, 55)]
CATCHMENT_HOUSEHOLDS = [(0, 10), (500, 30), (2000, 60), (5000, 85), (10000, 100)]
ACCESS_TEXT = {
    "EXCELLENT": 100,
    "GOOD": 80,
    "FAIR": 55,
    "AVERAGE": 55,
    "MODERATE": 55,
    "POOR": 25,
    "BAD": 20,
}


def _piecewise(x, points):
    if x <= points[0][0]:
        return float(points[0][1])
    for (x0, y0), (x1, y1) in zip(points, points[1:]):
        if x <= x1:
            return y0 + (y1 - y0) * (x - x0) / (x1 - x0)
    return float(points[-1][1])


def _weights():
    weights = getattr(settings, "PROPERTY_SCORE_WEIGHTS", None) or DEFAULT_WEIGHTS
    return {k: float(v) for k, v in weights.items() if float(v) > 0}


def find_area_analysis(prop):
    """Best completed AreaAnalysis for a property: assignment link, boundary, bbox, pincode."""
    try:
        AreaAnalysis = apps.get_model("areas", "AreaAnalysis")
    except LookupError:
        return None
    done = AreaAnalysis.objects.filter(status="COMPLETED").order_by("-completed_at", "-id")
    assignment = prop.scouting_assignment
    if assignment is not None and assignment.area_analysis_id:
        linked = done.filter(pk=assignment.area_analysis_id).first()
        if linked:
            return linked

    point = prop.location
    tiers = []
    try:
        AreaBoundary = apps.get_model("areas", "AreaBoundary")
        tiers.append(AreaBoundary.objects.filter(geometry__contains=point).values_list("area_id", flat=True))
    except (LookupError, FieldError):
        pass
    try:
        Area = apps.get_model("areas", "Area")
        tiers.append(Area.objects.filter(bbox__contains=point).values_list("pk", flat=True))
        if prop.pincode:
            tiers.append(Area.objects.filter(pincode=prop.pincode).values_list("pk", flat=True))
    except (LookupError, FieldError):
        pass
    for tier in tiers:
        area_ids = list(tier)
        if area_ids:
            analysis = done.filter(area_id__in=area_ids).first()
            if analysis:
                return analysis
    return None


def get_property_catchment_report(prop):
    """Report produced for this property (directly or via accepted reuse)."""
    try:
        CatchmentReport = apps.get_model("catchments", "CatchmentReport")
        SurveyRequest = apps.get_model("catchments", "SurveyRequest")
    except LookupError:
        return None
    report = (
        CatchmentReport.objects.filter(survey_request__property=prop).order_by("-created_at").first()
    )
    if report:
        return report
    reused = (
        SurveyRequest.objects.filter(property=prop, reuse_of__isnull=False)
        .select_related("reuse_of")
        .order_by("-created_at")
        .first()
    )
    return reused.reuse_of if reused else None


def _store_info(point):
    try:
        Store = apps.get_model("areas", "SavomartStore")
    except LookupError:
        return None
    rows = []
    demo = False
    for store in Store.objects.filter(is_operational=True):
        if store.location is None:
            continue
        demo = demo or bool(getattr(store, "is_demo_data", False))
        dist = haversine_m(point.y, point.x, store.location.y, store.location.x)
        rows.append({"id": store.pk, "name": store.name, "distance_m": round(dist, 1)})
    rows.sort(key=lambda r: r["distance_m"])
    return {
        "total_stores": len(rows),
        "nearest_m": rows[0]["distance_m"] if rows else None,
        "nearest_name": rows[0]["name"] if rows else None,
        "within_1km": sum(1 for r in rows if r["distance_m"] <= 1000),
        "within_3km": sum(1 for r in rows if r["distance_m"] <= 3000),
        "stores": rows[:5],
        "is_demo": demo,
    }


def _analysis_extras(analysis, point):
    """Feature counts + hotspots near the property from the area analysis."""
    feature_counts, hotspots = {}, []
    try:
        AreaAnalysisData = apps.get_model("areas", "AreaAnalysisData")
        data = AreaAnalysisData.objects.filter(analysis=analysis).first()
        if data is not None:
            feature_counts = data.feature_counts or {}
    except (LookupError, FieldError):
        pass
    try:
        AreaHotspot = apps.get_model("areas", "AreaHotspot")
        for hs in AreaHotspot.objects.filter(analysis=analysis):
            dist = haversine_m(point.y, point.x, hs.location.y, hs.location.x)
            hotspots.append(
                {"id": hs.pk, "name": hs.name, "priority": hs.priority, "distance_m": round(dist, 1)}
            )
    except (LookupError, FieldError):
        pass
    hotspots.sort(key=lambda h: h["distance_m"])
    return feature_counts, hotspots


def _recommendation_label(score):
    if score >= 75:
        return "STRONGLY_RECOMMENDED"
    if score >= 60:
        return "RECOMMENDED"
    if score >= 45:
        return "NEEDS_REVIEW"
    return "NOT_RECOMMENDED"


def compute_evaluation(prop):
    """Pure, deterministic scoring. Same inputs always give the same output."""
    point = prop.location
    missing, sources = [], ["property_form"]
    comps = {}  # name -> (score, note)

    rent = _f(prop.monthly_rent)
    area_sqft = _f(prop.building_area_sqft, 0.0)
    rent_psf = None
    if rent is not None and area_sqft > 0:
        rent_psf = rent / area_sqft
        comps["rent_affordability"] = (
            _piecewise(rent_psf, RENT_PER_SQFT),
            f"Rent of Rs {rent_psf:.0f}/sqft/month"
            + (" (mock figure)" if prop.rent_is_mock else ""),
        )
    else:
        comps["rent_affordability"] = (50.0, "Rent or built-up area missing; neutral rent score")
        missing.append("monthly_rent")

    if area_sqft > 0:
        comps["size_fit"] = (_piecewise(area_sqft, SIZE_SQFT), f"Built-up area of {area_sqft:.0f} sqft")
    else:
        comps["size_fit"] = (30.0, "Built-up area missing")
        missing.append("building_area_sqft")

    frontage = _f(prop.frontage_ft)
    if frontage is not None:
        comps["frontage"] = (_piecewise(frontage, FRONTAGE_FT), f"Frontage of {frontage:.0f} ft")
    else:
        comps["frontage"] = (50.0, "Frontage not recorded; neutral score")
        missing.append("frontage_ft")

    width = _f(prop.road_width_ft)
    access_text = (prop.road_accessibility or "").strip().upper()
    access_score = ACCESS_TEXT.get(access_text)
    if width is not None and access_score is not None:
        road = 0.6 * _piecewise(width, ROAD_WIDTH_FT) + 0.4 * access_score
        note = f"{width:.0f} ft road with {access_text.lower()} accessibility"
    elif width is not None:
        road = _piecewise(width, ROAD_WIDTH_FT)
        note = f"{width:.0f} ft access road"
    elif access_score is not None:
        road = float(access_score)
        note = f"Road accessibility rated {access_text.lower()}"
    else:
        road, note = 50.0, "Road width / accessibility not recorded; neutral score"
        missing.append("road_width_ft")
    comps["road_access"] = (road, note)

    comps["parking"] = (
        (100.0, "Parking is available") if prop.parking_available else (30.0, "No dedicated parking")
    )

    stores = _store_info(point)
    if stores and stores["total_stores"]:
        sources.append("savomart_stores")
        nearest_km = stores["nearest_m"] / 1000.0
        comps["store_spacing"] = (
            _piecewise(nearest_km, STORE_SPACING_KM),
            f"Nearest Savomart store ({stores['nearest_name']}) is {nearest_km:.1f} km away",
        )
    else:
        comps["store_spacing"] = (60.0, "Store locations unavailable; neutral spacing score")
        missing.append("savomart_stores")

    analysis = find_area_analysis(prop)
    feature_counts, hotspots = {}, []
    if analysis is not None and analysis.overall_score is not None:
        sources.append(f"area_analysis#{analysis.pk}")
        feature_counts, hotspots = _analysis_extras(analysis, point)
        comps["area_potential"] = (
            max(0.0, min(100.0, float(analysis.overall_score))),
            f"Area analysis score is {float(analysis.overall_score):.0f}/100",
        )
    else:
        comps["area_potential"] = (50.0, "No completed area analysis covers this property")
        missing.append("area_analysis")

    report = get_property_catchment_report(prop)
    catchment_indicators = {}
    if report is not None:
        sources.append(f"catchment_report#{report.pk}")
        totals = report.totals or {}
        households = _f(totals.get("estimated_households"), 0.0) or 0.0
        supermarkets = _f(totals.get("supermarkets"), 0.0) or 0.0
        demand = _piecewise(households, CATCHMENT_HOUSEHOLDS) - min(30.0, 10.0 * max(0.0, supermarkets - 1))
        comps["catchment_demand"] = (
            max(0.0, demand),
            f"Catchment survey: {households:.0f} households, {supermarkets:.0f} supermarkets",
        )
        catchment_indicators = {
            "report_id": report.pk,
            "totals": totals,
            "traffic_indicators": report.traffic_indicators,
            "coverage": report.coverage,
        }
    else:
        missing.append("catchment_report")

    # Weighted score over the components that exist (catchment is optional).
    weights = {k: w for k, w in _weights().items() if k in comps} or {k: 1.0 for k in comps}
    total_w = sum(weights.values()) or 1.0
    score = sum(comps[k][0] * w for k, w in weights.items()) / total_w
    score = round(max(0.0, min(100.0, score)), 1)

    component_scores = {k: round(v[0], 1) for k, v in comps.items()}
    strengths = [comps[k][1] for k in comps if comps[k][0] >= 75 and k in weights]
    risks = [comps[k][1] for k in comps if comps[k][0] <= 40 and k in weights]
    opportunities = []
    if prop.occupancy_status == OccupancyStatus.VACANT:
        strengths.append("Premises are vacant and can be fitted out immediately")
    else:
        risks.append("Premises are currently occupied; handover timeline uncertain")
    if hotspots and hotspots[0]["distance_m"] <= 1500:
        opportunities.append(
            f"{hotspots[0]['name']} analysis hotspot lies {hotspots[0]['distance_m']:.0f} m away"
        )
    if stores and stores["total_stores"] and stores["nearest_m"] > 4000:
        opportunities.append("Whitespace: no Savomart store within 4 km")
    if report is None:
        opportunities.append("Commission a catchment study to firm up demand estimates")

    label = _recommendation_label(score)
    ranked = sorted(weights, key=lambda k: comps[k][0], reverse=True)
    explanation = (
        f"Deterministic evaluation scored {score}/100 ({label.replace('_', ' ').title()}). "
        f"Strongest factor: {ranked[0].replace('_', ' ')} ({component_scores[ranked[0]]}); "
        f"weakest: {ranked[-1].replace('_', ' ')} ({component_scores[ranked[-1]]}). "
        + (f"Missing signals treated neutrally: {', '.join(missing)}." if missing else "All signals available.")
    )

    nearby_competition = {
        "savomart_stores_within_1km": stores["within_1km"] if stores else None,
        "savomart_stores_within_3km": stores["within_3km"] if stores else None,
        "area_competition_score": (analysis.component_scores or {}).get("competition")
        if analysis is not None
        else None,
        "area_feature_counts": feature_counts,
        "nearby_hotspots": hotspots[:3],
    }
    is_demo = bool(
        prop.rent_is_mock
        or (stores or {}).get("is_demo")
        or (analysis is not None and getattr(analysis, "is_demo_data", False))
    )
    return {
        "score": score,
        "component_scores": component_scores,
        "strengths": strengths,
        "risks": risks,
        "opportunities": opportunities,
        "nearby_competition": nearby_competition,
        "catchment_indicators": catchment_indicators,
        "distance_to_stores": stores or {},
        "recommendation": label,
        "explanation": explanation,
        "raw_snapshot": {
            "inputs": {
                "monthly_rent": rent,
                "rent_per_sqft": round(rent_psf, 2) if rent_psf is not None else None,
                "building_area_sqft": area_sqft,
                "frontage_ft": frontage,
                "road_width_ft": width,
                "road_accessibility": prop.road_accessibility,
                "parking_available": prop.parking_available,
                "occupancy_status": prop.occupancy_status,
                "location": [point.x, point.y],
            },
            "weights": weights,
            "component_notes": {k: v[1] for k, v in comps.items()},
            "missing_signals": missing,
            "area_analysis_id": analysis.pk if analysis is not None else None,
            "catchment_report_id": report.pk if report is not None else None,
        },
        "data_sources": sources,
        "is_demo_data": is_demo,
    }


def evaluate_property(prop, actor=None):
    result = compute_evaluation(prop)
    evaluation = PropertyEvaluation.objects.create(property=prop, **result)
    log_activity(
        actor,
        "property_evaluated",
        "property",
        prop.pk,
        evaluation_id=evaluation.pk,
        score=evaluation.score,
        recommendation=evaluation.recommendation,
    )
    return evaluation


# --------------------------------------------------------------------------- #
# Comparison
# --------------------------------------------------------------------------- #
def build_comparison(properties):
    rows = []
    for prop in properties:
        ev = prop.latest_evaluation()
        report = get_property_catchment_report(prop)
        area = _f(prop.building_area_sqft, 0.0)
        rent = _f(prop.monthly_rent)
        stores = (ev.distance_to_stores if ev else {}) or {}
        totals = (report.totals if report else {}) or {}
        rows.append(
            {
                "id": prop.pk,
                "reference_name": prop.reference_name,
                "locality": prop.locality,
                "pincode": prop.pincode,
                "status": prop.status,
                "monthly_rent": rent,
                "rent_is_mock": prop.rent_is_mock,
                "rent_per_sqft": round(rent / area, 2) if rent is not None and area > 0 else None,
                "building_area_sqft": area,
                "frontage_ft": _f(prop.frontage_ft),
                "road_width_ft": _f(prop.road_width_ft),
                "parking_available": prop.parking_available,
                "occupancy_status": prop.occupancy_status,
                "evaluation": {
                    "id": ev.pk,
                    "score": ev.score,
                    "recommendation": ev.recommendation,
                    "component_scores": ev.component_scores,
                    "strengths": ev.strengths,
                    "risks": ev.risks,
                    "is_demo_data": ev.is_demo_data,
                }
                if ev
                else None,
                "nearest_store_m": stores.get("nearest_m"),
                "catchment": {
                    "report_id": report.pk,
                    "estimated_households": totals.get("estimated_households"),
                    "total_shops": totals.get("total_shops"),
                    "supermarkets": totals.get("supermarkets"),
                }
                if report
                else None,
            }
        )

    def best(key, highest=True, getter=None):
        getter = getter or (lambda r: r.get(key))
        candidates = [(getter(r), r["id"]) for r in rows if getter(r) is not None]
        if not candidates:
            return None
        return (max if highest else min)(candidates)[1]

    highlights = {
        "best_score": best("score", True, lambda r: r["evaluation"]["score"] if r["evaluation"] else None),
        "lowest_rent_per_sqft": best("rent_per_sqft", False),
        "largest_area": best("building_area_sqft", True),
        "widest_frontage": best("frontage_ft", True),
        "widest_road": best("road_width_ft", True),
        "farthest_from_existing_store": best("nearest_store_m", True),
    }
    ranking = sorted(
        rows,
        key=lambda r: (r["evaluation"]["score"] if r["evaluation"] else -1),
        reverse=True,
    )
    return {
        "properties": rows,
        "highlights": highlights,
        "ranking": [r["id"] for r in ranking],
    }
