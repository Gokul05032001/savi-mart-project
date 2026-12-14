from django.contrib import admin
from django.contrib.gis.admin import GISModelAdmin

from .models import CatchmentBoundary, CatchmentReport, SurveyRequest


class CatchmentBoundaryInline(admin.StackedInline):
    model = CatchmentBoundary
    extra = 0
    raw_id_fields = ("defined_by",)


@admin.register(SurveyRequest)
class SurveyRequestAdmin(admin.ModelAdmin):
    list_display = ("id", "area", "property", "priority", "status", "requested_by", "created_at")
    list_filter = ("status", "priority")
    search_fields = ("purpose", "area__name", "property__reference_name")
    raw_id_fields = ("area", "property", "reuse_of", "requested_by")
    inlines = [CatchmentBoundaryInline]


@admin.register(CatchmentBoundary)
class CatchmentBoundaryAdmin(GISModelAdmin):
    list_display = ("id", "survey_request", "defined_by", "created_at")
    raw_id_fields = ("survey_request", "defined_by")


@admin.register(CatchmentReport)
class CatchmentReportAdmin(admin.ModelAdmin):
    list_display = ("id", "survey_request", "generated_by", "created_at")
    raw_id_fields = ("survey_request", "generated_by")
