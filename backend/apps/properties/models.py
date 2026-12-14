from django.conf import settings
from django.contrib.gis.db import models


class PropertyStatus(models.TextChoices):
    DRAFT = "DRAFT", "Draft"
    SUBMITTED = "SUBMITTED", "Submitted"
    UNDER_REVIEW = "UNDER_REVIEW", "Under review"
    MORE_INFO_REQUIRED = "MORE_INFO_REQUIRED", "More info required"
    SHORTLISTED = "SHORTLISTED", "Shortlisted"
    CATCHMENT_STUDY_REQUESTED = "CATCHMENT_STUDY_REQUESTED", "Catchment study requested"
    CATCHMENT_STUDY_COMPLETED = "CATCHMENT_STUDY_COMPLETED", "Catchment study completed"
    APPROVED = "APPROVED", "Approved"
    ON_HOLD = "ON_HOLD", "On hold"
    REJECTED = "REJECTED", "Rejected"
    RECOMMENDED_FOR_EXPANSION = "RECOMMENDED_FOR_EXPANSION", "Recommended for expansion"


class OccupancyStatus(models.TextChoices):
    VACANT = "VACANT", "Vacant"
    OCCUPIED = "OCCUPIED", "Occupied"


class Property(models.Model):
    reference_name = models.CharField(max_length=255)
    address = models.TextField(blank=True)
    locality = models.CharField(max_length=120, blank=True)
    pincode = models.CharField(max_length=10, blank=True, db_index=True)
    # geography=True keeps EPSG:4326 storage but allows metre-based D() lookups
    # (dwithin / distance) for the duplicate-proximity check.
    location = models.PointField(srid=4326, geography=True, spatial_index=True)
    monthly_rent = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)
    building_area_sqft = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    frontage_ft = models.DecimalField(max_digits=8, decimal_places=2, null=True, blank=True)
    floor = models.CharField(max_length=32, blank=True)
    road_width_ft = models.DecimalField(max_digits=8, decimal_places=2, null=True, blank=True)
    road_accessibility = models.CharField(
        max_length=32, blank=True, help_text="e.g. EXCELLENT / GOOD / FAIR / POOR"
    )
    parking_available = models.BooleanField(default=False)
    property_type = models.CharField(max_length=64, blank=True)
    occupancy_status = models.CharField(
        max_length=16, choices=OccupancyStatus.choices, default=OccupancyStatus.VACANT
    )
    owner_contact = models.CharField(max_length=120, null=True, blank=True)
    comments = models.TextField(blank=True)
    status = models.CharField(
        max_length=32, choices=PropertyStatus.choices, default=PropertyStatus.DRAFT, db_index=True
    )
    is_draft = models.BooleanField(default=True)
    rent_is_mock = models.BooleanField(default=False)
    scouting_assignment = models.ForeignKey(
        "scouting.ScoutingAssignment",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="properties",
    )
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="properties"
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name_plural = "properties"
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["status", "-created_at"]),
            models.Index(fields=["created_by", "status"]),
        ]

    def __str__(self):
        return f"{self.reference_name} [{self.status}]"

    def latest_evaluation(self):
        # Honours prefetch_related("evaluations") when present.
        evaluations = list(self.evaluations.all())
        if not evaluations:
            return None
        return max(evaluations, key=lambda e: (e.created_at, e.pk))


class PropertyPhoto(models.Model):
    property = models.ForeignKey(Property, on_delete=models.CASCADE, related_name="photos")
    image = models.ImageField(upload_to="property_photos/%Y/%m/")
    caption = models.CharField(max_length=255, blank=True)
    uploaded_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["uploaded_at", "id"]

    def __str__(self):
        return f"Photo {self.pk} of property {self.property_id}"


class PropertyEvaluation(models.Model):
    property = models.ForeignKey(Property, on_delete=models.CASCADE, related_name="evaluations")
    score = models.FloatField()
    component_scores = models.JSONField(default=dict, blank=True)
    strengths = models.JSONField(default=list, blank=True)
    risks = models.JSONField(default=list, blank=True)
    opportunities = models.JSONField(default=list, blank=True)
    nearby_competition = models.JSONField(default=dict, blank=True)
    catchment_indicators = models.JSONField(default=dict, blank=True)
    distance_to_stores = models.JSONField(default=dict, blank=True)
    recommendation = models.CharField(max_length=32, blank=True)
    explanation = models.TextField(blank=True)
    ai_summary = models.TextField(null=True, blank=True)
    raw_snapshot = models.JSONField(default=dict, blank=True)
    data_sources = models.JSONField(default=list, blank=True)
    is_demo_data = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at", "-id"]

    def __str__(self):
        return f"Evaluation {self.pk} property={self.property_id} score={self.score}"


class PropertyStatusHistory(models.Model):
    property = models.ForeignKey(
        Property, on_delete=models.CASCADE, related_name="status_history"
    )
    previous_status = models.CharField(max_length=32, blank=True)
    new_status = models.CharField(max_length=32)
    changed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="property_status_changes",
    )
    reason = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name_plural = "property status history"
        ordering = ["-created_at", "-id"]

    def __str__(self):
        return f"{self.property_id}: {self.previous_status} -> {self.new_status}"
