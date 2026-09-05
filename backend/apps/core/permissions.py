from rest_framework.permissions import SAFE_METHODS, BasePermission


class RequiresPermissionForWrite(BasePermission):
    """Read is open to any authenticated (still filtered by scoping); writes
    require `permission_required`."""

    permission_required = None

    def has_permission(self, request, view):
        if request.method in SAFE_METHODS:
            return True
        return request.user.has_perm(self.permission_required)


class RequiresManageWarehouses(RequiresPermissionForWrite):
    permission_required = "core.manage_warehouses"


class RequiresManageCatalog(RequiresPermissionForWrite):
    permission_required = "core.manage_catalog"
