from django.conf import settings
from django.contrib.gis.db import models
from django.db.models import Q

from apps.scouting.models import Priority


class SurveyRequestStatus(models.TextChoices):
    PENDING = "PENDING", "Pending"
    PLANNING = "PLANNING", "Planning"
    IN_PROGRESS = "IN_PROGRESS", "In progress"
    REPORT_READY = "REPORT_READY", "Report ready"
    COMPLETED = "COMPLETED", "Completed"
    CANCELLED = "CANCELLED", "Cancelled"
    REUSED = "REUSED", "Reused existing report"


OPEN_REQUEST_STATUSES = (
    SurveyRequestStatus.PENDING,
    SurveyRequestStatus.PLANNING,
    SurveyRequestStatus.IN_PROGRESS,
)

# Blocks a second open study for the same target (includes awaiting forward).
ACTIVE_REQUEST_STATUSES = OPEN_REQUEST_STATUSES + (SurveyRequestStatus.REPORT_READY,)


class SurveyRequest(models.Model):
    """A request to study the catchment of exactly one target: an Area XOR a Property."""

    area = models.ForeignKey(
        "areas.Area",
        null=True,
        blank=True,
        on_delete=models.CASCADE,
        related_name="survey_requests",
    )
    property = models.ForeignKey(
        "properties.Property",
        null=True,
        blank=True,
        on_delete=models.CASCADE,
        related_name="survey_requests",
    )
    purpose = models.TextField(blank=True)
    priority = models.CharField(
        max_length=16, choices=Priority.choices, default=Priority.MEDIUM
    )
    instructions = models.TextField(blank=True)
    status = models.CharField(
        max_length=16,
        choices=SurveyRequestStatus.choices,
        default=SurveyRequestStatus.PENDING,
        db_index=True,
    )
    reuse_of = models.ForeignKey(
        "catchments.CatchmentReport",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="reused_by",
    )
    reuse_rationale = models.TextField(blank=True)
    requested_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="survey_requests"
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            models.CheckConstraint(
                condition=(
                    Q(area__isnull=False, property__isnull=True)
                    | Q(area__isnull=True, property__isnull=False)
                ),
                name="exactly_one_target",
            )
        ]
        indexes = [models.Index(fields=["status", "-created_at"])]

    def __str__(self):
        return f"SurveyRequest #{self.pk} [{self.status}]"

    def target_type(self):
        return "AREA" if self.area_id else "PROPERTY"

    def target_name(self):
        if self.area_id:
            return getattr(self.area, "name", f"Area {self.area_id}")
        return self.property.reference_name

    def effective_report(self):
        """The report that satisfies this request (own, or the reused one)."""
        try:
            return self.report
        except CatchmentReport.DoesNotExist:
            return self.reuse_of


class CatchmentBoundary(models.Model):
    survey_request = models.OneToOneField(
        SurveyRequest, on_delete=models.CASCADE, related_name="boundary"
    )
    geometry = models.MultiPolygonField(srid=4326, spatial_index=True)
    defined_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="catchment_boundaries",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"Boundary for request {self.survey_request_id}"


class CatchmentReport(models.Model):
    survey_request = models.OneToOneField(
        SurveyRequest, on_delete=models.CASCADE, related_name="report"
    )
    totals = models.JSONField(default=dict, blank=True)
    traffic_indicators = models.JSONField(default=dict, blank=True)
    opportunities = models.JSONField(default=list, blank=True)
    risks = models.JSONField(default=list, blank=True)
    coverage = models.JSONField(default=dict, blank=True)
    data_quality = models.JSONField(default=dict, blank=True)
    survey_date_range = models.JSONField(default=dict, blank=True)
    explanation = models.TextField(blank=True)
    ai_summary = models.TextField(null=True, blank=True)
    raw_snapshot = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    generated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="catchment_reports",
    )

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"CatchmentReport #{self.pk} for request {self.survey_request_id}"
