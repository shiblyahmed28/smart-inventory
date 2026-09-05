import pytest

from apps.accounts.models import User, UserPreference

pytestmark = pytest.mark.django_db


def test_creating_user_auto_creates_preference_with_spectrum_default():
    user = User.objects.create_user(username="karim", password="x")

    preference = UserPreference.objects.get(user=user)

    assert preference.theme == "spectrum"
    assert preference.language == "bn"
