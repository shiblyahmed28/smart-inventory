from decimal import Decimal

import pytest
from django.db import IntegrityError, transaction

from apps.catalog.models import UoM, UoMConversionError, convert

pytestmark = pytest.mark.django_db


def test_seeded_uoms_include_expected_bases():
    piece = UoM.objects.get(code="piece")
    kg = UoM.objects.get(code="kg")
    assert piece.is_base_for_category is True
    assert piece.ratio_to_base == 1
    assert kg.category == UoM.WEIGHT


def test_convert_round_trip_identity_g_to_kg_to_g():
    g = UoM.objects.get(code="g")
    kg = UoM.objects.get(code="kg")

    as_kg = convert(1500, g, kg)
    assert as_kg == Decimal("1.5")

    back_to_g = convert(as_kg, kg, g)
    assert back_to_g == Decimal("1500")


def test_convert_cross_category_raises():
    kg = UoM.objects.get(code="kg")
    litre = UoM.objects.get(code="litre")

    with pytest.raises(UoMConversionError):
        convert(1, kg, litre)


def test_one_base_per_category_constraint_rejects_second_base():
    with pytest.raises(IntegrityError):
        with transaction.atomic():
            UoM.objects.create(
                code="kg2",
                name_i18n={"en": "Kilogram2"},
                category=UoM.WEIGHT,
                ratio_to_base=Decimal("1"),
                is_base_for_category=True,
            )
