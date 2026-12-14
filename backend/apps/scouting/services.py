"""Business logic for scouting assignments."""
import logging

from django.db import transaction
from django.utils import timezone
from rest_framework.exceptions import PermissionDenied, ValidationError

from apps.accounts.models import ActivityLog, Role

from .models import AssignmentStatus, ScoutingAssignment

logger = logging.getLogger(__name__)

# Allowed status transitions (manager can additionally re-open a completed assignment).
TRANSITIONS = {
    AssignmentStatus.PENDING: {AssignmentStatus.IN_PROGRESS, AssignmentStatus.CANCELLED},
    AssignmentStatus.IN_PROGRESS: {AssignmentStatus.COMPLETED, AssignmentStatus.CANCELLED},
    AssignmentStatus.COMPLETED: set(),
    AssignmentStatus.CANCELLED: set(),
}
MANAGER_EXTRA_TRANSITIONS = {
    AssignmentStatus.COMPLETED: {AssignmentStatus.IN_PROGRESS},
}
MANAGER_ONLY_FIELDS = {"priority", "instructions", "due_date", "assigned_to"}
EXECUTIVE_ALLOWED_STATUSES = {AssignmentStatus.IN_PROGRESS, AssignmentStatus.COMPLETED}


def log_activity(actor, action, entity_type, entity_id, **metadata):
    return ActivityLog.objects.create(
        actor=actor if getattr(actor, "pk", None) else None,
        action=action,
        entity_type=entity_type,
        entity_id=str(entity_id),
        metadata=metadata,
    )


def _validate_assignee(user):
    if user.role != Role.BD_EXECUTIVE or not user.is_active:
        raise ValidationError({"assigned_to": "Assignee must be an active BD Executive."})


def _resolve_links(area, area_analysis, hotspot):
    """Validate / back-fill the area <-> analysis <-> hotspot relationships."""
    if hotspot is not None:
        if area_analysis is None:
            area_analysis = hotspot.analysis
        elif hotspot.analysis_id != area_analysis.pk:
            raise ValidationError({"hotspot": "Hotspot does not belong to the given analysis."})
    if area_analysis is not None and area_analysis.area_id != area.pk:
        raise ValidationError({"area_analysis": "Analysis does not belong to the given area."})
    return area_analysis, hotspot


@transaction.atomic
def create_assignment(
    *,
    assigned_by,
    area,
    assigned_to,
    area_analysis=None,
    hotspot=None,
    priority="MEDIUM",
    instructions="",
    due_date=None,
):
    _validate_assignee(assigned_to)
    area_analysis, hotspot = _resolve_links(area, area_analysis, hotspot)
    if due_date and due_date < timezone.localdate():
        raise ValidationError({"due_date": "Due date cannot be in the past."})
    assignment = ScoutingAssignment.objects.create(
        area=area,
        area_analysis=area_analysis,
        hotspot=hotspot,
        assigned_to=assigned_to,
        assigned_by=assigned_by,
        priority=priority,
        instructions=instructions,
        due_date=due_date,
    )
    log_activity(
        assigned_by,
        "scouting_assignment_created",
        "scouting_assignment",
        assignment.pk,
        area_id=area.pk,
        assigned_to=assigned_to.pk,
        hotspot_id=hotspot.pk if hotspot else None,
        priority=priority,
    )
    return assignment


@transaction.atomic
def update_assignment(assignment, actor, data):
    """Apply a PATCH. Executives may only touch status/notes on their own assignment."""
    is_manager = actor.role == Role.BD_MANAGER
    if not is_manager:
        if actor.role != Role.BD_EXECUTIVE or assignment.assigned_to_id != actor.pk:
            raise PermissionDenied("You can only update your own assignments.")
        forbidden = MANAGER_ONLY_FIELDS & set(data)
        if forbidden:
            raise PermissionDenied(
                f"Only a BD Manager can change: {', '.join(sorted(forbidden))}."
            )
        if assignment.status == AssignmentStatus.CANCELLED:
            raise ValidationError({"status": "This assignment was cancelled."})

    changes = {}

    if "assigned_to" in data:
        _validate_assignee(data["assigned_to"])
        if data["assigned_to"].pk != assignment.assigned_to_id:
            changes["assigned_to"] = data["assigned_to"].pk
            assignment.assigned_to = data["assigned_to"]

    for field in ("priority", "instructions", "due_date", "notes"):
        if field in data and getattr(assignment, field) != data[field]:
            changes[field] = str(data[field]) if data[field] is not None else None
            setattr(assignment, field, data[field])

    if "status" in data and data["status"] != assignment.status:
        new_status = data["status"]
        allowed = set(TRANSITIONS.get(assignment.status, set()))
        if is_manager:
            allowed |= MANAGER_EXTRA_TRANSITIONS.get(assignment.status, set())
        elif new_status not in EXECUTIVE_ALLOWED_STATUSES:
            raise PermissionDenied("Executives can only mark an assignment in progress or completed.")
        if new_status not in allowed:
            raise ValidationError(
                {"status": f"Cannot move from {assignment.status} to {new_status}."}
            )
        changes["status"] = {"from": assignment.status, "to": new_status}
        assignment.status = new_status
        assignment.completed_at = timezone.now() if new_status == AssignmentStatus.COMPLETED else None

    if changes:
        assignment.save()
        log_activity(
            actor,
            "scouting_assignment_updated",
            "scouting_assignment",
            assignment.pk,
            changes=changes,
        )
    return assignment


def start_assignment_if_pending(assignment, actor):
    """Called when a property is registered against an assignment."""
    if assignment is not None and assignment.status == AssignmentStatus.PENDING:
        assignment.status = AssignmentStatus.IN_PROGRESS
        assignment.save(update_fields=["status", "updated_at"])
        log_activity(
            actor,
            "scouting_assignment_started",
            "scouting_assignment",
            assignment.pk,
            via="property_registered",
        )
