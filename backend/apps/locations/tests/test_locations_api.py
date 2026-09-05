import pytest
from rest_framework.test import APIClient

from apps.accounts.models import Role, RoleWarehouseAccess, User, UserRole
from apps.locations.models import Location, Warehouse

pytestmark = pytest.mark.django_db


@pytest.fixture
def api_client():
    return APIClient()


@pytest.fixture
def two_warehouses():
    wh_a = Warehouse.objects.create(code="WH-A", name_i18n={"en": "Warehouse A"})
    wh_b = Warehouse.objects.create(code="WH-B", name_i18n={"en": "Warehouse B"})
    return wh_a, wh_b


@pytest.fixture
def manager_permission():
    from django.contrib.auth.models import Permission

    return Permission.objects.get(content_type__app_label="core", codename="manage_warehouses")


@pytest.fixture
def scoped_user(two_warehouses, manager_permission):
    wh_a, wh_b = two_warehouses
    user = User.objects.create_user(username="scoped", password="x")
    role = Role.objects.create(code="scoped-role", name_i18n={"en": "Scoped"})
    role.permissions.add(manager_permission)
    RoleWarehouseAccess.objects.create(role=role, warehouse=wh_a)
    UserRole.objects.create(user=user, role=role)
    return user


def test_scoped_user_cannot_see_location_in_other_warehouse(api_client, two_warehouses, scoped_user):
    wh_a, wh_b = two_warehouses
    loc_a = Location.objects.create(
        warehouse=wh_a, code="ZONE-A", name_i18n={"en": "Zone A"}, kind=Location.ZONE
    )
    loc_b = Location.objects.create(
        warehouse=wh_b, code="ZONE-B", name_i18n={"en": "Zone B"}, kind=Location.ZONE
    )

    api_client.force_authenticate(user=scoped_user)
    response = api_client.get("/api/locations/")

    ids = {row["id"] for row in response.data}
    assert loc_a.id in ids
    assert loc_b.id not in ids

    detail_response = api_client.get(f"/api/locations/{loc_b.id}/")
    assert detail_response.status_code == 404


def test_scoped_user_cannot_create_location_in_other_warehouse(api_client, two_warehouses, scoped_user):
    wh_a, wh_b = two_warehouses
    api_client.force_authenticate(user=scoped_user)

    response = api_client.post(
        "/api/locations/",
        {
            "warehouse": wh_b.id,
            "code": "ZONE-X",
            "name_i18n": {"en": "Zone X"},
            "kind": Location.ZONE,
        },
        format="json",
    )

    assert response.status_code == 403


def test_scoped_user_can_create_location_in_own_warehouse(api_client, two_warehouses, scoped_user):
    wh_a, wh_b = two_warehouses
    api_client.force_authenticate(user=scoped_user)

    response = api_client.post(
        "/api/locations/",
        {
            "warehouse": wh_a.id,
            "code": "ZONE-X",
            "name_i18n": {"en": "Zone X"},
            "kind": Location.ZONE,
        },
        format="json",
    )

    assert response.status_code == 201


def test_write_without_manage_warehouses_permission_is_forbidden(api_client, two_warehouses):
    wh_a, wh_b = two_warehouses
    user = User.objects.create_superuser(username="noperm", password="x", email="a@b.com")
    # superuser bypasses scoping but not the explicit permission_classes check below —
    # use a plain authenticated non-superuser instead to exercise the permission gate.
    user.is_superuser = False
    user.save()

    api_client.force_authenticate(user=user)
    response = api_client.post(
        "/api/locations/",
        {"warehouse": wh_a.id, "code": "ZONE-X", "name_i18n": {"en": "Zone X"}, "kind": Location.ZONE},
        format="json",
    )

    assert response.status_code == 403


def test_tree_endpoint_returns_nested_four_level_structure(api_client):
    wh = Warehouse.objects.create(code="WH-A", name_i18n={"en": "Warehouse A"})
    zone = Location.objects.create(
        warehouse=wh, code="ZONE-1", name_i18n={"en": "Zone 1"}, kind=Location.ZONE
    )
    rack = Location.objects.create(
        warehouse=wh, parent=zone, code="RACK-1", name_i18n={"en": "Rack 1"}, kind=Location.RACK
    )
    shelf = Location.objects.create(
        warehouse=wh, parent=rack, code="SHELF-1", name_i18n={"en": "Shelf 1"}, kind=Location.SHELF
    )
    Location.objects.create(
        warehouse=wh, parent=shelf, code="BIN-1", name_i18n={"en": "Bin 1"}, kind=Location.BIN
    )

    admin = User.objects.create_superuser(username="root", password="x", email="root@example.com")
    api_client.force_authenticate(user=admin)

    response = api_client.get(f"/api/locations/tree/?warehouse={wh.id}")

    assert response.status_code == 200
    assert len(response.data) == 1
    level1 = response.data[0]
    assert level1["code"] == "ZONE-1"
    level2 = level1["children"][0]
    assert level2["code"] == "RACK-1"
    level3 = level2["children"][0]
    assert level3["code"] == "SHELF-1"
    level4 = level3["children"][0]
    assert level4["code"] == "BIN-1"
    assert level4["children"] == []


def test_warehouse_has_no_delete_route(api_client):
    admin = User.objects.create_superuser(username="root2", password="x", email="root2@example.com")
    wh = Warehouse.objects.create(code="WH-Z", name_i18n={"en": "Z"})
    api_client.force_authenticate(user=admin)

    response = api_client.delete(f"/api/warehouses/{wh.id}/")

    assert response.status_code == 405


def test_name_field_resolves_to_request_language():
    from rest_framework.test import APIClient

    admin = User.objects.create_superuser(username="root3", password="x", email="root3@example.com")
    wh = Warehouse.objects.create(code="WH-Q", name_i18n={"en": "Central", "bn": "কেন্দ্রীয়"})

    client = APIClient()
    client.force_authenticate(user=admin)
    response = client.get("/api/warehouses/", HTTP_ACCEPT_LANGUAGE="bn")

    row = next(r for r in response.data if r["id"] == wh.id)
    assert row["name"] == "কেন্দ্রীয়"
    assert row["name_i18n"] == {"en": "Central", "bn": "কেন্দ্রীয়"}
