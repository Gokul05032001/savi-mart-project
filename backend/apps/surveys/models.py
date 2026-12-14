from django.conf import settings
from django.contrib.gis.db import models
from django.utils import timezone

from apps.scouting.models import Priority


class TaskStatus(models.TextChoices):
    PENDING = "PENDING", "Pending"
    ASSIGNED = "ASSIGNED", "Assigned"
    IN_PROGRESS = "IN_PROGRESS", "In progress"
    SUBMITTED = "SUBMITTED", "Submitted"
    UNDER_REVIEW = "UNDER_REVIEW", "Under review"
    CORRECTION_REQUIRED = "CORRECTION_REQUIRED", "Correction required"
    APPROVED = "APPROVED", "Approved"
    REJECTED = "REJECTED", "Rejected"


class RoadCondition(models.TextChoices):
    GOOD = "GOOD", "Good"
    FAIR = "FAIR", "Fair"
    POOR = "POOR", "Poor"


class Accessibility(models.TextChoices):
    EXCELLENT = "EXCELLENT", "Excellent"
    GOOD = "GOOD", "Good"
    FAIR = "FAIR", "Fair"
    POOR = "POOR", "Poor"


class TrafficLevel(models.TextChoices):
    LOW = "LOW", "Low"
    MEDIUM = "MEDIUM", "Medium"
    HIGH = "HIGH", "High"


class ParkingLevel(models.TextChoices):
    NONE = "NONE", "None"
    LIMITED = "LIMITED", "Limited"
    ADEQUATE = "ADEQUATE", "Adequate"
    AMPLE = "AMPLE", "Ample"


class TransportLevel(models.TextChoices):
    NONE = "NONE", "None"
    LIMITED = "LIMITED", "Limited"
    GOOD = "GOOD", "Good"
    EXCELLENT = "EXCELLENT", "Excellent"


class PedestrianAccess(models.TextChoices):
    POOR = "POOR", "Poor"
    FAIR = "FAIR", "Fair"
    GOOD = "GOOD", "Good"
    EXCELLENT = "EXCELLENT", "Excellent"


class PhotoCategory(models.TextChoices):
    ROAD = "ROAD", "Road"
    BUILDING = "BUILDING", "Building"
    SHOP = "SHOP", "Shop"
    TRAFFIC = "TRAFFIC", "Traffic"
    OTHER = "OTHER", "Other"


class SurveyTask(models.Model):
    """One lane (street / block) of a catchment survey assigned to a Survey Executive."""

    survey_request = models.ForeignKey(
        "catchments.SurveyRequest", on_delete=models.CASCADE, related_name="tasks"
    )
    lane_name = models.CharField(max_length=255)
    lane_geometry = models.GeometryField(srid=4326, null=True, blank=True, spatial_index=True)
    assigned_to = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="survey_tasks",
    )
    assigned_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="assigned_survey_tasks",
    )
    priority = models.CharField(
        max_length=16, choices=Priority.choices, default=Priority.MEDIUM
    )
    due_date = models.DateField(null=True, blank=True)
    instructions = models.TextField(blank=True)
    status = models.CharField(
        max_length=24, choices=TaskStatus.choices, default=TaskStatus.PENDING, db_index=True
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["assigned_to", "status"])]

    def __str__(self):
        return f"{self.lane_name} [{self.status}]"


class SurveyResponse(models.Model):
    task = models.OneToOneField(SurveyTask, on_delete=models.CASCADE, related_name="response")
    gps_location = models.PointField(srid=4326, null=True, blank=True)
    survey_date = models.DateField(default=timezone.localdate)

    # Road
    road_type = models.CharField(max_length=64, blank=True)
    road_width = models.DecimalField(
        max_digits=6, decimal_places=2, null=True, blank=True, help_text="Feet"
    )
    road_condition = models.CharField(max_length=16, choices=RoadCondition.choices, blank=True)
    accessibility = models.CharField(max_length=16, choices=Accessibility.choices, blank=True)

    # Residential
    houses_count = models.PositiveIntegerField(null=True, blank=True)
    apartment_buildings = models.PositiveIntegerField(null=True, blank=True)
    estimated_households = models.PositiveIntegerField(null=True, blank=True)

    # Commercial
    grocery_shops = models.PositiveIntegerField(null=True, blank=True)
    supermarkets = models.PositiveIntegerField(null=True, blank=True)
    vegetable_shops = models.PositiveIntegerField(null=True, blank=True)
    pharmacies = models.PositiveIntegerField(null=True, blank=True)
    other_shops = models.PositiveIntegerField(null=True, blank=True)
    vacant_commercial = models.PositiveIntegerField(null=True, blank=True)

    # Movement
    foot_traffic = models.CharField(max_length=16, choices=TrafficLevel.choices, blank=True)
    vehicle_traffic = models.CharField(max_length=16, choices=TrafficLevel.choices, blank=True)
    parking = models.CharField(max_length=16, choices=ParkingLevel.choices, blank=True)
    public_transport = models.CharField(max_length=16, choices=TransportLevel.choices, blank=True)
    pedestrian_access = models.CharField(max_length=16, choices=PedestrianAccess.choices, blank=True)

    notes = models.TextField(blank=True)
    is_draft = models.BooleanField(default=True)
    review_comment = models.TextField(blank=True)
    reviewed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="reviewed_survey_responses",
    )
    reviewed_at = models.DateTimeField(null=True, blank=True)
    local_draft_key = models.CharField(
        max_length=64, null=True, blank=True, unique=True, help_text="Offline sync id"
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    submitted_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-updated_at"]

    def __str__(self):
        return f"Response for task {self.task_id} ({'draft' if self.is_draft else 'submitted'})"


class SurveyPhoto(models.Model):
    response = models.ForeignKey(SurveyResponse, on_delete=models.CASCADE, related_name="photos")
    image = models.ImageField(upload_to="survey_photos/%Y/%m/")
    category = models.CharField(
        max_length=16, choices=PhotoCategory.choices, default=PhotoCategory.OTHER
    )
    caption = models.CharField(max_length=255, blank=True)
    uploaded_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["uploaded_at", "id"]

    def __str__(self):
        return f"Photo {self.pk} ({self.category})"
