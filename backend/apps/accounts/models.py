from django.contrib.auth.models import AbstractUser
from django.db import models


class Role(models.TextChoices):
    ADMINISTRATOR = "ADMINISTRATOR", "Administrator"
    BD_MANAGER = "BD_MANAGER", "BD Manager"
    BD_EXECUTIVE = "BD_EXECUTIVE", "BD Executive"
    SURVEY_MANAGER = "SURVEY_MANAGER", "Survey Manager"
    SURVEY_EXECUTIVE = "SURVEY_EXECUTIVE", "Survey Executive"


# Roles an Administrator may create / assign (not other admins by default).
OPERATIONAL_ROLES = (
    Role.BD_MANAGER,
    Role.BD_EXECUTIVE,
    Role.SURVEY_MANAGER,
    Role.SURVEY_EXECUTIVE,
)


class User(AbstractUser):
    email = models.EmailField(unique=True)
    role = models.CharField(max_length=32, choices=Role.choices)
    display_name = models.CharField(max_length=120, blank=True)
    is_demo = models.BooleanField(default=False)

    USERNAME_FIELD = "email"
    REQUIRED_FIELDS = ["username"]

    class Meta:
        ordering = ["role", "email"]

    def __str__(self):
        return f"{self.display_name or self.email} ({self.role})"

    @property
    def effective_name(self):
        return self.display_name or self.get_full_name() or self.email


class ActivityLog(models.Model):
    actor = models.ForeignKey(
        User, null=True, blank=True, on_delete=models.SET_NULL, related_name="activities"
    )
    action = models.CharField(max_length=100)
    entity_type = models.CharField(max_length=64)
    entity_id = models.CharField(max_length=64)
    metadata = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["entity_type", "entity_id"]),
            models.Index(fields=["-created_at"]),
        ]

    def __str__(self):
        return f"{self.action} {self.entity_type}:{self.entity_id}"
