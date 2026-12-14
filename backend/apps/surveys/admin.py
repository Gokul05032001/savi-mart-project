from django.contrib import admin
from django.contrib.gis.admin import GISModelAdmin

from .models import SurveyPhoto, SurveyResponse, SurveyTask


@admin.register(SurveyTask)
class SurveyTaskAdmin(GISModelAdmin):
    list_display = (
        "id",
        "lane_name",
        "survey_request",
        "assigned_to",
        "priority",
        "status",
        "due_date",
        "created_at",
    )
    list_filter = ("status", "priority")
    search_fields = ("lane_name", "assigned_to__email", "assigned_to__display_name")
    raw_id_fields = ("survey_request", "assigned_to", "assigned_by")


class SurveyPhotoInline(admin.TabularInline):
    model = SurveyPhoto
    extra = 0


@admin.register(SurveyResponse)
class SurveyResponseAdmin(GISModelAdmin):
    list_display = (
        "id",
        "task",
        "survey_date",
        "is_draft",
        "estimated_households",
        "reviewed_by",
        "submitted_at",
    )
    list_filter = ("is_draft", "survey_date")
    raw_id_fields = ("task", "reviewed_by")
    inlines = [SurveyPhotoInline]


@admin.register(SurveyPhoto)
class SurveyPhotoAdmin(admin.ModelAdmin):
    list_display = ("id", "response", "category", "caption", "uploaded_at")
    list_filter = ("category",)
    raw_id_fields = ("response",)
