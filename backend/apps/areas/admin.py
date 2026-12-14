from django.contrib import admin
from django.contrib.gis.admin import GISModelAdmin

from .models import (
    Area,
    AreaAnalysis,
    AreaAnalysisData,
    AreaBoundary,
    AreaHotspot,
    LocationDirectory,
    SavomartStore,
)


@admin.register(Area)
class AreaAdmin(GISModelAdmin):
    list_display = ("name", "pincode", "locality", "selection_type", "created_at")
    search_fields = ("name", "pincode", "locality")


@admin.register(AreaBoundary)
class AreaBoundaryAdmin(GISModelAdmin):
    list_display = ("area", "source", "is_approximate")


@admin.register(AreaAnalysis)
class AreaAnalysisAdmin(admin.ModelAdmin):
    list_display = ("id", "area", "status", "overall_score", "created_at", "is_demo_data")
    list_filter = ("status", "is_demo_data")


@admin.register(AreaAnalysisData)
class AreaAnalysisDataAdmin(admin.ModelAdmin):
    list_display = ("analysis",)


@admin.register(AreaHotspot)
class AreaHotspotAdmin(GISModelAdmin):
    list_display = ("name", "analysis", "priority")


@admin.register(SavomartStore)
class SavomartStoreAdmin(GISModelAdmin):
    list_display = ("name", "pincode", "is_operational", "is_demo_data")


@admin.register(LocationDirectory)
class LocationDirectoryAdmin(GISModelAdmin):
    list_display = ("locality", "pincode", "is_approximate", "source")
    search_fields = ("locality", "pincode")
