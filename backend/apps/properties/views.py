from django.http import Http404
from rest_framework import generics, status
from rest_framework.exceptions import ValidationError
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.models import Role
from apps.accounts.permissions import HasRole, IsBDExecutive, IsBDManager, IsBDManagerOrExecutive

from . import services
from .models import Property, PropertyStatus
from .serializers import (
    DuplicateCheckSerializer,
    PropertyDetailSerializer,
    PropertyEvaluationSerializer,
    PropertyListSerializer,
    PropertyPhotoSerializer,
    PropertyStatusHistorySerializer,
    PropertyWriteSerializer,
    StatusChangeSerializer,
    SubmitSerializer,
)


class CanViewProperty(HasRole):
    allowed_roles = (Role.BD_MANAGER, Role.BD_EXECUTIVE, Role.SURVEY_MANAGER)


def _property_queryset():
    return Property.objects.select_related(
        "created_by", "scouting_assignment"
    ).prefetch_related("photos", "evaluations")


def visible_properties(user):
    """Role-scoped queryset: managers see submitted; executives own; survey managers
    only properties that have a catchment request."""
    qs = _property_queryset()
    if user.role == Role.BD_MANAGER:
        return qs.filter(is_draft=False)
    if user.role == Role.BD_EXECUTIVE:
        return qs.filter(created_by=user)
    if user.role == Role.SURVEY_MANAGER:
        return qs.filter(is_draft=False, survey_requests__isnull=False).distinct()
    return qs.none()


def _own_property_or_404(request, pk):
    try:
        return _property_queryset().get(pk=pk, created_by=request.user)
    except Property.DoesNotExist:
        raise Http404


def _manager_property_or_404(pk):
    try:
        return _property_queryset().get(pk=pk, is_draft=False)
    except Property.DoesNotExist:
        raise Http404


def _detail(prop, request):
    prop = _property_queryset().get(pk=prop.pk)
    return PropertyDetailSerializer(prop, context={"request": request}).data


class PropertyListCreateView(generics.ListCreateAPIView):
    filterset_fields = [
        "is_draft",
        "pincode",
        "locality",
        "created_by",
        "property_type",
        "occupancy_status",
        "scouting_assignment",
    ]
    search_fields = ["reference_name", "address", "locality", "pincode"]
    ordering_fields = ["created_at", "updated_at", "monthly_rent", "building_area_sqft", "status"]

    def get_permissions(self):
        if self.request.method == "POST":
            return [IsBDExecutive()]
        return [IsBDManagerOrExecutive()]

    def get_serializer_class(self):
        return PropertyWriteSerializer if self.request.method == "POST" else PropertyListSerializer

    def get_queryset(self):
        qs = visible_properties(self.request.user)
        statuses = self.request.query_params.get("status")
        if statuses:
            values = [s.strip().upper() for s in statuses.split(",") if s.strip()]
            invalid = [s for s in values if s not in PropertyStatus.values]
            if invalid:
                raise ValidationError({"status": f"Unknown status: {', '.join(invalid)}"})
            qs = qs.filter(status__in=values)
        return qs

    def create(self, request, *args, **kwargs):
        serializer = PropertyWriteSerializer(data=request.data, context={"request": request})
        serializer.is_valid(raise_exception=True)
        data = dict(serializer.validated_data)
        submit = data.pop("submit", False)
        confirm = data.pop("confirm_duplicate", False)
        prop = services.create_property(request.user, data, submit=submit, confirm_duplicate=confirm)
        return Response(_detail(prop, request), status=status.HTTP_201_CREATED)


class PropertyDetailView(generics.RetrieveUpdateDestroyAPIView):
    http_method_names = ["get", "patch", "delete", "head", "options"]

    def get_permissions(self):
        if self.request.method == "PATCH":
            return [IsBDExecutive()]
        if self.request.method == "DELETE":
            return [IsBDManagerOrExecutive()]
        return [CanViewProperty()]

    def get_serializer_class(self):
        return PropertyWriteSerializer if self.request.method == "PATCH" else PropertyDetailSerializer

    def get_queryset(self):
        return visible_properties(self.request.user)

    def update(self, request, *args, **kwargs):
        prop = self.get_object()
        serializer = PropertyWriteSerializer(
            prop, data=request.data, partial=True, context={"request": request}
        )
        serializer.is_valid(raise_exception=True)
        data = dict(serializer.validated_data)
        submit = data.pop("submit", False)
        confirm = data.pop("confirm_duplicate", False)
        services.update_property(prop, request.user, data)
        if submit:
            services.submit_property(prop, request.user, confirm_duplicate=confirm)
        return Response(_detail(prop, request))

    def destroy(self, request, *args, **kwargs):
        prop = self.get_object()
        services.delete_property(prop, request.user)
        return Response(status=status.HTTP_204_NO_CONTENT)


class PropertySubmitView(APIView):
    permission_classes = [IsBDExecutive]

    def post(self, request, pk):
        prop = _own_property_or_404(request, pk)
        serializer = SubmitSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        services.submit_property(
            prop, request.user, confirm_duplicate=serializer.validated_data["confirm_duplicate"]
        )
        return Response(_detail(prop, request))


class PropertyPhotoUploadView(APIView):
    permission_classes = [IsBDExecutive]
    parser_classes = [MultiPartParser, FormParser, JSONParser]

    def post(self, request, pk):
        prop = _own_property_or_404(request, pk)
        if prop.status not in services.EXECUTIVE_PHOTO_STATES:
            raise ValidationError(
                {"detail": f"Photos cannot be added while the property is {prop.status}."}
            )
        files = []
        for key in ("image", "images", "photos"):
            files.extend(request.FILES.getlist(key))
        if not files:
            raise ValidationError({"image": "Upload at least one image file."})
        captions = request.data.getlist("captions") if hasattr(request.data, "getlist") else []
        caption = request.data.get("caption", "")
        created = []
        for idx, file in enumerate(files):
            serializer = PropertyPhotoSerializer(
                data={"image": file, "caption": captions[idx] if idx < len(captions) else caption},
                context={"request": request},
            )
            serializer.is_valid(raise_exception=True)
            created.append(serializer.save(property=prop))
        services.log_activity(
            request.user, "property_photos_uploaded", "property", prop.pk, count=len(created)
        )
        data = PropertyPhotoSerializer(created, many=True, context={"request": request}).data
        return Response(data, status=status.HTTP_201_CREATED)


class PropertyEvaluateView(APIView):
    permission_classes = [IsBDManager]

    def post(self, request, pk):
        prop = _manager_property_or_404(pk)
        evaluation = services.evaluate_property(prop, actor=request.user)
        return Response(
            PropertyEvaluationSerializer(evaluation, context={"request": request}).data,
            status=status.HTTP_201_CREATED,
        )


class PropertyStatusView(APIView):
    permission_classes = [IsBDManager]

    def post(self, request, pk):
        prop = _manager_property_or_404(pk)
        serializer = StatusChangeSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        services.manager_change_status(
            prop,
            serializer.validated_data["status"],
            request.user,
            serializer.validated_data["reason"],
        )
        return Response(_detail(prop, request))


class PropertyHistoryView(generics.ListAPIView):
    permission_classes = [IsBDManager]
    serializer_class = PropertyStatusHistorySerializer
    filter_backends = []

    def get_queryset(self):
        prop = _manager_property_or_404(self.kwargs["pk"])
        return prop.status_history.select_related("changed_by")


class PropertyCatchmentRequestView(APIView):
    """Shortcut: BD Manager creates a catchment SurveyRequest for this property."""

    permission_classes = [IsBDManager]

    def post(self, request, pk):
        from apps.catchments import services as catchment_services
        from apps.catchments.serializers import (
            SurveyRequestDetailSerializer,
            SurveyRequestShortcutSerializer,
        )

        prop = _manager_property_or_404(pk)
        serializer = SurveyRequestShortcutSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        survey_request = catchment_services.create_survey_request(
            actor=request.user, property=prop, **serializer.validated_data
        )
        return Response(
            SurveyRequestDetailSerializer(survey_request, context={"request": request}).data,
            status=status.HTTP_201_CREATED,
        )


class PropertyCompareView(APIView):
    permission_classes = [IsBDManager]

    def get(self, request):
        raw = request.query_params.get("ids", "")
        try:
            ids = [int(i) for i in raw.split(",") if i.strip()]
        except ValueError:
            raise ValidationError({"ids": "Comma-separated integer ids expected."})
        ids = list(dict.fromkeys(ids))
        if not 2 <= len(ids) <= 6:
            raise ValidationError({"ids": "Provide between 2 and 6 property ids."})
        props = list(_property_queryset().filter(pk__in=ids, is_draft=False))
        found = {p.pk for p in props}
        missing = [i for i in ids if i not in found]
        if missing:
            raise ValidationError({"ids": f"Properties not found: {missing}"})
        props.sort(key=lambda p: ids.index(p.pk))
        return Response(services.build_comparison(props))


class PropertyCheckDuplicateView(APIView):
    permission_classes = [IsBDExecutive]

    def post(self, request):
        serializer = DuplicateCheckSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        payload = services.duplicate_check_payload(
            data["location"],
            data["reference_name"],
            data["address"],
            exclude_id=data.get("exclude_id"),
        )
        return Response(payload)
