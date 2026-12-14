from django.http import Http404
from rest_framework import generics, status
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.models import Role
from apps.accounts.permissions import HasRole, IsBDManager
from apps.catchments.models import SurveyRequest
from apps.catchments.serializers import CatchmentReportSerializer
from apps.properties.models import Property

from . import services
from .models import FinalExpansionRecommendation
from .serializers import FinalExpansionRecommendationSerializer, RecommendInputSerializer


class IsBDOrSurveyManager(HasRole):
    allowed_roles = (Role.BD_MANAGER, Role.SURVEY_MANAGER)


def _submitted_property_or_404(pk):
    try:
        return Property.objects.select_related("created_by", "scouting_assignment").prefetch_related(
            "photos", "evaluations"
        ).get(pk=pk, is_draft=False)
    except Property.DoesNotExist:
        raise Http404


class CatchmentReportDetailView(generics.RetrieveAPIView):
    """GET /reports/catchments/{report_id}/"""

    permission_classes = [IsBDOrSurveyManager]
    serializer_class = CatchmentReportSerializer

    def get_queryset(self):
        from apps.catchments.models import CatchmentReport

        return CatchmentReport.objects.select_related(
            "survey_request", "survey_request__area", "survey_request__property", "generated_by"
        )


class CatchmentReportByRequestView(APIView):
    """GET /reports/catchments/by-request/{request_id}/ - the report satisfying a request
    (its own, or the reused one)."""

    permission_classes = [IsBDOrSurveyManager]

    def get(self, request, request_id):
        survey_request = generics.get_object_or_404(
            SurveyRequest.objects.select_related("reuse_of", "area", "property"), pk=request_id
        )
        report = survey_request.effective_report()
        if report is None:
            raise Http404("No catchment report exists for this request yet.")
        data = CatchmentReportSerializer(report, context={"request": request}).data
        data["reused"] = report.survey_request_id != survey_request.pk
        data["requested_for"] = survey_request.pk
        return Response(data)


class DecisionPackView(APIView):
    permission_classes = [IsBDManager]

    def get(self, request, pk):
        prop = _submitted_property_or_404(pk)
        return Response(services.build_decision_pack(prop, request=request))


class RecommendView(APIView):
    permission_classes = [IsBDManager]

    def post(self, request, pk):
        prop = _submitted_property_or_404(pk)
        serializer = RecommendInputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        recommendation = services.recommend_property(prop, request.user, **serializer.validated_data)
        recommendation = FinalExpansionRecommendation.objects.select_related(
            "property", "property_evaluation", "area_analysis", "decided_by"
        ).get(pk=recommendation.pk)
        return Response(
            FinalExpansionRecommendationSerializer(recommendation).data,
            status=status.HTTP_201_CREATED,
        )


class RecommendationListView(generics.ListAPIView):
    permission_classes = [IsBDManager]
    serializer_class = FinalExpansionRecommendationSerializer
    filterset_fields = ["property", "status", "decided_by"]
    search_fields = ["property__reference_name", "property__locality", "reason"]
    ordering_fields = ["created_at"]

    def get_queryset(self):
        return FinalExpansionRecommendation.objects.select_related(
            "property", "property_evaluation", "area_analysis", "decided_by"
        )


class RecommendationDetailView(generics.RetrieveAPIView):
    permission_classes = [IsBDManager]
    serializer_class = FinalExpansionRecommendationSerializer

    def get_queryset(self):
        return FinalExpansionRecommendation.objects.select_related(
            "property", "property_evaluation", "area_analysis", "decided_by"
        )
