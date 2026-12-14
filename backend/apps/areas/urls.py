from django.urls import path

from .views import (
    AnalysisDetailView,
    AnalysisListView,
    AnalysisRetryView,
    AnalysisStatusView,
    AnalyzeAreaView,
    AreaDetailView,
    AreaListCreateView,
    CompareAnalysesView,
    HotspotListView,
    LocationSearchView,
    StoreListView,
)

urlpatterns = [
    path("areas/search/", LocationSearchView.as_view()),
    path("areas/", AreaListCreateView.as_view()),
    path("areas/<int:pk>/", AreaDetailView.as_view()),
    path("areas/analyze/", AnalyzeAreaView.as_view()),
    path("areas/analyses/", AnalysisListView.as_view()),
    path("areas/analyses/<int:pk>/", AnalysisDetailView.as_view()),
    path("areas/analyses/<int:pk>/status/", AnalysisStatusView.as_view()),
    path("areas/analyses/<int:pk>/retry/", AnalysisRetryView.as_view()),
    path("areas/compare/", CompareAnalysesView.as_view()),
    path("areas/hotspots/", HotspotListView.as_view()),
    path("stores/", StoreListView.as_view()),
]
