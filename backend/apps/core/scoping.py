from django.db import models
from django.utils import timezone


class _AllSentinel:
    def __repr__(self):
        return "ALL_WAREHOUSES"


ALL_WAREHOUSES = _AllSentinel()


def accessible_warehouse_ids(user):
    """The set of warehouse ids `user` may see, or ALL_WAREHOUSES.

    Semantics (CLAUDE.md §5, LOCKED): the UNION across all of the user's
    roles' RoleWarehouseAccess rows, plus any of their own UserWarehouseGrant
    rows that have not expired. Superusers and holders of
    core.view_all_warehouses bypass the filter entirely via the sentinel.

    Cached on the user instance for the lifetime of that instance (in
    practice, one request, since ScopedViewMixin builds the queryset from
    request.user).
    """
    cached = getattr(user, "_warehouse_scope", None)
    if cached is not None:
        return cached

    if not getattr(user, "is_authenticated", False):
        result = set()
    elif user.has_perm("core.view_all_warehouses"):
        result = ALL_WAREHOUSES
    else:
        from apps.accounts.models import RoleWarehouseAccess, UserWarehouseGrant

        role_ids = user.user_roles.values_list("role_id", flat=True)
        warehouse_ids = set(
            RoleWarehouseAccess.objects.filter(role_id__in=role_ids).values_list(
                "warehouse_id", flat=True
            )
        )
        active_grants = UserWarehouseGrant.objects.filter(user=user).filter(
            models.Q(expires_at__isnull=True) | models.Q(expires_at__gt=timezone.now())
        )
        warehouse_ids |= set(active_grants.values_list("warehouse_id", flat=True))
        result = warehouse_ids

    user._warehouse_scope = result
    return result


class ScopedQuerySet(models.QuerySet):
    def for_user(self, user):
        ids = accessible_warehouse_ids(user)
        if ids is ALL_WAREHOUSES:
            return self
        return self.filter(self._scope_q(ids))

    def _scope_q(self, ids):
        return models.Q(**{f"{self.model.WAREHOUSE_PATH}__in": ids})


class ScopedViewMixin:
    """DRF mixin applying .for_user() so the default list/detail path is scoped."""

    def get_queryset(self):
        return super().get_queryset().for_user(self.request.user)
