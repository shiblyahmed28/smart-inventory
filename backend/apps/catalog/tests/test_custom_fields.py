import pytest
from django.core.exceptions import ValidationError

from apps.catalog.models import Category, CustomFieldDefinition, Item, UoM

pytestmark = pytest.mark.django_db


@pytest.fixture
def category():
    return Category.objects.create(code="ITEQ", name_i18n={"en": "IT Equipment"})


@pytest.fixture
def piece():
    return UoM.objects.get(code="piece")


def _definition(**kwargs):
    defaults = dict(applies_to=CustomFieldDefinition.ITEM, label_i18n={"en": kwargs.get("key", "")})
    defaults.update(kwargs)
    return CustomFieldDefinition.objects.create(**defaults)


def test_unknown_key_rejected(category, piece):
    with pytest.raises(ValidationError):
        Item.objects.create(
            name_i18n={"en": "Laptop"},
            category=category,
            base_uom=piece,
            custom_fields={"not_defined": "x"},
        )


def test_required_field_missing_rejected(category, piece):
    _definition(key="warranty_months", datatype=CustomFieldDefinition.NUMBER, is_required=True)

    with pytest.raises(ValidationError):
        Item.objects.create(
            name_i18n={"en": "Laptop"}, category=category, base_uom=piece, custom_fields={}
        )


def test_number_datatype_rejects_non_numeric_string(category, piece):
    _definition(key="warranty_months", datatype=CustomFieldDefinition.NUMBER)

    with pytest.raises(ValidationError) as exc_info:
        Item.objects.create(
            name_i18n={"en": "Laptop"},
            category=category,
            base_uom=piece,
            custom_fields={"warranty_months": "abc"},
        )
    assert "warranty_months" in exc_info.value.message_dict


def test_number_datatype_accepts_numeric_string(category, piece):
    _definition(key="warranty_months", datatype=CustomFieldDefinition.NUMBER)

    item = Item.objects.create(
        name_i18n={"en": "Laptop"},
        category=category,
        base_uom=piece,
        custom_fields={"warranty_months": "24"},
    )
    assert item.custom_fields["warranty_months"] == "24"


def test_text_datatype(category, piece):
    _definition(key="note", datatype=CustomFieldDefinition.TEXT)
    item = Item.objects.create(
        name_i18n={"en": "Laptop"}, category=category, base_uom=piece, custom_fields={"note": "ok"}
    )
    assert item.custom_fields["note"] == "ok"

    with pytest.raises(ValidationError):
        Item.objects.create(
            name_i18n={"en": "Laptop 2"},
            category=category,
            base_uom=piece,
            custom_fields={"note": 123},
        )


def test_date_datatype(category, piece):
    _definition(key="warranty_expiry", datatype=CustomFieldDefinition.DATE)
    item = Item.objects.create(
        name_i18n={"en": "Laptop"},
        category=category,
        base_uom=piece,
        custom_fields={"warranty_expiry": "2027-01-01"},
    )
    assert item.custom_fields["warranty_expiry"] == "2027-01-01"

    with pytest.raises(ValidationError):
        Item.objects.create(
            name_i18n={"en": "Laptop 2"},
            category=category,
            base_uom=piece,
            custom_fields={"warranty_expiry": "not-a-date"},
        )


def test_bool_datatype(category, piece):
    _definition(key="is_fragile", datatype=CustomFieldDefinition.BOOL)
    item = Item.objects.create(
        name_i18n={"en": "Monitor"},
        category=category,
        base_uom=piece,
        custom_fields={"is_fragile": True},
    )
    assert item.custom_fields["is_fragile"] is True

    with pytest.raises(ValidationError):
        Item.objects.create(
            name_i18n={"en": "Monitor 2"},
            category=category,
            base_uom=piece,
            custom_fields={"is_fragile": "yes"},
        )


def test_choice_datatype_validates_allowed_set(category, piece):
    _definition(
        key="voltage_rating",
        datatype=CustomFieldDefinition.CHOICE,
        choices=["110V", "220V"],
    )
    item = Item.objects.create(
        name_i18n={"en": "Adapter"},
        category=category,
        base_uom=piece,
        custom_fields={"voltage_rating": "220V"},
    )
    assert item.custom_fields["voltage_rating"] == "220V"

    with pytest.raises(ValidationError):
        Item.objects.create(
            name_i18n={"en": "Adapter 2"},
            category=category,
            base_uom=piece,
            custom_fields={"voltage_rating": "9V"},
        )


def test_choice_definition_requires_nonempty_choices():
    definition = CustomFieldDefinition(
        applies_to=CustomFieldDefinition.ITEM,
        key="color",
        label_i18n={"en": "Color"},
        datatype=CustomFieldDefinition.CHOICE,
        choices=None,
    )
    with pytest.raises(ValidationError):
        definition.full_clean()


def test_inactive_definition_is_treated_as_unknown_key(category, piece):
    _definition(key="legacy_field", datatype=CustomFieldDefinition.NUMBER, is_active=False)

    # An inactive definition drops out of validation entirely, so its key is
    # simply unrecognized rather than "allowed but unchecked".
    with pytest.raises(ValidationError) as exc_info:
        Item.objects.create(
            name_i18n={"en": "Widget"},
            category=category,
            base_uom=piece,
            custom_fields={"legacy_field": "42"},
        )
    assert "legacy_field" in exc_info.value.message_dict


def test_lot_scoped_definition_does_not_authorize_the_same_key_on_item(category, piece):
    _definition(applies_to=CustomFieldDefinition.LOT, key="batch_note", datatype=CustomFieldDefinition.TEXT)

    # A LOT definition must not leak into ITEM validation as an allowed key.
    with pytest.raises(ValidationError):
        Item.objects.create(
            name_i18n={"en": "Widget"},
            category=category,
            base_uom=piece,
            custom_fields={"batch_note": "hello"},
        )


def test_unique_definition_generates_migration_file(category):
    definition = _definition(key="serial_no", datatype=CustomFieldDefinition.TEXT, is_unique=True)

    assert definition.unique_index_generated_at is not None
    assert hasattr(definition, "_generated_migration_path")
    path = definition._generated_migration_path
    assert path.exists()
    content = path.read_text()
    assert "serial_no" in content
    assert "CREATE UNIQUE INDEX" in content
    assert "RunSQL" in content

    path.unlink()
