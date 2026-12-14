from django.urls import path

from .views import (
    SurveyRequestBoundaryView,
    SurveyRequestDetailView,
    SurveyRequestForwardReportView,
    SurveyRequestGenerateReportView,
    SurveyRequestListCreateView,
    SurveyRequestReuseView,
)

urlpatterns = [
    path("catchments/requests/", SurveyRequestListCreateView.as_view(), name="catchment-requests"),
    path(
        "catchments/requests/<int:pk>/",
        SurveyRequestDetailView.as_view(),
        name="catchment-request-detail",
    ),
    path(
        "catchments/requests/<int:pk>/boundary/",
        SurveyRequestBoundaryView.as_view(),
        name="catchment-request-boundary",
    ),
    path(
        "catchments/requests/<int:pk>/reuse/",
        SurveyRequestReuseView.as_view(),
        name="catchment-request-reuse",
    ),
    path(
        "catchments/requests/<int:pk>/generate-report/",
        SurveyRequestGenerateReportView.as_view(),
        name="catchment-request-generate-report",
    ),
    path(
        "catchments/requests/<int:pk>/forward-report/",
        SurveyRequestForwardReportView.as_view(),
        name="catchment-request-forward-report",
    ),
]
