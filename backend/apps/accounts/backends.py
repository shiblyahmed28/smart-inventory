from django.contrib.auth.backends import ModelBackend
from django.contrib.auth.models import Permission


class RolePermissionsBackend(ModelBackend):
    """Resolves permissions granted through Role -> UserRole.

    Django's default ModelBackend only sees permissions assigned directly to
    a user or through contrib.auth Groups. Our RBAC model (CLAUDE.md §5)
    grants permissions through Role instead, so without this backend
    `user.has_perm(...)` would never see a role-granted permission.
    """

    def get_all_permissions(self, user_obj, obj=None):
        if obj is not None or not user_obj.is_active or user_obj.is_anonymous:
            return set()

        cached = getattr(user_obj, "_role_perm_cache", None)
        if cached is None:
            role_ids = user_obj.user_roles.values_list("role_id", flat=True)
            rows = Permission.objects.filter(roles__in=role_ids).values_list(
                "content_type__app_label", "codename"
            )
            cached = {f"{app_label}.{codename}" for app_label, codename in rows}
            user_obj._role_perm_cache = cached
        return cached

    def has_perm(self, user_obj, perm, obj=None):
        return perm in self.get_all_permissions(user_obj, obj)
