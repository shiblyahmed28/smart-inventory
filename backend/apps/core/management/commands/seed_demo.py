from django.conf import settings
from django.contrib.auth.models import Permission
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from apps.accounts.models import Role, RoleWarehouseAccess, User, UserRole, UserWarehouseGrant
from apps.locations.models import Location, Warehouse

DEMO_PASSWORD = "demo1234"

WAREHOUSES = [
    ("DHAKA", {"en": "Dhaka Central", "bn": "ঢাকা কেন্দ্রীয়"}),
    ("GAZIPUR", {"en": "Gazipur Unit-1", "bn": "গাজীপুর ইউনিট-১"}),
    ("CHATTOGRAM", {"en": "Chattogram Depot", "bn": "চট্টগ্রাম ডিপো"}),
]

VIRTUAL_LOCATIONS = [
    (Location.TRANSIT, {"en": "Transit", "bn": "ট্রানজিট"}),
    (Location.QUARANTINE, {"en": "Quarantine", "bn": "কোয়ারেন্টাইন"}),
    (Location.DAMAGED, {"en": "Damaged", "bn": "ক্ষতিগ্রস্ত"}),
    (Location.SCRAP, {"en": "Scrap", "bn": "বাতিল"}),
]


class Command(BaseCommand):
    help = (
        "Seeds demo warehouses/locations/roles/users for the Unit-1/DMD union-"
        "scoping demo (CLAUDE.md §5). Idempotent; refuses to run with DEBUG=False."
    )

    def handle(self, *args, **options):
        if not settings.DEBUG:
            raise CommandError("seed_demo refuses to run with DEBUG=False.")

        with transaction.atomic():
            warehouses = self._seed_warehouses()
            self._seed_virtual_locations()
            roles = self._seed_roles()
            self._seed_role_access(roles, warehouses)
            self._seed_users(roles, warehouses)

        self.stdout.write(self.style.SUCCESS("Demo data seeded."))

    def _seed_warehouses(self):
        warehouses = {}
        for code, name_i18n in WAREHOUSES:
            warehouse, _ = Warehouse.objects.get_or_create(
                code=code, defaults={"name_i18n": name_i18n}
            )
            warehouses[code] = warehouse

            zone, _ = Location.objects.get_or_create(
                warehouse=warehouse,
                parent=None,
                code="ZONE-1",
                defaults={"name_i18n": {"en": "Zone 1", "bn": "জোন ১"}, "kind": Location.ZONE},
            )
            rack, _ = Location.objects.get_or_create(
                warehouse=warehouse,
                parent=zone,
                code="RACK-1",
                defaults={"name_i18n": {"en": "Rack 1", "bn": "র‍্যাক ১"}, "kind": Location.RACK},
            )
            Location.objects.get_or_create(
                warehouse=warehouse,
                parent=rack,
                code="SHELF-1",
                defaults={"name_i18n": {"en": "Shelf 1", "bn": "শেলফ ১"}, "kind": Location.SHELF},
            )
        return warehouses

    def _seed_virtual_locations(self):
        for kind, name_i18n in VIRTUAL_LOCATIONS:
            Location.objects.get_or_create(
                warehouse=None,
                parent=None,
                code=kind,
                defaults={"name_i18n": name_i18n, "kind": kind},
            )

    def _seed_roles(self):
        roles = {
            code: Role.objects.get(code=code)
            for code in ("administrator", "store_incharge", "store_approver")
        }

        md, _ = Role.objects.get_or_create(
            code="md", defaults={"name_i18n": {"en": "MD", "bn": "এমডি"}}
        )
        md.permissions.set(
            Permission.objects.filter(
                content_type__app_label="core",
                codename__in=["view_all_warehouses", "view_costs", "view_admin_dashboard"],
            )
        )
        md.can_view_admin_dashboard = True
        md.save()
        roles["md"] = md

        roles["dmd"], _ = Role.objects.get_or_create(
            code="dmd", defaults={"name_i18n": {"en": "DMD", "bn": "ডিএমডি"}}
        )
        roles["unit1"], _ = Role.objects.get_or_create(
            code="unit1", defaults={"name_i18n": {"en": "Unit-1", "bn": "ইউনিট-১"}}
        )
        return roles

    def _seed_role_access(self, roles, warehouses):
        # The union-semantics demo (CLAUDE.md §5, ADR-0001): Unit-1 and DMD
        # share warehouse "Dhaka" — a user holding both roles must see
        # {Dhaka, Chattogram, Gazipur}, not just their intersection.
        RoleWarehouseAccess.objects.get_or_create(role=roles["unit1"], warehouse=warehouses["DHAKA"])
        RoleWarehouseAccess.objects.get_or_create(
            role=roles["unit1"], warehouse=warehouses["CHATTOGRAM"]
        )
        RoleWarehouseAccess.objects.get_or_create(role=roles["dmd"], warehouse=warehouses["DHAKA"])
        RoleWarehouseAccess.objects.get_or_create(role=roles["dmd"], warehouse=warehouses["GAZIPUR"])

    def _get_or_create_user(self, username, **defaults):
        user, created = User.objects.get_or_create(username=username, defaults=defaults)
        if created:
            user.set_password(DEMO_PASSWORD)
            user.save()
        return user

    def _seed_users(self, roles, warehouses):
        admin = self._get_or_create_user(
            "admin", is_staff=True, is_superuser=True, designation="Administrator"
        )
        UserRole.objects.get_or_create(user=admin, role=roles["administrator"])

        incharge_dhaka = self._get_or_create_user(
            "incharge_dhaka", designation="Store Incharge — Dhaka Central"
        )
        UserRole.objects.get_or_create(user=incharge_dhaka, role=roles["store_incharge"])
        UserWarehouseGrant.objects.get_or_create(
            user=incharge_dhaka,
            warehouse=warehouses["DHAKA"],
            defaults={"granted_by": admin},
        )

        approver_dhaka = self._get_or_create_user(
            "approver_dhaka", designation="Store Approver — Dhaka Central"
        )
        UserRole.objects.get_or_create(user=approver_dhaka, role=roles["store_approver"])
        UserWarehouseGrant.objects.get_or_create(
            user=approver_dhaka,
            warehouse=warehouses["DHAKA"],
            defaults={"granted_by": admin},
        )

        viewer_unit1 = self._get_or_create_user("viewer_unit1", designation="Unit-1 viewer")
        UserRole.objects.get_or_create(user=viewer_unit1, role=roles["unit1"])

        viewer_dmd = self._get_or_create_user("viewer_dmd", designation="DMD viewer")
        UserRole.objects.get_or_create(user=viewer_dmd, role=roles["dmd"])
