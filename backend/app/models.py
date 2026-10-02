import uuid
from django.contrib.auth.models import User
from django.db import models


class TimeStamped(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        abstract = True


class Organization(TimeStamped):
    code = models.CharField(max_length=50, unique=True)
    name_en = models.CharField(max_length=200)
    name_bn = models.CharField(max_length=200, blank=True)
    legal_name_en = models.CharField(max_length=200, blank=True)
    legal_name_bn = models.CharField(max_length=200, blank=True)
    currency_code = models.CharField(max_length=10, default="BDT")
    timezone = models.CharField(max_length=64, default="Asia/Dhaka")
    is_active = models.BooleanField(default=True)

    def __str__(self):
        return self.name_en


class OrganizationBranding(TimeStamped):
    organization = models.OneToOneField(Organization, on_delete=models.CASCADE, related_name="branding")
    primary_color = models.CharField(max_length=20, default="#7b2cff")
    secondary_color = models.CharField(max_length=20, default="#4d67ff")
    background_color = models.CharField(max_length=20, default="#eef3f8")
    logo_url = models.URLField(blank=True)
    favicon_url = models.URLField(blank=True)
    custom_css_variables = models.JSONField(default=dict, blank=True)


class OrganizationMembership(TimeStamped):
    STATUS = [("ACTIVE", "Active"), ("INACTIVE", "Inactive")]
    organization = models.ForeignKey(Organization, on_delete=models.CASCADE, related_name="memberships")
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="organization_memberships")
    employee_code = models.CharField(max_length=80, blank=True)
    designation = models.CharField(max_length=120, blank=True)
    department = models.CharField(max_length=120, blank=True)
    status = models.CharField(max_length=20, choices=STATUS, default="ACTIVE")
    joined_at = models.DateTimeField(null=True, blank=True)
    left_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["organization", "user"], name="uniq_org_membership")]


class UserProfile(TimeStamped):
    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name="profile")
    employee_id = models.CharField(max_length=80, blank=True)
    designation = models.CharField(max_length=120, blank=True)
    department = models.CharField(max_length=120, blank=True)
    mobile = models.CharField(max_length=40, blank=True)
    address_en = models.TextField(blank=True)
    address_bn = models.TextField(blank=True)
    preferred_language = models.CharField(max_length=5, default="en")
    timezone = models.CharField(max_length=64, default="Asia/Dhaka")
    theme = models.CharField(max_length=30, default="spectrum")
    primary_color = models.CharField(max_length=20, blank=True)
    background_color = models.CharField(max_length=20, blank=True)
    text_color = models.CharField(max_length=20, blank=True)
    dashboard_layout = models.JSONField(default=dict, blank=True)
    dashboard_filters = models.JSONField(default=dict, blank=True)


class PermissionDef(TimeStamped):
    code = models.CharField(max_length=120, unique=True)
    module = models.CharField(max_length=80)
    action = models.CharField(max_length=80, blank=True)
    name_en = models.CharField(max_length=200)
    name_bn = models.CharField(max_length=200, blank=True)
    is_system = models.BooleanField(default=True)
    is_active = models.BooleanField(default=True)

    def __str__(self):
        return self.code


class Role(TimeStamped):
    organization = models.ForeignKey(Organization, on_delete=models.CASCADE, related_name="roles", null=True, blank=True)
    code = models.CharField(max_length=80)
    name_en = models.CharField(max_length=150)
    name_bn = models.CharField(max_length=150, blank=True)
    description_en = models.TextField(blank=True)
    description_bn = models.TextField(blank=True)
    is_system_role = models.BooleanField(default=False)
    is_super_admin_role = models.BooleanField(default=False)
    is_active = models.BooleanField(default=True)
    permissions = models.ManyToManyField(PermissionDef, through="RolePermission")

    class Meta:
        constraints = [models.UniqueConstraint(fields=["organization", "code"], name="uniq_role_org_code")]

    def __str__(self):
        return self.name_en


class RolePermission(TimeStamped):
    role = models.ForeignKey(Role, on_delete=models.CASCADE, related_name="role_permissions")
    permission = models.ForeignKey(PermissionDef, on_delete=models.CASCADE, related_name="role_permissions")

    class Meta:
        constraints = [models.UniqueConstraint(fields=["role", "permission"], name="uniq_role_permission")]


class Warehouse(TimeStamped):
    STATUS = [("ACTIVE", "Active"), ("INACTIVE", "Inactive"), ("MAINTENANCE", "Maintenance")]
    organization = models.ForeignKey(Organization, on_delete=models.CASCADE, related_name="warehouses")
    code = models.CharField(max_length=50)
    name_en = models.CharField(max_length=200)
    name_bn = models.CharField(max_length=200, blank=True)
    description_en = models.TextField(blank=True)
    description_bn = models.TextField(blank=True)
    address_en = models.TextField(blank=True)
    address_bn = models.TextField(blank=True)
    phone = models.CharField(max_length=50, blank=True)
    email = models.EmailField(blank=True)
    latitude = models.DecimalField(max_digits=10, decimal_places=7, null=True, blank=True)
    longitude = models.DecimalField(max_digits=10, decimal_places=7, null=True, blank=True)
    status = models.CharField(max_length=20, choices=STATUS, default="ACTIVE")

    class Meta:
        constraints = [models.UniqueConstraint(fields=["organization", "code"], name="uniq_warehouse_org_code")]

    def __str__(self):
        return self.name_en


class RoleWarehouseScope(TimeStamped):
    role = models.ForeignKey(Role, on_delete=models.CASCADE, related_name="warehouse_scopes")
    warehouse = models.ForeignKey(Warehouse, on_delete=models.CASCADE, related_name="role_scopes")

    class Meta:
        constraints = [models.UniqueConstraint(fields=["role", "warehouse"], name="uniq_role_warehouse_scope")]


class UserRoleAssignment(TimeStamped):
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="role_assignments")
    role = models.ForeignKey(Role, on_delete=models.CASCADE, related_name="user_assignments")
    warehouse = models.ForeignKey(Warehouse, on_delete=models.CASCADE, null=True, blank=True, related_name="role_assignments")
    is_active = models.BooleanField(default=True)
    valid_from = models.DateTimeField(null=True, blank=True)
    valid_until = models.DateTimeField(null=True, blank=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["user", "role", "warehouse"], name="uniq_user_role_warehouse")]


class Location(TimeStamped):
    STATUS = [("ACTIVE", "Active"), ("INACTIVE", "Inactive"), ("MAINTENANCE", "Maintenance"), ("BLOCKED", "Blocked")]
    warehouse = models.ForeignKey(Warehouse, on_delete=models.PROTECT, related_name="locations")
    parent = models.ForeignKey("self", on_delete=models.PROTECT, null=True, blank=True, related_name="children")
    location_type = models.CharField(max_length=40, default="ZONE")
    code = models.CharField(max_length=80)
    name_en = models.CharField(max_length=150)
    name_bn = models.CharField(max_length=150, blank=True)
    capacity_quantity = models.DecimalField(max_digits=18, decimal_places=6, null=True, blank=True)
    capacity_weight = models.DecimalField(max_digits=18, decimal_places=6, null=True, blank=True)
    capacity_volume = models.DecimalField(max_digits=18, decimal_places=6, null=True, blank=True)
    status = models.CharField(max_length=20, choices=STATUS, default="ACTIVE")

    class Meta:
        constraints = [models.UniqueConstraint(fields=["warehouse", "code"], name="uniq_location_warehouse_code")]

    def __str__(self):
        return f"{self.warehouse.code}/{self.code}"


class Category(TimeStamped):
    organization = models.ForeignKey(Organization, on_delete=models.CASCADE, related_name="categories")
    parent = models.ForeignKey("self", on_delete=models.PROTECT, null=True, blank=True, related_name="children")
    code = models.CharField(max_length=60)
    name_en = models.CharField(max_length=150)
    name_bn = models.CharField(max_length=150, blank=True)
    is_active = models.BooleanField(default=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["organization", "code"], name="uniq_category_org_code")]


class Brand(TimeStamped):
    organization = models.ForeignKey(Organization, on_delete=models.CASCADE, related_name="brands")
    code = models.CharField(max_length=60)
    name_en = models.CharField(max_length=120)
    name_bn = models.CharField(max_length=120, blank=True)
    is_active = models.BooleanField(default=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["organization", "code"], name="uniq_brand_org_code")]


class Manufacturer(TimeStamped):
    organization = models.ForeignKey(Organization, on_delete=models.CASCADE, related_name="manufacturers")
    code = models.CharField(max_length=60)
    name_en = models.CharField(max_length=150)
    name_bn = models.CharField(max_length=150, blank=True)
    is_active = models.BooleanField(default=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["organization", "code"], name="uniq_manufacturer_org_code")]


class UOM(TimeStamped):
    organization = models.ForeignKey(Organization, on_delete=models.CASCADE, related_name="uoms")
    code = models.CharField(max_length=30)
    name_en = models.CharField(max_length=80)
    name_bn = models.CharField(max_length=80, blank=True)
    symbol = models.CharField(max_length=20, blank=True)
    is_active = models.BooleanField(default=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["organization", "code"], name="uniq_uom_org_code")]


class ItemType(TimeStamped):
    TRACKING = [("BULK", "Bulk"), ("LOT", "Lot"), ("SERIALIZED", "Serialized")]
    organization = models.ForeignKey(Organization, on_delete=models.CASCADE, related_name="item_types")
    category = models.ForeignKey(Category, on_delete=models.PROTECT, related_name="item_types")
    code = models.CharField(max_length=60)
    name_en = models.CharField(max_length=150)
    name_bn = models.CharField(max_length=150, blank=True)
    tracking_mode = models.CharField(max_length=20, choices=TRACKING, default="BULK")
    base_uom = models.ForeignKey(UOM, on_delete=models.PROTECT, related_name="item_types")
    is_active = models.BooleanField(default=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["organization", "code"], name="uniq_itemtype_org_code")]


class Supplier(TimeStamped):
    organization = models.ForeignKey(Organization, on_delete=models.CASCADE, related_name="suppliers")
    code = models.CharField(max_length=60)
    name_en = models.CharField(max_length=180)
    name_bn = models.CharField(max_length=180, blank=True)
    contact_person = models.CharField(max_length=150, blank=True)
    phone = models.CharField(max_length=50, blank=True)
    email = models.EmailField(blank=True)
    address_en = models.TextField(blank=True)
    address_bn = models.TextField(blank=True)
    tax_vat_number = models.CharField(max_length=100, blank=True)
    is_active = models.BooleanField(default=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["organization", "code"], name="uniq_supplier_org_code")]


class Item(TimeStamped):
    organization = models.ForeignKey(Organization, on_delete=models.CASCADE, related_name="items")
    item_type = models.ForeignKey(ItemType, on_delete=models.PROTECT, related_name="items")
    category = models.ForeignKey(Category, on_delete=models.PROTECT, related_name="items")
    sku = models.CharField(max_length=80)
    name_en = models.CharField(max_length=200)
    name_bn = models.CharField(max_length=200, blank=True)
    short_description_en = models.TextField(blank=True)
    short_description_bn = models.TextField(blank=True)
    brand = models.ForeignKey(Brand, on_delete=models.PROTECT, null=True, blank=True, related_name="items")
    manufacturer = models.ForeignKey(Manufacturer, on_delete=models.PROTECT, null=True, blank=True, related_name="items")
    model_number = models.CharField(max_length=100, blank=True)
    part_number = models.CharField(max_length=100, blank=True)
    default_supplier = models.ForeignKey(Supplier, on_delete=models.PROTECT, null=True, blank=True, related_name="default_items")
    is_active = models.BooleanField(default=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["organization", "sku"], name="uniq_item_org_sku")]

    def __str__(self):
        return f"{self.sku} - {self.name_en}"


class UOMConversion(TimeStamped):
    organization = models.ForeignKey(Organization, on_delete=models.CASCADE)
    item = models.ForeignKey(Item, on_delete=models.CASCADE, null=True, blank=True, related_name="uom_conversions")
    from_uom = models.ForeignKey(UOM, on_delete=models.PROTECT, related_name="from_conversions")
    to_uom = models.ForeignKey(UOM, on_delete=models.PROTECT, related_name="to_conversions")
    factor = models.DecimalField(max_digits=18, decimal_places=6, default=1)


class ItemCustomFieldDefinition(TimeStamped):
    DATA_TYPES = [(x, x) for x in ["TEXT", "NUMBER", "DECIMAL", "BOOLEAN", "DATE", "DATETIME", "SELECT"]]
    organization = models.ForeignKey(Organization, on_delete=models.CASCADE, related_name="custom_fields")
    item_type = models.ForeignKey(ItemType, on_delete=models.CASCADE, null=True, blank=True, related_name="custom_fields")
    field_key = models.CharField(max_length=100)
    name_en = models.CharField(max_length=120)
    name_bn = models.CharField(max_length=120, blank=True)
    data_type = models.CharField(max_length=20, choices=DATA_TYPES, default="TEXT")
    is_required = models.BooleanField(default=False)
    display_order = models.PositiveIntegerField(default=0)
    options = models.JSONField(default=list, blank=True)
    is_active = models.BooleanField(default=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["organization", "field_key"], name="uniq_custom_field_key")]


class ItemCustomFieldValue(TimeStamped):
    item = models.ForeignKey(Item, on_delete=models.CASCADE, related_name="custom_values")
    field_definition = models.ForeignKey(ItemCustomFieldDefinition, on_delete=models.CASCADE, related_name="values")
    value_json = models.JSONField(default=dict, blank=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["item", "field_definition"], name="uniq_item_custom_value")]


class InventoryStatus(TimeStamped):
    organization = models.ForeignKey(Organization, on_delete=models.CASCADE, related_name="inventory_statuses")
    code = models.CharField(max_length=40)
    name_en = models.CharField(max_length=100)
    name_bn = models.CharField(max_length=100, blank=True)
    is_available_for_issue = models.BooleanField(default=False)
    is_counted_as_stock = models.BooleanField(default=True)
    is_active = models.BooleanField(default=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["organization", "code"], name="uniq_inventory_status_org_code")]


class InventoryLot(TimeStamped):
    organization = models.ForeignKey(Organization, on_delete=models.CASCADE, related_name="lots")
    item = models.ForeignKey(Item, on_delete=models.PROTECT, related_name="lots")
    lot_number = models.CharField(max_length=120)
    batch_number = models.CharField(max_length=120, blank=True)
    supplier = models.ForeignKey(Supplier, on_delete=models.PROTECT, null=True, blank=True)
    purchase_date = models.DateField(null=True, blank=True)
    manufacturing_date = models.DateField(null=True, blank=True)
    expiry_date = models.DateField(null=True, blank=True)
    unit_cost = models.DecimalField(max_digits=19, decimal_places=4, default=0)
    currency_code = models.CharField(max_length=10, default="BDT")

    class Meta:
        constraints = [models.UniqueConstraint(fields=["organization", "item", "lot_number"], name="uniq_lot_item")]


class InventoryUnit(TimeStamped):
    STATUS = [(x, x) for x in ["AVAILABLE", "RESERVED", "IN_TRANSIT", "DAMAGED", "QUARANTINED", "LOST", "EXPIRED", "RETURNED", "DISPOSED"]]
    organization = models.ForeignKey(Organization, on_delete=models.CASCADE, related_name="inventory_units")
    warehouse = models.ForeignKey(Warehouse, on_delete=models.PROTECT, null=True, blank=True, related_name="inventory_units")
    item = models.ForeignKey(Item, on_delete=models.PROTECT, related_name="inventory_units")
    lot = models.ForeignKey(InventoryLot, on_delete=models.PROTECT, null=True, blank=True, related_name="units")
    parent = models.ForeignKey("self", on_delete=models.PROTECT, null=True, blank=True, related_name="children")
    oid = models.CharField(max_length=120, unique=True)
    serial_number = models.CharField(max_length=120, blank=True)
    quantity = models.DecimalField(max_digits=18, decimal_places=6, default=1)
    status = models.CharField(max_length=30, choices=STATUS, default="AVAILABLE")
    condition = models.CharField(max_length=30, default="GOOD")
    current_location = models.ForeignKey(Location, on_delete=models.PROTECT, null=True, blank=True, related_name="inventory_units")
    last_detected_location = models.ForeignKey(Location, on_delete=models.PROTECT, null=True, blank=True, related_name="detected_inventory_units")
    last_detected_at = models.DateTimeField(null=True, blank=True)
    last_detection_source = models.CharField(max_length=30, blank=True)
    detection_confidence = models.DecimalField(max_digits=6, decimal_places=3, null=True, blank=True)
    unit_price = models.DecimalField(max_digits=19, decimal_places=4, default=0)
    manufacturing_date = models.DateField(null=True, blank=True)
    expiry_date = models.DateField(null=True, blank=True)
    note_1 = models.TextField(blank=True)
    note_2 = models.TextField(blank=True)
    note_3 = models.TextField(blank=True)


class InventoryIdentifier(TimeStamped):
    TYPE_CHOICES = [(x, x) for x in ["BARCODE", "QR", "RFID", "BLUETOOTH", "OTHER"]]
    organization = models.ForeignKey(Organization, on_delete=models.CASCADE, related_name="identifiers")
    inventory_unit = models.ForeignKey(InventoryUnit, on_delete=models.CASCADE, null=True, blank=True, related_name="identifiers")
    item = models.ForeignKey(Item, on_delete=models.CASCADE, null=True, blank=True, related_name="identifiers")
    identifier_type = models.CharField(max_length=20, choices=TYPE_CHOICES)
    identifier_value = models.CharField(max_length=200)
    is_system_generated = models.BooleanField(default=False)
    is_primary = models.BooleanField(default=False)
    is_active = models.BooleanField(default=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["organization", "identifier_type", "identifier_value"], name="uniq_identifier_org_type_value")]


class InventoryTransaction(TimeStamped):
    TYPES = [(x, x) for x in ["OPENING", "RECEIPT", "ISSUE", "TRANSFER_DISPATCH", "TRANSFER_RECEIVE", "RETURN", "ADJUSTMENT", "AUDIT_ADJUSTMENT"]]
    STATUSES = [(x, x) for x in ["DRAFT", "PENDING_APPROVAL", "POSTED", "CANCELLED"]]
    organization = models.ForeignKey(Organization, on_delete=models.PROTECT, related_name="inventory_transactions")
    number = models.CharField(max_length=80, unique=True)
    transaction_type = models.CharField(max_length=30, choices=TYPES)
    warehouse = models.ForeignKey(Warehouse, on_delete=models.PROTECT, related_name="inventory_transactions")
    performed_by = models.ForeignKey(User, on_delete=models.PROTECT, related_name="inventory_transactions")
    status = models.CharField(max_length=30, choices=STATUSES, default="POSTED")
    reference_type = models.CharField(max_length=80, blank=True)
    reference_id = models.CharField(max_length=120, blank=True)
    idempotency_key = models.CharField(max_length=120, blank=True, null=True, db_index=True)
    party = models.ForeignKey("Party", on_delete=models.PROTECT, null=True, blank=True, related_name="inventory_transactions")

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=['organization', 'idempotency_key'],
                                    name='uniq_tx_idempotency',
                                    condition=models.Q(idempotency_key__gt='')),
        ]
    note_en = models.TextField(blank=True)
    note_bn = models.TextField(blank=True)
    posted_at = models.DateTimeField(null=True, blank=True)


class InventoryTransactionLine(TimeStamped):
    transaction = models.ForeignKey(InventoryTransaction, on_delete=models.PROTECT, related_name="lines")
    item = models.ForeignKey(Item, on_delete=models.PROTECT)
    lot = models.ForeignKey(InventoryLot, on_delete=models.PROTECT, null=True, blank=True)
    inventory_unit = models.ForeignKey(InventoryUnit, on_delete=models.PROTECT, null=True, blank=True)
    location = models.ForeignKey(Location, on_delete=models.PROTECT, null=True, blank=True)
    quantity = models.DecimalField(max_digits=18, decimal_places=6)
    base_quantity = models.DecimalField(max_digits=18, decimal_places=6)
    unit_cost = models.DecimalField(max_digits=19, decimal_places=4, default=0)
    total_cost = models.DecimalField(max_digits=19, decimal_places=4, default=0)
    notes = models.TextField(blank=True)


class InventoryMovement(TimeStamped):
    transaction = models.ForeignKey(InventoryTransaction, on_delete=models.PROTECT, related_name="movements")
    item = models.ForeignKey(Item, on_delete=models.PROTECT)
    lot = models.ForeignKey(InventoryLot, on_delete=models.PROTECT, null=True, blank=True)
    inventory_unit = models.ForeignKey(InventoryUnit, on_delete=models.PROTECT, null=True, blank=True)
    warehouse = models.ForeignKey(Warehouse, on_delete=models.PROTECT)
    location = models.ForeignKey(Location, on_delete=models.PROTECT, null=True, blank=True)
    movement_type = models.CharField(max_length=40)
    quantity = models.DecimalField(max_digits=18, decimal_places=6)
    unit_cost = models.DecimalField(max_digits=19, decimal_places=4, default=0)
    total_value = models.DecimalField(max_digits=19, decimal_places=4, default=0)
    occurred_at = models.DateTimeField(auto_now_add=True)


class InventoryBalance(TimeStamped):
    organization = models.ForeignKey(Organization, on_delete=models.CASCADE, related_name="inventory_balances")
    warehouse = models.ForeignKey(Warehouse, on_delete=models.PROTECT, related_name="balances")
    location = models.ForeignKey(Location, on_delete=models.PROTECT, null=True, blank=True, related_name="balances")
    item = models.ForeignKey(Item, on_delete=models.PROTECT, related_name="balances")
    lot = models.ForeignKey(InventoryLot, on_delete=models.PROTECT, null=True, blank=True, related_name="balances")
    inventory_status = models.CharField(max_length=30, default="AVAILABLE")
    quantity = models.DecimalField(max_digits=18, decimal_places=6, default=0)
    reserved_quantity = models.DecimalField(max_digits=18, decimal_places=6, default=0)
    available_quantity = models.DecimalField(max_digits=18, decimal_places=6, default=0)
    unit_cost = models.DecimalField(max_digits=19, decimal_places=4, default=0)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["warehouse", "location", "item", "lot", "inventory_status"], name="uniq_balance_warehouse_location_item_lot_status")]


class Party(TimeStamped):
    TYPES = [(x, x) for x in ["USER", "EMPLOYEE", "DEPARTMENT", "OFFICE", "EXTERNAL_PERSON", "CONTRACTOR", "ORGANIZATION", "OTHER"]]
    organization = models.ForeignKey(Organization, on_delete=models.PROTECT, related_name="parties")
    party_type = models.CharField(max_length=30, choices=TYPES)
    name_en = models.CharField(max_length=180)
    name_bn = models.CharField(max_length=180, blank=True)
    linked_user = models.ForeignKey(User, on_delete=models.PROTECT, null=True, blank=True, related_name="party_links")
    organization_name = models.CharField(max_length=180, blank=True)
    phone = models.CharField(max_length=50, blank=True)
    email = models.EmailField(blank=True)
    external_reference = models.CharField(max_length=120, blank=True)
    is_active = models.BooleanField(default=True)


class InventoryReservation(TimeStamped):
    STATUS = [(x, x) for x in ["ACTIVE", "PARTIALLY_CONSUMED", "CONSUMED", "RELEASED", "CANCELLED"]]
    requisition_line = models.ForeignKey("RequisitionLine", on_delete=models.PROTECT, related_name="reservations")
    warehouse = models.ForeignKey(Warehouse, on_delete=models.PROTECT)
    location = models.ForeignKey(Location, on_delete=models.PROTECT, null=True, blank=True)
    item = models.ForeignKey(Item, on_delete=models.PROTECT)
    lot = models.ForeignKey(InventoryLot, on_delete=models.PROTECT, null=True, blank=True)
    inventory_unit = models.ForeignKey(InventoryUnit, on_delete=models.PROTECT, null=True, blank=True)
    quantity = models.DecimalField(max_digits=18, decimal_places=6)
    status = models.CharField(max_length=30, choices=STATUS, default="ACTIVE")
    reserved_at = models.DateTimeField(auto_now_add=True)
    released_at = models.DateTimeField(null=True, blank=True)


class ItemWarehousePolicy(TimeStamped):
    organization = models.ForeignKey(Organization, on_delete=models.CASCADE)
    item = models.ForeignKey(Item, on_delete=models.CASCADE)
    warehouse = models.ForeignKey(Warehouse, on_delete=models.CASCADE)
    reorder_point = models.DecimalField(max_digits=18, decimal_places=6, default=0)
    maximum_stock = models.DecimalField(max_digits=18, decimal_places=6, null=True, blank=True)
    reorder_quantity = models.DecimalField(max_digits=18, decimal_places=6, null=True, blank=True)
    safety_stock = models.DecimalField(max_digits=18, decimal_places=6, null=True, blank=True)
    reorder_basis = models.CharField(max_length=20, default="AVAILABLE")

    class Meta:
        constraints = [models.UniqueConstraint(fields=["item", "warehouse"], name="uniq_item_warehouse_policy")]


class ReorderEvent(TimeStamped):
    organization = models.ForeignKey(Organization, on_delete=models.CASCADE)
    item = models.ForeignKey(Item, on_delete=models.PROTECT)
    warehouse = models.ForeignKey(Warehouse, on_delete=models.PROTECT)
    quantity_at_trigger = models.DecimalField(max_digits=18, decimal_places=6)
    reorder_point = models.DecimalField(max_digits=18, decimal_places=6)
    triggered_at = models.DateTimeField(auto_now_add=True)
    status = models.CharField(max_length=30, default="OPEN")


class Requisition(TimeStamped):
    STATUS = [(x, x) for x in ["DRAFT", "SUBMITTED", "PENDING_APPROVAL", "APPROVED", "PARTIALLY_ISSUED", "COMPLETED", "REJECTED", "CANCELLED", "EXPIRED"]]
    organization = models.ForeignKey(Organization, on_delete=models.PROTECT, related_name="requisitions")
    number = models.CharField(max_length=80, unique=True)
    warehouse = models.ForeignKey(Warehouse, on_delete=models.PROTECT, related_name="requisitions")
    requester = models.ForeignKey(User, on_delete=models.PROTECT, related_name="requisitions")
    purpose = models.TextField(blank=True)
    required_date = models.DateField(null=True, blank=True)
    status = models.CharField(max_length=30, choices=STATUS, default="SUBMITTED")


class RequisitionLine(TimeStamped):
    requisition = models.ForeignKey(Requisition, on_delete=models.PROTECT, related_name="lines")
    item = models.ForeignKey(Item, on_delete=models.PROTECT)
    requested_quantity = models.DecimalField(max_digits=18, decimal_places=6)
    approved_quantity = models.DecimalField(max_digits=18, decimal_places=6, default=0)
    issued_quantity = models.DecimalField(max_digits=18, decimal_places=6, default=0)


class ApprovalWorkflow(TimeStamped):
    operation_type = models.CharField(max_length=50)
    organization = models.ForeignKey(Organization, on_delete=models.CASCADE, related_name="approval_workflows")
    warehouse = models.ForeignKey(Warehouse, on_delete=models.CASCADE, null=True, blank=True, related_name="approval_workflows")
    name_en = models.CharField(max_length=150)
    name_bn = models.CharField(max_length=150, blank=True)
    self_approval_allowed = models.BooleanField(default=False)
    is_active = models.BooleanField(default=True)


class ApprovalWorkflowStep(TimeStamped):
    MODES = [(x, x) for x in ["ANY_ONE", "ALL_REQUIRED", "MINIMUM_N_OF_M"]]
    workflow = models.ForeignKey(ApprovalWorkflow, on_delete=models.CASCADE, related_name="steps")
    step_order = models.PositiveIntegerField()
    approval_mode = models.CharField(max_length=30, choices=MODES, default="ANY_ONE")
    minimum_approvals = models.PositiveIntegerField(default=1)
    timeout_hours = models.PositiveIntegerField(null=True, blank=True)


class ApprovalStepRole(TimeStamped):
    step = models.ForeignKey(ApprovalWorkflowStep, on_delete=models.CASCADE, related_name="role_targets")
    role = models.ForeignKey(Role, on_delete=models.CASCADE)


class ApprovalStepUser(TimeStamped):
    step = models.ForeignKey(ApprovalWorkflowStep, on_delete=models.CASCADE, related_name="user_targets")
    user = models.ForeignKey(User, on_delete=models.CASCADE)


class ApprovalInstance(TimeStamped):
    STATUS = [(x, x) for x in ["PENDING", "APPROVED", "REJECTED", "RETURNED", "CANCELLED"]]
    workflow = models.ForeignKey(ApprovalWorkflow, on_delete=models.PROTECT)
    object_type = models.CharField(max_length=80)
    object_id = models.CharField(max_length=120)
    current_step = models.PositiveIntegerField(default=1)
    status = models.CharField(max_length=20, choices=STATUS, default="PENDING")
    started_at = models.DateTimeField(auto_now_add=True)
    completed_at = models.DateTimeField(null=True, blank=True)


class ApprovalAction(TimeStamped):
    approval_instance = models.ForeignKey(ApprovalInstance, on_delete=models.PROTECT, related_name="actions", null=True, blank=True)
    requisition = models.ForeignKey(Requisition, on_delete=models.PROTECT, related_name="approval_actions", null=True, blank=True)
    actor = models.ForeignKey(User, on_delete=models.PROTECT)
    level = models.PositiveIntegerField(default=1)
    action = models.CharField(max_length=30)
    comment = models.TextField(blank=True)


class StockTransfer(TimeStamped):
    STATUS = [(x, x) for x in ["DRAFT", "PENDING_APPROVAL", "APPROVED", "DISPATCHED", "IN_TRANSIT", "PARTIALLY_RECEIVED", "RECEIVED", "CANCELLED"]]
    organization = models.ForeignKey(Organization, on_delete=models.PROTECT)
    number = models.CharField(max_length=80, unique=True)
    source_warehouse = models.ForeignKey(Warehouse, on_delete=models.PROTECT, related_name="outgoing_transfers")
    destination_warehouse = models.ForeignKey(Warehouse, on_delete=models.PROTECT, related_name="incoming_transfers")
    requested_by = models.ForeignKey(User, on_delete=models.PROTECT)
    status = models.CharField(max_length=30, choices=STATUS, default="PENDING_APPROVAL")
    note = models.TextField(blank=True)
    dispatched_at = models.DateTimeField(null=True, blank=True)
    received_at = models.DateTimeField(null=True, blank=True)


class StockTransferLine(TimeStamped):
    transfer = models.ForeignKey(StockTransfer, on_delete=models.PROTECT, related_name="lines")
    item = models.ForeignKey(Item, on_delete=models.PROTECT)
    lot = models.ForeignKey(InventoryLot, on_delete=models.PROTECT, null=True, blank=True)
    quantity = models.DecimalField(max_digits=18, decimal_places=6)
    shipped_quantity = models.DecimalField(max_digits=18, decimal_places=6, default=0)
    received_quantity = models.DecimalField(max_digits=18, decimal_places=6, default=0)


class InventoryInTransit(TimeStamped):
    transfer = models.ForeignKey(StockTransfer, on_delete=models.PROTECT, related_name="in_transit_items")
    transfer_line = models.ForeignKey(StockTransferLine, on_delete=models.PROTECT)
    item = models.ForeignKey(Item, on_delete=models.PROTECT)
    lot = models.ForeignKey(InventoryLot, on_delete=models.PROTECT, null=True, blank=True)
    inventory_unit = models.ForeignKey(InventoryUnit, on_delete=models.PROTECT, null=True, blank=True)
    quantity = models.DecimalField(max_digits=18, decimal_places=6)
    status = models.CharField(max_length=30, default="IN_TRANSIT")
    dispatched_at = models.DateTimeField(auto_now_add=True)
    received_at = models.DateTimeField(null=True, blank=True)


class StockReturn(TimeStamped):
    organization = models.ForeignKey(Organization, on_delete=models.PROTECT)
    number = models.CharField(max_length=80, unique=True)
    warehouse = models.ForeignKey(Warehouse, on_delete=models.PROTECT)
    original_issue = models.ForeignKey(InventoryTransaction, on_delete=models.PROTECT, related_name="returns")
    returned_by = models.ForeignKey(User, on_delete=models.PROTECT, related_name="stock_returns")
    received_by = models.ForeignKey(User, on_delete=models.PROTECT, related_name="received_stock_returns")
    reason = models.TextField(blank=True)
    status = models.CharField(max_length=30, default="POSTED")


class StockAudit(TimeStamped):
    STATUS = [(x, x) for x in ["DRAFT", "ASSIGNED", "IN_PROGRESS", "SUBMITTED", "UNDER_REVIEW", "APPROVED", "REJECTED", "CANCELLED"]]
    organization = models.ForeignKey(Organization, on_delete=models.PROTECT)
    number = models.CharField(max_length=80, unique=True)
    warehouse = models.ForeignKey(Warehouse, on_delete=models.PROTECT, related_name="stock_audits")
    location = models.ForeignKey(Location, on_delete=models.PROTECT, null=True, blank=True, related_name="stock_audits")
    initiated_by = models.ForeignKey(User, on_delete=models.PROTECT, related_name="initiated_audits")
    status = models.CharField(max_length=30, choices=STATUS, default="DRAFT")
    scheduled_at = models.DateTimeField(null=True, blank=True)
    started_at = models.DateTimeField(null=True, blank=True)
    submitted_at = models.DateTimeField(null=True, blank=True)
    approved_at = models.DateTimeField(null=True, blank=True)


class StockAuditAssignment(TimeStamped):
    audit = models.ForeignKey(StockAudit, on_delete=models.CASCADE, related_name="assignments")
    user = models.ForeignKey(User, on_delete=models.PROTECT)
    assigned_by = models.ForeignKey(User, on_delete=models.PROTECT, related_name="audit_assignments_made")
    status = models.CharField(max_length=30, default="ASSIGNED")
    completed_at = models.DateTimeField(null=True, blank=True)


class StockAuditLine(TimeStamped):
    audit = models.ForeignKey(StockAudit, on_delete=models.PROTECT, related_name="lines")
    item = models.ForeignKey(Item, on_delete=models.PROTECT)
    lot = models.ForeignKey(InventoryLot, on_delete=models.PROTECT, null=True, blank=True)
    location = models.ForeignKey(Location, on_delete=models.PROTECT, null=True, blank=True)
    expected_quantity = models.DecimalField(max_digits=18, decimal_places=6)
    counted_quantity = models.DecimalField(max_digits=18, decimal_places=6, default=0)
    variance_quantity = models.DecimalField(max_digits=18, decimal_places=6, default=0)
    condition_status = models.CharField(max_length=30, blank=True)
    remarks = models.TextField(blank=True)


class PutawayRule(TimeStamped):
    organization = models.ForeignKey(Organization, on_delete=models.CASCADE, related_name="putaway_rules")
    warehouse = models.ForeignKey(Warehouse, on_delete=models.CASCADE)
    name_en = models.CharField(max_length=150)
    name_bn = models.CharField(max_length=150, blank=True)
    priority = models.PositiveIntegerField(default=100)
    conditions = models.JSONField(default=dict, blank=True)
    target_location = models.ForeignKey(Location, on_delete=models.PROTECT)
    capacity_check_enabled = models.BooleanField(default=True)
    is_active = models.BooleanField(default=True)


class PutawayDecision(TimeStamped):
    organization = models.ForeignKey(Organization, on_delete=models.PROTECT)
    item = models.ForeignKey(Item, on_delete=models.PROTECT)
    inventory_unit = models.ForeignKey(InventoryUnit, on_delete=models.PROTECT, null=True, blank=True)
    suggested_location = models.ForeignKey(Location, on_delete=models.PROTECT, related_name="putaway_suggestions")
    actual_location = models.ForeignKey(Location, on_delete=models.PROTECT, related_name="putaway_actuals")
    rule = models.ForeignKey(PutawayRule, on_delete=models.PROTECT, null=True, blank=True)
    override_reason = models.TextField(blank=True)
    decided_by = models.ForeignKey(User, on_delete=models.PROTECT)
    decided_at = models.DateTimeField(auto_now_add=True)


class Attachment(TimeStamped):
    organization = models.ForeignKey(Organization, on_delete=models.PROTECT)
    file = models.FileField(upload_to="attachments/")
    original_name = models.CharField(max_length=255)
    mime_type = models.CharField(max_length=120, blank=True)
    size = models.BigIntegerField(default=0)
    checksum = models.CharField(max_length=128, blank=True)
    uploaded_by = models.ForeignKey(User, on_delete=models.PROTECT)
    entity_type = models.CharField(max_length=80, blank=True)
    entity_id = models.CharField(max_length=120, blank=True)


class AuditLog(TimeStamped):
    organization = models.ForeignKey(Organization, on_delete=models.PROTECT, null=True, blank=True)
    actor = models.ForeignKey(User, on_delete=models.PROTECT, null=True, blank=True)
    action = models.CharField(max_length=120)
    entity_type = models.CharField(max_length=120)
    entity_id = models.CharField(max_length=120, blank=True)
    before_json = models.JSONField(null=True, blank=True)
    after_json = models.JSONField(null=True, blank=True)
    ip_address = models.GenericIPAddressField(null=True, blank=True)
    user_agent = models.TextField(blank=True)
    request_id = models.CharField(max_length=120, blank=True)
    occurred_at = models.DateTimeField(auto_now_add=True)


class NotificationRule(TimeStamped):
    organization = models.ForeignKey(Organization, on_delete=models.CASCADE, related_name="notification_rules")
    event_code = models.CharField(max_length=120)
    warehouse = models.ForeignKey(Warehouse, on_delete=models.CASCADE, null=True, blank=True)
    is_enabled = models.BooleanField(default=True)
    channels = models.JSONField(default=list, blank=True)


class NotificationRuleRole(TimeStamped):
    rule = models.ForeignKey(NotificationRule, on_delete=models.CASCADE, related_name="role_recipients")
    role = models.ForeignKey(Role, on_delete=models.CASCADE)


class NotificationRuleUser(TimeStamped):
    rule = models.ForeignKey(NotificationRule, on_delete=models.CASCADE, related_name="user_recipients")
    user = models.ForeignKey(User, on_delete=models.CASCADE)


class NotificationRuleEmail(TimeStamped):
    rule = models.ForeignKey(NotificationRule, on_delete=models.CASCADE, related_name="email_recipients")
    email = models.EmailField()
    display_name = models.CharField(max_length=150, blank=True)


class Notification(TimeStamped):
    organization = models.ForeignKey(Organization, on_delete=models.CASCADE, related_name="notifications")
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="notifications")
    event_code = models.CharField(max_length=120)
    title_en = models.CharField(max_length=250)
    title_bn = models.CharField(max_length=250, blank=True)
    message_en = models.TextField()
    message_bn = models.TextField(blank=True)
    entity_type = models.CharField(max_length=80, blank=True)
    entity_id = models.CharField(max_length=120, blank=True)
    is_read = models.BooleanField(default=False)
    read_at = models.DateTimeField(null=True, blank=True)


class NotificationDelivery(TimeStamped):
    notification = models.ForeignKey(Notification, on_delete=models.CASCADE, related_name="deliveries")
    channel = models.CharField(max_length=30)
    destination = models.CharField(max_length=255)
    status = models.CharField(max_length=30, default="PENDING")
    attempt_count = models.PositiveIntegerField(default=0)
    sent_at = models.DateTimeField(null=True, blank=True)
    error_message = models.TextField(blank=True)


class EmailConfiguration(TimeStamped):
    organization = models.OneToOneField(Organization, on_delete=models.CASCADE, related_name="email_configuration")
    smtp_host = models.CharField(max_length=255, blank=True)
    smtp_port = models.PositiveIntegerField(default=587)
    security_mode = models.CharField(max_length=20, default="TLS")
    username = models.CharField(max_length=255, blank=True)
    encrypted_password = models.TextField(blank=True)
    from_email = models.EmailField(blank=True)
    from_name = models.CharField(max_length=180, blank=True)
    reply_to = models.EmailField(blank=True)
    timeout_seconds = models.PositiveIntegerField(default=15)
    is_enabled = models.BooleanField(default=False)


class NotificationTemplate(TimeStamped):
    organization = models.ForeignKey(Organization, on_delete=models.CASCADE)
    event_code = models.CharField(max_length=120)
    subject_en = models.CharField(max_length=255)
    subject_bn = models.CharField(max_length=255, blank=True)
    body_en = models.TextField()
    body_bn = models.TextField(blank=True)
    is_active = models.BooleanField(default=True)


class LoginSession(TimeStamped):
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="auth_sessions")
    session_key = models.CharField(max_length=80, unique=True)
    login_at = models.DateTimeField(auto_now_add=True)
    last_activity_at = models.DateTimeField(auto_now=True)
    logout_at = models.DateTimeField(null=True, blank=True)
    expires_at = models.DateTimeField(null=True, blank=True)
    ip_address = models.GenericIPAddressField(null=True, blank=True)
    user_agent = models.TextField(blank=True)
    browser = models.CharField(max_length=100, blank=True)
    operating_system = models.CharField(max_length=120, blank=True)
    device_type = models.CharField(max_length=50, blank=True)
    country = models.CharField(max_length=100, blank=True)
    region = models.CharField(max_length=100, blank=True)
    city = models.CharField(max_length=100, blank=True)
    location_source = models.CharField(max_length=80, blank=True)
    status = models.CharField(max_length=30, default="ACTIVE")
    forced_logout = models.BooleanField(default=False)
    forced_logout_at = models.DateTimeField(null=True, blank=True)


class PasswordResetToken(TimeStamped):
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="password_reset_tokens")
    token_hash = models.CharField(max_length=128)
    expires_at = models.DateTimeField()
    used_at = models.DateTimeField(null=True, blank=True)
    requested_ip = models.GenericIPAddressField(null=True, blank=True)


class SystemSetting(TimeStamped):
    organization = models.ForeignKey(Organization, on_delete=models.CASCADE, null=True, blank=True, related_name="settings")
    key = models.CharField(max_length=150)
    value_json = models.JSONField(default=dict, blank=True)
    is_sensitive = models.BooleanField(default=False)
    scope_type = models.CharField(max_length=30, default="ORGANIZATION")
    warehouse = models.ForeignKey(Warehouse, on_delete=models.CASCADE, null=True, blank=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["organization", "key", "warehouse"], name="uniq_setting_org_key_warehouse")]


class ReportDefinition(TimeStamped):
    organization = models.ForeignKey(Organization, on_delete=models.CASCADE, related_name="reports")
    code = models.CharField(max_length=80)
    name_en = models.CharField(max_length=180)
    name_bn = models.CharField(max_length=180, blank=True)
    description_en = models.TextField(blank=True)
    description_bn = models.TextField(blank=True)
    report_type = models.CharField(max_length=50)
    query_definition = models.JSONField(default=dict, blank=True)
    is_active = models.BooleanField(default=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["organization", "code"], name="uniq_report_org_code")]


class ReportColumn(TimeStamped):
    report_definition = models.ForeignKey(ReportDefinition, on_delete=models.CASCADE, related_name="columns")
    column_key = models.CharField(max_length=100)
    label_en = models.CharField(max_length=150)
    label_bn = models.CharField(max_length=150, blank=True)
    data_type = models.CharField(max_length=30, default="TEXT")
    is_default = models.BooleanField(default=True)
    display_order = models.PositiveIntegerField(default=0)


class ReportRoleAccess(TimeStamped):
    report_definition = models.ForeignKey(ReportDefinition, on_delete=models.CASCADE, related_name="role_access")
    role = models.ForeignKey(Role, on_delete=models.CASCADE)
    can_view = models.BooleanField(default=True)
    can_export_pdf = models.BooleanField(default=True)
    can_export_xlsx = models.BooleanField(default=True)
    can_export_csv = models.BooleanField(default=True)


class SavedReport(TimeStamped):
    organization = models.ForeignKey(Organization, on_delete=models.CASCADE)
    user = models.ForeignKey(User, on_delete=models.CASCADE)
    report_definition = models.ForeignKey(ReportDefinition, on_delete=models.CASCADE)
    name = models.CharField(max_length=180)
    filters_json = models.JSONField(default=dict, blank=True)
    columns_json = models.JSONField(default=list, blank=True)
    is_shared = models.BooleanField(default=False)


class ReportExecution(TimeStamped):
    organization = models.ForeignKey(Organization, on_delete=models.CASCADE)
    report_definition = models.ForeignKey(ReportDefinition, on_delete=models.PROTECT, null=True, blank=True)
    requested_by = models.ForeignKey(User, on_delete=models.PROTECT)
    filters_json = models.JSONField(default=dict, blank=True)
    columns_json = models.JSONField(default=list, blank=True)
    warehouse_scope_json = models.JSONField(default=list, blank=True)
    format = models.CharField(max_length=20)
    status = models.CharField(max_length=30, default="QUEUED")
    started_at = models.DateTimeField(null=True, blank=True)
    completed_at = models.DateTimeField(null=True, blank=True)
    error_message = models.TextField(blank=True)
    file_attachment = models.ForeignKey(Attachment, on_delete=models.PROTECT, null=True, blank=True)


class InventoryMonthlySnapshot(TimeStamped):
    organization = models.ForeignKey(Organization, on_delete=models.CASCADE, related_name="monthly_snapshots")
    snapshot_month = models.DateField()
    generated_at = models.DateTimeField(auto_now_add=True)
    status = models.CharField(max_length=30, default="FINAL")
    checksum = models.CharField(max_length=128, blank=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["organization", "snapshot_month"], name="uniq_monthly_snapshot")]


class InventoryMonthlySnapshotLine(TimeStamped):
    snapshot = models.ForeignKey(InventoryMonthlySnapshot, on_delete=models.PROTECT, related_name="lines")
    warehouse = models.ForeignKey(Warehouse, on_delete=models.PROTECT)
    location = models.ForeignKey(Location, on_delete=models.PROTECT, null=True, blank=True)
    item = models.ForeignKey(Item, on_delete=models.PROTECT)
    lot = models.ForeignKey(InventoryLot, on_delete=models.PROTECT, null=True, blank=True)
    inventory_status = models.CharField(max_length=30, default="AVAILABLE")
    quantity = models.DecimalField(max_digits=18, decimal_places=6)
    reserved_quantity = models.DecimalField(max_digits=18, decimal_places=6)
    available_quantity = models.DecimalField(max_digits=18, decimal_places=6)
    unit_cost = models.DecimalField(max_digits=19, decimal_places=4)
    total_value = models.DecimalField(max_digits=19, decimal_places=4)


class HardwareDevice(TimeStamped):
    TYPES = [(x, x) for x in [
        "BARCODE_SCANNER", "RFID_READER", "BLE_GATEWAY", "CAMERA", "OTHER",
        "SMART_SHELF", "IOT_SENSOR", "BARCODE_PRINTER", "MOBILE_TERMINAL",
        "FIXED_RFID_PORTAL", "HANDHELD_RFID_READER", "BLE_TAG",
    ]]
    organization = models.ForeignKey(Organization, on_delete=models.CASCADE, related_name="hardware_devices")
    name = models.CharField(max_length=150)
    device_type = models.CharField(max_length=30, choices=TYPES)
    manufacturer = models.CharField(max_length=150, blank=True)
    model = models.CharField(max_length=150, blank=True)
    serial_number = models.CharField(max_length=150, blank=True)
    device_identifier = models.CharField(max_length=180, blank=True)
    warehouse = models.ForeignKey(Warehouse, on_delete=models.PROTECT, null=True, blank=True)
    location = models.ForeignKey(Location, on_delete=models.PROTECT, null=True, blank=True)
    connection_type = models.CharField(max_length=50, blank=True)
    configuration = models.JSONField(default=dict, blank=True)
    status = models.CharField(max_length=30, default="ACTIVE")
    last_seen_at = models.DateTimeField(null=True, blank=True)

    @property
    def is_healthy(self):
        from django.utils import timezone
        if not self.last_seen_at:
            return False
        return (timezone.now() - self.last_seen_at).total_seconds() < 300


class HardwareEvent(TimeStamped):
    organization = models.ForeignKey(Organization, on_delete=models.CASCADE, related_name="hardware_events")
    device = models.ForeignKey(HardwareDevice, on_delete=models.PROTECT, related_name="events")
    event_type = models.CharField(max_length=80)
    identifier_type = models.CharField(max_length=30, blank=True)
    identifier_value = models.CharField(max_length=200, blank=True)
    warehouse = models.ForeignKey(Warehouse, on_delete=models.PROTECT, null=True, blank=True)
    location = models.ForeignKey(Location, on_delete=models.PROTECT, null=True, blank=True)
    event_time = models.DateTimeField()
    received_at = models.DateTimeField(auto_now_add=True)
    signal_strength = models.DecimalField(max_digits=8, decimal_places=3, null=True, blank=True)
    confidence_score = models.DecimalField(max_digits=6, decimal_places=3, null=True, blank=True)
    payload_json = models.JSONField(default=dict, blank=True)
    processing_status = models.CharField(max_length=30, default="RECEIVED")
    processed_at = models.DateTimeField(null=True, blank=True)


class DeviceHealth(TimeStamped):
    STATUS_CHOICES = [("HEALTHY", "Healthy"), ("WARNING", "Warning"), ("OFFLINE", "Offline"), ("ERROR", "Error")]
    organization = models.ForeignKey(Organization, on_delete=models.CASCADE, related_name="device_healths")
    device = models.ForeignKey(HardwareDevice, on_delete=models.CASCADE, related_name="health_records")
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default="HEALTHY")
    last_check_at = models.DateTimeField(null=True, blank=True)
    battery_level = models.DecimalField(max_digits=5, decimal_places=2, null=True, blank=True)
    signal_strength = models.DecimalField(max_digits=8, decimal_places=3, null=True, blank=True)
    message = models.CharField(max_length=500, blank=True)
    details_json = models.JSONField(default=dict, blank=True)


class IntegrationSystem(TimeStamped):
    organization = models.ForeignKey(Organization, on_delete=models.CASCADE, related_name="integration_systems")
    name = models.CharField(max_length=150)
    code = models.CharField(max_length=80)
    base_url = models.URLField(blank=True)
    authentication_type = models.CharField(max_length=40, default="NONE")
    encrypted_credentials = models.TextField(blank=True)
    is_enabled = models.BooleanField(default=False)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["organization", "code"], name="uniq_integration_code")]


class ExternalItemMapping(TimeStamped):
    integration_system = models.ForeignKey(IntegrationSystem, on_delete=models.CASCADE, related_name="item_mappings")
    external_item_id = models.CharField(max_length=180)
    item = models.ForeignKey(Item, on_delete=models.CASCADE, related_name="external_mappings")
    external_item_code = models.CharField(max_length=180, blank=True)
    last_synced_at = models.DateTimeField(null=True, blank=True)


class ImportJob(TimeStamped):
    organization = models.ForeignKey(Organization, on_delete=models.CASCADE, related_name="import_jobs")
    integration_system = models.ForeignKey(IntegrationSystem, on_delete=models.SET_NULL, null=True, blank=True)
    import_type = models.CharField(max_length=50)
    status = models.CharField(max_length=30, default="QUEUED")
    started_at = models.DateTimeField(null=True, blank=True)
    completed_at = models.DateTimeField(null=True, blank=True)
    total_records = models.PositiveIntegerField(default=0)
    success_records = models.PositiveIntegerField(default=0)
    failed_records = models.PositiveIntegerField(default=0)
    error_summary = models.JSONField(default=list, blank=True)
    file_attachment = models.ForeignKey(Attachment, on_delete=models.SET_NULL, null=True, blank=True, related_name="import_jobs")

    class Meta:
        constraints = [models.CheckConstraint(check=~models.Q(import_type=''), name='import_job_type_nonempty')]


class OneTimePassword(TimeStamped):
    PURPOSE_CHOICES = [(x, x) for x in ['LOGIN', 'PASSWORD_RESET', 'TWO_FACTOR']]
    CHANNEL_CHOICES = [(x, x) for x in ['EMAIL', 'SMS']]
    organization = models.ForeignKey(Organization, on_delete=models.CASCADE, related_name="otps")
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="otps")
    code_hash = models.CharField(max_length=128)
    purpose = models.CharField(max_length=30, choices=PURPOSE_CHOICES)
    channel = models.CharField(max_length=20, choices=CHANNEL_CHOICES)
    expires_at = models.DateTimeField()
    used_at = models.DateTimeField(null=True, blank=True)
    attempt_count = models.PositiveIntegerField(default=0)
    ip_address = models.GenericIPAddressField(null=True, blank=True)
    delivery_destination = models.CharField(max_length=255, blank=True)

    class Meta:
        indexes = [models.Index(fields=['code_hash', 'purpose', 'used_at'])]


class GatePass(TimeStamped):
    STATUS_CHOICES = [(x, x) for x in ['DRAFT', 'PENDING_APPROVAL', 'APPROVED', 'REJECTED', 'COMPLETED', 'CANCELLED']]
    organization = models.ForeignKey(Organization, on_delete=models.CASCADE, related_name="gate_passes")
    warehouse = models.ForeignKey(Warehouse, on_delete=models.PROTECT, related_name="gate_passes")
    number = models.CharField(max_length=80, unique=True)
    stock_transaction = models.ForeignKey(InventoryTransaction, on_delete=models.PROTECT, null=True, blank=True,
                                          related_name="gate_passes")
    item = models.ForeignKey(Item, on_delete=models.PROTECT, related_name="gate_passes")
    quantity = models.DecimalField(max_digits=18, decimal_places=6)
    uom = models.ForeignKey(UOM, on_delete=models.PROTECT, related_name="gate_passes")
    direction = models.CharField(max_length=20, choices=[('IN', 'In'), ('OUT', 'Out')])
    driver_name = models.CharField(max_length=150)
    driver_phone = models.CharField(max_length=50, blank=True)
    vehicle_number = models.CharField(max_length=50, blank=True)
    vehicle_type = models.CharField(max_length=50, blank=True)
    receiver_name = models.CharField(max_length=150, blank=True)
    receiver_phone = models.CharField(max_length=50, blank=True)
    purpose = models.TextField(blank=True)
    notes = models.TextField(blank=True)
    status = models.CharField(max_length=30, default='DRAFT', choices=STATUS_CHOICES)
    approved_by = models.ForeignKey(User, on_delete=models.PROTECT, null=True, blank=True, related_name="approved_gate_passes")
    approved_at = models.DateTimeField(null=True, blank=True)
    gate_in_at = models.DateTimeField(null=True, blank=True)
    gate_out_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=['organization', 'number'], name='uniq_gate_pass_number')]


class FailedLoginAttempt(TimeStamped):
    organization = models.ForeignKey(Organization, on_delete=models.CASCADE, related_name="failed_login_attempts")
    username = models.CharField(max_length=150, blank=True)
    email = models.EmailField(blank=True)
    ip_address = models.GenericIPAddressField(null=True, blank=True)
    user_agent = models.TextField(blank=True)
    succeeded = models.BooleanField(default=False)

    class Meta:
        indexes = [models.Index(fields=['ip_address', '-created_at'])]


class SecurityEvent(TimeStamped):
    EVENT_TYPE_CHOICES = [(x, x) for x in [
        'OTP_REQUEST', 'OTP_VERIFY', 'OTP_FAILED', 'OTP_INVALIDATED',
        'ACCOUNT_LOCKOUT', 'PASSWORD_POLICY_VIOLATION', 'SENSITIVE_ACCESS',
        'LOGIN_ATTEMPT', 'SETTINGS_ACCESS', 'FILE_DOWNLOAD'
    ]]
    organization = models.ForeignKey(Organization, on_delete=models.CASCADE, related_name="security_events")
    user = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True, related_name="security_events")
    event_type = models.CharField(max_length=60, choices=EVENT_TYPE_CHOICES)
    ip_address = models.GenericIPAddressField(null=True, blank=True)
    user_agent = models.TextField(blank=True)
    details_json = models.JSONField(default=dict, blank=True)
    severity = models.CharField(max_length=20, choices=[(x, x) for x in ['INFO', 'WARNING', 'CRITICAL']], default='INFO')


class Kit(TimeStamped):
    organization = models.ForeignKey(Organization, on_delete=models.CASCADE, related_name="kits")
    parent_item = models.ForeignKey(Item, on_delete=models.CASCADE, related_name="kit_parent")
    child_item = models.ForeignKey(Item, on_delete=models.CASCADE, related_name="kit_children")
    quantity = models.DecimalField(max_digits=18, decimal_places=6)
    is_active = models.BooleanField(default=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["organization", "parent_item", "child_item"], name="uniq_kit_child")]


class Pallet(TimeStamped):
    organization = models.ForeignKey(Organization, on_delete=models.CASCADE, related_name="pallets")
    warehouse = models.ForeignKey(Warehouse, on_delete=models.PROTECT, related_name="pallets")
    code = models.CharField(max_length=80)
    location = models.ForeignKey(Location, on_delete=models.PROTECT, null=True, blank=True, related_name="pallets")
    item = models.ForeignKey(Item, on_delete=models.PROTECT, null=True, blank=True, related_name="pallets")
    quantity = models.DecimalField(max_digits=18, decimal_places=6, default=0)
    uom = models.ForeignKey(UOM, on_delete=models.PROTECT, null=True, blank=True, related_name="pallets")
    status = models.CharField(max_length=30, default="ACTIVE")
    height = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)
    weight = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)
    dimensions_json = models.JSONField(default=dict, blank=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["organization", "warehouse", "code"], name="uniq_pallet_org_wh")]


class Container(TimeStamped):
    organization = models.ForeignKey(Organization, on_delete=models.CASCADE, related_name="containers")
    warehouse = models.ForeignKey(Warehouse, on_delete=models.PROTECT, related_name="containers")
    code = models.CharField(max_length=80)
    location = models.ForeignKey(Location, on_delete=models.PROTECT, null=True, blank=True, related_name="containers")
    item = models.ForeignKey(Item, on_delete=models.PROTECT, null=True, blank=True, related_name="containers")
    quantity = models.DecimalField(max_digits=18, decimal_places=6, default=0)
    uom = models.ForeignKey(UOM, on_delete=models.PROTECT, null=True, blank=True, related_name="containers")
    status = models.CharField(max_length=30, default="ACTIVE")
    seal_number = models.CharField(max_length=80, blank=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["organization", "warehouse", "code"], name="uniq_container_org_wh")]


class WarehouseTask(TimeStamped):
    TYPE_CHOICES = [(x, x) for x in ['PICKING', 'PACKING', 'CYCLE_COUNT', 'PUTAWAY', 'REPLENISH']]
    STATUS_CHOICES = [(x, x) for x in ['CREATED', 'ASSIGNED', 'IN_PROGRESS', 'COMPLETED', 'CANCELLED']]
    organization = models.ForeignKey(Organization, on_delete=models.CASCADE, related_name="warehouse_tasks")
    warehouse = models.ForeignKey(Warehouse, on_delete=models.PROTECT, related_name="warehouse_tasks")
    task_type = models.CharField(max_length=30, choices=TYPE_CHOICES)
    status = models.CharField(max_length=30, choices=STATUS_CHOICES, default='CREATED')
    assigned_to = models.ForeignKey(User, on_delete=models.PROTECT, null=True, blank=True, related_name="warehouse_tasks")
    priority = models.PositiveIntegerField(default=100)
    due_at = models.DateTimeField(null=True, blank=True)
    completed_at = models.DateTimeField(null=True, blank=True)
    reference_id = models.CharField(max_length=120, blank=True)
    notes = models.TextField(blank=True)


class PickingList(TimeStamped):
    organization = models.ForeignKey(Organization, on_delete=models.CASCADE, related_name="picking_lists")
    warehouse = models.ForeignKey(Warehouse, on_delete=models.PROTECT, related_name="picking_lists")
    number = models.CharField(max_length=80, unique=True)
    task = models.ForeignKey(WarehouseTask, on_delete=models.PROTECT, null=True, blank=True, related_name="picking_lists")
    status = models.CharField(max_length=30, default="CREATED")
    planned_at = models.DateTimeField(null=True, blank=True)
    completed_at = models.DateTimeField(null=True, blank=True)
    total_lines = models.PositiveIntegerField(default=0)
    picked_lines = models.PositiveIntegerField(default=0)


class PickingLine(TimeStamped):
    picking_list = models.ForeignKey(PickingList, on_delete=models.CASCADE, related_name="lines")
    item = models.ForeignKey(Item, on_delete=models.PROTECT)
    inventory_unit = models.ForeignKey(InventoryUnit, on_delete=models.PROTECT, null=True, blank=True)
    location = models.ForeignKey(Location, on_delete=models.PROTECT, null=True, blank=True)
    quantity = models.DecimalField(max_digits=18, decimal_places=6)
    picked_quantity = models.DecimalField(max_digits=18, decimal_places=6, default=0)
    uom = models.ForeignKey(UOM, on_delete=models.PROTECT)
    is_verified = models.BooleanField(default=False)


class PackingList(TimeStamped):
    organization = models.ForeignKey(Organization, on_delete=models.CASCADE, related_name="packing_lists")
    warehouse = models.ForeignKey(Warehouse, on_delete=models.PROTECT, related_name="packing_lists")
    number = models.CharField(max_length=80, unique=True)
    picking_list = models.ForeignKey(PickingList, on_delete=models.PROTECT, null=True, blank=True, related_name="packing_lists")
    task = models.ForeignKey(WarehouseTask, on_delete=models.PROTECT, null=True, blank=True, related_name="packing_lists")
    status = models.CharField(max_length=30, default="CREATED")
    planned_at = models.DateTimeField(null=True, blank=True)
    completed_at = models.DateTimeField(null=True, blank=True)
    box_number = models.CharField(max_length=80, blank=True)
    shipping_carrier = models.CharField(max_length=100, blank=True)
    tracking_number = models.CharField(max_length=120, blank=True)
    total_items = models.PositiveIntegerField(default=0)


class BatchLabel(TimeStamped):
    organization = models.ForeignKey(Organization, on_delete=models.CASCADE, related_name="batch_labels")
    warehouse = models.ForeignKey(Warehouse, on_delete=models.PROTECT, related_name="batch_labels")
    code = models.CharField(max_length=80)
    item = models.ForeignKey(Item, on_delete=models.PROTECT, related_name="batch_labels")
    quantity = models.DecimalField(max_digits=18, decimal_places=6)
    uom = models.ForeignKey(UOM, on_delete=models.PROTECT, related_name="batch_labels")
    lot = models.ForeignKey(InventoryLot, on_delete=models.PROTECT, null=True, blank=True, related_name="batch_labels")
    location = models.ForeignKey(Location, on_delete=models.PROTECT, null=True, blank=True, related_name="batch_labels")
    batch_number = models.CharField(max_length=100, blank=True)
    status = models.CharField(max_length=30, default="PENDING")
    applied_to_transaction = models.ForeignKey(InventoryTransaction, on_delete=models.PROTECT, null=True, blank=True, related_name="batch_labels")

    class Meta:
        constraints = [models.UniqueConstraint(fields=["organization", "warehouse", "code"], name="uniq_batch_label")]


class CycleCount(TimeStamped):
    STATUS_CHOICES = [(x, x) for x in ['SCHEDULED', 'IN_PROGRESS', 'COMPLETED', 'CANCELLED']]
    organization = models.ForeignKey(Organization, on_delete=models.CASCADE, related_name="cycle_counts")
    warehouse = models.ForeignKey(Warehouse, on_delete=models.PROTECT, related_name="cycle_counts")
    location = models.ForeignKey(Location, on_delete=models.PROTECT, null=True, blank=True, related_name="cycle_counts")
    item = models.ForeignKey(Item, on_delete=models.PROTECT, related_name="cycle_counts")
    count_frequency_days = models.PositiveIntegerField(default=30)
    next_count_date = models.DateField(null=True, blank=True)
    last_count_date = models.DateField(null=True, blank=True)
    last_counted_quantity = models.DecimalField(max_digits=18, decimal_places=6, default=0)
    recorded_quantity = models.DecimalField(max_digits=18, decimal_places=6, default=0)
    variance_quantity = models.DecimalField(max_digits=18, decimal_places=6, default=0)
    status = models.CharField(max_length=30, choices=STATUS_CHOICES, default='SCHEDULED')
    recorded_by = models.ForeignKey(User, on_delete=models.PROTECT, null=True, blank=True, related_name="cycle_counts")
    recorded_at = models.DateTimeField(null=True, blank=True)
    discrepancy_adjusted = models.BooleanField(default=False)


class AIInsight(TimeStamped):
    TYPE_CHOICES = [(x, x) for x in [
        'DEMAND_FORECAST', 'REORDER_RECOMMENDATION', 'SLOW_STOCK',
        'ANOMALY_DETECTION', 'NL_SEARCH', 'SUMMARY',
        'WAREHOUSE_RECOMMENDATION', 'AUDIT_ANALYSIS'
    ]]
    organization = models.ForeignKey(Organization, on_delete=models.CASCADE, related_name="ai_insights")
    user = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True, related_name="ai_insights")
    insight_type = models.CharField(max_length=40, choices=TYPE_CHOICES)
    warehouse = models.ForeignKey(Warehouse, on_delete=models.PROTECT, null=True, blank=True, related_name="ai_insights")
    item = models.ForeignKey(Item, on_delete=models.PROTECT, null=True, blank=True, related_name="ai_insights")
    title_en = models.CharField(max_length=250)
    description_en = models.TextField(blank=True)
    confidence = models.DecimalField(max_digits=5, decimal_places=2, null=True, blank=True)
    data_json = models.JSONField(default=dict, blank=True)
    is_ai_generated = models.BooleanField(default=True)
    ai_model_version = models.CharField(max_length=80, blank=True)
    is_dismissed = models.BooleanField(default=False)
    dismissed_at = models.DateTimeField(null=True, blank=True)
    dismissed_by = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True, related_name="dismissed_ai_insights")
    source_method = models.CharField(max_length=50, default="STATISTICAL")

    class Meta:
        indexes = [models.Index(fields=['organization', 'insight_type', '-created_at'])]


class AIDocument(TimeStamped):
    DOC_TYPE_CHOICES = [(x, x) for x in ['INVOICE', 'GRN', 'PO', 'REQUISITION', 'WARRANTY']]
    STATUS_CHOICES = [(x, x) for x in ['DRAFT', 'REVIEWED', 'MATCHED']]
    organization = models.ForeignKey(Organization, on_delete=models.CASCADE, related_name="ai_documents")
    warehouse = models.ForeignKey(Warehouse, on_delete=models.PROTECT, null=True, blank=True,
                                  related_name="ai_documents")
    created_by = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True,
                                   related_name="ai_documents")
    doc_type = models.CharField(max_length=20, choices=DOC_TYPE_CHOICES)
    reference = models.CharField(max_length=120, blank=True)
    vendor_name = models.CharField(max_length=250, blank=True)
    extracted_data = models.JSONField(default=dict, blank=True)
    confidence = models.DecimalField(max_digits=5, decimal_places=2, default=0)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='DRAFT')
    matched_transaction = models.ForeignKey('InventoryTransaction', on_delete=models.SET_NULL,
                                            null=True, blank=True, related_name="ai_documents")
    receiving_handoff = models.JSONField(default=dict, blank=True)
    raw_content = models.TextField(blank=True)

    class Meta:
        indexes = [models.Index(fields=['organization', 'warehouse', 'doc_type', '-created_at'])]


class BarcodeGenerationRecord(TimeStamped):
    FORMAT_CHOICES = [("barcode", "Barcode (CODE128)"), ("qr", "QR Code")]
    organization = models.ForeignKey(Organization, on_delete=models.CASCADE, related_name="barcode_generation_records")
    warehouse = models.ForeignKey(Warehouse, on_delete=models.PROTECT, related_name="barcode_generation_records")
    item = models.ForeignKey(Item, on_delete=models.PROTECT, related_name="barcode_generation_records")
    generated_by = models.ForeignKey(User, on_delete=models.PROTECT, related_name="barcode_generation_records")
    prefix = models.CharField(max_length=60)
    start_number = models.PositiveIntegerField()
    quantity = models.PositiveIntegerField()
    format_type = models.CharField(max_length=20, choices=FORMAT_CHOICES)
    identifier_type = models.CharField(max_length=20)
    identifier_values = models.JSONField(default=list, blank=True)

    class Meta:
        indexes = [models.Index(fields=['organization', '-created_at'])]


class AIModelVersion(TimeStamped):
    PROVIDER_CHOICES = [("mock", "Mock (offline)"), ("openai", "OpenAI")]
    provider = models.CharField(max_length=30, choices=PROVIDER_CHOICES, default="mock")
    model = models.CharField(max_length=100, default="mock-simple")
    version = models.CharField(max_length=50, blank=True)
    description = models.TextField(blank=True)
    is_active = models.BooleanField(default=False)
    is_offline_capable = models.BooleanField(default=True)
    is_default = models.BooleanField(default=False)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["provider", "model", "version"], name="uniq_ai_model_version")]

    def __str__(self):
        return f"{self.provider}:{self.model}@{self.version or 'default'}"


class AIUsageLog(TimeStamped):
    STATUS_CHOICES = [("OK", "OK"), ("ERROR", "Error"), ("TIMEOUT", "Timeout"),
                      ("DEGRADED", "Degraded"), ("DISABLED", "Disabled")]
    organization = models.ForeignKey(Organization, on_delete=models.PROTECT, null=True, blank=True,
                                     related_name="ai_usage_logs")
    user = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True,
                             related_name="ai_usage_logs")
    warehouse = models.ForeignKey(Warehouse, on_delete=models.PROTECT, null=True, blank=True,
                                  related_name="ai_usage_logs")
    feature = models.CharField(max_length=60, blank=True)
    provider = models.CharField(max_length=30, blank=True)
    model = models.CharField(max_length=100, blank=True)
    tool_names = models.JSONField(default=list, blank=True)
    status = models.CharField(max_length=30, choices=STATUS_CHOICES, default="OK")
    error_category = models.CharField(max_length=60, blank=True)
    latency_ms = models.PositiveIntegerField(default=0)
    request_id = models.CharField(max_length=120, blank=True)
    ip_address = models.GenericIPAddressField(null=True, blank=True)

    class Meta:
        indexes = [models.Index(fields=['organization', '-created_at'])]
