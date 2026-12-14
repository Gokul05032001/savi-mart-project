from django.contrib.auth import authenticate
from rest_framework import generics, permissions, status
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework_simplejwt.tokens import RefreshToken

from .models import OPERATIONAL_ROLES, ActivityLog, Role, User
from .permissions import IsAdministrator
from .serializers import (
    ActivityLogSerializer,
    LoginSerializer,
    UserCreateSerializer,
    UserSerializer,
    UserUpdateSerializer,
)


def _tokens_for(user: User) -> dict:
    refresh = RefreshToken.for_user(user)
    return {
        "access": str(refresh.access_token),
        "refresh": str(refresh),
        "user": UserSerializer(user).data,
    }


class LoginView(APIView):
    permission_classes = [permissions.AllowAny]

    def post(self, request):
        serializer = LoginSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        email = serializer.validated_data["email"].strip().lower()
        password = serializer.validated_data["password"]
        try:
            account = User.objects.get(email__iexact=email)
        except User.DoesNotExist:
            return Response({"detail": "Invalid email or password."}, status=status.HTTP_401_UNAUTHORIZED)
        if not account.is_active:
            return Response({"detail": "This account is disabled."}, status=status.HTTP_403_FORBIDDEN)
        # USERNAME_FIELD is email
        user = authenticate(request, email=email, password=password)
        if user is None and account.check_password(password):
            user = account
        if user is None:
            return Response({"detail": "Invalid email or password."}, status=status.HTTP_401_UNAUTHORIZED)
        ActivityLog.objects.create(
            actor=user,
            action="login",
            entity_type="user",
            entity_id=str(user.pk),
        )
        return Response(_tokens_for(user))


class LogoutView(APIView):
    def post(self, request):
        # Client discards JWT; we only log the event (no token blacklist required).
        ActivityLog.objects.create(
            actor=request.user,
            action="logout",
            entity_type="user",
            entity_id=str(request.user.pk),
        )
        return Response({"detail": "Signed out."})


class MeView(APIView):
    def get(self, request):
        return Response(UserSerializer(request.user).data)


class UserListCreateView(generics.ListCreateAPIView):
    """
    GET: authenticated users can list (filter by role) — needed for assignment dropdowns.
    POST: Administrator only — create operational-role users.
    """

    search_fields = ["email", "display_name", "username"]
    filterset_fields = ["role", "is_active"]
    ordering_fields = ["email", "role", "date_joined", "display_name"]

    def get_permissions(self):
        if self.request.method == "POST":
            return [IsAdministrator()]
        return [permissions.IsAuthenticated()]

    def get_serializer_class(self):
        if self.request.method == "POST":
            return UserCreateSerializer
        return UserSerializer

    def get_queryset(self):
        qs = User.objects.all().order_by("role", "email")
        # Non-admins only see active operational users (for pickers)
        if getattr(self.request.user, "role", None) != Role.ADMINISTRATOR:
            qs = qs.filter(is_active=True).exclude(role=Role.ADMINISTRATOR)
        role = self.request.query_params.get("role")
        if role:
            qs = qs.filter(role=role)
        return qs

    def create(self, request, *args, **kwargs):
        serializer = UserCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        email = data["email"]
        username = email.split("@")[0][:140]
        # Ensure unique username
        base = username
        i = 1
        while User.objects.filter(username=username).exists():
            username = f"{base}{i}"
            i += 1
        user = User.objects.create_user(
            username=username,
            email=email,
            password=data["password"],
            role=data["role"],
            display_name=data.get("display_name") or email.split("@")[0],
            first_name=data.get("first_name", ""),
            last_name=data.get("last_name", ""),
            is_demo=False,
            is_staff=False,
        )
        ActivityLog.objects.create(
            actor=request.user,
            action="user_created",
            entity_type="user",
            entity_id=str(user.pk),
            metadata={"email": user.email, "role": user.role},
        )
        return Response(UserSerializer(user).data, status=status.HTTP_201_CREATED)


class UserDetailView(generics.RetrieveUpdateDestroyAPIView):
    queryset = User.objects.all()
    permission_classes = [IsAdministrator]

    def get_serializer_class(self):
        if self.request.method in ("PUT", "PATCH"):
            return UserUpdateSerializer
        return UserSerializer

    def update(self, request, *args, **kwargs):
        user = self.get_object()
        if user.role == Role.ADMINISTRATOR and user.pk != request.user.pk:
            # Allow editing other admins' active flag only via careful path — block role demotion of last admin later
            pass
        serializer = UserUpdateSerializer(data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        if "role" in data:
            if user.role == Role.ADMINISTRATOR:
                return Response(
                    {"detail": "Cannot change an administrator's role here."},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            user.role = data["role"]
        if "display_name" in data:
            user.display_name = data["display_name"]
        if "first_name" in data:
            user.first_name = data["first_name"]
        if "last_name" in data:
            user.last_name = data["last_name"]
        if "is_active" in data:
            if user.pk == request.user.pk and not data["is_active"]:
                return Response({"detail": "You cannot deactivate your own account."}, status=400)
            user.is_active = data["is_active"]
        if data.get("password"):
            user.set_password(data["password"])
        user.save()
        ActivityLog.objects.create(
            actor=request.user,
            action="user_updated",
            entity_type="user",
            entity_id=str(user.pk),
            metadata={"fields": list(data.keys())},
        )
        return Response(UserSerializer(user).data)

    def destroy(self, request, *args, **kwargs):
        user = self.get_object()
        if user.pk == request.user.pk:
            return Response({"detail": "You cannot delete your own account."}, status=400)
        if user.role == Role.ADMINISTRATOR:
            admin_count = User.objects.filter(role=Role.ADMINISTRATOR, is_active=True).count()
            if admin_count <= 1:
                return Response({"detail": "Cannot delete the last administrator."}, status=400)
        if user.role not in OPERATIONAL_ROLES and user.role != Role.ADMINISTRATOR:
            return Response({"detail": "Unknown role."}, status=400)
        # Soft-delete preferred for history FKs — deactivate + mark
        email = user.email
        user.is_active = False
        user.email = f"deleted+{user.pk}.{email}"
        user.set_unusable_password()
        user.save(update_fields=["is_active", "email", "password"])
        ActivityLog.objects.create(
            actor=request.user,
            action="user_deleted",
            entity_type="user",
            entity_id=str(user.pk),
            metadata={"email": email, "role": user.role},
        )
        return Response(status=status.HTTP_204_NO_CONTENT)


class ActivityListView(generics.ListAPIView):
    serializer_class = ActivityLogSerializer
    permission_classes = [IsAdministrator]

    def get_queryset(self):
        return ActivityLog.objects.select_related("actor")[:200]


class RoleChoicesView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def get(self, request):
        # Admins see all roles; others see operational only (for info)
        if request.user.role == Role.ADMINISTRATOR:
            roles = list(Role)
        else:
            roles = list(OPERATIONAL_ROLES)
        return Response([{"value": c.value, "label": c.label} for c in roles])


class OperationalRolesView(APIView):
    """Roles the administrator can assign when creating users."""

    permission_classes = [IsAdministrator]

    def get(self, request):
        return Response([{"value": c.value, "label": c.label} for c in OPERATIONAL_ROLES])
