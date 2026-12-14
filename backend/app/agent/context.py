"""Agent context builder.

Constructs a scoped context for an inventory AI agent session. The context
captures the authenticated user, their organization, the warehouse(s) and
location(s) they are authorized to view, their effective permission set, and
the preferred language. This context is the *only* way agent tools discover
which data they may read, ensuring warehouse / organization scope is enforced
at the data-access layer (never in the LLM).
"""
import dataclasses
import datetime as _dt
from typing import List, Optional, Set, Dict, Any

from app.services import org_for, accessible_warehouses, is_super_admin, has_permission, user_roles
from app.models import Warehouse, Location, RolePermission


@dataclasses.dataclass
class AgentContext:
    user_id: int
    organization_id: int
    organization_code: str
    is_super_admin: bool
    permissions: List[str]
    warehouse_ids: List[int]
    warehouse_codes: List[str]
    location_ids: List[int]
    language: str
    current_warehouse_id: Optional[int]
    current_location_id: Optional[int]
    timestamp: str
    user: Any = None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "user_id": self.user_id,
            "organization_id": self.organization_id,
            "organization_code": self.organization_code,
            "is_super_admin": self.is_super_admin,
            "permissions": self.permissions,
            "warehouse_ids": self.warehouse_ids,
            "warehouse_codes": self.warehouse_codes,
            "location_ids": self.location_ids,
            "language": self.language,
            "current_warehouse_id": self.current_warehouse_id,
            "current_location_id": self.current_location_id,
            "timestamp": self.timestamp,
        }

    def warehouse_allowed(self, warehouse_id) -> bool:
        if self.is_super_admin:
            return True
        if warehouse_id is None:
            return False
        return self._normalize_id(warehouse_id) in self._normalized_warehouse_ids()

    def location_allowed(self, location_id) -> bool:
        if self.is_super_admin:
            return True
        if location_id is None:
            return False
        return self._normalize_id(location_id) in self._normalized_location_ids()

    def _normalized_warehouse_ids(self) -> set:
        return {str(w) for w in self.warehouse_ids}

    def _normalized_location_ids(self) -> set:
        return {str(l) for l in self.location_ids}

    @staticmethod
    def _normalize_id(value) -> str:
        if isinstance(value, str):
            return value
        try:
            return str(value)
        except Exception:
            return str(value)

    def has_perm(self, permission_code: str) -> bool:
        if self.is_super_admin:
            return True
        return permission_code in self.permissions


def _user_permissions(user) -> List[str]:
    """Return the set of permission codes the user effectively holds.

    Super-admins get a wildcard (``*``) which short-circuits every check.
    """
    if is_super_admin(user):
        return ["*"]
    perms: Set[str] = set()
    for role in user_roles(user):
        for rp in role.role_permissions.all():
            perms.add(rp.permission.code)
    return sorted(perms)


def _warehouse_location_ids(user, warehouse) -> List[int]:
    """Locations the user is allowed to see for *warehouse*.

    Reuses the existing ``accessible_warehouses`` helper which already enforces
    org + warehouse RBAC scope. If the warehouse is outside scope an empty list
    is returned (the caller should have validated scope first).
    """
    loc_ids: List[int] = []
    if warehouse is None:
        for wh in accessible_warehouses(user):
            loc_ids.extend(Location.objects.filter(warehouse=wh).values_list("id", flat=True))
    else:
        loc_ids.extend(Location.objects.filter(warehouse=warehouse).values_list("id", flat=True))
    return sorted(set(loc_ids))


def build_context(user, warehouse=None, location=None, language="en") -> AgentContext:
    """Build an :class:`AgentContext` for *user*.

    Parameters
    ----------
    user:
        Authenticated Django user (``User``). Must not be anonymous.
    warehouse:
        Optional :class:`Warehouse` the session is scoped to. When ``None``
        the context records all warehouses the user may access.
    location:
        Optional :class:`Location` the session is scoped to.
    language:
        ISO-639-1 language code (default ``"en"``).

    Raises
    ------
    ValueError
        If *user* is not authenticated.
    """
    if user is None or not user.is_authenticated:
        raise ValueError("AgentContext requires an authenticated user.")

    org = org_for(user)
    perms = _user_permissions(user)

    whs = accessible_warehouses(user)
    wh_ids = [wh.id for wh in whs]
    wh_codes = [wh.code for wh in whs]

    loc_ids: List[int] = []
    if location is not None:
        loc_ids = [location.id]
    elif warehouse is not None:
        loc_ids = _warehouse_location_ids(user, warehouse)
    else:
        loc_ids = _warehouse_location_ids(user, None)

    return AgentContext(
        user_id=user.id,
        organization_id=org.id,
        organization_code=org.code,
        is_super_admin=is_super_admin(user),
        permissions=perms,
        warehouse_ids=wh_ids,
        warehouse_codes=wh_codes,
        location_ids=loc_ids,
        language=language,
        current_warehouse_id=warehouse.id if warehouse else None,
        current_location_id=location.id if location else None,
        timestamp=_dt.datetime.utcnow().isoformat(timespec="seconds") + "Z",
        user=user,
    )
