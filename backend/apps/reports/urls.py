"""Reports API.

Property comparison (`GET /api/properties/compare/?ids=`) intentionally lives in the
properties app; this module covers catchment reports, decision packs and final
recommendations.
"""
from django.urls import path

from .views import (
    CatchmentReportByRequestView,
    CatchmentReportDetailView,
    DecisionPackView,
    RecommendationDetailView,
    RecommendationListView,
    RecommendView,
)

urlpatterns = [
    path(
        "reports/catchments/by-request/<int:request_id>/",
        CatchmentReportByRequestView.as_view(),
        name="report-catchment-by-request",
    ),
    path(
        "reports/catchments/<int:pk>/",
        CatchmentReportDetailView.as_view(),
        name="report-catchment-detail",
    ),
    path(
        "reports/properties/<int:pk>/decision/",
        DecisionPackView.as_view(),
        name="report-decision-pack",
    ),
    path(
        "reports/properties/<int:pk>/recommend/",
        RecommendView.as_view(),
        name="report-recommend",
    ),
    path(
        "reports/recommendations/",
        RecommendationListView.as_view(),
        name="report-recommendations",
    ),
    path(
        "reports/recommendations/<int:pk>/",
        RecommendationDetailView.as_view(),
        name="report-recommendation-detail",
    ),
]
