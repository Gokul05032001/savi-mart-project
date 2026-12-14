from rest_framework import generics, status
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.models import Role
from apps.accounts.permissions import HasRole, IsBDManager, IsSurveyManager

from . import services
from .models import SurveyRequest
from .serializers import (
    BoundaryInputSerializer,
    CatchmentBoundarySerializer,
    CatchmentReportSerializer,
    ReuseInputSerializer,
    SurveyRequestCreateSerializer,
    SurveyRequestDetailSerializer,
    SurveyRequestSerializer,
)


class IsBDOrSurveyManager(HasRole):
    allowed_roles = (Role.BD_MANAGER, Role.SURVEY_MANAGER)


def _queryset():
    return SurveyRequest.objects.select_related(
        "area", "property", "requested_by", "boundary", "report", "reuse_of"
    )


def _detail(survey_request, request):
    survey_request = _queryset().get(pk=survey_request.pk)
    return SurveyRequestDetailSerializer(survey_request, context={"request": request}).data


class SurveyRequestListCreateView(generics.ListCreateAPIView):
    filterset_fields = ["status", "priority", "area", "property", "requested_by"]
    search_fields = ["purpose", "area__name", "property__reference_name", "property__locality"]
    ordering_fields = ["created_at", "priority", "status"]

    def get_permissions(self):
        if self.request.method == "POST":
            return [IsBDManager()]
        return [IsBDOrSurveyManager()]

    def get_queryset(self):
        return _queryset()

    def get_serializer_class(self):
        if self.request.method == "POST":
            return SurveyRequestCreateSerializer
        return SurveyRequestSerializer

    def create(self, request, *args, **kwargs):
        serializer = SurveyRequestCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        survey_request = services.create_survey_request(actor=request.user, **serializer.validated_data)
        return Response(_detail(survey_request, request), status=status.HTTP_201_CREATED)


class SurveyRequestDetailView(generics.RetrieveAPIView):
    permission_classes = [IsBDOrSurveyManager]

    def get_queryset(self):
        return _queryset()

    def get_serializer_class(self):
        return SurveyRequestDetailSerializer


class SurveyRequestBoundaryView(APIView):
    permission_classes = [IsSurveyManager]

    def post(self, request, pk):
        survey_request = generics.get_object_or_404(_queryset(), pk=pk)
        # Accept {"geometry": {...}}, a bare GeoJSON geometry, or a Feature.
        payload = request.data
        if "geometry" not in payload and "type" in payload:
            payload = {"geometry": payload}
        serializer = BoundaryInputSerializer(data=payload)
        serializer.is_valid(raise_exception=True)
        boundary = services.set_boundary(survey_request, serializer.validated_data["geometry"], request.user)
        return Response(CatchmentBoundarySerializer(boundary).data, status=status.HTTP_201_CREATED)


class SurveyRequestReuseView(APIView):
    permission_classes = [IsSurveyManager]

    def post(self, request, pk):
        survey_request = generics.get_object_or_404(_queryset(), pk=pk)
        serializer = ReuseInputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        services.accept_reuse(
            survey_request,
            serializer.validated_data["report"],
            serializer.validated_data["rationale"],
            request.user,
        )
        return Response(_detail(survey_request, request))


class SurveyRequestGenerateReportView(APIView):
    """Consolidate survey lanes into a CatchmentReport for Survey Manager review.

    Does not forward to the BD Manager — use ``forward-report/`` after review.
    Body: ``{ "force": true }`` includes submitted / incomplete lanes.
    """

    permission_classes = [IsSurveyManager]

    def post(self, request, pk):
        from apps.surveys import services as survey_services

        survey_request = generics.get_object_or_404(_queryset(), pk=pk)
        force = bool(
            request.data.get("force")
            if hasattr(request.data, "get")
            else False
        )
        report = survey_services.generate_catchment_report(
            survey_request, request.user, force=force
        )
        return Response(
            CatchmentReportSerializer(report, context={"request": request}).data,
            status=status.HTTP_201_CREATED,
        )


class SurveyRequestForwardReportView(APIView):
    """Forward a reviewed catchment report to the BD Manager."""

    permission_classes = [IsSurveyManager]

    def post(self, request, pk):
        survey_request = generics.get_object_or_404(_queryset(), pk=pk)
        report = services.forward_catchment_report(survey_request, request.user)
        return Response(
            {
                **CatchmentReportSerializer(report, context={"request": request}).data,
                "request_status": SurveyRequest.objects.get(pk=pk).status,
            }
        )
