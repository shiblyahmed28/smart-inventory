"""Writes (never applies) the migration file for a CustomFieldDefinition's
`is_unique=True` constraint.

CLAUDE.md P1.3's documented tradeoff: app-level uniqueness checking on a
JSONB path has a check-then-insert race. The correct fix is a partial unique
index on the JSONB path, e.g.:

    CREATE UNIQUE INDEX ... ON catalog_item ((custom_fields->>'serial_no'))
    WHERE custom_fields ? 'serial_no';

Executing that DDL at runtime from a model's save() would take a table lock
triggered by an admin form submission with no review step — an operational
and security problem. Instead this module only writes the migration *file*
to disk; nothing is applied until an operator runs `manage.py migrate`. See
ADR-0008.
"""

import re
from pathlib import Path

MIGRATIONS_DIR = Path(__file__).resolve().parent / "migrations"

TEMPLATE = '''"""Auto-generated: CustomFieldDefinition(applies_to="ITEM", key={key!r}, is_unique=True).

Creates a partial unique index on catalog_item.custom_fields->>'{key}' so
that field is unique among items where it is present. Generated to disk by
apps.catalog.migration_gen — review before applying with `manage.py migrate`.
"""

from django.db import migrations


class Migration(migrations.Migration):

    dependencies = [
        ("catalog", "{dependency}"),
    ]

    operations = [
        migrations.RunSQL(
            sql=(
                'CREATE UNIQUE INDEX "{index_name}" ON "catalog_item" '
                "((custom_fields->>'{key}')) WHERE custom_fields ? '{key}';"
            ),
            reverse_sql='DROP INDEX IF EXISTS "{index_name}";',
        ),
    ]
'''


def _existing_migration_stems():
    return sorted(p.stem for p in MIGRATIONS_DIR.glob("[0-9]" * 4 + "_*.py"))


def _next_migration_number():
    numbers = [int(stem[:4]) for stem in _existing_migration_stems()]
    return (max(numbers) + 1) if numbers else 1


def _latest_migration_name():
    stems = _existing_migration_stems()
    return stems[-1] if stems else None


def generate_unique_index_migration(definition) -> Path:
    """Writes the migration file for `definition` (a CustomFieldDefinition
    with applies_to=ITEM, is_unique=True) and returns its path. Does not
    touch the database.
    """
    key = definition.key
    safe_key = re.sub(r"[^a-z0-9_]", "_", key.lower())
    index_name = f"catalog_item_custom_{safe_key}_uniq"[:63]
    number = _next_migration_number()
    dependency = _latest_migration_name()
    filename = f"{number:04d}_unique_custom_field_{safe_key}.py"
    content = TEMPLATE.format(key=key, index_name=index_name, dependency=dependency)

    path = MIGRATIONS_DIR / filename
    path.write_text(content)
    return path
