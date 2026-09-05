from decimal import Decimal

from django.conf import settings
from django.contrib.auth.models import Permission
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from apps.accounts.models import Role, RoleWarehouseAccess, User, UserRole, UserWarehouseGrant
from apps.catalog.identifiers import issue_barcode
from apps.catalog.models import (
    Category,
    CustomFieldDefinition,
    Item,
    ItemPackaging,
    UoM,
)
from apps.locations.models import Location, Warehouse

DEMO_PASSWORD = "demo1234"

# Phase 1 catalog demo: ~60 items across 8 categories, mixing all three
# tracking modes, with Bengali names, packaging on several, and two custom
# fields (warranty_months, voltage_rating). See docs/phases/PHASE-1.md P1.12.
CATALOG_CATEGORIES = [
    ("ELEC", {"en": "Electrical", "bn": "ইলেকট্রিক্যাল"}),
    ("CABLE", {"en": "Cable", "bn": "কেবল"}),
    ("TOOL", {"en": "Tools", "bn": "টুলস"}),
    ("SAFETY", {"en": "Safety", "bn": "সেফটি"}),
    ("STA", {"en": "Stationery", "bn": "স্টেশনারি"}),
    ("ITEQ", {"en": "IT Equipment", "bn": "আইটি সরঞ্জাম"}),
    ("PLUMB", {"en": "Plumbing", "bn": "প্লাম্বিং"}),
    ("CONS", {"en": "Consumables", "bn": "খরচযোগ্য সামগ্রী"}),
]

# (category_code, name_en, name_bn, tracking, base_uom_code, standard_cost,
#  packaging: (name_en, qty_in_base) | None, custom_fields: dict)
CATALOG_ITEMS = [
    # --- Electrical ---
    ("ELEC", "LED Bulb 9W", "এলইডি বাল্ব ৯ওয়াট", Item.NONE, "piece", "120.00", None, {}),
    ("ELEC", "LED Bulb 12W", "এলইডি বাল্ব ১২ওয়াট", Item.NONE, "piece", "180.00", None, {}),
    ("ELEC", "Ceiling Fan 56 inch", "সিলিং ফ্যান ৫৬ ইঞ্চি", Item.SERIAL, "piece", "2500.00", None, {}),
    ("ELEC", "Switch Socket 5A", "সুইচ সকেট ৫ অ্যাম্পিয়ার", Item.NONE, "piece", "85.00", None, {}),
    ("ELEC", "MCB 32A", "এমসিবি ৩২ অ্যাম্পিয়ার", Item.LOT, "piece", "350.00", None, {}),
    (
        "ELEC",
        "Distribution Board 8-way",
        "ডিস্ট্রিবিউশন বোর্ড ৮-ওয়ে",
        Item.NONE,
        "piece",
        "950.00",
        None,
        {},
    ),
    (
        "ELEC",
        "Tube Light 20W",
        "টিউব লাইট ২০ওয়াট",
        Item.NONE,
        "piece",
        "150.00",
        None,
        {"voltage_rating": "220V"},
    ),
    ("ELEC", "Exhaust Fan 8 inch", "এক্সহস্ট ফ্যান ৮ ইঞ্চি", Item.SERIAL, "piece", "1200.00", None, {}),
    # --- Cable ---
    (
        "CABLE",
        "Copper Wire 1.5mm²",
        "কপার তার ১.৫মিমি²",
        Item.LOT,
        "piece",
        "3500.00",
        ("Coil of 90m", "90"),
        {},
    ),
    (
        "CABLE",
        "Copper Wire 2.5mm²",
        "কপার তার ২.৫মিমি²",
        Item.LOT,
        "piece",
        "5200.00",
        ("Coil of 90m", "90"),
        {},
    ),
    ("CABLE", "Flexible Cable 3-core", "ফ্লেক্সিবল কেবল ৩-কোর", Item.LOT, "piece", "4800.00", None, {}),
    (
        "CABLE",
        "Coaxial Cable RG6",
        "কোএক্সিয়াল কেবল আরজি৬",
        Item.LOT,
        "piece",
        "3200.00",
        ("Roll of 100m", "100"),
        {},
    ),
    (
        "CABLE",
        "Network Cable Cat6",
        "নেটওয়ার্ক কেবল ক্যাট৬",
        Item.LOT,
        "piece",
        "8500.00",
        ("Box of 305m", "305"),
        {},
    ),
    ("CABLE", "Extension Cord 5m", "এক্সটেনশন কর্ড ৫মিটার", Item.NONE, "piece", "450.00", None, {}),
    ("CABLE", "Heat Shrink Tube", "হিট শ্রিংক টিউব", Item.LOT, "piece", "25.00", None, {}),
    # --- Tools ---
    ("TOOL", "Claw Hammer", "ক্ল হাতুড়ি", Item.NONE, "piece", "320.00", None, {}),
    ("TOOL", "Screwdriver Set", "স্ক্রুড্রাইভার সেট", Item.NONE, "piece", "450.00", None, {}),
    (
        "TOOL",
        "Adjustable Wrench 10 inch",
        "অ্যাডজাস্টেবল রেঞ্চ ১০ ইঞ্চি",
        Item.NONE,
        "piece",
        "380.00",
        None,
        {},
    ),
    (
        "TOOL",
        "Electric Drill Machine",
        "ইলেকট্রিক ড্রিল মেশিন",
        Item.SERIAL,
        "piece",
        "3800.00",
        None,
        {"warranty_months": "12"},
    ),
    (
        "TOOL",
        "Angle Grinder",
        "অ্যাংগেল গ্রাইন্ডার",
        Item.SERIAL,
        "piece",
        "4500.00",
        None,
        {"warranty_months": "12"},
    ),
    ("TOOL", "Measuring Tape 5m", "পরিমাপ ফিতা ৫মিটার", Item.NONE, "piece", "150.00", None, {}),
    ("TOOL", "Pliers Set", "প্লায়ার্স সেট", Item.NONE, "piece", "400.00", None, {}),
    # --- Safety ---
    ("SAFETY", "Safety Helmet", "সেফটি হেলমেট", Item.LOT, "piece", "250.00", None, {}),
    (
        "SAFETY",
        "Safety Gloves",
        "সেফটি গ্লাভস",
        Item.LOT,
        "piece",
        "45.00",
        ("Box of 12 pairs", "12"),
        {},
    ),
    ("SAFETY", "Safety Goggles", "সেফটি গগলস", Item.LOT, "piece", "120.00", None, {}),
    (
        "SAFETY",
        "Fire Extinguisher 5kg",
        "ফায়ার এক্সটিংগুইশার ৫কেজি",
        Item.SERIAL,
        "piece",
        "2800.00",
        None,
        {},
    ),
    ("SAFETY", "Reflective Vest", "রিফ্লেক্টিভ ভেস্ট", Item.LOT, "piece", "180.00", None, {}),
    ("SAFETY", "First Aid Kit", "ফার্স্ট এইড কিট", Item.NONE, "piece", "650.00", None, {}),
    ("SAFETY", "Ear Muffs", "ইয়ার মাফ", Item.LOT, "piece", "220.00", None, {}),
    # --- Stationery ---
    ("STA", "Matador Pen", "ম্যাটাডোর কলম", Item.LOT, "piece", "10.00", ("Box of 100", "100"), {}),
    ("STA", "Pencil HB", "পেন্সিল এইচবি", Item.LOT, "piece", "5.00", ("Box of 100", "100"), {}),
    ("STA", "Eraser", "রাবার", Item.LOT, "piece", "4.00", ("Box of 40", "40"), {}),
    ("STA", "A4 Paper Ream", "এ৪ কাগজ রিম", Item.LOT, "piece", "380.00", None, {}),
    ("STA", "Stapler", "স্টেপলার", Item.NONE, "piece", "150.00", None, {}),
    ("STA", "Sticky Notes", "স্টিকি নোটস", Item.LOT, "piece", "60.00", None, {}),
    (
        "STA",
        "File Folder",
        "ফাইল ফোল্ডার",
        Item.LOT,
        "piece",
        "120.00",
        ("Pack of 10", "10"),
        {},
    ),
    (
        "STA",
        "Whiteboard Marker",
        "হোয়াইটবোর্ড মার্কার",
        Item.LOT,
        "piece",
        "25.00",
        ("Box of 12", "12"),
        {},
    ),
    # --- IT Equipment ---
    (
        "ITEQ",
        "Desktop Computer",
        "ডেস্কটপ কম্পিউটার",
        Item.SERIAL,
        "piece",
        "45000.00",
        None,
        {"warranty_months": "36"},
    ),
    (
        "ITEQ",
        "Laptop",
        "ল্যাপটপ",
        Item.SERIAL,
        "piece",
        "65000.00",
        None,
        {"warranty_months": "24"},
    ),
    (
        "ITEQ",
        "Monitor 24 inch",
        "মনিটর ২৪ ইঞ্চি",
        Item.SERIAL,
        "piece",
        "12000.00",
        None,
        {"warranty_months": "24"},
    ),
    ("ITEQ", "Keyboard", "কীবোর্ড", Item.NONE, "piece", "650.00", None, {}),
    ("ITEQ", "Mouse", "মাউস", Item.NONE, "piece", "350.00", None, {}),
    ("ITEQ", "USB Flash Drive 32GB", "ইউএসবি ফ্ল্যাশ ড্রাইভ ৩২জিবি", Item.LOT, "piece", "450.00", None, {}),
    (
        "ITEQ",
        "Network Switch 24-port",
        "নেটওয়ার্ক সুইচ ২৪-পোর্ট",
        Item.SERIAL,
        "piece",
        "8500.00",
        None,
        {"warranty_months": "12"},
    ),
    (
        "ITEQ",
        "UPS 650VA",
        "ইউপিএস ৬৫০ভিএ",
        Item.SERIAL,
        "piece",
        "3200.00",
        None,
        {"warranty_months": "12"},
    ),
    # --- Plumbing ---
    (
        "PLUMB",
        "PVC Pipe 1 inch",
        "পিভিসি পাইপ ১ ইঞ্চি",
        Item.LOT,
        "piece",
        "180.00",
        ("Bundle of 6", "6"),
        {},
    ),
    (
        "PLUMB",
        "PVC Pipe 2 inch",
        "পিভিসি পাইপ ২ ইঞ্চি",
        Item.LOT,
        "piece",
        "320.00",
        ("Bundle of 6", "6"),
        {},
    ),
    ("PLUMB", "Elbow Joint 1 inch", "এলবো জয়েন্ট ১ ইঞ্চি", Item.LOT, "piece", "25.00", None, {}),
    ("PLUMB", "Ball Valve 1 inch", "বল ভাল্ভ ১ ইঞ্চি", Item.LOT, "piece", "280.00", None, {}),
    ("PLUMB", "Water Tap", "পানির কল", Item.NONE, "piece", "350.00", None, {}),
    ("PLUMB", "Teflon Tape", "টেফলন টেপ", Item.LOT, "piece", "15.00", None, {}),
    ("PLUMB", "Pipe Wrench 14 inch", "পাইপ রেঞ্চ ১৪ ইঞ্চি", Item.NONE, "piece", "650.00", None, {}),
    # --- Consumables ---
    ("CONS", "Hand Soap 500ml", "হ্যান্ড সোপ ৫০০মিলি", Item.LOT, "piece", "120.00", None, {}),
    (
        "CONS",
        "Toilet Tissue",
        "টয়লেট টিস্যু",
        Item.LOT,
        "piece",
        "220.00",
        ("Pack of 10", "10"),
        {},
    ),
    ("CONS", "Floor Cleaner 1L", "ফ্লোর ক্লিনার ১লিটার", Item.LOT, "piece", "180.00", None, {}),
    (
        "CONS",
        "Garbage Bag",
        "আবর্জনার ব্যাগ",
        Item.LOT,
        "piece",
        "150.00",
        ("Pack of 50", "50"),
        {},
    ),
    (
        "CONS",
        "Hand Sanitizer 500ml",
        "হ্যান্ড স্যানিটাইজার ৫০০মিলি",
        Item.LOT,
        "piece",
        "250.00",
        None,
        {},
    ),
    ("CONS", "Air Freshener", "এয়ার ফ্রেশনার", Item.LOT, "piece", "180.00", None, {}),
    (
        "CONS",
        "Dish Wash Liquid 500ml",
        "ডিশ ওয়াশ লিকুইড ৫০০মিলি",
        Item.LOT,
        "piece",
        "140.00",
        None,
        {},
    ),
    ("CONS", "Mop Set", "মপ সেট", Item.NONE, "piece", "450.00", None, {}),
]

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
            users = self._seed_users(roles, warehouses)
            self._seed_catalog(users["admin"])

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

        return {"admin": admin}

    def _seed_catalog(self, admin):
        categories = {}
        for code, name_i18n in CATALOG_CATEGORIES:
            category, _ = Category.objects.get_or_create(code=code, defaults={"name_i18n": name_i18n})
            categories[code] = category

        CustomFieldDefinition.objects.get_or_create(
            applies_to=CustomFieldDefinition.ITEM,
            key="warranty_months",
            defaults={
                "label_i18n": {"en": "Warranty (months)", "bn": "ওয়ারেন্টি (মাস)"},
                "datatype": CustomFieldDefinition.NUMBER,
            },
        )
        CustomFieldDefinition.objects.get_or_create(
            applies_to=CustomFieldDefinition.ITEM,
            key="voltage_rating",
            defaults={
                "label_i18n": {"en": "Voltage rating", "bn": "ভোল্টেজ রেটিং"},
                "datatype": CustomFieldDefinition.CHOICE,
                "choices": ["110V", "220V"],
            },
        )

        base_uom_cache = {u.code: u for u in UoM.objects.all()}

        for (
            category_code,
            name_en,
            name_bn,
            tracking,
            base_uom_code,
            standard_cost,
            packaging,
            custom_fields,
        ) in CATALOG_ITEMS:
            existing = Item.objects.filter(
                category=categories[category_code], name_i18n__en=name_en
            ).first()
            if existing is not None:
                continue

            item = Item.objects.create(
                name_i18n={"en": name_en, "bn": name_bn},
                category=categories[category_code],
                base_uom=base_uom_cache[base_uom_code],
                tracking=tracking,
                standard_cost=Decimal(standard_cost),
                custom_fields=custom_fields,
            )

            if packaging is not None:
                packaging_name, qty_in_base = packaging
                ItemPackaging.objects.get_or_create(
                    item=item,
                    name_i18n={"en": packaging_name},
                    defaults={"qty_in_base": Decimal(qty_in_base)},
                )

            issue_barcode(item, user=admin)
