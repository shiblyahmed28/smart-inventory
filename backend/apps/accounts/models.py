from django.contrib.auth.models import AbstractUser, Permission
from django.db import models
from django.db.models.deletion import ProtectedError

from apps.core.i18n import I18nField
from apps.core.models import TimeStampedModel


class User(AbstractUser):
    employee_id = models.CharField(max_length=32, unique=True, null=True, blank=True)
    designation = models.CharField(max_length=150, blank=True, default="")
    phone = models.CharField(max_length=20, blank=True, default="")
    phone_verified = models.BooleanField(default=False)


class UserPreference(models.Model):
    LANGUAGE_CHOICES = [("en", "English"), ("bn", "Bengali")]
    THEME_CHOICES = [
        ("spectrum", "Spectrum"),
        ("light", "Light"),
        ("dark", "Dark"),
        ("default", "Default"),
    ]

    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name="preference")
    language = models.CharField(max_length=2, choices=LANGUAGE_CHOICES, default="bn")
    theme = models.CharField(max_length=20, choices=THEME_CHOICES, default="spectrum")
    color_overrides = models.JSONField(default=dict, blank=True)
    use_bengali_numerals = models.BooleanField(default=False)

    def __str__(self):
        return f"Preferences for {self.user.get_username()}"


class Role(TimeStampedModel):
    code = models.SlugField(max_length=50, unique=True)
    name_i18n = I18nField()
    description_i18n = I18nField(blank=True, default=dict)
    is_system = models.BooleanField(default=False)
    can_view_admin_dashboard = models.BooleanField(default=False)
    permissions = models.ManyToManyField(Permission, blank=True, related_name="roles")

    def __str__(self):
        return self.code

    def delete(self, *args, **kwargs):
        if self.is_system:
            raise ProtectedError("System roles cannot be deleted.", [self])
        return super().delete(*args, **kwargs)


class RoleWarehouseAccess(TimeStampedModel):
    role = models.ForeignKey(Role, on_delete=models.CASCADE, related_name="warehouse_access")
    warehouse = models.ForeignKey(
        "locations.Warehouse", on_delete=models.CASCADE, related_name="role_access"
    )

    class Meta:
        unique_together = [("role", "warehouse")]


class UserRole(TimeStampedModel):
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="user_roles")
    role = models.ForeignKey(Role, on_delete=models.CASCADE, related_name="user_roles")

    class Meta:
        unique_together = [("user", "role")]


class UserWarehouseGrant(TimeStampedModel):
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="warehouse_grants")
    warehouse = models.ForeignKey(
        "locations.Warehouse", on_delete=models.CASCADE, related_name="user_grants"
    )
    granted_by = models.ForeignKey(
        User, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    expires_at = models.DateTimeField(null=True, blank=True)
