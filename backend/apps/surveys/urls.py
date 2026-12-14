from django.urls import path

from .views import (
    MyTasksView,
    ResponseDetailView,
    ResponseListCreateView,
    ResponsePhotoUploadView,
    ResponseReviewView,
    ResponseSubmitView,
    TaskDetailView,
    TaskListCreateView,
)

urlpatterns = [
    path("surveys/tasks/", TaskListCreateView.as_view(), name="survey-tasks"),
    path("surveys/tasks/<int:pk>/", TaskDetailView.as_view(), name="survey-task-detail"),
    path("surveys/my-tasks/", MyTasksView.as_view(), name="survey-my-tasks"),
    path("surveys/responses/", ResponseListCreateView.as_view(), name="survey-responses"),
    path(
        "surveys/responses/<int:pk>/",
        ResponseDetailView.as_view(),
        name="survey-response-detail",
    ),
    path(
        "surveys/responses/<int:pk>/photos/",
        ResponsePhotoUploadView.as_view(),
        name="survey-response-photos",
    ),
    path(
        "surveys/responses/<int:pk>/submit/",
        ResponseSubmitView.as_view(),
        name="survey-response-submit",
    ),
    path(
        "surveys/responses/<int:pk>/review/",
        ResponseReviewView.as_view(),
        name="survey-response-review",
    ),
]
