from django.urls import path

from .views import AssignmentDetailView, AssignmentListCreateView, MyAssignmentsView

urlpatterns = [
    path("scouting/assignments/", AssignmentListCreateView.as_view(), name="scouting-assignments"),
    path("scouting/my-assignments/", MyAssignmentsView.as_view(), name="scouting-my-assignments"),
    path(
        "scouting/assignments/<int:pk>/",
        AssignmentDetailView.as_view(),
        name="scouting-assignment-detail",
    ),
]
