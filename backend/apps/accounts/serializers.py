from rest_framework import serializers

from apps.accounts.models import Role, UserPreference
from apps.core.colors import WCAG_AA_NORMAL_TEXT, contrast_ratio, is_hex_color
from apps.core.scoping import ALL_WAREHOUSES, accessible_warehouse_ids
from apps.core.theme_tokens import OVERRIDABLE_TOKENS, THEME_TOKENS


class LoginSerializer(serializers.Serializer):
    username = serializers.CharField()
    password = serializers.CharField()


def serialize_me(user):
    warehouse_ids = accessible_warehouse_ids(user)
    warehouse_ids_payload = (
        "ALL" if warehouse_ids is ALL_WAREHOUSES else sorted(warehouse_ids)
    )
    pref = user.preference
    return {
        "user": {
            "id": user.id,
            "username": user.username,
            "email": user.email,
            "employee_id": user.employee_id,
            "designation": user.designation,
            "phone": user.phone,
            "is_superuser": user.is_superuser,
        },
        "roles": list(
            Role.objects.filter(user_roles__user=user).values_list("code", flat=True)
        ),
        "permissions": sorted(user.get_all_permissions()),
        "accessible_warehouse_ids": warehouse_ids_payload,
        "preferences": serialize_preferences(pref),
    }


def serialize_preferences(pref):
    return {
        "language": pref.language,
        "theme": pref.theme,
        "color_overrides": pref.color_overrides,
        "use_bengali_numerals": pref.use_bengali_numerals,
    }


class PreferenceUpdateSerializer(serializers.Serializer):
    language = serializers.ChoiceField(choices=UserPreference.LANGUAGE_CHOICES, required=False)
    theme = serializers.ChoiceField(choices=UserPreference.THEME_CHOICES, required=False)
    color_overrides = serializers.DictField(required=False)
    use_bengali_numerals = serializers.BooleanField(required=False)

    def validate_color_overrides(self, value):
        for key, val in value.items():
            if key not in OVERRIDABLE_TOKENS:
                raise serializers.ValidationError(
                    f"'{key}' is not an overridable token. Allowed: {sorted(OVERRIDABLE_TOKENS)}."
                )
            if not is_hex_color(val):
                raise serializers.ValidationError(
                    f"'{key}' must be a hex colour like #RRGGBB, got {val!r}."
                )
        return value

    def validate(self, attrs):
        new_overrides = attrs.get("color_overrides")
        if new_overrides is not None:
            merged = {**self.instance.color_overrides, **new_overrides}
            theme_key = attrs.get("theme", self.instance.theme)
            defaults = THEME_TOKENS[theme_key]

            effective_ink = merged.get("--ink", defaults["ink"])
            effective_bg = merged.get("--bg", defaults["bg"])
            effective_body = merged.get("--body", defaults["body"])
            effective_surface = merged.get("--surface", defaults["surface"])

            if contrast_ratio(effective_ink, effective_bg) < WCAG_AA_NORMAL_TEXT:
                raise serializers.ValidationError(
                    {
                        "color_overrides": (
                            f"--ink ({effective_ink}) on --bg ({effective_bg}) fails WCAG AA "
                            f"contrast (needs >= {WCAG_AA_NORMAL_TEXT}:1)."
                        )
                    }
                )
            if contrast_ratio(effective_body, effective_surface) < WCAG_AA_NORMAL_TEXT:
                raise serializers.ValidationError(
                    {
                        "color_overrides": (
                            f"--body ({effective_body}) on --surface ({effective_surface}) fails "
                            f"WCAG AA contrast (needs >= {WCAG_AA_NORMAL_TEXT}:1)."
                        )
                    }
                )
            attrs["color_overrides"] = merged
        return attrs
