from django.urls import path
from rest_framework_simplejwt.views import TokenRefreshView

from .views import (
    ActivityListView,
    LoginView,
    LogoutView,
    MeView,
    OperationalRolesView,
    RoleChoicesView,
    UserDetailView,
    UserListCreateView,
)

urlpatterns = [
    path("auth/login/", LoginView.as_view()),
    path("auth/logout/", LogoutView.as_view()),
    path("auth/refresh/", TokenRefreshView.as_view()),
    path("users/me/", MeView.as_view()),
    path("users/roles/", RoleChoicesView.as_view()),
    path("users/operational-roles/", OperationalRolesView.as_view()),
    path("users/", UserListCreateView.as_view()),
    path("users/<int:pk>/", UserDetailView.as_view()),
    path("activity/", ActivityListView.as_view()),
]
