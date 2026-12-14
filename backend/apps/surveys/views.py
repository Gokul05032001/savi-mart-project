from rest_framework import generics, status
from rest_framework.exceptions import ValidationError
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.models import Role
from apps.accounts.permissions import IsSurveyExecutive, IsSurveyManager, IsSurveyTeam

from . import services
from .models import SurveyResponse, SurveyTask
from .serializers import (
    ReviewSerializer,
    SurveyPhotoSerializer,
    SurveyResponseSerializer,
    SurveyResponseWriteSerializer,
    SurveyTaskCreateSerializer,
    SurveyTaskSerializer,
    SurveyTaskUpdateSerializer,
)


def _task_queryset():
    return SurveyTask.objects.select_related(
        "survey_request",
        "survey_request__area",
        "survey_request__property",
        "survey_request__boundary",
        "assigned_to",
        "assigned_by",
        "response",
    )


def _response_queryset():
    return SurveyResponse.objects.select_related(
        "task", "task__survey_request", "reviewed_by"
    ).prefetch_related("photos")


def _scoped_tasks(user):
    qs = _task_queryset()
    if user.role == Role.SURVEY_EXECUTIVE:
        qs = qs.filter(assigned_to=user)
    return qs


def _scoped_responses(user):
    qs = _response_queryset()
    if user.role == Role.SURVEY_EXECUTIVE:
        qs = qs.filter(task__assigned_to=user)
    return qs


def _response_data(response, request):
    response = _response_queryset().get(pk=response.pk)
    return SurveyResponseSerializer(response, context={"request": request}).data


# --------------------------------------------------------------------------- #
# Tasks
# --------------------------------------------------------------------------- #
class TaskListCreateView(generics.ListCreateAPIView):
    permission_classes = [IsSurveyManager]
    filterset_fields = ["survey_request", "status", "assigned_to", "priority"]
    search_fields = ["lane_name", "instructions", "assigned_to__display_name"]
    ordering_fields = ["created_at", "due_date", "priority", "status"]

    def get_queryset(self):
        return _task_queryset()

    def get_serializer_class(self):
        return SurveyTaskCreateSerializer if self.request.method == "POST" else SurveyTaskSerializer

    def create(self, request, *args, **kwargs):
        serializer = SurveyTaskCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = dict(serializer.validated_data)
        survey_request = data.pop("survey_request")
        assigned_to = data.pop("assigned_to", None)
        task = services.create_task(request.user, survey_request, assigned_to, **data)
        task = _task_queryset().get(pk=task.pk)
        return Response(SurveyTaskSerializer(task).data, status=status.HTTP_201_CREATED)


class MyTasksView(generics.ListAPIView):
    permission_classes = [IsSurveyExecutive]
    serializer_class = SurveyTaskSerializer
    filterset_fields = ["status", "priority", "survey_request"]
    search_fields = ["lane_name"]
    ordering_fields = ["created_at", "due_date", "priority", "status"]

    def get_queryset(self):
        return _task_queryset().filter(assigned_to=self.request.user)


class TaskDetailView(generics.RetrieveUpdateAPIView):
    http_method_names = ["get", "patch", "head", "options"]

    def get_permissions(self):
        if self.request.method == "PATCH":
            return [IsSurveyManager()]
        return [IsSurveyTeam()]

    def get_queryset(self):
        return _scoped_tasks(self.request.user)

    def get_serializer_class(self):
        return SurveyTaskUpdateSerializer if self.request.method == "PATCH" else SurveyTaskSerializer

    def update(self, request, *args, **kwargs):
        task = self.get_object()
        serializer = SurveyTaskUpdateSerializer(data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        services.update_task(task, request.user, dict(serializer.validated_data))
        return Response(SurveyTaskSerializer(_task_queryset().get(pk=task.pk)).data)


# --------------------------------------------------------------------------- #
# Responses
# --------------------------------------------------------------------------- #
class ResponseListCreateView(generics.ListCreateAPIView):
    filterset_fields = ["task", "task__survey_request", "is_draft", "task__status", "reviewed_by"]
    search_fields = ["task__lane_name", "notes"]
    ordering_fields = ["created_at", "updated_at", "submitted_at", "survey_date"]

    def get_permissions(self):
        if self.request.method == "POST":
            return [IsSurveyExecutive()]
        return [IsSurveyTeam()]

    def get_queryset(self):
        return _scoped_responses(self.request.user)

    def get_serializer_class(self):
        return (
            SurveyResponseWriteSerializer
            if self.request.method == "POST"
            else SurveyResponseSerializer
        )

    def create(self, request, *args, **kwargs):
        """Create a draft, or update the existing draft for the same task."""
        raw_task = request.data.get("task")
        try:
            task = _scoped_tasks(request.user).get(pk=int(raw_task))
        except (TypeError, ValueError):
            raise ValidationError({"task": "A valid task id is required."})
        except SurveyTask.DoesNotExist:
            raise ValidationError({"task": "Task not found or not assigned to you."})
        existing = services.get_response(task)
        serializer = SurveyResponseWriteSerializer(
            existing, data=request.data, partial=existing is not None
        )
        serializer.is_valid(raise_exception=True)
        data = dict(serializer.validated_data)
        data.pop("task", None)
        response, created = services.save_response(request.user, task, data, response=existing)
        return Response(
            _response_data(response, request),
            status=status.HTTP_201_CREATED if created else status.HTTP_200_OK,
        )


class ResponseDetailView(generics.RetrieveUpdateDestroyAPIView):
    http_method_names = ["get", "patch", "delete", "head", "options"]

    def get_permissions(self):
        if self.request.method in ("PATCH", "DELETE"):
            return [IsSurveyExecutive()]
        return [IsSurveyTeam()]

    def get_queryset(self):
        return _scoped_responses(self.request.user)

    def get_serializer_class(self):
        return (
            SurveyResponseWriteSerializer
            if self.request.method == "PATCH"
            else SurveyResponseSerializer
        )

    def update(self, request, *args, **kwargs):
        response = self.get_object()
        serializer = SurveyResponseWriteSerializer(response, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        data = dict(serializer.validated_data)
        data.pop("task", None)
        services.save_response(request.user, response.task, data, response=response)
        return Response(_response_data(response, request))

    def destroy(self, request, *args, **kwargs):
        response = self.get_object()
        task = services.discard_draft(response, request.user)
        return Response(
            SurveyTaskSerializer(_task_queryset().get(pk=task.pk)).data,
            status=status.HTTP_200_OK,
        )


class ResponsePhotoUploadView(APIView):
    permission_classes = [IsSurveyExecutive]
    parser_classes = [MultiPartParser, FormParser, JSONParser]

    def post(self, request, pk):
        response = generics.get_object_or_404(_scoped_responses(request.user), pk=pk)
        if not response.is_draft or response.task.status not in services.WORKABLE:
            raise ValidationError({"detail": "Photos can only be added while the response is a draft."})
        files = []
        for key in ("image", "images", "photos"):
            files.extend(request.FILES.getlist(key))
        if not files:
            raise ValidationError({"image": "Upload at least one image file."})
        category = request.data.get("category") or "OTHER"
        caption = request.data.get("caption", "")
        created = []
        for file in files:
            serializer = SurveyPhotoSerializer(
                data={"image": file, "category": category, "caption": caption},
                context={"request": request},
            )
            serializer.is_valid(raise_exception=True)
            created.append(serializer.save(response=response))
        services.log_activity(
            request.user,
            "survey_photos_uploaded",
            "survey_response",
            response.pk,
            count=len(created),
        )
        return Response(
            SurveyPhotoSerializer(created, many=True, context={"request": request}).data,
            status=status.HTTP_201_CREATED,
        )


class ResponseSubmitView(APIView):
    permission_classes = [IsSurveyExecutive]

    def post(self, request, pk):
        response = generics.get_object_or_404(_scoped_responses(request.user), pk=pk)
        services.submit_response(response, request.user)
        return Response(_response_data(response, request))


class ResponseReviewView(APIView):
    permission_classes = [IsSurveyManager]

    def post(self, request, pk):
        response = generics.get_object_or_404(_response_queryset(), pk=pk)
        serializer = ReviewSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        services.review_response(
            response,
            request.user,
            serializer.validated_data["decision"],
            serializer.validated_data["comment"],
        )
        data = _response_data(response, request)
        siblings = SurveyTask.objects.filter(survey_request=response.task.survey_request_id)
        data["request_progress"] = {
            "lanes_total": siblings.exclude(status="REJECTED").count(),
            "lanes_approved": siblings.filter(status="APPROVED").count(),
            "ready_to_generate_report": not siblings.exclude(status__in=["APPROVED", "REJECTED"]).exists()
            and siblings.filter(status="APPROVED").exists(),
        }
        return Response(data)
