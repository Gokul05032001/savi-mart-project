from rest_framework import generics, status
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.models import Role
from apps.accounts.permissions import HasRole

from .models import Area, AreaAnalysis, AnalysisStatus, AreaHotspot, SavomartStore
from .serializers import (
    AnalyzeSerializer,
    AreaAnalysisSerializer,
    AreaAnalysisStatusSerializer,
    AreaCreateSerializer,
    AreaSerializer,
    CompareAnalysesSerializer,
    AreaHotspotSerializer,
    SavomartStoreSerializer,
)
from .services import create_area_from_selection, queue_analysis, search_locations


class BDManagerPermission(HasRole):
    allowed_roles = (Role.BD_MANAGER,)


class LocationSearchView(APIView):
    permission_classes = [BDManagerPermission]

    def get(self, request):
        q = request.query_params.get("q", "")
        return Response({"results": search_locations(q)})


class AreaListCreateView(generics.ListCreateAPIView):
    permission_classes = [BDManagerPermission]
    serializer_class = AreaSerializer

    def get_queryset(self):
        return Area.objects.select_related("boundary").all()

    def create(self, request, *args, **kwargs):
        ser = AreaCreateSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        data = ser.validated_data
        area = create_area_from_selection(user=request.user, **data)
        return Response(AreaSerializer(area).data, status=status.HTTP_201_CREATED)


class AreaDetailView(generics.RetrieveAPIView):
    permission_classes = [BDManagerPermission]
    serializer_class = AreaSerializer
    queryset = Area.objects.select_related("boundary").all()


class AnalyzeAreaView(APIView):
    permission_classes = [BDManagerPermission]

    def post(self, request):
        ser = AnalyzeSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        try:
            area = Area.objects.get(pk=ser.validated_data["area_id"])
        except Area.DoesNotExist:
            return Response({"detail": "Area not found."}, status=404)
        analysis = queue_analysis(area, request.user)
        return Response(AreaAnalysisSerializer(analysis).data, status=201)


class AnalysisListView(generics.ListAPIView):
    permission_classes = [BDManagerPermission]
    serializer_class = AreaAnalysisSerializer
    filterset_fields = ["status", "area"]
    ordering_fields = ["created_at", "overall_score"]

    def get_queryset(self):
        return AreaAnalysis.objects.select_related("area", "area__boundary", "data").prefetch_related(
            "hotspots"
        )


class AnalysisDetailView(generics.RetrieveAPIView):
    permission_classes = [BDManagerPermission]
    serializer_class = AreaAnalysisSerializer
    queryset = AreaAnalysis.objects.select_related("area", "area__boundary", "data").prefetch_related(
        "hotspots"
    )


class AnalysisStatusView(generics.RetrieveAPIView):
    permission_classes = [BDManagerPermission]
    serializer_class = AreaAnalysisStatusSerializer
    queryset = AreaAnalysis.objects.all()


class AnalysisRetryView(APIView):
    permission_classes = [BDManagerPermission]

    def post(self, request, pk):
        try:
            analysis = AreaAnalysis.objects.select_related("area").get(pk=pk)
        except AreaAnalysis.DoesNotExist:
            return Response({"detail": "Not found."}, status=404)
        if analysis.status not in (AnalysisStatus.FAILED, AnalysisStatus.COMPLETED):
            return Response({"detail": "Only failed/completed analyses can be retried."}, status=400)
        new_analysis = queue_analysis(analysis.area, request.user)
        return Response(AreaAnalysisSerializer(new_analysis).data, status=201)


class CompareAnalysesView(APIView):
    permission_classes = [BDManagerPermission]

    def post(self, request):
        ser = CompareAnalysesSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        ids = ser.validated_data["analysis_ids"]
        analyses = AreaAnalysis.objects.filter(
            pk__in=ids, status=AnalysisStatus.COMPLETED
        ).select_related("area")
        return Response(
            {
                "results": [
                    {
                        "id": a.pk,
                        "area_name": a.area.name,
                        "pincode": a.area.pincode,
                        "overall_score": a.overall_score,
                        "component_scores": a.component_scores,
                        "created_at": a.created_at,
                        "is_demo_data": a.is_demo_data,
                    }
                    for a in analyses
                ]
            }
        )


class HotspotListView(generics.ListAPIView):
    permission_classes = [BDManagerPermission]
    serializer_class = AreaHotspotSerializer

    def get_queryset(self):
        qs = AreaHotspot.objects.select_related("analysis")
        analysis_id = self.request.query_params.get("analysis_id")
        if analysis_id:
            qs = qs.filter(analysis_id=analysis_id)
        return qs


class StoreListView(generics.ListAPIView):
    permission_classes = [BDManagerPermission]
    serializer_class = SavomartStoreSerializer
    queryset = SavomartStore.objects.filter(is_operational=True)
