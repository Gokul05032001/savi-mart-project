from django.contrib import admin
from django.contrib.auth.admin import UserAdmin as DjangoUserAdmin

from .models import ActivityLog, User


@admin.register(User)
class UserAdmin(DjangoUserAdmin):
    list_display = ("email", "display_name", "role", "is_demo", "is_staff")
    list_filter = ("role", "is_demo", "is_staff")
    search_fields = ("email", "display_name", "username")
    ordering = ("email",)
    fieldsets = DjangoUserAdmin.fieldsets + (
        ("SiteScout", {"fields": ("role", "display_name", "is_demo")}),
    )
    add_fieldsets = DjangoUserAdmin.add_fieldsets + (
        ("SiteScout", {"fields": ("email", "role", "display_name", "is_demo")}),
    )


@admin.register(ActivityLog)
class ActivityLogAdmin(admin.ModelAdmin):
    list_display = ("action", "entity_type", "entity_id", "actor", "created_at")
    list_filter = ("action", "entity_type")
