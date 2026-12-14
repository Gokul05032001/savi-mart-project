from django.contrib.auth import get_user_model
from django.utils.functional import SimpleLazyObject


def _get_demo_user(request):
    if getattr(request, "_cached_demo_user", None) is not None:
        return request._cached_demo_user
    user_id = request.META.get("HTTP_X_DEMO_USER_ID")
    user = None
    if user_id:
        User = get_user_model()
        try:
            user = User.objects.get(pk=user_id, is_active=True)
        except (User.DoesNotExist, ValueError, TypeError):
            user = None
    request._cached_demo_user = user
    return user


class DemoUserMiddleware:
    """Attach demo user from header when session auth is empty."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if not getattr(request, "user", None) or not request.user.is_authenticated:
            demo = _get_demo_user(request)
            if demo is not None:
                request.user = demo
        return self.get_response(request)
