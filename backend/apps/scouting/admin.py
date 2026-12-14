from django.contrib import admin

from .models import ScoutingAssignment


@admin.register(ScoutingAssignment)
class ScoutingAssignmentAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "area",
        "hotspot",
        "assigned_to",
        "assigned_by",
        "priority",
        "status",
        "due_date",
        "created_at",
    )
    list_filter = ("status", "priority")
    search_fields = ("area__name", "assigned_to__email", "assigned_to__display_name", "instructions")
    raw_id_fields = ("area", "area_analysis", "hotspot", "assigned_to", "assigned_by")
    date_hierarchy = "created_at"
