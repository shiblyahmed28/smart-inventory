from datetime import timedelta

import pytest
from django.apps import apps as django_apps
from django.db.models import Sum
from django.utils import timezone

from apps.accounts.models import Role, RoleWarehouseAccess, User, UserRole, UserWarehouseGrant
from apps.core.scoping import ALL_WAREHOUSES, accessible_warehouse_ids
from apps.locations.models import Location, Warehouse

pytestmark = pytest.mark.django_db


def _build_location(warehouse, code="LOC", capacity=None):
    return Location.objects.create(
        warehouse=warehouse,
        code=code,
        name_i18n={"en": code},
        kind=Location.ZONE,
        capacity=capacity,
    )


# Every model that declares WAREHOUSE_PATH must have a factory registered here.
# This is what lets the leak test below discover future scoped models
# automatically: forget to register one and the test fails loudly rather
# than silently skipping the model.
SCOPED_MODEL_FACTORIES = {
    Location: _build_location,
    # A Warehouse scopes itself: the "object in warehouse X" is X itself.
    Warehouse: lambda warehouse, code: warehouse,
}


def _scoped_models():
    return [m for m in django_apps.get_models() if hasattr(m, "WAREHOUSE_PATH")]


def _make_user_scoped_to(*warehouses):
    user = User.objects.create_user(username=f"scoped-{id(warehouses)}", password="x")
    role = Role.objects.create(code=f"role-{id(warehouses)}", name_i18n={"en": "Role"})
    for wh in warehouses:
        RoleWarehouseAccess.objects.create(role=role, warehouse=wh)
    UserRole.objects.create(user=user, role=role)
    return user


@pytest.mark.parametrize("model", _scoped_models(), ids=lambda m: m.__name__)
def test_scoped_model_never_leaks_other_warehouse(model):
    factory = SCOPED_MODEL_FACTORIES.get(model)
    assert factory is not None, (
        f"{model.__name__} declares WAREHOUSE_PATH but has no factory registered "
        "in SCOPED_MODEL_FACTORIES — add one so the leak test covers it."
    )

    wh_a = Warehouse.objects.create(code="WH-A", name_i18n={"en": "A"})
    wh_b = Warehouse.objects.create(code="WH-B", name_i18n={"en": "B"})
    obj_a = factory(wh_a, "IN-A")
    obj_b = factory(wh_b, "IN-B")

    user = _make_user_scoped_to(wh_a)

    visible = model.objects.for_user(user)

    assert obj_a in visible
    assert obj_b not in visible


def test_union_semantics_across_two_roles():
    wh_a = Warehouse.objects.create(code="WH-A", name_i18n={"en": "A"})
    wh_c = Warehouse.objects.create(code="WH-C", name_i18n={"en": "C"})
    wh_d = Warehouse.objects.create(code="WH-D", name_i18n={"en": "D"})
    wh_e = Warehouse.objects.create(code="WH-E", name_i18n={"en": "E"})
    wh_f = Warehouse.objects.create(code="WH-F", name_i18n={"en": "F"})

    user = User.objects.create_user(username="dual-role", password="x")

    unit1 = Role.objects.create(code="unit1", name_i18n={"en": "Unit-1"})
    for wh in (wh_a, wh_c, wh_f):
        RoleWarehouseAccess.objects.create(role=unit1, warehouse=wh)

    dmd = Role.objects.create(code="dmd", name_i18n={"en": "DMD"})
    for wh in (wh_a, wh_d, wh_e):
        RoleWarehouseAccess.objects.create(role=dmd, warehouse=wh)

    UserRole.objects.create(user=user, role=unit1)
    UserRole.objects.create(user=user, role=dmd)

    ids = accessible_warehouse_ids(user)

    assert ids == {wh_a.id, wh_c.id, wh_d.id, wh_e.id, wh_f.id}


def test_superuser_gets_all_warehouses_sentinel():
    superuser = User.objects.create_superuser(username="root", password="x", email="root@example.com")

    assert accessible_warehouse_ids(superuser) is ALL_WAREHOUSES


def test_aggregate_over_scoped_queryset_matches_hand_computed_total():
    wh_a = Warehouse.objects.create(code="WH-A", name_i18n={"en": "A"})
    wh_b = Warehouse.objects.create(code="WH-B", name_i18n={"en": "B"})

    _build_location(wh_a, "A-1", capacity=10)
    _build_location(wh_a, "A-2", capacity=15)
    _build_location(wh_b, "B-1", capacity=1000)  # must never leak into the scoped sum

    user = _make_user_scoped_to(wh_a)

    scoped_total = Location.objects.for_user(user).aggregate(total=Sum("capacity"))["total"]

    assert scoped_total == 25


def test_expired_grant_does_not_grant_access():
    wh = Warehouse.objects.create(code="WH-A", name_i18n={"en": "A"})
    user = User.objects.create_user(username="expired-grant", password="x")
    UserWarehouseGrant.objects.create(
        user=user, warehouse=wh, expires_at=timezone.now() - timedelta(days=1)
    )

    assert accessible_warehouse_ids(user) == set()


def test_unexpired_grant_grants_access():
    wh = Warehouse.objects.create(code="WH-A", name_i18n={"en": "A"})
    user = User.objects.create_user(username="active-grant", password="x")
    UserWarehouseGrant.objects.create(
        user=user, warehouse=wh, expires_at=timezone.now() + timedelta(days=1)
    )

    assert accessible_warehouse_ids(user) == {wh.id}


def test_null_expiry_grant_never_expires():
    wh = Warehouse.objects.create(code="WH-A", name_i18n={"en": "A"})
    user = User.objects.create_user(username="permanent-grant", password="x")
    UserWarehouseGrant.objects.create(user=user, warehouse=wh, expires_at=None)

    assert accessible_warehouse_ids(user) == {wh.id}


def test_virtual_location_visible_regardless_of_warehouse_access():
    wh_a = Warehouse.objects.create(code="WH-A", name_i18n={"en": "A"})
    Warehouse.objects.create(code="WH-B", name_i18n={"en": "B"})
    transit = Location.objects.create(
        warehouse=None, code="TRANSIT", name_i18n={"en": "Transit"}, kind=Location.TRANSIT
    )

    user = _make_user_scoped_to(wh_a)

    assert transit in Location.objects.for_user(user)
