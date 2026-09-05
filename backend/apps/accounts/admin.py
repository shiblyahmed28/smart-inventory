from django.contrib import admin
from django.contrib.auth.admin import UserAdmin as DjangoUserAdmin

from apps.accounts.models import (
    Role,
    RoleWarehouseAccess,
    User,
    UserPreference,
    UserRole,
    UserWarehouseGrant,
)


@admin.register(User)
class UserAdmin(DjangoUserAdmin):
    fieldsets = DjangoUserAdmin.fieldsets + (
        ("Spectrum", {"fields": ("employee_id", "designation", "phone", "phone_verified")}),
    )
    list_display = ("username", "email", "employee_id", "designation", "is_staff")


@admin.register(UserPreference)
class UserPreferenceAdmin(admin.ModelAdmin):
    list_display = ("user", "language", "theme", "use_bengali_numerals")
    list_filter = ("language", "theme")


class RoleWarehouseAccessInline(admin.TabularInline):
    model = RoleWarehouseAccess
    extra = 1


@admin.register(Role)
class RoleAdmin(admin.ModelAdmin):
    list_display = ("code", "is_system", "can_view_admin_dashboard")
    filter_horizontal = ("permissions",)
    inlines = [RoleWarehouseAccessInline]


@admin.register(UserRole)
class UserRoleAdmin(admin.ModelAdmin):
    list_display = ("user", "role")


@admin.register(UserWarehouseGrant)
class UserWarehouseGrantAdmin(admin.ModelAdmin):
    list_display = ("user", "warehouse", "granted_by", "expires_at")
