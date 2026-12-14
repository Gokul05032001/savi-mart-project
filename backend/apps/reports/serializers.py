from rest_framework import serializers

from apps.accounts.serializers import UserSerializer

from .models import FinalExpansionRecommendation


class FinalExpansionRecommendationSerializer(serializers.ModelSerializer):
    decided_by = UserSerializer(read_only=True)
    property_summary = serializers.SerializerMethodField()
    evaluation_score = serializers.SerializerMethodField()
    area_analysis_score = serializers.SerializerMethodField()

    class Meta:
        model = FinalExpansionRecommendation
        fields = [
            "id",
            "property",
            "property_summary",
            "area_analysis",
            "area_analysis_score",
            "property_evaluation",
            "evaluation_score",
            "catchment_report",
            "strengths",
            "risks",
            "reason",
            "supporting_evidence",
            "cost_details",
            "decided_by",
            "status",
            "created_at",
        ]
        read_only_fields = fields

    def get_property_summary(self, obj):
        prop = obj.property
        return {
            "id": prop.pk,
            "reference_name": prop.reference_name,
            "address": prop.address,
            "locality": prop.locality,
            "pincode": prop.pincode,
            "status": prop.status,
            "monthly_rent": float(prop.monthly_rent) if prop.monthly_rent is not None else None,
            "building_area_sqft": float(prop.building_area_sqft),
            "latitude": prop.location.y if prop.location else None,
            "longitude": prop.location.x if prop.location else None,
        }

    def get_evaluation_score(self, obj):
        return obj.property_evaluation.score if obj.property_evaluation else None

    def get_area_analysis_score(self, obj):
        return getattr(obj.area_analysis, "overall_score", None) if obj.area_analysis else None


class RecommendInputSerializer(serializers.Serializer):
    reason = serializers.CharField()
    strengths = serializers.ListField(child=serializers.JSONField(), required=False)
    risks = serializers.ListField(child=serializers.JSONField(), required=False)
    cost_details = serializers.DictField(required=False)
    supporting_evidence = serializers.DictField(required=False)
