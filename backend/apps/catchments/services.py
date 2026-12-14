"""Catchment request workflow + reuse policy."""
import json
import logging
from datetime import timedelta

from django.apps import apps
from django.conf import settings
from django.contrib.gis.geos import GEOSException, GEOSGeometry, MultiPolygon, Polygon
from django.core.exceptions import FieldError
from django.db import transaction
from django.utils import timezone
from rest_framework.exceptions import PermissionDenied, ValidationError

from apps.accounts.models import ActivityLog, Role
from apps.properties import services as property_services
from apps.properties.models import PropertyStatus
from apps.properties.services import Conflict

from .models import (
    ACTIVE_REQUEST_STATUSES,
    OPEN_REQUEST_STATUSES,
    CatchmentBoundary,
    CatchmentReport,
    SurveyRequest,
    SurveyRequestStatus,
)

logger = logging.getLogger(__name__)

METRIC_SRID = 32644  # UTM 44N, accurate for Chennai
DEFAULT_PROPERTY_RADIUS_M = 1500.0


def log_activity(actor, action, entity_type, entity_id, **metadata):
    return ActivityLog.objects.create(
        actor=actor if getattr(actor, "pk", None) else None,
        action=action,
        entity_type=entity_type,
        entity_id=str(entity_id),
        metadata=metadata,
    )


# --------------------------------------------------------------------------- #
# Geometry helpers
# --------------------------------------------------------------------------- #
def _wgs84(geom):
    geom = geom.clone()
    if geom.srid is None:
        geom.srid = 4326
    return geom


def to_metric(geom):
    geom = _wgs84(geom)
    geom.transform(METRIC_SRID)
    return geom


def parse_geometry(payload):
    """GeoJSON geometry / Feature -> validated MultiPolygon in EPSG:4326."""
    if isinstance(payload, str):
        try:
            payload = json.loads(payload)
        except ValueError:
            raise ValidationError({"geometry": "Invalid GeoJSON."})
    if isinstance(payload, dict) and payload.get("type") == "Feature":
        payload = payload.get("geometry")
    if not isinstance(payload, dict) or payload.get("type") not in ("Polygon", "MultiPolygon"):
        raise ValidationError({"geometry": "A GeoJSON Polygon or MultiPolygon is required."})
    try:
        geom = GEOSGeometry(json.dumps(payload), srid=4326)
    except (GEOSException, ValueError, TypeError):
        raise ValidationError({"geometry": "Could not parse the GeoJSON geometry."})
    if not geom.valid:
        geom = geom.buffer(0)  # repair self-intersections
        if geom.empty or not geom.valid:
            raise ValidationError({"geometry": "Geometry is invalid or empty."})
    if isinstance(geom, Polygon):
        geom = MultiPolygon(geom, srid=4326)
    elif not isinstance(geom, MultiPolygon):
        raise ValidationError({"geometry": "Geometry must resolve to polygon(s)."})
    geom.srid = 4326
    min_lon, min_lat, max_lon, max_lat = -180, -90, 180, 90
    xmin, ymin, xmax, ymax = geom.extent
    if xmin < min_lon or xmax > max_lon or ymin < min_lat or ymax > max_lat:
        raise ValidationError({"geometry": "Coordinates must be longitude/latitude (EPSG:4326)."})
    area_km2 = to_metric(geom).area / 1_000_000
    max_km2 = float(getattr(settings, "CATCHMENT_MAX_AREA_SQKM", 100))
    if area_km2 <= 0:
        raise ValidationError({"geometry": "Geometry has no area."})
    if area_km2 > max_km2:
        raise ValidationError(
            {"geometry": f"Catchment is {area_km2:.1f} km2; the maximum allowed is {max_km2:.0f} km2."}
        )
    return geom


def _area_geometry(area):
    try:
        AreaBoundary = apps.get_model("areas", "AreaBoundary")
        boundary = AreaBoundary.objects.filter(area=area).first()
        if boundary is not None and boundary.geometry:
            return boundary.geometry
    except (LookupError, FieldError):
        pass
    bbox = getattr(area, "bbox", None)
    if bbox:
        return bbox
    return getattr(area, "center", None)


def _metric_geometry(survey_request):
    """Footprint of a request in metres: drawn boundary > area boundary > property buffer."""
    try:
        boundary = survey_request.boundary
    except CatchmentBoundary.DoesNotExist:
        boundary = None
    if boundary is not None:
        return to_metric(boundary.geometry)
    if survey_request.area_id:
        geom = _area_geometry(survey_request.area)
        if geom is None:
            return None
    else:
        geom = survey_request.property.location
    metric = to_metric(geom)
    if metric.geom_type == "Point":
        metric = metric.buffer(DEFAULT_PROPERTY_RADIUS_M)
    return metric


def _safe_overlap(target, candidate):
    try:
        if not target.valid:
            target = target.buffer(0)
        if not candidate.valid:
            candidate = candidate.buffer(0)
        if target.area <= 0:
            return 0.0
        return target.intersection(candidate).area / target.area
    except GEOSException:
        return 0.0


# --------------------------------------------------------------------------- #
# Reuse policy
# --------------------------------------------------------------------------- #
def reuse_policy():
    return {
        "max_age_days": int(getattr(settings, "CATCHMENT_REUSE_MAX_AGE_DAYS", 90)),
        "min_overlap": float(getattr(settings, "CATCHMENT_REUSE_MIN_OVERLAP", 0.6)),
        "min_completeness": float(getattr(settings, "CATCHMENT_REUSE_MIN_COMPLETENESS", 0.8)),
    }


def evaluate_candidate(target_metric, report):
    """Check one existing report against geographic overlap, age and completeness."""
    policy = reuse_policy()
    source = report.survey_request
    cand_metric = _metric_geometry(source)
    overlap = 0.0
    reasons = []
    if target_metric is None or cand_metric is None:
        reasons.append("Geometry unavailable for overlap check.")
    else:
        overlap = _safe_overlap(target_metric, cand_metric)
    age_days = (timezone.now() - report.created_at).days
    try:
        completeness = float((report.data_quality or {}).get("completeness") or 0)
    except (TypeError, ValueError):
        completeness = 0.0

    if overlap < policy["min_overlap"]:
        reasons.append(f"Overlap {overlap:.0%} is below the required {policy['min_overlap']:.0%}.")
    if age_days > policy["max_age_days"]:
        reasons.append(f"Report is {age_days} days old (limit {policy['max_age_days']}).")
    if completeness < policy["min_completeness"]:
        reasons.append(
            f"Data completeness {completeness:.0%} is below the required {policy['min_completeness']:.0%}."
        )
    return {
        "report_id": report.pk,
        "survey_request_id": source.pk,
        "target_name": source.target_name(),
        "overlap": round(overlap, 3),
        "age_days": age_days,
        "completeness": round(completeness, 3),
        "report_created_at": report.created_at,
        "eligible": not reasons,
        "reasons": reasons,
    }


def find_reuse_candidates(survey_request, limit=5):
    policy = reuse_policy()
    target = _metric_geometry(survey_request)
    if target is None:
        return []
    horizon = timezone.now() - timedelta(days=policy["max_age_days"] * 2)
    reports = (
        CatchmentReport.objects.filter(created_at__gte=horizon)
        .exclude(survey_request=survey_request)
        .select_related("survey_request", "survey_request__area", "survey_request__property")
    )
    results = [evaluate_candidate(target, r) for r in reports]
    results = [r for r in results if r["overlap"] > 0]
    results.sort(key=lambda r: (r["eligible"], r["overlap"], r["completeness"]), reverse=True)
    return results[:limit]


def suggest_reuse(survey_request):
    if survey_request.status not in (SurveyRequestStatus.PENDING, SurveyRequestStatus.PLANNING):
        return {"policy": reuse_policy(), "recommended": None, "candidates": []}
    candidates = find_reuse_candidates(survey_request)
    recommended = next((c for c in candidates if c["eligible"]), None)
    return {"policy": reuse_policy(), "recommended": recommended, "candidates": candidates}


@transaction.atomic
def accept_reuse(survey_request, report, rationale, actor):
    if actor.role != Role.SURVEY_MANAGER:
        raise PermissionDenied("Only a Survey Manager can accept report reuse.")
    if survey_request.status not in (SurveyRequestStatus.PENDING, SurveyRequestStatus.PLANNING):
        raise Conflict(f"Request is {survey_request.status}; reuse is no longer possible.")
    if survey_request.tasks.exists():
        raise Conflict("Survey lanes already exist for this request; reuse is not possible.")
    if report.survey_request_id == survey_request.pk:
        raise ValidationError({"report_id": "A request cannot reuse its own report."})
    check = evaluate_candidate(_metric_geometry(survey_request), report)
    if not check["eligible"]:
        raise ValidationError(
            {"report_id": "Report does not satisfy the reuse policy.", "reasons": check["reasons"]}
        )
    summary = (
        f"Reused report #{report.pk} (overlap {check['overlap']:.0%}, "
        f"{check['age_days']} days old, completeness {check['completeness']:.0%})."
    )
    survey_request.reuse_of = report
    survey_request.reuse_rationale = f"{summary} {rationale}".strip()
    survey_request.status = SurveyRequestStatus.REUSED
    survey_request.save(update_fields=["reuse_of", "reuse_rationale", "status", "updated_at"])
    complete_property_study(survey_request, actor, f"Catchment study satisfied by reuse of report #{report.pk}")
    log_activity(
        actor,
        "catchment_report_reused",
        "survey_request",
        survey_request.pk,
        report_id=report.pk,
        overlap=check["overlap"],
        age_days=check["age_days"],
        completeness=check["completeness"],
    )
    return survey_request


def complete_property_study(survey_request, actor, reason):
    """Advance the property pipeline once its catchment study is satisfied."""
    prop = survey_request.property
    if prop is not None and prop.status == PropertyStatus.CATCHMENT_STUDY_REQUESTED:
        property_services.change_status(
            prop, PropertyStatus.CATCHMENT_STUDY_COMPLETED, actor, reason
        )


@transaction.atomic
def forward_catchment_report(survey_request, actor):
    """Survey Manager forwards a reviewed report to the BD Manager."""
    if actor.role != Role.SURVEY_MANAGER:
        raise PermissionDenied("Only a Survey Manager can forward catchment reports.")
    try:
        report = survey_request.report
    except CatchmentReport.DoesNotExist:
        report = None
    if report is None:
        raise ValidationError({"detail": "Generate a catchment report before forwarding."})
    if survey_request.status == SurveyRequestStatus.COMPLETED:
        raise Conflict("This report has already been forwarded to the BD Manager.")
    if survey_request.status != SurveyRequestStatus.REPORT_READY:
        raise Conflict(
            f"Request is {survey_request.status}; forward only after the report is ready for review."
        )
    survey_request.status = SurveyRequestStatus.COMPLETED
    survey_request.save(update_fields=["status", "updated_at"])
    complete_property_study(
        survey_request,
        actor,
        f"Catchment report #{report.pk} forwarded to BD Manager",
    )
    log_activity(
        actor,
        "catchment_report_forwarded",
        "catchment_report",
        report.pk,
        survey_request_id=survey_request.pk,
    )
    return report


# --------------------------------------------------------------------------- #
# Request lifecycle
# --------------------------------------------------------------------------- #
@transaction.atomic
def create_survey_request(
    *, actor, area=None, property=None, purpose="", priority="MEDIUM", instructions=""
):
    if actor.role != Role.BD_MANAGER:
        raise PermissionDenied("Only a BD Manager can request a catchment study.")
    if (area is None) == (property is None):
        raise ValidationError("Provide exactly one of area_id or property_id.")

    open_qs = SurveyRequest.objects.filter(status__in=ACTIVE_REQUEST_STATUSES)
    open_qs = open_qs.filter(area=area) if area is not None else open_qs.filter(property=property)
    existing = open_qs.first()
    if existing is not None:
        raise Conflict(
            {
                "detail": "An open catchment request already exists for this target.",
                "code": "duplicate_request",
                "existing_request_id": existing.pk,
            }
        )

    if property is not None:
        if property.is_draft:
            raise ValidationError({"property_id": "Draft properties cannot be studied."})
        if property.status not in property_services.CATCHMENT_REQUESTABLE:
            raise ValidationError(
                {
                    "property_id": f"A property in status {property.status} cannot enter a "
                    "catchment study. Move it to UNDER_REVIEW or SHORTLISTED first."
                }
            )

    survey_request = SurveyRequest.objects.create(
        area=area,
        property=property,
        purpose=purpose,
        priority=priority,
        instructions=instructions,
        requested_by=actor,
    )
    if property is not None:
        property_services.change_status(
            property,
            PropertyStatus.CATCHMENT_STUDY_REQUESTED,
            actor,
            f"Catchment request #{survey_request.pk} created",
        )
    log_activity(
        actor,
        "catchment_request_created",
        "survey_request",
        survey_request.pk,
        area_id=area.pk if area else None,
        property_id=property.pk if property else None,
        priority=priority,
    )
    return survey_request


@transaction.atomic
def set_boundary(survey_request, geometry_payload, actor):
    if actor.role != Role.SURVEY_MANAGER:
        raise PermissionDenied("Only a Survey Manager can define the catchment boundary.")
    if survey_request.status not in OPEN_REQUEST_STATUSES:
        raise Conflict(f"Request is {survey_request.status}; the boundary can no longer be changed.")
    geometry = parse_geometry(geometry_payload)
    boundary, created = CatchmentBoundary.objects.update_or_create(
        survey_request=survey_request,
        defaults={"geometry": geometry, "defined_by": actor},
    )
    if survey_request.status == SurveyRequestStatus.PENDING:
        survey_request.status = SurveyRequestStatus.PLANNING
        survey_request.save(update_fields=["status", "updated_at"])
    log_activity(
        actor,
        "catchment_boundary_defined" if created else "catchment_boundary_updated",
        "survey_request",
        survey_request.pk,
        area_km2=round(to_metric(geometry).area / 1_000_000, 3),
    )
    return boundary
