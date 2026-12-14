from django.conf import settings
from django.contrib.gis.db import models as gis_models
from django.db import models


class SelectionType(models.TextChoices):
    PINCODE = "PINCODE", "Pincode"
    LOCALITY = "LOCALITY", "Locality"
    GRID = "GRID", "Grid cells"
    MANUAL = "MANUAL", "Manual polygon"
    APPROXIMATE = "APPROXIMATE", "Approximate point"


class AnalysisStatus(models.TextChoices):
    PENDING = "PENDING", "Pending"
    PROCESSING = "PROCESSING", "Processing"
    COMPLETED = "COMPLETED", "Completed"
    FAILED = "FAILED", "Failed"


class Area(models.Model):
    name = models.CharField(max_length=255)
    pincode = models.CharField(max_length=10, blank=True, null=True, db_index=True)
    locality = models.CharField(max_length=255, blank=True, null=True)
    selection_type = models.CharField(max_length=20, choices=SelectionType.choices)
    center = gis_models.PointField(srid=4326, geography=True)
    bbox = gis_models.PolygonField(srid=4326, null=True, blank=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        related_name="areas_created",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return self.name


class AreaBoundary(models.Model):
    area = models.OneToOneField(Area, on_delete=models.CASCADE, related_name="boundary")
    geometry = gis_models.MultiPolygonField(srid=4326)
    source = models.CharField(max_length=64)
    is_approximate = models.BooleanField(default=False)
    attribution = models.TextField(blank=True)

    class Meta:
        verbose_name_plural = "area boundaries"

    def __str__(self):
        return f"Boundary for {self.area_id}"


class AreaAnalysis(models.Model):
    area = models.ForeignKey(Area, on_delete=models.CASCADE, related_name="analyses")
    status = models.CharField(
        max_length=20, choices=AnalysisStatus.choices, default=AnalysisStatus.PENDING, db_index=True
    )
    overall_score = models.FloatField(null=True, blank=True)
    component_scores = models.JSONField(default=dict, blank=True)
    weights_used = models.JSONField(default=dict, blank=True)
    strengths = models.JSONField(default=list, blank=True)
    risks = models.JSONField(default=list, blank=True)
    opportunities = models.JSONField(default=list, blank=True)
    explanation = models.TextField(blank=True)
    ai_explanation = models.TextField(blank=True, null=True)
    ai_metadata = models.JSONField(default=dict, blank=True)
    missing_signals = models.JSONField(default=list, blank=True)
    data_sources = models.JSONField(default=list, blank=True)
    is_demo_data = models.BooleanField(default=False)
    error_message = models.TextField(blank=True)
    celery_task_id = models.CharField(max_length=255, blank=True)
    started_at = models.DateTimeField(null=True, blank=True)
    completed_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        related_name="analyses_created",
    )

    class Meta:
        ordering = ["-created_at"]
        verbose_name_plural = "area analyses"

    def __str__(self):
        return f"Analysis {self.pk} ({self.status})"


class AreaAnalysisData(models.Model):
    analysis = models.OneToOneField(
        AreaAnalysis, on_delete=models.CASCADE, related_name="data"
    )
    raw_snapshot = models.JSONField(default=dict, blank=True)
    feature_counts = models.JSONField(default=dict, blank=True)
    stores_nearby = models.JSONField(default=list, blank=True)
    osm_features = models.JSONField(default=dict, blank=True)

    def __str__(self):
        return f"Data for analysis {self.analysis_id}"


class AreaHotspot(models.Model):
    """A scored section of the analysed area (shown as Area 1, Area 2, …).

    ``priority`` encodes suitability for the map legend:
    1 = HIGH (green), 2 = MEDIUM (orange), 3 = LOW (red).
    """

    analysis = models.ForeignKey(
        AreaAnalysis, on_delete=models.CASCADE, related_name="hotspots"
    )
    name = models.CharField(max_length=255)
    location = gis_models.PointField(srid=4326, geography=True)
    geometry = gis_models.PolygonField(srid=4326, null=True, blank=True)
    score = models.FloatField(null=True, blank=True)
    reason = models.TextField()
    supporting_data = models.JSONField(default=dict, blank=True)
    priority = models.PositiveSmallIntegerField(default=3)

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return self.name


class SavomartStore(models.Model):
    external_id = models.CharField(max_length=64, unique=True, null=True, blank=True)
    name = models.CharField(max_length=255)
    address = models.TextField(blank=True)
    pincode = models.CharField(max_length=10, blank=True)
    location = gis_models.PointField(srid=4326, geography=True)
    is_operational = models.BooleanField(default=True)
    is_demo_data = models.BooleanField(default=False)
    raw_payload = models.JSONField(default=dict, blank=True)
    synced_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return self.name


class LocationDirectory(models.Model):
    """Seeded Chennai pincode / locality directory for search."""

    pincode = models.CharField(max_length=10, db_index=True)
    locality = models.CharField(max_length=255)
    office_name = models.CharField(max_length=255, blank=True)
    center = gis_models.PointField(srid=4326, geography=True)
    boundary = gis_models.MultiPolygonField(srid=4326, null=True, blank=True)
    is_approximate = models.BooleanField(default=False)
    source = models.CharField(max_length=64, default="seed")
    attribution = models.TextField(blank=True)

    class Meta:
        verbose_name_plural = "location directory"
        indexes = [
            models.Index(fields=["pincode"]),
            models.Index(fields=["locality"]),
        ]

    def __str__(self):
        return f"{self.locality} ({self.pincode})"
