from unittest.mock import patch

import pytest
from django.utils import translation
from rest_framework.test import APIClient

from apps.accounts.models import User
from apps.catalog.models import Category, Item, LabelTemplate, UoM

pytestmark = pytest.mark.django_db


@pytest.fixture
def api_client():
    return APIClient()


@pytest.fixture
def user():
    return User.objects.create_user(username="clerk", password="x")


@pytest.fixture
def category():
    return Category.objects.create(code="LBLAPI", name_i18n={"en": "Label API Test"})


@pytest.fixture
def item(category):
    piece = UoM.objects.get(code="piece")
    return Item.objects.create(name_i18n={"en": "Widget"}, category=category, base_uom=piece)


@pytest.fixture
def template():
    return LabelTemplate.objects.get(name="A4 3x8 (70x37mm)")


def test_label_sheet_endpoint_requires_authentication(api_client, template, item):
    response = api_client.post(
        "/api/catalog/labels/",
        {"template_id": template.id, "items": [{"item_id": item.id, "copies": 1}]},
        format="json",
    )
    assert response.status_code == 403


def test_label_sheet_endpoint_returns_pdf_and_auto_issued_header(api_client, user, template, item):
    api_client.force_authenticate(user=user)

    response = api_client.post(
        "/api/catalog/labels/",
        {"template_id": template.id, "items": [{"item_id": item.id, "copies": 2}]},
        format="json",
    )

    assert response.status_code == 200
    assert response["Content-Type"] == "application/pdf"
    assert response.content.startswith(b"%PDF")
    assert item.sku in response["X-Auto-Issued-Skus"]


def test_label_sheet_endpoint_rejects_empty_items(api_client, user, template):
    api_client.force_authenticate(user=user)

    response = api_client.post(
        "/api/catalog/labels/", {"template_id": template.id, "items": []}, format="json"
    )
    assert response.status_code == 400


def test_label_sheet_preview_returns_png(api_client, user, template, item):
    api_client.force_authenticate(user=user)

    response = api_client.get(
        "/api/catalog/labels/preview/",
        {"template_id": template.id, "item_ids": str(item.id), "copies": "1"},
    )

    assert response.status_code == 200
    assert response["Content-Type"] == "image/png"
    assert response.content.startswith(b"\x89PNG")


def test_label_sheet_preview_mismatched_lengths_rejected(api_client, user, template, item):
    api_client.force_authenticate(user=user)

    response = api_client.get(
        "/api/catalog/labels/preview/",
        {"template_id": template.id, "item_ids": str(item.id), "copies": "1,2"},
    )
    assert response.status_code == 400


def test_label_sheet_endpoint_honors_explicit_lang_param(api_client, user, template, item):
    """An <img> preview request can't set Accept-Language at all, and this
    POST is app code, not a browser-negotiated page load — so the label
    sheet's language must come from an explicit `lang` param, not whatever
    Django's LocaleMiddleware guessed from headers/cookies.
    """
    api_client.force_authenticate(user=user)
    seen_language = {}

    def fake_build(*args, **kwargs):
        seen_language["value"] = translation.get_language()
        return b"%PDF-fake", []

    with patch("apps.catalog.views.build_label_sheet_pdf", side_effect=fake_build):
        api_client.post(
            "/api/catalog/labels/",
            {
                "template_id": template.id,
                "items": [{"item_id": item.id, "copies": 1}],
                "lang": "bn",
            },
            format="json",
        )

    assert seen_language["value"] == "bn"


def test_label_sheet_preview_endpoint_honors_explicit_lang_param(api_client, user, template, item):
    api_client.force_authenticate(user=user)
    seen_language = {}

    def fake_build(*args, **kwargs):
        seen_language["value"] = translation.get_language()
        return b"%PDF-fake", []

    with (
        patch("apps.catalog.views.build_label_sheet_pdf", side_effect=fake_build),
        patch("apps.catalog.views.subprocess.run"),
        patch("pathlib.Path.read_bytes", return_value=b"\x89PNG fake"),
    ):
        api_client.get(
            "/api/catalog/labels/preview/",
            {"template_id": template.id, "item_ids": str(item.id), "copies": "1", "lang": "bn"},
        )

    assert seen_language["value"] == "bn"


def test_label_template_list_returns_seeded_templates(api_client, user):
    api_client.force_authenticate(user=user)
    response = api_client.get("/api/catalog/label-templates/")
    results = response.data["results"] if isinstance(response.data, dict) else response.data
    names = {row["name"] for row in results}
    assert "A4 3x8 (70x37mm)" in names
    assert "A4 2x7 (99x38mm)" in names
