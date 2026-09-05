from django.db import migrations

UOMS = [
    # code, name_en, name_bn, category, ratio_to_base, is_base
    ("piece", "Piece", "টি", "COUNT", "1", True),
    ("dozen", "Dozen", "ডজন", "COUNT", "12", False),
    ("gross", "Gross", "গ্রোস", "COUNT", "144", False),
    ("g", "Gram", "গ্রাম", "WEIGHT", "1", True),
    ("kg", "Kilogram", "কিলোগ্রাম", "WEIGHT", "1000", False),
    ("tonne", "Tonne", "টন", "WEIGHT", "1000000", False),
    ("ml", "Millilitre", "মিলিলিটার", "VOLUME", "1", True),
    ("litre", "Litre", "লিটার", "VOLUME", "1000", False),
    ("mm", "Millimetre", "মিলিমিটার", "LENGTH", "1", True),
    ("cm", "Centimetre", "সেন্টিমিটার", "LENGTH", "10", False),
    ("m", "Metre", "মিটার", "LENGTH", "1000", False),
    ("sq_m", "Square Metre", "বর্গমিটার", "AREA", "1", True),
]


def seed_uoms(apps, schema_editor):
    UoM = apps.get_model("catalog", "UoM")
    for code, name_en, name_bn, category, ratio, is_base in UOMS:
        UoM.objects.get_or_create(
            code=code,
            defaults={
                "name_i18n": {"en": name_en, "bn": name_bn},
                "category": category,
                "ratio_to_base": ratio,
                "is_base_for_category": is_base,
            },
        )


def remove_uoms(apps, schema_editor):
    UoM = apps.get_model("catalog", "UoM")
    UoM.objects.filter(code__in=[row[0] for row in UOMS]).delete()


class Migration(migrations.Migration):

    dependencies = [
        ("catalog", "0001_initial"),
    ]

    operations = [
        migrations.RunPython(seed_uoms, remove_uoms),
    ]
