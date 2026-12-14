from django.urls import path

from .views import (
    PropertyCatchmentRequestView,
    PropertyCheckDuplicateView,
    PropertyCompareView,
    PropertyDetailView,
    PropertyEvaluateView,
    PropertyHistoryView,
    PropertyListCreateView,
    PropertyPhotoUploadView,
    PropertyStatusView,
    PropertySubmitView,
)

urlpatterns = [
    path("properties/", PropertyListCreateView.as_view(), name="property-list"),
    path("properties/compare/", PropertyCompareView.as_view(), name="property-compare"),
    path(
        "properties/check-duplicate/",
        PropertyCheckDuplicateView.as_view(),
        name="property-check-duplicate",
    ),
    path("properties/<int:pk>/", PropertyDetailView.as_view(), name="property-detail"),
    path("properties/<int:pk>/submit/", PropertySubmitView.as_view(), name="property-submit"),
    path("properties/<int:pk>/photos/", PropertyPhotoUploadView.as_view(), name="property-photos"),
    path("properties/<int:pk>/evaluate/", PropertyEvaluateView.as_view(), name="property-evaluate"),
    path("properties/<int:pk>/status/", PropertyStatusView.as_view(), name="property-status"),
    path("properties/<int:pk>/history/", PropertyHistoryView.as_view(), name="property-history"),
    path(
        "properties/<int:pk>/catchment-request/",
        PropertyCatchmentRequestView.as_view(),
        name="property-catchment-request",
    ),
]
