from django.contrib import admin

from .models import FinalExpansionRecommendation


@admin.register(FinalExpansionRecommendation)
class FinalExpansionRecommendationAdmin(admin.ModelAdmin):
    list_display = ("id", "property", "status", "decided_by", "created_at")
    list_filter = ("status",)
    search_fields = ("property__reference_name", "reason")
    raw_id_fields = (
        "property",
        "area_analysis",
        "property_evaluation",
        "catchment_report",
        "decided_by",
    )
