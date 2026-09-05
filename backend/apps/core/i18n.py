from django.core.exceptions import ValidationError
from django.db import models
from django.utils.translation import get_language


def validate_i18n(value):
    if not isinstance(value, dict):
        raise ValidationError("Value must be a JSON object mapping language code to text.")
    if "en" not in value:
        raise ValidationError('Value must include an "en" key.')
    for code, text in value.items():
        if not isinstance(code, str) or not code:
            raise ValidationError("Language codes must be non-empty strings.")
        if not isinstance(text, str):
            raise ValidationError(f'Value for language "{code}" must be a string.')


class I18nField(models.JSONField):
    """A JSONField holding {"<BCP-47 lang>": "<text>", ...}, always with "en"."""

    def validate(self, value, model_instance):
        super().validate(value, model_instance)
        validate_i18n(value)


def t(value, lang=None):
    """Resolve an I18nField value to display text.

    Falls back active language -> "en" -> any present key -> "".
    """
    if not value:
        return ""
    if lang is None:
        lang = get_language() or "en"
    if lang in value:
        return value[lang]
    if "en" in value:
        return value["en"]
    for text in value.values():
        return text
    return ""
