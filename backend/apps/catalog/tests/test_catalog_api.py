import pytest
from django.contrib.auth.models import Permission
from rest_framework.test import APIClient

from apps.accounts.models import Role, User, UserRole
from apps.catalog.identifiers import attach_identifier
from apps.catalog.models import Category, Identifier, Item, UoM

pytestmark = pytest.mark.django_db


@pytest.fixture
def api_client():
    return APIClient()


@pytest.fixture
def category():
    return Category.objects.create(code="APITEST", name_i18n={"en": "API Test", "bn": "এপিআই টেস্ট"})


@pytest.fixture
def piece():
    return UoM.objects.get(code="piece")


def _user_with_permissions(*codenames):
    user = User.objects.create_user(username=f"user-{'-'.join(codenames) or 'plain'}", password="x")
    if codenames:
        role = Role.objects.create(code=f"role-{'-'.join(codenames)}", name_i18n={"en": "Role"})
        role.permissions.set(
            Permission.objects.filter(content_type__app_label="core", codename__in=codenames)
        )
        UserRole.objects.create(user=user, role=role)
    return user


@pytest.fixture
def catalog_manager():
    return _user_with_permissions("manage_catalog")


@pytest.fixture
def viewer_with_costs():
    return _user_with_permissions("view_costs")


@pytest.fixture
def plain_viewer():
    return _user_with_permissions()


def test_item_list_requires_authentication(api_client):
    response = api_client.get("/api/catalog/items/")
    assert response.status_code == 403


def test_plain_authenticated_user_can_read_items(api_client, plain_viewer, category, piece):
    Item.objects.create(name_i18n={"en": "Widget"}, category=category, base_uom=piece)
    api_client.force_authenticate(user=plain_viewer)

    response = api_client.get("/api/catalog/items/")
    assert response.status_code == 200
    results = response.data["results"] if isinstance(response.data, dict) else response.data
    assert len(results) == 1


def test_plain_authenticated_user_cannot_create_item(api_client, plain_viewer, category, piece):
    api_client.force_authenticate(user=plain_viewer)
    response = api_client.post(
        "/api/catalog/items/",
        {"name_i18n": {"en": "Widget"}, "category": category.id, "base_uom": piece.id},
        format="json",
    )
    assert response.status_code == 403


def test_catalog_manager_can_create_item_with_auto_sku(api_client, catalog_manager, category, piece):
    api_client.force_authenticate(user=catalog_manager)
    response = api_client.post(
        "/api/catalog/items/",
        {"name_i18n": {"en": "Widget"}, "category": category.id, "base_uom": piece.id},
        format="json",
    )
    assert response.status_code == 201
    assert response.data["sku"].startswith("APITEST-")


def test_manual_sku_collision_returns_400_with_field_error(api_client, catalog_manager, category, piece):
    Item.objects.create(sku="DUP-1", name_i18n={"en": "First"}, category=category, base_uom=piece)
    api_client.force_authenticate(user=catalog_manager)

    response = api_client.post(
        "/api/catalog/items/",
        {"sku": "DUP-1", "name_i18n": {"en": "Second"}, "category": category.id, "base_uom": piece.id},
        format="json",
    )
    assert response.status_code == 400
    assert "sku" in response.data


def test_standard_cost_omitted_without_view_costs(api_client, plain_viewer, category, piece):
    Item.objects.create(
        name_i18n={"en": "Widget"}, category=category, base_uom=piece, standard_cost="12.5000"
    )
    api_client.force_authenticate(user=plain_viewer)

    response = api_client.get("/api/catalog/items/")
    results = response.data["results"] if "results" in response.data else response.data
    assert "standard_cost" not in results[0]


def test_standard_cost_present_with_view_costs(api_client, viewer_with_costs, category, piece):
    Item.objects.create(
        name_i18n={"en": "Widget"}, category=category, base_uom=piece, standard_cost="12.5000"
    )
    api_client.force_authenticate(user=viewer_with_costs)

    response = api_client.get("/api/catalog/items/")
    results = response.data["results"] if "results" in response.data else response.data
    assert results[0]["standard_cost"] == "12.5000"


def test_item_list_filters_by_descendant_category(api_client, plain_viewer, piece):
    parent = Category.objects.create(code="PARENT", name_i18n={"en": "Parent"})
    child = Category.objects.create(code="CHILD", name_i18n={"en": "Child"}, parent=parent)
    other = Category.objects.create(code="OTHER", name_i18n={"en": "Other"})

    in_parent = Item.objects.create(name_i18n={"en": "In parent"}, category=parent, base_uom=piece)
    in_child = Item.objects.create(name_i18n={"en": "In child"}, category=child, base_uom=piece)
    in_other = Item.objects.create(name_i18n={"en": "In other"}, category=other, base_uom=piece)

    api_client.force_authenticate(user=plain_viewer)
    response = api_client.get(f"/api/catalog/items/?category={parent.id}")
    results = response.data["results"] if "results" in response.data else response.data
    skus = {row["sku"] for row in results}

    assert in_parent.sku in skus
    assert in_child.sku in skus
    assert in_other.sku not in skus


def test_item_search_matches_bengali_name(api_client, plain_viewer, category, piece):
    Item.objects.create(
        name_i18n={"en": "Cement bag", "bn": "সিমেন্ট ব্যাগ"}, category=category, base_uom=piece
    )
    api_client.force_authenticate(user=plain_viewer)

    response = api_client.get("/api/catalog/items/?search=সিমেন্ট")
    results = response.data["results"] if "results" in response.data else response.data
    assert len(results) == 1


def test_resolve_finds_item_by_each_identifier_kind(api_client, plain_viewer, category, piece):
    item = Item.objects.create(name_i18n={"en": "Widget"}, category=category, base_uom=piece)
    attach_identifier(item, Identifier.BARCODE, "RESOLVE-BC-1", source=Identifier.MANUAL, user=None)
    attach_identifier(item, Identifier.QR, "RESOLVE-QR-1", source=Identifier.MANUAL, user=None)

    api_client.force_authenticate(user=plain_viewer)

    for value in ("RESOLVE-BC-1", "RESOLVE-QR-1"):
        response = api_client.get(f"/api/catalog/resolve/?value={value}")
        assert response.status_code == 200
        assert response.data["sku"] == item.sku


def test_resolve_returns_404_for_unknown_value(api_client, plain_viewer):
    api_client.force_authenticate(user=plain_viewer)
    response = api_client.get("/api/catalog/resolve/?value=NOPE")
    assert response.status_code == 404


def test_item_delete_is_soft(api_client, catalog_manager, category, piece):
    item = Item.objects.create(name_i18n={"en": "Widget"}, category=category, base_uom=piece)
    api_client.force_authenticate(user=catalog_manager)

    response = api_client.delete(f"/api/catalog/items/{item.id}/")
    assert response.status_code == 204
    item.refresh_from_db()
    assert item.is_active is False


def test_generate_barcode_action_issues_identifier(api_client, catalog_manager, category, piece):
    item = Item.objects.create(name_i18n={"en": "Widget"}, category=category, base_uom=piece)
    api_client.force_authenticate(user=catalog_manager)

    response = api_client.post(f"/api/catalog/items/{item.id}/generate-barcode/")
    assert response.status_code == 201
    assert response.data["kind"] == Identifier.BARCODE
    assert response.data["value"].startswith("SPC")
    assert item.identifiers.filter(kind=Identifier.BARCODE, valid_to__isnull=True).count() == 1


def test_identifier_delete_retires_not_deletes(api_client, catalog_manager, category, piece):
    item = Item.objects.create(name_i18n={"en": "Widget"}, category=category, base_uom=piece)
    identifier = attach_identifier(
        item, Identifier.BARCODE, "RETIRE-VIA-API", source=Identifier.MANUAL, user=None
    )
    api_client.force_authenticate(user=catalog_manager)

    response = api_client.delete(f"/api/catalog/identifiers/{identifier.id}/")
    assert response.status_code == 204
    identifier.refresh_from_db()
    assert identifier.valid_to is not None
