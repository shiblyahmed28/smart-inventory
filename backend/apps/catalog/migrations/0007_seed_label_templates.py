from django.db import migrations

TEMPLATES = [
    {
        "name": "A4 3x8 (70x37mm)",
        "page_size": "A4",
        "columns": 3,
        "rows": 8,
        "label_width_mm": "70",
        "label_height_mm": "37",
        "margin_top_mm": "0",
        "margin_left_mm": "0",
        "gutter_x_mm": "0",
        "gutter_y_mm": "0",
        "barcode_height_mm": "12",
        "module_width_mm": "0.4",
    },
    {
        "name": "A4 2x7 (99x38mm)",
        "page_size": "A4",
        "columns": 2,
        "rows": 7,
        "label_width_mm": "99",
        "label_height_mm": "38",
        "margin_top_mm": "0",
        "margin_left_mm": "6",
        "gutter_x_mm": "0",
        "gutter_y_mm": "0",
        "barcode_height_mm": "12",
        "module_width_mm": "0.4",
    },
]


def seed_templates(apps, schema_editor):
    LabelTemplate = apps.get_model("catalog", "LabelTemplate")
    for defaults in TEMPLATES:
        name = defaults.pop("name")
        LabelTemplate.objects.get_or_create(name=name, defaults=defaults)
        defaults["name"] = name  # restore for idempotent re-runs in tests


def remove_templates(apps, schema_editor):
    LabelTemplate = apps.get_model("catalog", "LabelTemplate")
    LabelTemplate.objects.filter(name__in=[t["name"] for t in TEMPLATES]).delete()


class Migration(migrations.Migration):

    dependencies = [
        ("catalog", "0006_labeltemplate"),
    ]

    operations = [
        migrations.RunPython(seed_templates, remove_templates),
    ]
