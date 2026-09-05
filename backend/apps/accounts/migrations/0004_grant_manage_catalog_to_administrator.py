from django.apps import apps as global_apps
from django.contrib.auth.management import create_permissions
from django.db import migrations


def _ensure_permissions_exist():
    for app_config in global_apps.get_app_configs():
        app_config.models_module = True
        create_permissions(app_config, verbosity=0)
        app_config.models_module = None


def grant_manage_catalog(apps, schema_editor):
    _ensure_permissions_exist()

    Role = apps.get_model("accounts", "Role")
    Permission = apps.get_model("auth", "Permission")

    try:
        administrator = Role.objects.get(code="administrator")
    except Role.DoesNotExist:
        return

    manage_catalog = Permission.objects.get(
        content_type__app_label="core", codename="manage_catalog"
    )
    administrator.permissions.add(manage_catalog)


def revoke_manage_catalog(apps, schema_editor):
    Role = apps.get_model("accounts", "Role")
    Permission = apps.get_model("auth", "Permission")
    try:
        administrator = Role.objects.get(code="administrator")
        manage_catalog = Permission.objects.get(
            content_type__app_label="core", codename="manage_catalog"
        )
    except (Role.DoesNotExist, Permission.DoesNotExist):
        return
    administrator.permissions.remove(manage_catalog)


class Migration(migrations.Migration):

    dependencies = [
        ("accounts", "0003_seed_system_roles"),
        ("core", "0003_alter_globalpermissions_options"),
    ]

    operations = [
        migrations.RunPython(grant_manage_catalog, revoke_manage_catalog),
    ]
