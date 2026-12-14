from django.db.models import Count
from rest_framework import generics, status
from rest_framework.response import Response

from apps.accounts.models import Role
from apps.accounts.permissions import IsBDExecutive, IsBDManager, IsBDManagerOrExecutive

from . import services
from .models import ScoutingAssignment
from .serializers import (
    ScoutingAssignmentCreateSerializer,
    ScoutingAssignmentSerializer,
    ScoutingAssignmentUpdateSerializer,
)


def _base_queryset():
    return (
        ScoutingAssignment.objects.select_related(
            "area", "area_analysis", "hotspot", "assigned_to", "assigned_by"
        )
        .annotate(properties_count=Count("properties", distinct=True))
        .order_by("-created_at")
    )


class AssignmentListCreateView(generics.ListCreateAPIView):
    """POST: BD Manager creates. GET: BD Manager lists all."""

    permission_classes = [IsBDManager]
    filterset_fields = ["status", "priority", "area", "assigned_to", "hotspot", "area_analysis"]
    search_fields = ["area__name", "instructions", "assigned_to__display_name", "assigned_to__email"]
    ordering_fields = ["created_at", "due_date", "priority", "status"]

    def get_queryset(self):
        return _base_queryset()

    def get_serializer_class(self):
        if self.request.method == "POST":
            return ScoutingAssignmentCreateSerializer
        return ScoutingAssignmentSerializer

    def create(self, request, *args, **kwargs):
        serializer = ScoutingAssignmentCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        assignment = services.create_assignment(assigned_by=request.user, **serializer.validated_data)
        assignment = _base_queryset().get(pk=assignment.pk)
        return Response(ScoutingAssignmentSerializer(assignment).data, status=status.HTTP_201_CREATED)


class MyAssignmentsView(generics.ListAPIView):
    """BD Executive: assignments assigned to me."""

    permission_classes = [IsBDExecutive]
    serializer_class = ScoutingAssignmentSerializer
    filterset_fields = ["status", "priority", "area"]
    search_fields = ["area__name", "instructions"]
    ordering_fields = ["created_at", "due_date", "priority", "status"]

    def get_queryset(self):
        return _base_queryset().filter(assigned_to=self.request.user)


class AssignmentDetailView(generics.RetrieveUpdateAPIView):
    """GET/PATCH: BD Manager (any) or BD Executive (own)."""

    permission_classes = [IsBDManagerOrExecutive]
    http_method_names = ["get", "patch", "head", "options"]

    def get_queryset(self):
        qs = _base_queryset()
        if self.request.user.role == Role.BD_EXECUTIVE:
            qs = qs.filter(assigned_to=self.request.user)
        return qs

    def get_serializer_class(self):
        if self.request.method == "PATCH":
            return ScoutingAssignmentUpdateSerializer
        return ScoutingAssignmentSerializer

    def update(self, request, *args, **kwargs):
        assignment = self.get_object()
        serializer = ScoutingAssignmentUpdateSerializer(data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        services.update_assignment(assignment, request.user, serializer.validated_data)
        assignment = _base_queryset().get(pk=assignment.pk)
        return Response(ScoutingAssignmentSerializer(assignment).data)
