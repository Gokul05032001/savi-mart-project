from django.conf import settings
from django.db import models


class Priority(models.TextChoices):
    LOW = "LOW", "Low"
    MEDIUM = "MEDIUM", "Medium"
    HIGH = "HIGH", "High"
    URGENT = "URGENT", "Urgent"


class AssignmentStatus(models.TextChoices):
    PENDING = "PENDING", "Pending"
    IN_PROGRESS = "IN_PROGRESS", "In progress"
    COMPLETED = "COMPLETED", "Completed"
    CANCELLED = "CANCELLED", "Cancelled"


class ScoutingAssignment(models.Model):
    """A BD Manager asks a BD Executive to scout properties in an area / hotspot."""

    area = models.ForeignKey(
        "areas.Area", on_delete=models.CASCADE, related_name="scouting_assignments"
    )
    area_analysis = models.ForeignKey(
        "areas.AreaAnalysis",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="scouting_assignments",
    )
    hotspot = models.ForeignKey(
        "areas.AreaHotspot",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="scouting_assignments",
    )
    assigned_to = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="scouting_assignments",
    )
    assigned_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="created_scouting_assignments",
    )
    priority = models.CharField(
        max_length=16, choices=Priority.choices, default=Priority.MEDIUM
    )
    instructions = models.TextField(blank=True)
    notes = models.TextField(blank=True, help_text="Field notes added by the assignee.")
    due_date = models.DateField(null=True, blank=True)
    status = models.CharField(
        max_length=16,
        choices=AssignmentStatus.choices,
        default=AssignmentStatus.PENDING,
        db_index=True,
    )
    completed_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["status", "assigned_to"]),
            models.Index(fields=["-created_at"]),
        ]

    def __str__(self):
        return f"Scouting #{self.pk} area={self.area_id} -> user={self.assigned_to_id} [{self.status}]"
