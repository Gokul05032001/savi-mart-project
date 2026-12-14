import json

from django.db.models import Count
from rest_framework import serializers

from apps.accounts.serializers import UserSerializer
from apps.areas.models import Area
from apps.properties.models import Property
from apps.scouting.models import Priority

from . import services
from .models import CatchmentBoundary, CatchmentReport, SurveyRequest


def _geojson(geom):
    return json.loads(geom.geojson) if geom else None


class CatchmentReportSerializer(serializers.ModelSerializer):
    target_type = serializers.SerializerMethodField()
    target_name = serializers.SerializerMethodField()
    generated_by_name = serializers.CharField(
        source="generated_by.effective_name", read_only=True, default=None
    )

    class Meta:
        model = CatchmentReport
        fields = [
            "id",
            "survey_request",
            "target_type",
            "target_name",
            "totals",
            "traffic_indicators",
            "opportunities",
            "risks",
            "coverage",
            "data_quality",
            "survey_date_range",
            "explanation",
            "ai_summary",
            "created_at",
            "generated_by",
            "generated_by_name",
        ]
        read_only_fields = fields

    def get_target_type(self, obj):
        return obj.survey_request.target_type()

    def get_target_name(self, obj):
        return obj.survey_request.target_name()


class CatchmentBoundarySerializer(serializers.ModelSerializer):
    geometry = serializers.SerializerMethodField()
    area_sq_km = serializers.SerializerMethodField()

    class Meta:
        model = CatchmentBoundary
        fields = ["id", "survey_request", "geometry", "area_sq_km", "defined_by", "created_at", "updated_at"]
        read_only_fields = fields

    def get_geometry(self, obj):
        return _geojson(obj.geometry)

    def get_area_sq_km(self, obj):
        return round(services.to_metric(obj.geometry).area / 1_000_000, 3)


class SurveyRequestSerializer(serializers.ModelSerializer):
    """List representation."""

    area_id = serializers.IntegerField(read_only=True)
    property_id = serializers.IntegerField(read_only=True)
    target_type = serializers.SerializerMethodField()
    target_name = serializers.SerializerMethodField()
    requested_by = UserSerializer(read_only=True)
    has_boundary = serializers.SerializerMethodField()
    report_id = serializers.SerializerMethodField()

    class Meta:
        model = SurveyRequest
        fields = [
            "id",
            "area",
            "area_id",
            "property",
            "property_id",
            "target_type",
            "target_name",
            "purpose",
            "priority",
            "instructions",
            "status",
            "reuse_of",
            "reuse_rationale",
            "requested_by",
            "has_boundary",
            "report_id",
            "created_at",
            "updated_at",
        ]
        read_only_fields = fields

    def get_target_type(self, obj):
        return obj.target_type()

    def get_target_name(self, obj):
        return obj.target_name()

    def get_has_boundary(self, obj):
        return hasattr(obj, "boundary")

    def get_report_id(self, obj):
        report = obj.effective_report()
        return report.pk if report else None


class SurveyRequestDetailSerializer(SurveyRequestSerializer):
    boundary = serializers.SerializerMethodField()
    target = serializers.SerializerMethodField()
    tasks_summary = serializers.SerializerMethodField()
    report = serializers.SerializerMethodField()
    reuse_suggestion = serializers.SerializerMethodField()

    class Meta(SurveyRequestSerializer.Meta):
        fields = SurveyRequestSerializer.Meta.fields + [
            "boundary",
            "target",
            "tasks_summary",
            "report",
            "reuse_suggestion",
        ]
        read_only_fields = fields

    def get_boundary(self, obj):
        return _geojson(obj.boundary.geometry) if hasattr(obj, "boundary") else None

    def get_target(self, obj):
        if obj.area_id:
            area = obj.area
            return {
                "type": "AREA",
                "id": area.pk,
                "name": getattr(area, "name", ""),
                "pincode": getattr(area, "pincode", None),
                "locality": getattr(area, "locality", None),
                "center": _geojson(getattr(area, "center", None)),
            }
        prop = obj.property
        return {
            "type": "PROPERTY",
            "id": prop.pk,
            "name": prop.reference_name,
            "address": prop.address,
            "locality": prop.locality,
            "pincode": prop.pincode,
            "status": prop.status,
            "center": _geojson(prop.location),
        }

    def get_tasks_summary(self, obj):
        rows = obj.tasks.values("status").annotate(count=Count("id"))
        by_status = {row["status"]: row["count"] for row in rows}
        return {"total": sum(by_status.values()), "by_status": by_status}

    def get_report(self, obj):
        report = obj.effective_report()
        if report is None:
            return None
        return {
            "id": report.pk,
            "created_at": report.created_at,
            "reused": report.survey_request_id != obj.pk,
            "totals": report.totals,
        }

    def get_reuse_suggestion(self, obj):
        return services.suggest_reuse(obj)


class SurveyRequestCreateSerializer(serializers.Serializer):
    area_id = serializers.PrimaryKeyRelatedField(
        source="area", queryset=Area.objects.all(), required=False, allow_null=True
    )
    property_id = serializers.PrimaryKeyRelatedField(
        source="property", queryset=Property.objects.all(), required=False, allow_null=True
    )
    purpose = serializers.CharField(required=False, allow_blank=True, default="")
    priority = serializers.ChoiceField(choices=Priority.choices, default=Priority.MEDIUM)
    instructions = serializers.CharField(required=False, allow_blank=True, default="")

    def validate(self, attrs):
        if (attrs.get("area") is None) == (attrs.get("property") is None):
            raise serializers.ValidationError("Provide exactly one of area_id or property_id.")
        return attrs


class SurveyRequestShortcutSerializer(serializers.Serializer):
    purpose = serializers.CharField(required=False, allow_blank=True, default="")
    priority = serializers.ChoiceField(choices=Priority.choices, default=Priority.MEDIUM)
    instructions = serializers.CharField(required=False, allow_blank=True, default="")


class BoundaryInputSerializer(serializers.Serializer):
    geometry = serializers.JSONField()


class ReuseInputSerializer(serializers.Serializer):
    report_id = serializers.PrimaryKeyRelatedField(
        source="report", queryset=CatchmentReport.objects.select_related("survey_request")
    )
    rationale = serializers.CharField(required=False, allow_blank=True, default="")
