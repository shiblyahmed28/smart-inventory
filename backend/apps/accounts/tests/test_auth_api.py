import pytest
from django.core.cache import cache
from rest_framework.test import APIClient

from apps.accounts.models import Role, RoleWarehouseAccess, User, UserRole
from apps.locations.models import Warehouse

pytestmark = pytest.mark.django_db


@pytest.fixture(autouse=True)
def _clear_cache():
    cache.clear()
    yield
    cache.clear()


@pytest.fixture
def api_client():
    return APIClient()


def _create_user(username, password="demo1234"):
    return User.objects.create_user(username=username, password=password)


def test_login_with_correct_credentials_returns_me_payload(api_client):
    _create_user("karim")

    response = api_client.post("/api/auth/login/", {"username": "karim", "password": "demo1234"})

    assert response.status_code == 200
    assert response.data["user"]["username"] == "karim"


def test_login_with_wrong_password_returns_400(api_client):
    _create_user("karim")

    response = api_client.post("/api/auth/login/", {"username": "karim", "password": "wrong"})

    assert response.status_code == 400


def test_login_by_email_succeeds(api_client):
    User.objects.create_user(username="karim", password="demo1234", email="karim@example.com")

    response = api_client.post(
        "/api/auth/login/", {"username": "karim@example.com", "password": "demo1234"}
    )

    assert response.status_code == 200
    assert response.data["user"]["username"] == "karim"


def test_sixth_failed_login_is_rate_limited(api_client):
    _create_user("karim")

    for _ in range(5):
        api_client.post("/api/auth/login/", {"username": "karim", "password": "wrong"})

    response = api_client.post("/api/auth/login/", {"username": "karim", "password": "wrong"})

    assert response.status_code == 429


def test_failed_login_is_logged_to_audit_log(api_client):
    from apps.core.models import AuditLog

    _create_user("karim")
    api_client.post("/api/auth/login/", {"username": "karim", "password": "wrong"})

    assert AuditLog.objects.filter(action="login_failed", object_id="karim").exists()


def test_logout_requires_authentication(api_client):
    response = api_client.post("/api/auth/logout/")

    assert response.status_code in (401, 403)


def test_me_returns_correct_warehouse_ids_for_scoped_user(api_client):
    user = _create_user("scoped")
    wh_a = Warehouse.objects.create(code="WH-A", name_i18n={"en": "A"})
    Warehouse.objects.create(code="WH-B", name_i18n={"en": "B"})
    role = Role.objects.create(code="scoped-role", name_i18n={"en": "Scoped"})
    RoleWarehouseAccess.objects.create(role=role, warehouse=wh_a)
    UserRole.objects.create(user=user, role=role)

    api_client.force_authenticate(user=user)
    response = api_client.get("/api/auth/me/")

    assert response.status_code == 200
    assert response.data["accessible_warehouse_ids"] == [wh_a.id]


def test_preferences_patch_updates_theme_and_language(api_client):
    user = _create_user("karim")
    api_client.force_authenticate(user=user)

    response = api_client.patch(
        "/api/auth/preferences/", {"theme": "dark", "language": "en"}, format="json"
    )

    assert response.status_code == 200
    user.preference.refresh_from_db()
    assert user.preference.theme == "dark"
    assert user.preference.language == "en"


def test_preferences_patch_rejects_white_on_white_contrast(api_client):
    user = _create_user("karim")
    api_client.force_authenticate(user=user)

    response = api_client.patch(
        "/api/auth/preferences/",
        {"color_overrides": {"--ink": "#FFFFFF", "--bg": "#FFFFFF"}},
        format="json",
    )

    assert response.status_code == 400


def test_preferences_patch_rejects_key_outside_allowlist(api_client):
    user = _create_user("karim")
    api_client.force_authenticate(user=user)

    response = api_client.patch(
        "/api/auth/preferences/",
        {"color_overrides": {"--sidebar": "#000000"}},
        format="json",
    )

    assert response.status_code == 400


def test_preferences_patch_accepts_valid_override(api_client):
    user = _create_user("karim")
    api_client.force_authenticate(user=user)

    response = api_client.patch(
        "/api/auth/preferences/",
        {"color_overrides": {"--accent": "#1A6C9E"}},
        format="json",
    )

    assert response.status_code == 200
    user.preference.refresh_from_db()
    assert user.preference.color_overrides["--accent"] == "#1A6C9E"


def test_login_enforces_csrf_when_checks_enabled():
    strict_client = APIClient(enforce_csrf_checks=True)
    _create_user("karim")

    csrf_response = strict_client.get("/api/auth/csrf/")
    assert csrf_response.status_code == 200
    csrf_token = strict_client.cookies["csrftoken"].value

    without_token = strict_client.post(
        "/api/auth/login/", {"username": "karim", "password": "demo1234"}
    )
    assert without_token.status_code == 403

    with_token = strict_client.post(
        "/api/auth/login/",
        {"username": "karim", "password": "demo1234"},
        HTTP_X_CSRFTOKEN=csrf_token,
    )
    assert with_token.status_code == 200
