from django.conf import settings
from django.db import models


class RecommendationStatus(models.TextChoices):
    RECOMMENDED_FOR_EXPANSION = "RECOMMENDED_FOR_EXPANSION", "Recommended for expansion"


class FinalExpansionRecommendation(models.Model):
    """Immutable record of the BD Manager's final call, with an evidence snapshot."""

    property = models.ForeignKey(
        "properties.Property", on_delete=models.CASCADE, related_name="recommendations"
    )
    area_analysis = models.ForeignKey(
        "areas.AreaAnalysis",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="expansion_recommendations",
    )
    property_evaluation = models.ForeignKey(
        "properties.PropertyEvaluation",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="expansion_recommendations",
    )
    catchment_report = models.ForeignKey(
        "catchments.CatchmentReport",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="expansion_recommendations",
    )
    strengths = models.JSONField(default=list, blank=True)
    risks = models.JSONField(default=list, blank=True)
    reason = models.TextField()
    supporting_evidence = models.JSONField(default=dict, blank=True)
    cost_details = models.JSONField(default=dict, blank=True)
    decided_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="expansion_recommendations",
    )
    status = models.CharField(
        max_length=32,
        choices=RecommendationStatus.choices,
        default=RecommendationStatus.RECOMMENDED_FOR_EXPANSION,
        db_index=True,
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"Recommendation #{self.pk} for property {self.property_id}"
