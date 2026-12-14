from rest_framework.permissions import BasePermission

from .models import Role


class IsAuthenticatedUser(BasePermission):
    def has_permission(self, request, view):
        return bool(request.user and request.user.is_authenticated)


class HasRole(BasePermission):
    allowed_roles: tuple[str, ...] = ()

    def has_permission(self, request, view):
        if not request.user or not request.user.is_authenticated:
            return False
        roles = getattr(view, "allowed_roles", None) or self.allowed_roles
        return request.user.role in roles


class IsAdministrator(HasRole):
    allowed_roles = (Role.ADMINISTRATOR,)


class IsBDManager(HasRole):
    allowed_roles = (Role.BD_MANAGER,)


class IsBDExecutive(HasRole):
    allowed_roles = (Role.BD_EXECUTIVE,)


class IsSurveyManager(HasRole):
    allowed_roles = (Role.SURVEY_MANAGER,)


class IsSurveyExecutive(HasRole):
    allowed_roles = (Role.SURVEY_EXECUTIVE,)


class IsBDManagerOrExecutive(HasRole):
    allowed_roles = (Role.BD_MANAGER, Role.BD_EXECUTIVE)


class IsSurveyTeam(HasRole):
    allowed_roles = (Role.SURVEY_MANAGER, Role.SURVEY_EXECUTIVE)


# Backwards-compatible alias
IsDemoAuthenticated = IsAuthenticatedUser
