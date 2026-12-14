from rest_framework import serializers
from rest_framework_gis.serializers import GeoFeatureModelSerializer

from .models import (
    Area,
    AreaAnalysis,
    AreaAnalysisData,
    AreaBoundary,
    AreaHotspot,
    SavomartStore,
)


class AreaBoundarySerializer(serializers.ModelSerializer):
    geometry = serializers.SerializerMethodField()

    class Meta:
        model = AreaBoundary
        fields = ["geometry", "source", "is_approximate", "attribution"]

    def get_geometry(self, obj):
        import json

        return json.loads(obj.geometry.geojson)


class AreaSerializer(serializers.ModelSerializer):
    boundary = AreaBoundarySerializer(read_only=True)
    center = serializers.SerializerMethodField()

    class Meta:
        model = Area
        fields = [
            "id",
            "name",
            "pincode",
            "locality",
            "selection_type",
            "center",
            "boundary",
            "created_at",
            "updated_at",
        ]

    def get_center(self, obj):
        return {"type": "Point", "coordinates": [obj.center.x, obj.center.y]}


class AreaCreateSerializer(serializers.Serializer):
    name = serializers.CharField(max_length=255)
    pincode = serializers.CharField(required=False, allow_null=True, allow_blank=True)
    locality = serializers.CharField(required=False, allow_null=True, allow_blank=True)
    selection_type = serializers.CharField()
    center = serializers.DictField()
    boundary = serializers.DictField(required=False, allow_null=True)
    is_approximate = serializers.BooleanField(default=False)
    source = serializers.CharField(required=False, default="manual")
    attribution = serializers.CharField(required=False, allow_blank=True, default="")
    grid_cells = serializers.ListField(child=serializers.DictField(), required=False)


class AreaHotspotSerializer(serializers.ModelSerializer):
    location = serializers.SerializerMethodField()

    class Meta:
        model = AreaHotspot
        fields = ["id", "name", "location", "reason", "supporting_data", "priority"]

    def get_location(self, obj):
        return {"type": "Point", "coordinates": [obj.location.x, obj.location.y]}


class AreaAnalysisDataSerializer(serializers.ModelSerializer):
    class Meta:
        model = AreaAnalysisData
        fields = ["feature_counts", "stores_nearby", "osm_features", "raw_snapshot"]


class AreaAnalysisSerializer(serializers.ModelSerializer):
    area = AreaSerializer(read_only=True)
    hotspots = AreaHotspotSerializer(many=True, read_only=True)
    data = AreaAnalysisDataSerializer(read_only=True)

    class Meta:
        model = AreaAnalysis
        fields = [
            "id",
            "area",
            "status",
            "overall_score",
            "component_scores",
            "weights_used",
            "strengths",
            "risks",
            "opportunities",
            "explanation",
            "ai_explanation",
            "ai_metadata",
            "missing_signals",
            "data_sources",
            "is_demo_data",
            "error_message",
            "started_at",
            "completed_at",
            "created_at",
            "hotspots",
            "data",
        ]


class AreaAnalysisStatusSerializer(serializers.ModelSerializer):
    class Meta:
        model = AreaAnalysis
        fields = ["id", "status", "overall_score", "error_message", "completed_at", "is_demo_data"]


class SavomartStoreSerializer(serializers.ModelSerializer):
    location = serializers.SerializerMethodField()

    class Meta:
        model = SavomartStore
        fields = [
            "id",
            "name",
            "address",
            "pincode",
            "location",
            "is_operational",
            "is_demo_data",
        ]

    def get_location(self, obj):
        return {"type": "Point", "coordinates": [obj.location.x, obj.location.y]}


class AnalyzeSerializer(serializers.Serializer):
    area_id = serializers.IntegerField()


class CompareAnalysesSerializer(serializers.Serializer):
    analysis_ids = serializers.ListField(
        child=serializers.IntegerField(), min_length=2, max_length=5
    )
