from django.apps import apps as global_apps
from django.contrib.auth.management import create_permissions
from django.db import migrations


def _ensure_permissions_exist():
    # Permissions are normally created by a post_migrate signal, which fires
    # only after the whole `migrate` run finishes. This data migration runs
    # inside that same run, so create them now against the real app registry.
    for app_config in global_apps.get_app_configs():
        app_config.models_module = True
        create_permissions(app_config, verbosity=0)
        app_config.models_module = None


def seed_system_roles(apps, schema_editor):
    _ensure_permissions_exist()

    Role = apps.get_model("accounts", "Role")
    Permission = apps.get_model("auth", "Permission")

    def perms(*codenames):
        return Permission.objects.filter(content_type__app_label="core", codename__in=codenames)

    administrator, _ = Role.objects.get_or_create(
        code="administrator",
        defaults={
            "name_i18n": {"en": "Administrator", "bn": "প্রশাসক"},
            "is_system": True,
            "can_view_admin_dashboard": True,
        },
    )
    administrator.permissions.set(
        perms(
            "view_all_warehouses",
            "view_admin_dashboard",
            "manage_roles",
            "manage_users",
            "manage_warehouses",
            "adjust_stock",
            "approve_requisition",
            "transfer_stock",
            "view_costs",
        )
    )

    incharge, _ = Role.objects.get_or_create(
        code="store_incharge",
        defaults={
            "name_i18n": {"en": "Store Incharge", "bn": "স্টোর ইনচার্জ"},
            "is_system": True,
        },
    )
    incharge.permissions.set(perms("adjust_stock", "transfer_stock"))

    approver, _ = Role.objects.get_or_create(
        code="store_approver",
        defaults={
            "name_i18n": {"en": "Store Approver", "bn": "স্টোর অনুমোদনকারী"},
            "is_system": True,
        },
    )
    approver.permissions.set(perms("approve_requisition", "view_costs"))


def unseed_system_roles(apps, schema_editor):
    Role = apps.get_model("accounts", "Role")
    Role.objects.filter(
        code__in=["administrator", "store_incharge", "store_approver"], is_system=True
    ).delete()


class Migration(migrations.Migration):

    dependencies = [
        ("accounts", "0002_role_userwarehousegrant_rolewarehouseaccess_userrole"),
        ("core", "0002_globalpermissions"),
    ]

    operations = [
        migrations.RunPython(seed_system_roles, unseed_system_roles),
    ]
