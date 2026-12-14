from rest_framework.authentication import BaseAuthentication

from .models import User


class DemoUserAuthentication(BaseAuthentication):
    """Authenticate via X-Demo-User-Id header for hackathon demo mode."""

    header = "HTTP_X_DEMO_USER_ID"

    def authenticate(self, request):
        user_id = request.META.get(self.header)
        if not user_id:
            return None
        try:
            user = User.objects.get(pk=user_id, is_active=True)
        except (User.DoesNotExist, ValueError):
            return None
        return (user, None)
