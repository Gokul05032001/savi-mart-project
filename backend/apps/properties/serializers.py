import json

from rest_framework import serializers
from rest_framework_gis.fields import GeometryField

from apps.accounts.models import Role
from apps.scouting.models import ScoutingAssignment

from . import services
from .models import (
    OccupancyStatus,
    Property,
    PropertyEvaluation,
    PropertyPhoto,
    PropertyStatus,
    PropertyStatusHistory,
)

MAX_PHOTO_BYTES = 10 * 1024 * 1024


def _geojson(geom):
    return json.loads(geom.geojson) if geom else None


class PropertyPhotoSerializer(serializers.ModelSerializer):
    class Meta:
        model = PropertyPhoto
        fields = ["id", "image", "caption", "uploaded_at"]
        read_only_fields = ["id", "uploaded_at"]

    def validate_image(self, image):
        if image.size > MAX_PHOTO_BYTES:
            raise serializers.ValidationError("Image must be 10 MB or smaller.")
        return image


class PropertyEvaluationSerializer(serializers.ModelSerializer):
    class Meta:
        model = PropertyEvaluation
        fields = [
            "id",
            "property",
            "score",
            "component_scores",
            "strengths",
            "risks",
            "opportunities",
            "nearby_competition",
            "catchment_indicators",
            "distance_to_stores",
            "recommendation",
            "explanation",
            "ai_summary",
            "data_sources",
            "is_demo_data",
            "created_at",
        ]
        read_only_fields = fields


class PropertyStatusHistorySerializer(serializers.ModelSerializer):
    changed_by_name = serializers.CharField(
        source="changed_by.effective_name", read_only=True, default=None
    )

    class Meta:
        model = PropertyStatusHistory
        fields = [
            "id",
            "property",
            "previous_status",
            "new_status",
            "changed_by",
            "changed_by_name",
            "reason",
            "created_at",
        ]
        read_only_fields = fields


class _PropertyBase(serializers.ModelSerializer):
    location = GeometryField(read_only=True)
    latitude = serializers.SerializerMethodField()
    longitude = serializers.SerializerMethodField()
    created_by_name = serializers.CharField(source="created_by.effective_name", read_only=True)
    latest_score = serializers.SerializerMethodField()
    latest_recommendation = serializers.SerializerMethodField()

    def get_latitude(self, obj):
        return obj.location.y if obj.location else None

    def get_longitude(self, obj):
        return obj.location.x if obj.location else None

    def get_latest_score(self, obj):
        ev = obj.latest_evaluation()
        return ev.score if ev else None

    def get_latest_recommendation(self, obj):
        ev = obj.latest_evaluation()
        return ev.recommendation if ev else None


LIST_FIELDS = [
    "id",
    "reference_name",
    "address",
    "locality",
    "pincode",
    "location",
    "latitude",
    "longitude",
    "monthly_rent",
    "rent_is_mock",
    "building_area_sqft",
    "frontage_ft",
    "property_type",
    "occupancy_status",
    "status",
    "is_draft",
    "scouting_assignment",
    "created_by",
    "created_by_name",
    "latest_score",
    "latest_recommendation",
    "created_at",
    "updated_at",
]


class PropertyListSerializer(_PropertyBase):
    class Meta:
        model = Property
        fields = LIST_FIELDS
        read_only_fields = fields


class PropertyDetailSerializer(_PropertyBase):
    photos = PropertyPhotoSerializer(many=True, read_only=True)
    latest_evaluation = serializers.SerializerMethodField()
    allowed_next_statuses = serializers.SerializerMethodField()
    open_catchment_request = serializers.SerializerMethodField()

    class Meta:
        model = Property
        fields = LIST_FIELDS + [
            "floor",
            "road_width_ft",
            "road_accessibility",
            "parking_available",
            "owner_contact",
            "comments",
            "photos",
            "latest_evaluation",
            "allowed_next_statuses",
            "open_catchment_request",
        ]
        read_only_fields = fields

    def get_latest_evaluation(self, obj):
        ev = obj.latest_evaluation()
        return PropertyEvaluationSerializer(ev, context=self.context).data if ev else None

    def get_allowed_next_statuses(self, obj):
        request = self.context.get("request")
        if request and request.user.role == Role.BD_MANAGER:
            return services.allowed_next_statuses(obj.status)
        return []

    def get_open_catchment_request(self, obj):
        req = (
            obj.survey_requests.filter(status__in=["PENDING", "PLANNING", "IN_PROGRESS"])
            .order_by("-created_at")
            .first()
        )
        return {"id": req.pk, "status": req.status} if req else None


class PropertyWriteSerializer(serializers.ModelSerializer):
    """Create / PATCH payload. Location is given as latitude+longitude or GeoJSON."""

    latitude = serializers.FloatField(write_only=True, required=False, min_value=-90, max_value=90)
    longitude = serializers.FloatField(write_only=True, required=False, min_value=-180, max_value=180)
    location = GeometryField(write_only=True, required=False)
    occupancy_status = serializers.ChoiceField(
        choices=OccupancyStatus.choices, required=False, default=OccupancyStatus.VACANT
    )
    scouting_assignment = serializers.PrimaryKeyRelatedField(
        queryset=ScoutingAssignment.objects.all(), required=False, allow_null=True
    )
    # Workflow switches (not stored on the model)
    submit = serializers.BooleanField(write_only=True, required=False, default=False)
    confirm_duplicate = serializers.BooleanField(write_only=True, required=False, default=False)

    class Meta:
        model = Property
        fields = [
            "reference_name",
            "address",
            "locality",
            "pincode",
            "latitude",
            "longitude",
            "location",
            "monthly_rent",
            "rent_is_mock",
            "building_area_sqft",
            "frontage_ft",
            "floor",
            "road_width_ft",
            "road_accessibility",
            "parking_available",
            "property_type",
            "occupancy_status",
            "owner_contact",
            "comments",
            "scouting_assignment",
            "is_draft",
            "submit",
            "confirm_duplicate",
        ]
        extra_kwargs = {
            "address": {"required": False},
            "locality": {"required": False},
            "pincode": {"required": False},
            "building_area_sqft": {"required": False},
            "is_draft": {"required": False},
            "reference_name": {"required": False},
        }

    def validate_location(self, value):
        if value.geom_type != "Point":
            raise serializers.ValidationError("Location must be a GeoJSON Point.")
        if value.srid is None:
            value.srid = 4326
        return value

    def validate_scouting_assignment(self, assignment):
        user = self.context["request"].user
        if assignment is not None and assignment.assigned_to_id != user.pk:
            raise serializers.ValidationError("This scouting assignment is not assigned to you.")
        return assignment

    def validate(self, attrs):
        lat, lng = attrs.pop("latitude", None), attrs.pop("longitude", None)
        if (lat is None) != (lng is None):
            raise serializers.ValidationError("Provide both latitude and longitude.")
        if lat is not None:
            attrs["location"] = services.point_from_lat_lng(lat, lng)
        if not self.partial:
            if not (attrs.get("reference_name") or "").strip():
                raise serializers.ValidationError({"reference_name": "This field is required."})
            if "location" not in attrs:
                raise serializers.ValidationError(
                    {"location": "Provide latitude/longitude or a GeoJSON location."}
                )
        for field in ("monthly_rent", "building_area_sqft", "frontage_ft", "road_width_ft"):
            if attrs.get(field) is not None and attrs[field] < 0:
                raise serializers.ValidationError({field: "Must not be negative."})
        # `is_draft: false` on create means "submit"; `submit` flag wins if set.
        is_draft = attrs.pop("is_draft", None)
        if not self.partial and (attrs.get("submit") or is_draft is False):
            attrs["submit"] = True
        return attrs


class StatusChangeSerializer(serializers.Serializer):
    status = serializers.ChoiceField(choices=PropertyStatus.choices)
    reason = serializers.CharField(required=False, allow_blank=True, default="")


class SubmitSerializer(serializers.Serializer):
    confirm_duplicate = serializers.BooleanField(required=False, default=False)


class DuplicateCheckSerializer(serializers.Serializer):
    latitude = serializers.FloatField(required=False, min_value=-90, max_value=90)
    longitude = serializers.FloatField(required=False, min_value=-180, max_value=180)
    location = GeometryField(required=False)
    reference_name = serializers.CharField(required=False, allow_blank=True, default="")
    address = serializers.CharField(required=False, allow_blank=True, default="")
    exclude_id = serializers.IntegerField(required=False)

    def validate(self, attrs):
        lat, lng = attrs.get("latitude"), attrs.get("longitude")
        if lat is not None and lng is not None:
            attrs["location"] = services.point_from_lat_lng(lat, lng)
        loc = attrs.get("location")
        if loc is None or loc.geom_type != "Point":
            raise serializers.ValidationError(
                {"location": "Provide latitude/longitude or a GeoJSON Point."}
            )
        return attrs
