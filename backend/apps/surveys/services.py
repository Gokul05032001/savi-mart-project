"""Survey workflow: lane tasks, field responses, review and catchment consolidation."""
import logging
from collections import Counter

from django.db import transaction
from django.utils import timezone
from rest_framework.exceptions import PermissionDenied, ValidationError

from apps.accounts.models import ActivityLog, Role
from apps.catchments import services as catchment_services
from apps.catchments.models import CatchmentReport, SurveyRequestStatus
from apps.properties.services import Conflict

from .models import SurveyResponse, SurveyTask, TaskStatus

logger = logging.getLogger(__name__)

T = TaskStatus

OPEN_REQUEST = (
    SurveyRequestStatus.PENDING,
    SurveyRequestStatus.PLANNING,
    SurveyRequestStatus.IN_PROGRESS,
)
# Task states in which the assignee may still enter data.
WORKABLE = (T.ASSIGNED, T.IN_PROGRESS, T.CORRECTION_REQUIRED)
# Task states in which the manager may still re-plan the lane.
REASSIGNABLE = (T.PENDING, T.ASSIGNED, T.IN_PROGRESS, T.CORRECTION_REQUIRED)
REVIEWABLE = (T.SUBMITTED, T.UNDER_REVIEW)

COUNT_FIELDS = [
    "houses_count",
    "apartment_buildings",
    "estimated_households",
    "grocery_shops",
    "supermarkets",
    "vegetable_shops",
    "pharmacies",
    "other_shops",
    "vacant_commercial",
]
SHOP_FIELDS = ["grocery_shops", "supermarkets", "vegetable_shops", "pharmacies", "other_shops"]
REQUIRED_FOR_SUBMIT = (
    ["survey_date", "road_type"] + COUNT_FIELDS + ["foot_traffic", "vehicle_traffic"]
)
COMPLETENESS_FIELDS = REQUIRED_FOR_SUBMIT + [
    "gps_location",
    "road_width",
    "road_condition",
    "accessibility",
    "parking",
    "public_transport",
    "pedestrian_access",
]
LEVEL_VALUE = {"LOW": 1, "MEDIUM": 2, "HIGH": 3}


def log_activity(actor, action, entity_type, entity_id, **metadata):
    return ActivityLog.objects.create(
        actor=actor if getattr(actor, "pk", None) else None,
        action=action,
        entity_type=entity_type,
        entity_id=str(entity_id),
        metadata=metadata,
    )


def _validate_survey_executive(user):
    if user is not None and (user.role != Role.SURVEY_EXECUTIVE or not user.is_active):
        raise ValidationError({"assigned_to": "Assignee must be an active Survey Executive."})


def _require_role(actor, role, message):
    if actor.role != role:
        raise PermissionDenied(message)


# --------------------------------------------------------------------------- #
# Tasks
# --------------------------------------------------------------------------- #
@transaction.atomic
def create_task(actor, survey_request, assigned_to=None, **fields):
    _require_role(actor, Role.SURVEY_MANAGER, "Only a Survey Manager can create survey tasks.")
    if survey_request.status not in OPEN_REQUEST:
        raise Conflict(f"Catchment request is {survey_request.status}; lanes cannot be added.")
    _validate_survey_executive(assigned_to)
    task = SurveyTask.objects.create(
        survey_request=survey_request,
        assigned_to=assigned_to,
        assigned_by=actor,
        status=T.ASSIGNED if assigned_to else T.PENDING,
        **fields,
    )
    if survey_request.status != SurveyRequestStatus.IN_PROGRESS:
        survey_request.status = SurveyRequestStatus.IN_PROGRESS
        survey_request.save(update_fields=["status", "updated_at"])
    log_activity(
        actor,
        "survey_task_created",
        "survey_task",
        task.pk,
        survey_request_id=survey_request.pk,
        assigned_to=assigned_to.pk if assigned_to else None,
    )
    return task


@transaction.atomic
def update_task(task, actor, data):
    _require_role(actor, Role.SURVEY_MANAGER, "Only a Survey Manager can update survey tasks.")
    if task.status in (T.APPROVED, T.REJECTED):
        raise Conflict(f"A {task.status} lane can no longer be changed.")
    changes = {}
    if "assigned_to" in data:
        new = data["assigned_to"]
        _validate_survey_executive(new)
        if (new.pk if new else None) != task.assigned_to_id:
            if task.status not in REASSIGNABLE:
                raise Conflict(f"A lane in {task.status} cannot be reassigned.")
            if new is None and task.status in (T.IN_PROGRESS, T.CORRECTION_REQUIRED):
                raise ValidationError({"assigned_to": "A lane in progress must keep an assignee."})
            changes["assigned_to"] = new.pk if new else None
            task.assigned_to = new
            if task.status in (T.PENDING, T.ASSIGNED):
                task.status = T.ASSIGNED if new else T.PENDING
    for field in ("lane_name", "lane_geometry", "priority", "due_date", "instructions"):
        if field in data:
            setattr(task, field, data[field])
            changes[field] = "updated"
    if changes:
        task.save()
        log_activity(actor, "survey_task_updated", "survey_task", task.pk, changes=changes)
    return task


# --------------------------------------------------------------------------- #
# Responses
# --------------------------------------------------------------------------- #
def get_response(task):
    try:
        return task.response
    except SurveyResponse.DoesNotExist:
        return None


def _ensure_task_owner(task, actor):
    if actor.role != Role.SURVEY_EXECUTIVE or task.assigned_to_id != actor.pk:
        raise PermissionDenied("This survey task is not assigned to you.")


def _ensure_editable(response):
    if not response.is_draft:
        raise Conflict("This response has been submitted and can no longer be edited.")


@transaction.atomic
def save_response(actor, task, data, response=None):
    """Create or update a draft response. Returns (response, created)."""
    _ensure_task_owner(task, actor)
    response = response or get_response(task)
    created = response is None
    if created:
        if task.status not in WORKABLE:
            raise Conflict(f"Task is {task.status}; no response can be started.")
        response = SurveyResponse(task=task, is_draft=True)
    else:
        _ensure_editable(response)
        if task.status not in WORKABLE:
            raise Conflict(f"Task is {task.status}; the response cannot be edited.")
    for field, value in data.items():
        setattr(response, field, value)
    response.save()
    if task.status == T.ASSIGNED:
        task.status = T.IN_PROGRESS
        task.save(update_fields=["status", "updated_at"])
    log_activity(
        actor,
        "survey_response_created" if created else "survey_response_saved",
        "survey_response",
        response.pk,
        task_id=task.pk,
    )
    return response, created


def missing_for_submit(response):
    missing = []
    for field in REQUIRED_FOR_SUBMIT:
        value = getattr(response, field)
        if value is None or value == "":
            missing.append(field)
    return missing


@transaction.atomic
def submit_response(response, actor):
    task = response.task
    _ensure_task_owner(task, actor)
    _ensure_editable(response)
    if task.status not in WORKABLE:
        raise Conflict(f"Task is {task.status}; it cannot be submitted.")
    missing = missing_for_submit(response)
    if missing:
        raise ValidationError({field: "Required to submit." for field in missing})
    response.is_draft = False
    response.submitted_at = timezone.now()
    response.save(update_fields=["is_draft", "submitted_at", "updated_at"])
    task.status = T.SUBMITTED
    task.save(update_fields=["status", "updated_at"])
    log_activity(
        actor,
        "survey_response_submitted",
        "survey_response",
        response.pk,
        task_id=task.pk,
        survey_request_id=task.survey_request_id,
    )
    return response


@transaction.atomic
def discard_draft(response, actor):
    """Delete a saved draft so the executive can start the lane again."""
    task = response.task
    _ensure_task_owner(task, actor)
    if not response.is_draft:
        raise Conflict("Only draft responses can be deleted. Submitted surveys stay on record.")
    if task.status not in WORKABLE:
        raise Conflict(f"Task is {task.status}; this draft cannot be deleted.")
    response_id = response.pk
    task_id = task.pk
    request_id = task.survey_request_id
    previous_status = task.status
    response.delete()
    # Fresh start after an in-progress draft; keep correction status so the lane stays open.
    if previous_status == T.IN_PROGRESS:
        task.status = T.ASSIGNED
        task.save(update_fields=["status", "updated_at"])
    log_activity(
        actor,
        "survey_draft_discarded",
        "survey_response",
        response_id,
        task_id=task_id,
        survey_request_id=request_id,
        previous_status=previous_status,
    )
    return task


DECISIONS = {
    "approve": T.APPROVED,
    "approved": T.APPROVED,
    "correction_required": T.CORRECTION_REQUIRED,
    "correction": T.CORRECTION_REQUIRED,
    "reject": T.REJECTED,
    "rejected": T.REJECTED,
}


def normalize_decision(value):
    key = (value or "").strip().lower()
    if key not in DECISIONS:
        raise ValidationError({"decision": "Use one of: approve, correction_required, reject."})
    return DECISIONS[key]


@transaction.atomic
def review_response(response, actor, decision, comment=""):
    _require_role(actor, Role.SURVEY_MANAGER, "Only a Survey Manager can review responses.")
    task = response.task
    new_status = normalize_decision(decision)
    if response.is_draft or task.status not in REVIEWABLE:
        raise Conflict("Only submitted responses awaiting review can be reviewed.")
    if new_status != T.APPROVED and not (comment or "").strip():
        raise ValidationError({"comment": "A comment is required for correction or rejection."})

    response.review_comment = comment or ""
    response.reviewed_by = actor
    response.reviewed_at = timezone.now()
    if new_status == T.CORRECTION_REQUIRED:
        response.is_draft = True  # re-opened for the executive
    response.save(update_fields=["review_comment", "reviewed_by", "reviewed_at", "is_draft", "updated_at"])
    task.status = new_status
    task.save(update_fields=["status", "updated_at"])
    log_activity(
        actor,
        f"survey_response_{new_status.lower()}",
        "survey_response",
        response.pk,
        task_id=task.pk,
        survey_request_id=task.survey_request_id,
        comment=comment or "",
    )
    return response


# --------------------------------------------------------------------------- #
# Consolidation -> CatchmentReport
# --------------------------------------------------------------------------- #
def _filled(response, field):
    value = getattr(response, field)
    return value is not None and value != ""


def _level_label(values):
    scores = [LEVEL_VALUE[v] for v in values if v in LEVEL_VALUE]
    if not scores:
        return None
    avg = sum(scores) / len(scores)
    return "LOW" if avg < 5 / 3 else "MEDIUM" if avg < 7 / 3 else "HIGH"


def _distribution(responses, field):
    return dict(Counter(getattr(r, field) for r in responses if getattr(r, field)))


def _snapshot(task, response):
    def clean(v):
        if hasattr(v, "isoformat"):
            return v.isoformat()
        if hasattr(v, "quantize"):
            return float(v)
        return v

    data = {f: clean(getattr(response, f)) for f in COMPLETENESS_FIELDS if f != "gps_location"}
    gps = response.gps_location
    data["gps_location"] = [gps.x, gps.y] if gps else None
    data.update(
        {
            "task_id": task.pk,
            "lane_name": task.lane_name,
            "response_id": response.pk,
            "notes": response.notes,
            "photo_count": response.photos.count(),
        }
    )
    return data


def consolidate(tasks, approved):
    """Pure aggregation of approved lane responses into report fields.

    ``approved`` is a list of (task, response) tuples.
    """
    responses = [r for _, r in approved]
    totals = {f: sum(getattr(r, f) or 0 for r in responses) for f in COUNT_FIELDS}
    total_shops = sum(totals[f] for f in SHOP_FIELDS)
    totals["total_shops"] = total_shops
    totals["lanes_surveyed"] = len(responses)
    households = totals["estimated_households"]
    totals["households_per_shop"] = round(households / total_shops, 1) if total_shops else None
    totals["shops_per_1000_households"] = (
        round(total_shops * 1000 / households, 1) if households else None
    )
    commercial_units = total_shops + totals["vacant_commercial"]
    totals["commercial_vacancy_rate"] = (
        round(totals["vacant_commercial"] / commercial_units, 3) if commercial_units else None
    )

    widths = [float(r.road_width) for r in responses if r.road_width is not None]
    foot_level = _level_label([r.foot_traffic for r in responses])
    vehicle_level = _level_label([r.vehicle_traffic for r in responses])
    traffic = {
        "foot_traffic": _distribution(responses, "foot_traffic"),
        "foot_traffic_level": foot_level,
        "vehicle_traffic": _distribution(responses, "vehicle_traffic"),
        "vehicle_traffic_level": vehicle_level,
        "parking": _distribution(responses, "parking"),
        "public_transport": _distribution(responses, "public_transport"),
        "pedestrian_access": _distribution(responses, "pedestrian_access"),
        "road_condition": _distribution(responses, "road_condition"),
        "accessibility": _distribution(responses, "accessibility"),
        "avg_road_width_ft": round(sum(widths) / len(widths), 1) if widths else None,
    }

    non_rejected = [t for t in tasks if t.status != T.REJECTED]
    lanes_total = len(non_rejected)
    ratio = round(len(approved) / lanes_total, 3) if lanes_total else 0.0
    coverage = {
        "lanes_total": lanes_total,
        "lanes_approved": len(approved),
        "lanes_rejected": len(tasks) - lanes_total,
        "lanes_outstanding": lanes_total - len(approved),
        "ratio": ratio,
        "is_partial": len(approved) < lanes_total,
        "lanes": [{"task_id": t.pk, "lane_name": t.lane_name, "status": t.status} for t in tasks],
    }

    field_scores = [
        (sum(1 for f in COMPLETENESS_FIELDS if _filled(r, f)) + (1 if r.photos.exists() else 0))
        / (len(COMPLETENESS_FIELDS) + 1)
        for r in responses
    ]
    field_completeness = sum(field_scores) / len(field_scores) if field_scores else 0.0
    missing_fields = {}
    for r in responses:
        for f in COMPLETENESS_FIELDS:
            if not _filled(r, f):
                missing_fields[f] = missing_fields.get(f, 0) + 1
    photos_total = sum(r.photos.count() for r in responses)
    warnings = []
    if coverage["is_partial"]:
        warnings.append(
            f"Only {len(approved)} of {lanes_total} lanes are approved; figures understate the catchment."
        )
    if any(not r.photos.exists() for r in responses):
        warnings.append("Some approved lanes have no photo evidence.")
    data_quality = {
        # `completeness` drives the reuse policy: field completeness x lane coverage.
        "completeness": round(field_completeness * ratio, 3),
        "field_completeness": round(field_completeness, 3),
        "lane_coverage": ratio,
        "photos_total": photos_total,
        "missing_fields": missing_fields,
        "warnings": warnings,
    }

    dates = sorted(r.survey_date for r in responses)
    date_range = {"start": dates[0].isoformat(), "end": dates[-1].isoformat()} if dates else {}

    opportunities, risks = [], []
    supermarkets = totals["supermarkets"]
    if supermarkets == 0 and households >= 1000:
        opportunities.append(f"No supermarket in the surveyed lanes serving about {households} households")
    if foot_level == "HIGH":
        opportunities.append("High foot traffic along surveyed lanes")
    if totals["apartment_buildings"] >= 10:
        opportunities.append(
            f"{totals['apartment_buildings']} apartment buildings give dense, repeat demand"
        )
    if "GOOD" in traffic["public_transport"] or "EXCELLENT" in traffic["public_transport"]:
        opportunities.append("Good public transport access supports footfall")
    if households and total_shops and totals["households_per_shop"] >= 60:
        opportunities.append(f"Under-served: about {totals['households_per_shop']:.0f} households per shop")
    if supermarkets >= 2:
        risks.append(f"{supermarkets} supermarkets already operate in the catchment")
    if households and totals["grocery_shops"] * 1000 / households > 8:
        risks.append("Dense neighbourhood grocery competition")
    if (totals["commercial_vacancy_rate"] or 0) > 0.2:
        risks.append(f"High commercial vacancy ({totals['commercial_vacancy_rate']:.0%})")
    if foot_level == "LOW":
        risks.append("Low foot traffic along surveyed lanes")
    if vehicle_level == "HIGH" and (
        traffic["parking"].get("NONE", 0) + traffic["parking"].get("LIMITED", 0) >= len(responses) / 2
    ):
        risks.append("Heavy vehicle traffic but limited parking")
    if traffic["road_condition"].get("POOR", 0) >= max(1, len(responses) / 2):
        risks.append("Road condition is poor on most lanes")
    if coverage["is_partial"]:
        risks.append(f"Partial coverage: {len(approved)} of {lanes_total} lanes approved")

    explanation = (
        f"Consolidated from {len(approved)} approved lane(s): about {households} households "
        f"({totals['houses_count']} houses, {totals['apartment_buildings']} apartment buildings) and "
        f"{total_shops} shops ({supermarkets} supermarkets, {totals['grocery_shops']} grocery), "
        f"with {totals['vacant_commercial']} vacant commercial units. "
        f"Foot traffic is {foot_level or 'n/a'} and vehicle traffic {vehicle_level or 'n/a'}. "
        f"Data completeness is {data_quality['completeness']:.0%}."
    )
    return {
        "totals": totals,
        "traffic_indicators": traffic,
        "opportunities": opportunities,
        "risks": risks,
        "coverage": coverage,
        "data_quality": data_quality,
        "survey_date_range": date_range,
        "explanation": explanation,
    }


# Lane statuses that already have field data a manager may force-include.
_FORCE_INCLUDE_STATUSES = (
    T.APPROVED,
    T.SUBMITTED,
    T.UNDER_REVIEW,
    T.IN_PROGRESS,
    T.CORRECTION_REQUIRED,
)


@transaction.atomic
def generate_catchment_report(survey_request, actor, force=False):
    """Build a CatchmentReport from lane surveys.

    Normal mode: only APPROVED lanes.
    Force mode (Survey Manager choice): include any lane with a non-draft
    response, even if not approved / missing photos, and mark the report.
    """
    _require_role(actor, Role.SURVEY_MANAGER, "Only a Survey Manager can generate catchment reports.")
    if survey_request.status not in (
        SurveyRequestStatus.PLANNING,
        SurveyRequestStatus.IN_PROGRESS,
        SurveyRequestStatus.REPORT_READY,
        SurveyRequestStatus.COMPLETED,
    ):
        raise Conflict(
            f"Request is {survey_request.status}; reports can only be generated from "
            "PLANNING, IN_PROGRESS, REPORT_READY or COMPLETED requests."
        )
    tasks = list(
        survey_request.tasks.select_related("response").prefetch_related("response__photos").order_by("id")
    )
    included = []
    for task in tasks:
        response = get_response(task)
        if response is None or response.is_draft:
            continue
        if force:
            if task.status in _FORCE_INCLUDE_STATUSES or task.status == T.APPROVED:
                included.append((task, response))
        elif task.status == T.APPROVED:
            included.append((task, response))

    if not included:
        if force:
            raise ValidationError(
                {
                    "detail": (
                        "Force generate needs at least one lane with a submitted "
                        "(non-draft) survey response."
                    )
                }
            )
        raise ValidationError(
            {"detail": "At least one approved lane is required to generate a report. Use Force generate to proceed with submitted lanes."}
        )

    # When forcing, auto-approve included non-approved lanes so the pipeline closes cleanly.
    if force:
        for task, response in included:
            if task.status != T.APPROVED:
                previous = task.status
                task.status = T.APPROVED
                task.save(update_fields=["status", "updated_at"])
                response.review_comment = (
                    (response.review_comment or "")
                    + f"\n[Force-approved by {actor.effective_name} for report generation]"
                ).strip()
                response.reviewed_by = actor
                response.reviewed_at = timezone.now()
                response.save(
                    update_fields=["review_comment", "reviewed_by", "reviewed_at", "updated_at"]
                )
                log_activity(
                    actor,
                    "survey_force_approved",
                    "survey_task",
                    task.pk,
                    previous_status=previous,
                    survey_request_id=survey_request.pk,
                )

    result = consolidate(tasks, included)
    if force:
        result["data_quality"] = dict(result.get("data_quality") or {})
        warnings = list(result["data_quality"].get("warnings") or [])
        warnings.insert(
            0,
            "Force-generated by Survey Manager — may include lanes that were not fully reviewed or lack photos.",
        )
        result["data_quality"]["warnings"] = warnings
        result["data_quality"]["forced"] = True
        result["data_quality"]["forced_by"] = actor.effective_name
        result["coverage"] = dict(result.get("coverage") or {})
        result["coverage"]["forced"] = True
        result["explanation"] = (
            "[FORCE GENERATED] " + (result.get("explanation") or "")
        ).strip()

    result["raw_snapshot"] = {
        "lanes": [_snapshot(t, r) for t, r in included],
        "forced": bool(force),
    }
    report, created = CatchmentReport.objects.update_or_create(
        survey_request=survey_request,
        defaults={**result, "generated_by": actor},
    )
    # Preview for Survey Manager first — BD Manager only sees it after Forward.
    if survey_request.status != SurveyRequestStatus.COMPLETED:
        survey_request.status = SurveyRequestStatus.REPORT_READY
        survey_request.save(update_fields=["status", "updated_at"])
    log_activity(
        actor,
        "catchment_report_force_generated"
        if force
        else ("catchment_report_generated" if created else "catchment_report_regenerated"),
        "catchment_report",
        report.pk,
        survey_request_id=survey_request.pk,
        lanes_included=len(included),
        lanes_total=result["coverage"]["lanes_total"],
        forced=bool(force),
        awaiting_forward=survey_request.status == SurveyRequestStatus.REPORT_READY,
    )
    return report
