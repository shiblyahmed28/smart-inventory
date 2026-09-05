from django.conf import settings
from django.db import models

from apps.core.middleware import get_current_user


class TimeStampedModel(models.Model):
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        editable=False,
        on_delete=models.PROTECT,
        related_name="+",
    )
    updated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        editable=False,
        on_delete=models.PROTECT,
        related_name="+",
    )

    class Meta:
        abstract = True

    def save(self, *args, **kwargs):
        user = get_current_user()
        if user is not None and getattr(user, "is_authenticated", False):
            if self._state.adding and self.created_by_id is None:
                self.created_by = user
            self.updated_by = user
        super().save(*args, **kwargs)


class AuditLog(models.Model):
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="audit_logs",
    )
    action = models.CharField(max_length=100)
    model_label = models.CharField(max_length=200)
    object_id = models.CharField(max_length=64)
    before = models.JSONField(null=True, blank=True)
    after = models.JSONField(null=True, blank=True)
    reason = models.TextField(blank=True, default="")
    ip = models.GenericIPAddressField(null=True, blank=True)
    user_agent = models.CharField(max_length=500, blank=True, default="")
    at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-at"]
        indexes = [
            models.Index(fields=["model_label", "object_id"]),
        ]

    def __str__(self):
        return f"{self.action} {self.model_label}#{self.object_id} @ {self.at:%Y-%m-%d %H:%M}"


class GlobalPermissions(AuditLog):
    """Holds permissions not tied to any one model's table.

    Proxies AuditLog purely so Django has a model to hang these permissions
    off of — no AuditLog behaviour or data is implied.
    """

    class Meta:
        proxy = True
        default_permissions = ()
        permissions = [
            ("view_all_warehouses", "Can view all warehouses regardless of scoping"),
            ("view_admin_dashboard", "Can view the admin dashboard"),
            ("manage_roles", "Can manage roles"),
            ("manage_users", "Can manage users"),
            ("manage_warehouses", "Can manage warehouses"),
            ("adjust_stock", "Can post stock adjustments"),
            ("approve_requisition", "Can approve requisitions"),
            ("transfer_stock", "Can post stock transfers"),
            ("view_costs", "Can view unit costs and stock value"),
            ("manage_catalog", "Can create/edit categories, units, items and identifiers"),
        ]


def record_audit(*, actor, action, instance, before=None, after=None, reason="", request=None):
    ip = None
    user_agent = ""
    if request is not None:
        ip = request.META.get("REMOTE_ADDR")
        user_agent = request.META.get("HTTP_USER_AGENT", "")[:500]
    return AuditLog.objects.create(
        actor=actor if actor is not None and getattr(actor, "is_authenticated", False) else None,
        action=action,
        model_label=f"{instance._meta.app_label}.{instance._meta.model_name}",
        object_id=str(instance.pk),
        before=before,
        after=after,
        reason=reason,
        ip=ip,
        user_agent=user_agent,
    )
