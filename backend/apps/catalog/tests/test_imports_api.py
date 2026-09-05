import io

import pytest
from django.contrib.auth.models import Permission
from rest_framework.test import APIClient

from apps.accounts.models import Role, User, UserRole
from apps.catalog.models import Category, Item, UoM

pytestmark = pytest.mark.django_db


@pytest.fixture
def api_client():
    return APIClient()


@pytest.fixture
def catalog_manager():
    user = User.objects.create_user(username="importer", password="x")
    role = Role.objects.create(code="importer-role", name_i18n={"en": "Importer"})
    role.permissions.set(
        Permission.objects.filter(content_type__app_label="core", codename="manage_catalog")
    )
    UserRole.objects.create(user=user, role=role)
    return user


@pytest.fixture
def category():
    return Category.objects.create(code="IMPAPI", name_i18n={"en": "Import API Test"})


@pytest.fixture
def piece():
    return UoM.objects.get(code="piece")


def _upload(category, piece, name="items.csv"):
    content = (
        "sku,name_en,name_bn,category_code,base_uom_code,tracking,standard_cost,reorder_point\n"
        f",Widget,,{category.code},{piece.code},NONE,,\n"
    ).encode("utf-8")
    return io.BytesIO(content), name


def test_import_dry_run_endpoint_writes_nothing(api_client, catalog_manager, category, piece):
    api_client.force_authenticate(user=catalog_manager)
    content, name = _upload(category, piece)
    content.name = name

    response = api_client.post("/api/catalog/import/", {"file": content}, format="multipart")

    assert response.status_code == 200
    assert response.data["counts"] == {"create": 1, "update": 0, "error": 0}
    assert Item.objects.count() == 0


def test_import_confirm_endpoint_applies_changes(api_client, catalog_manager, category, piece):
    api_client.force_authenticate(user=catalog_manager)
    content, name = _upload(category, piece)
    content.name = name

    dry_run_response = api_client.post("/api/catalog/import/", {"file": content}, format="multipart")
    token = dry_run_response.data["token"]

    confirm_response = api_client.post(
        "/api/catalog/import/confirm/", {"token": token, "filename": name}, format="json"
    )

    assert confirm_response.status_code == 200
    assert confirm_response.data == {"created": 1, "updated": 0, "total": 1}
    assert Item.objects.count() == 1


def test_import_requires_manage_catalog_permission(api_client, category, piece):
    plain_user = User.objects.create_user(username="plain", password="x")
    api_client.force_authenticate(user=plain_user)
    content, name = _upload(category, piece)
    content.name = name

    response = api_client.post("/api/catalog/import/", {"file": content}, format="multipart")
    assert response.status_code == 403
