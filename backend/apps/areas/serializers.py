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
    geometry = serializers.SerializerMethodField()
    suitability = serializers.SerializerMethodField()

    class Meta:
        model = AreaHotspot
        fields = [
            "id",
            "name",
            "location",
            "geometry",
            "score",
            "suitability",
            "reason",
            "supporting_data",
            "priority",
        ]

    def get_location(self, obj):
        return {"type": "Point", "coordinates": [obj.location.x, obj.location.y]}

    def get_geometry(self, obj):
        if not obj.geometry:
            return None
        import json

        return json.loads(obj.geometry.geojson)

    def get_suitability(self, obj):
        data = obj.supporting_data or {}
        if data.get("suitability") in ("HIGH", "MEDIUM", "LOW"):
            return data["suitability"]
        # Fall back from score bands: green 80–100, orange 50–79, red below 50
        score = obj.score
        if score is not None:
            if score >= 80:
                return "HIGH"
            if score >= 50:
                return "MEDIUM"
            return "LOW"
        if obj.priority == 1:
            return "HIGH"
        if obj.priority == 2:
            return "MEDIUM"
        return "LOW"


class AreaAnalysisDataSerializer(serializers.ModelSerializer):
    class Meta:
        model = AreaAnalysisData
        fields = ["feature_counts", "stores_nearby", "osm_features", "raw_snapshot"]


class AreaAnalysisSerializer(serializers.ModelSerializer):
    area = AreaSerializer(read_only=True)
    hotspots = AreaHotspotSerializer(many=True, read_only=True)
    data = AreaAnalysisDataSerializer(read_only=True)
    ai_explanation = serializers.SerializerMethodField()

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

    def get_ai_explanation(self, obj):
        from integrations.ai.client import briefing_from_analysis, looks_like_raw_json_dump

        text = obj.ai_explanation or ""
        if obj.status != "COMPLETED":
            return text or None
        if text and not looks_like_raw_json_dump(text):
            return text
        # Replace old JSON dumps with sentence-style briefing (and persist once).
        try:
            friendly = briefing_from_analysis(obj)
        except Exception:  # noqa: BLE001
            return text or obj.explanation or None
        if friendly and friendly != text:
            type(obj).objects.filter(pk=obj.pk).update(ai_explanation=friendly)
            obj.ai_explanation = friendly
        return friendly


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
