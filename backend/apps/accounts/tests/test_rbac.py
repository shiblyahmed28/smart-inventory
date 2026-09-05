import pytest
from django.db.models.deletion import ProtectedError

from apps.accounts.models import Role, RoleWarehouseAccess, User, UserRole
from apps.locations.models import Warehouse

pytestmark = pytest.mark.django_db


def test_creating_role_persists_fields():
    role = Role.objects.create(code="warehouse_clerk", name_i18n={"en": "Warehouse Clerk"})

    assert Role.objects.get(pk=role.pk).code == "warehouse_clerk"


def test_assigning_warehouse_to_role_creates_access_row():
    role = Role.objects.create(code="warehouse_clerk", name_i18n={"en": "Warehouse Clerk"})
    warehouse = Warehouse.objects.create(code="WH-A", name_i18n={"en": "Warehouse A"})

    access = RoleWarehouseAccess.objects.create(role=role, warehouse=warehouse)

    assert access in role.warehouse_access.all()


def test_assigning_role_to_user_creates_user_role_row():
    role = Role.objects.create(code="warehouse_clerk", name_i18n={"en": "Warehouse Clerk"})
    user = User.objects.create_user(username="karim", password="x")

    UserRole.objects.create(user=user, role=role)

    assert Role.objects.filter(user_roles__user=user).get() == role


def test_deleting_system_role_raises():
    role = Role.objects.create(
        code="custom_system", name_i18n={"en": "Custom System"}, is_system=True
    )

    with pytest.raises(ProtectedError):
        role.delete()


def test_deleting_non_system_role_succeeds():
    role = Role.objects.create(code="warehouse_clerk", name_i18n={"en": "Warehouse Clerk"})

    role.delete()

    assert not Role.objects.filter(code="warehouse_clerk").exists()


def test_seeded_system_roles_exist_after_migrate():
    codes = set(Role.objects.filter(is_system=True).values_list("code", flat=True))

    assert {"administrator", "store_incharge", "store_approver"} <= codes
