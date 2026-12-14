import json

from rest_framework import serializers
from rest_framework_gis.fields import GeometryField

from apps.accounts.models import Role, User
from apps.accounts.serializers import UserSerializer
from apps.catchments.models import SurveyRequest
from apps.scouting.models import Priority

from . import services
from .models import PhotoCategory, SurveyPhoto, SurveyResponse, SurveyTask

MAX_PHOTO_BYTES = 10 * 1024 * 1024
LANE_GEOMETRY_TYPES = ("Polygon", "MultiPolygon", "LineString", "MultiLineString")


def _geojson(geom):
    return json.loads(geom.geojson) if geom else None


class SurveyPhotoSerializer(serializers.ModelSerializer):
    category = serializers.ChoiceField(choices=PhotoCategory.choices, default=PhotoCategory.OTHER)

    class Meta:
        model = SurveyPhoto
        fields = ["id", "response", "image", "category", "caption", "uploaded_at"]
        read_only_fields = ["id", "response", "uploaded_at"]

    def validate_image(self, image):
        if image.size > MAX_PHOTO_BYTES:
            raise serializers.ValidationError("Image must be 10 MB or smaller.")
        return image


# --------------------------------------------------------------------------- #
# Tasks
# --------------------------------------------------------------------------- #
class SurveyTaskSerializer(serializers.ModelSerializer):
    assigned_to = UserSerializer(read_only=True)
    assigned_by = UserSerializer(read_only=True)
    lane_geometry = serializers.SerializerMethodField()
    request_summary = serializers.SerializerMethodField()
    catchment_boundary = serializers.SerializerMethodField()
    response_id = serializers.SerializerMethodField()
    response_is_draft = serializers.SerializerMethodField()

    class Meta:
        model = SurveyTask
        fields = [
            "id",
            "survey_request",
            "request_summary",
            "catchment_boundary",
            "lane_name",
            "lane_geometry",
            "assigned_to",
            "assigned_by",
            "priority",
            "due_date",
            "instructions",
            "status",
            "response_id",
            "response_is_draft",
            "created_at",
            "updated_at",
        ]
        read_only_fields = fields

    def get_lane_geometry(self, obj):
        return _geojson(obj.lane_geometry)

    def get_request_summary(self, obj):
        sr = obj.survey_request
        data = {
            "id": sr.pk,
            "status": sr.status,
            "target_type": sr.target_type(),
            "target_name": sr.target_name(),
            "purpose": sr.purpose,
        }
        if sr.property_id:
            data["location"] = _geojson(sr.property.location)
        return data

    def get_catchment_boundary(self, obj):
        sr = obj.survey_request
        return _geojson(sr.boundary.geometry) if hasattr(sr, "boundary") else None

    def get_response_id(self, obj):
        response = services.get_response(obj)
        return response.pk if response else None

    def get_response_is_draft(self, obj):
        response = services.get_response(obj)
        return response.is_draft if response else None


def _validate_lane_geometry(value):
    if value is not None and value.geom_type not in LANE_GEOMETRY_TYPES:
        raise serializers.ValidationError("Lane geometry must be a Polygon or LineString.")
    return value


class SurveyTaskCreateSerializer(serializers.ModelSerializer):
    survey_request = serializers.PrimaryKeyRelatedField(queryset=SurveyRequest.objects.all())
    assigned_to = serializers.PrimaryKeyRelatedField(
        queryset=User.objects.filter(role=Role.SURVEY_EXECUTIVE, is_active=True),
        required=False,
        allow_null=True,
    )
    lane_geometry = GeometryField(required=False, allow_null=True)
    priority = serializers.ChoiceField(choices=Priority.choices, default=Priority.MEDIUM)

    class Meta:
        model = SurveyTask
        fields = [
            "survey_request",
            "lane_name",
            "lane_geometry",
            "assigned_to",
            "priority",
            "due_date",
            "instructions",
        ]

    def validate_lane_geometry(self, value):
        return _validate_lane_geometry(value)


class SurveyTaskUpdateSerializer(serializers.ModelSerializer):
    assigned_to = serializers.PrimaryKeyRelatedField(
        queryset=User.objects.filter(role=Role.SURVEY_EXECUTIVE, is_active=True),
        required=False,
        allow_null=True,
    )
    lane_geometry = GeometryField(required=False, allow_null=True)
    priority = serializers.ChoiceField(choices=Priority.choices, required=False)

    class Meta:
        model = SurveyTask
        fields = ["lane_name", "lane_geometry", "assigned_to", "priority", "due_date", "instructions"]

    def validate_lane_geometry(self, value):
        return _validate_lane_geometry(value)


# --------------------------------------------------------------------------- #
# Responses
# --------------------------------------------------------------------------- #
RESPONSE_DATA_FIELDS = [
    "survey_date",
    "road_type",
    "road_width",
    "road_condition",
    "accessibility",
    "houses_count",
    "apartment_buildings",
    "estimated_households",
    "grocery_shops",
    "supermarkets",
    "vegetable_shops",
    "pharmacies",
    "other_shops",
    "vacant_commercial",
    "foot_traffic",
    "vehicle_traffic",
    "parking",
    "public_transport",
    "pedestrian_access",
    "notes",
]


class SurveyResponseSerializer(serializers.ModelSerializer):
    gps_location = serializers.SerializerMethodField()
    latitude = serializers.SerializerMethodField()
    longitude = serializers.SerializerMethodField()
    photos = SurveyPhotoSerializer(many=True, read_only=True)
    reviewed_by_name = serializers.CharField(
        source="reviewed_by.effective_name", read_only=True, default=None
    )
    task_summary = serializers.SerializerMethodField()
    missing_for_submit = serializers.SerializerMethodField()

    class Meta:
        model = SurveyResponse
        fields = (
            ["id", "task", "task_summary", "gps_location", "latitude", "longitude"]
            + RESPONSE_DATA_FIELDS
            + [
                "is_draft",
                "review_comment",
                "reviewed_by",
                "reviewed_by_name",
                "reviewed_at",
                "local_draft_key",
                "photos",
                "missing_for_submit",
                "created_at",
                "updated_at",
                "submitted_at",
            ]
        )
        read_only_fields = fields

    def get_gps_location(self, obj):
        return _geojson(obj.gps_location)

    def get_latitude(self, obj):
        return obj.gps_location.y if obj.gps_location else None

    def get_longitude(self, obj):
        return obj.gps_location.x if obj.gps_location else None

    def get_task_summary(self, obj):
        task = obj.task
        return {
            "id": task.pk,
            "lane_name": task.lane_name,
            "status": task.status,
            "survey_request": task.survey_request_id,
            "assigned_to": task.assigned_to_id,
        }

    def get_missing_for_submit(self, obj):
        return services.missing_for_submit(obj) if obj.is_draft else []


class SurveyResponseWriteSerializer(serializers.ModelSerializer):
    # Explicit so the OneToOne unique validator does not block upserts by task.
    task = serializers.PrimaryKeyRelatedField(queryset=SurveyTask.objects.all(), required=False)
    latitude = serializers.FloatField(write_only=True, required=False, min_value=-90, max_value=90)
    longitude = serializers.FloatField(write_only=True, required=False, min_value=-180, max_value=180)
    gps_location = GeometryField(write_only=True, required=False, allow_null=True)

    class Meta:
        model = SurveyResponse
        fields = (
            ["task", "latitude", "longitude", "gps_location"]
            + RESPONSE_DATA_FIELDS
            + ["local_draft_key"]
        )

    def validate_gps_location(self, value):
        if value is not None and value.geom_type != "Point":
            raise serializers.ValidationError("gps_location must be a GeoJSON Point.")
        return value

    def validate(self, attrs):
        lat, lng = attrs.pop("latitude", None), attrs.pop("longitude", None)
        if (lat is None) != (lng is None):
            raise serializers.ValidationError("Provide both latitude and longitude.")
        if lat is not None:
            from django.contrib.gis.geos import Point

            attrs["gps_location"] = Point(lng, lat, srid=4326)
        return attrs


class ReviewSerializer(serializers.Serializer):
    decision = serializers.CharField()
    comment = serializers.CharField(required=False, allow_blank=True, default="")

    def validate_decision(self, value):
        services.normalize_decision(value)
        return value
