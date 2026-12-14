from django.contrib import admin
from django.contrib.gis.admin import GISModelAdmin

from .models import Property, PropertyEvaluation, PropertyPhoto, PropertyStatusHistory


class PropertyPhotoInline(admin.TabularInline):
    model = PropertyPhoto
    extra = 0


@admin.register(Property)
class PropertyAdmin(GISModelAdmin):
    list_display = (
        "id",
        "reference_name",
        "locality",
        "pincode",
        "status",
        "monthly_rent",
        "building_area_sqft",
        "is_draft",
        "created_by",
        "created_at",
    )
    list_filter = ("status", "is_draft", "occupancy_status", "rent_is_mock")
    search_fields = ("reference_name", "address", "locality", "pincode")
    raw_id_fields = ("created_by", "scouting_assignment")
    inlines = [PropertyPhotoInline]


@admin.register(PropertyEvaluation)
class PropertyEvaluationAdmin(admin.ModelAdmin):
    list_display = ("id", "property", "score", "recommendation", "is_demo_data", "created_at")
    list_filter = ("recommendation", "is_demo_data")
    raw_id_fields = ("property",)


@admin.register(PropertyStatusHistory)
class PropertyStatusHistoryAdmin(admin.ModelAdmin):
    list_display = ("id", "property", "previous_status", "new_status", "changed_by", "created_at")
    list_filter = ("new_status",)
    raw_id_fields = ("property", "changed_by")


@admin.register(PropertyPhoto)
class PropertyPhotoAdmin(admin.ModelAdmin):
    list_display = ("id", "property", "caption", "uploaded_at")
    raw_id_fields = ("property",)
