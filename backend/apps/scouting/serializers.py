import json

from rest_framework import serializers

from apps.accounts.models import Role, User
from apps.accounts.serializers import UserSerializer

from .models import AssignmentStatus, Priority, ScoutingAssignment


def _geojson(geom):
    return json.loads(geom.geojson) if geom else None


class ScoutingAssignmentSerializer(serializers.ModelSerializer):
    """Read serializer with nested summaries."""

    assigned_to = UserSerializer(read_only=True)
    assigned_by = UserSerializer(read_only=True)
    area_summary = serializers.SerializerMethodField()
    analysis_summary = serializers.SerializerMethodField()
    hotspot_summary = serializers.SerializerMethodField()
    properties_count = serializers.SerializerMethodField()

    class Meta:
        model = ScoutingAssignment
        fields = [
            "id",
            "area",
            "area_summary",
            "area_analysis",
            "analysis_summary",
            "hotspot",
            "hotspot_summary",
            "assigned_to",
            "assigned_by",
            "priority",
            "instructions",
            "notes",
            "due_date",
            "status",
            "completed_at",
            "properties_count",
            "created_at",
            "updated_at",
        ]
        read_only_fields = fields

    def get_area_summary(self, obj):
        area = obj.area
        return {
            "id": area.pk,
            "name": getattr(area, "name", ""),
            "pincode": getattr(area, "pincode", None),
            "locality": getattr(area, "locality", None),
            "center": _geojson(getattr(area, "center", None)),
        }

    def get_analysis_summary(self, obj):
        analysis = obj.area_analysis
        if analysis is None:
            return None
        return {
            "id": analysis.pk,
            "status": getattr(analysis, "status", None),
            "overall_score": getattr(analysis, "overall_score", None),
        }

    def get_hotspot_summary(self, obj):
        hotspot = obj.hotspot
        if hotspot is None:
            return None
        return {
            "id": hotspot.pk,
            "name": getattr(hotspot, "name", ""),
            "priority": getattr(hotspot, "priority", None),
            "reason": getattr(hotspot, "reason", ""),
            "location": _geojson(getattr(hotspot, "location", None)),
        }

    def get_properties_count(self, obj):
        # Uses annotation when the queryset provides it, otherwise a count query.
        value = getattr(obj, "properties_count", None)
        if value is not None:
            return value
        return obj.properties.count()


class ScoutingAssignmentCreateSerializer(serializers.ModelSerializer):
    assigned_to = serializers.PrimaryKeyRelatedField(
        queryset=User.objects.filter(role=Role.BD_EXECUTIVE, is_active=True)
    )
    priority = serializers.ChoiceField(choices=Priority.choices, default=Priority.MEDIUM)

    class Meta:
        model = ScoutingAssignment
        fields = [
            "area",
            "area_analysis",
            "hotspot",
            "assigned_to",
            "priority",
            "instructions",
            "due_date",
        ]
        extra_kwargs = {
            "area_analysis": {"required": False, "allow_null": True},
            "hotspot": {"required": False, "allow_null": True},
            "instructions": {"required": False},
        }


class ScoutingAssignmentUpdateSerializer(serializers.ModelSerializer):
    status = serializers.ChoiceField(choices=AssignmentStatus.choices, required=False)
    assigned_to = serializers.PrimaryKeyRelatedField(
        queryset=User.objects.filter(role=Role.BD_EXECUTIVE, is_active=True), required=False
    )
    priority = serializers.ChoiceField(choices=Priority.choices, required=False)

    class Meta:
        model = ScoutingAssignment
        fields = ["status", "notes", "priority", "instructions", "due_date", "assigned_to"]
