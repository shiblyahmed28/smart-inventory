from django.contrib.auth.models import User
from rest_framework import serializers
from .models import *


class UserSerializer(serializers.ModelSerializer):
    profile = serializers.SerializerMethodField()
    roles = serializers.SerializerMethodField()

    class Meta:
        model = User
        fields = ['id', 'username', 'email', 'first_name', 'last_name', 'is_active', 'is_staff', 'profile', 'roles']

    def get_profile(self, obj):
        p = getattr(obj, 'profile', None)
        if not p:
            return None
        return {
            'employee_id': p.employee_id,
            'designation': p.designation,
            'department': p.department,
            'mobile': p.mobile,
            'language': p.preferred_language,
            'timezone': p.timezone,
            'theme': p.theme,
            'primary_color': p.primary_color,
            'background_color': p.background_color,
            'text_color': p.text_color,
        }

    def get_roles(self, obj):
        rows = obj.role_assignments.filter(is_active=True).select_related('role', 'warehouse')
        return [
            {'id': str(r.id), 'role': r.role.name_en, 'warehouse': r.warehouse.name_en if r.warehouse else 'All'}
            for r in rows
        ]


class PermissionSerializer(serializers.ModelSerializer):
    class Meta:
        model = PermissionDef
        fields = '__all__'


class RoleSerializer(serializers.ModelSerializer):
    permission_ids = serializers.ListField(child=serializers.UUIDField(), write_only=True, required=False)
    warehouse_ids = serializers.ListField(child=serializers.UUIDField(), write_only=True, required=False)
    permissions_display = serializers.SerializerMethodField(read_only=True)
    warehouses_display = serializers.SerializerMethodField(read_only=True)

    class Meta:
        model = Role
        fields = ['id', 'organization', 'code', 'name_en', 'name_bn', 'description_en', 'description_bn',
                  'is_system_role', 'is_super_admin_role', 'is_active', 'permission_ids', 'warehouse_ids',
                   'permissions_display', 'warehouses_display']

    def get_permissions_display(self, obj):
        return list(obj.permissions.values_list('code', flat=True))

    def get_warehouses_display(self, obj):
        return list(obj.warehouse_scopes.select_related('warehouse').values_list('warehouse__name_en', flat=True))

    def create(self, validated_data):
        permission_ids = validated_data.pop('permission_ids', [])
        warehouse_ids = validated_data.pop('warehouse_ids', [])
        obj = Role.objects.create(**validated_data)
        for pid in permission_ids:
            RolePermission.objects.get_or_create(role=obj, permission_id=pid)
        for wid in warehouse_ids:
            RoleWarehouseScope.objects.get_or_create(role=obj, warehouse_id=wid)
        return obj

    def update(self, instance, validated_data):
        permission_ids = validated_data.pop('permission_ids', None)
        warehouse_ids = validated_data.pop('warehouse_ids', None)
        instance = super().update(instance, validated_data)
        if permission_ids is not None:
            RolePermission.objects.filter(role=instance).delete()
            for pid in permission_ids:
                RolePermission.objects.get_or_create(role=instance, permission_id=pid)
        if warehouse_ids is not None:
            RoleWarehouseScope.objects.filter(role=instance).delete()
            for wid in warehouse_ids:
                RoleWarehouseScope.objects.get_or_create(role=instance, warehouse_id=wid)
        return instance


class OrganizationSerializer(serializers.ModelSerializer):
    class Meta:
        model = Organization
        fields = '__all__'


class WarehouseSerializer(serializers.ModelSerializer):
    personnel = serializers.SerializerMethodField(read_only=True)

    class Meta:
        model = Warehouse
        fields = '__all__'
        read_only_fields = ['organization']

    def get_personnel(self, obj):
        rows = obj.role_assignments.filter(is_active=True).select_related('user', 'role')
        return [{'user': r.user.username, 'role': r.role.name_en} for r in rows]


class LocationSerializer(serializers.ModelSerializer):
    class Meta:
        model = Location
        fields = '__all__'


class CategorySerializer(serializers.ModelSerializer):
    class Meta:
        model = Category
        fields = '__all__'
        read_only_fields = ['organization']


class BrandSerializer(serializers.ModelSerializer):
    class Meta:
        model = Brand
        fields = '__all__'
        read_only_fields = ['organization']


class ManufacturerSerializer(serializers.ModelSerializer):
    class Meta:
        model = Manufacturer
        fields = '__all__'
        read_only_fields = ['organization']


class UOMSerializer(serializers.ModelSerializer):
    class Meta:
        model = UOM
        fields = '__all__'
        read_only_fields = ['organization']


class ItemTypeSerializer(serializers.ModelSerializer):
    category_name = serializers.CharField(source='category.name_en', read_only=True)
    base_uom_name = serializers.CharField(source='base_uom.name_en', read_only=True)

    class Meta:
        model = ItemType
        fields = '__all__'
        read_only_fields = ['organization']


class SupplierSerializer(serializers.ModelSerializer):
    class Meta:
        model = Supplier
        fields = '__all__'
        read_only_fields = ['organization']


class ItemSerializer(serializers.ModelSerializer):
    category_name = serializers.CharField(source='category.name_en', read_only=True)
    item_type_name = serializers.CharField(source='item_type.name_en', read_only=True)
    tracking_mode = serializers.CharField(source='item_type.tracking_mode', read_only=True)

    class Meta:
        model = Item
        fields = '__all__'
        read_only_fields = ['organization']


class UOMConversionSerializer(serializers.ModelSerializer):
    class Meta:
        model = UOMConversion
        fields = '__all__'
        read_only_fields = ['organization']


class InventoryLotSerializer(serializers.ModelSerializer):
    item_name = serializers.CharField(source='item.name_en', read_only=True)
    class Meta:
        model = InventoryLot
        fields = '__all__'
        read_only_fields = ['organization']


class InventoryUnitSerializer(serializers.ModelSerializer):
    item_name = serializers.CharField(source='item.name_en', read_only=True)
    location_name = serializers.CharField(source='current_location.name_en', read_only=True)
    identifiers = serializers.SerializerMethodField()

    class Meta:
        model = InventoryUnit
        fields = '__all__'
        read_only_fields = ['organization', 'oid']

    def get_identifiers(self, obj):
        return list(obj.identifiers.filter(is_active=True).values('identifier_type', 'identifier_value', 'is_primary'))


class ItemCustomFieldDefinitionSerializer(serializers.ModelSerializer):
    item_type_name = serializers.CharField(source='item_type.name_en', read_only=True)

    class Meta:
        model = ItemCustomFieldDefinition
        fields = ['id', 'organization', 'item_type', 'item_type_name', 'field_key',
                  'name_en', 'name_bn', 'data_type', 'is_required', 'display_order',
                  'options', 'is_active']
        read_only_fields = ['organization']


class ItemCustomFieldValueSerializer(serializers.ModelSerializer):
    field_key = serializers.CharField(source='field_definition.field_key', read_only=True)
    field_name_en = serializers.CharField(source='field_definition.name_en', read_only=True)

    class Meta:
        model = ItemCustomFieldValue
        fields = ['id', 'item', 'field_definition', 'field_key', 'field_name_en', 'value_json']
        read_only_fields = ['item']


class InventoryIdentifierSerializer(serializers.ModelSerializer):
    item_name = serializers.CharField(source='item.name_en', read_only=True)
    oid = serializers.CharField(source='inventory_unit.oid', read_only=True)
    class Meta:
        model = InventoryIdentifier
        fields = '__all__'
        read_only_fields = ['organization']


class InventoryBalanceSerializer(serializers.ModelSerializer):
    item_name = serializers.CharField(source='item.name_en', read_only=True)
    item_sku = serializers.CharField(source='item.sku', read_only=True)
    warehouse_name = serializers.CharField(source='warehouse.name_en', read_only=True)
    location_name = serializers.SerializerMethodField()
    lot_number = serializers.CharField(source='lot.lot_number', read_only=True)
    value = serializers.SerializerMethodField()

    class Meta:
        model = InventoryBalance
        fields = '__all__'

    def get_location_name(self, obj):
        return obj.location.name_en if obj.location else 'Unassigned'

    def get_value(self, obj):
        return str(obj.quantity * obj.unit_cost)


class InventoryTransactionSerializer(serializers.ModelSerializer):
    warehouse_name = serializers.CharField(source='warehouse.name_en', read_only=True)
    performed_by_name = serializers.CharField(source='performed_by.username', read_only=True)

    class Meta:
        model = InventoryTransaction
        fields = '__all__'


class RequisitionLineSerializer(serializers.ModelSerializer):
    item_name = serializers.CharField(source='item.name_en', read_only=True)
    class Meta:
        model = RequisitionLine
        fields = '__all__'


class RequisitionSerializer(serializers.ModelSerializer):
    lines = RequisitionLineSerializer(many=True, read_only=True)
    requester_name = serializers.CharField(source='requester.username', read_only=True)
    warehouse_name = serializers.CharField(source='warehouse.name_en', read_only=True)

    class Meta:
        model = Requisition
        fields = '__all__'


class TransferLineSerializer(serializers.ModelSerializer):
    item_name = serializers.CharField(source='item.name_en', read_only=True)
    class Meta:
        model = StockTransferLine
        fields = '__all__'


class TransferSerializer(serializers.ModelSerializer):
    lines = TransferLineSerializer(many=True, read_only=True)
    source_warehouse_name = serializers.CharField(source='source_warehouse.name_en', read_only=True)
    destination_warehouse_name = serializers.CharField(source='destination_warehouse.name_en', read_only=True)
    requester_name = serializers.CharField(source='requested_by.username', read_only=True)

    class Meta:
        model = StockTransfer
        fields = '__all__'


class AuditSerializer(serializers.ModelSerializer):
    class Meta:
        model = StockAudit
        fields = '__all__'


class AuditLineSerializer(serializers.ModelSerializer):
    item_name = serializers.CharField(source='item.name_en', read_only=True)
    location_name = serializers.CharField(source='location.name_en', read_only=True)
    class Meta:
        model = StockAuditLine
        fields = '__all__'


class NotificationSerializer(serializers.ModelSerializer):
    class Meta:
        model = Notification
        fields = '__all__'


class AuditLogSerializer(serializers.ModelSerializer):
    actor_name = serializers.CharField(source='actor.username', read_only=True)
    class Meta:
        model = AuditLog
        fields = '__all__'


class StockOperationSerializer(serializers.Serializer):
    operation = serializers.ChoiceField(choices=['RECEIPT', 'ISSUE', 'OPENING', 'RETURN', 'ADJUSTMENT'])
    warehouse_id = serializers.UUIDField()
    item_id = serializers.UUIDField()
    quantity = serializers.DecimalField(max_digits=18, decimal_places=6)
    unit_cost = serializers.DecimalField(max_digits=19, decimal_places=4, default=0)
    location_id = serializers.UUIDField(required=False, allow_null=True)
    lot_number = serializers.CharField(required=False, allow_blank=True)
    note = serializers.CharField(required=False, allow_blank=True)
    inventory_unit_id = serializers.UUIDField(required=False, allow_null=True)
    party_id = serializers.UUIDField(required=False, allow_null=True)
    idempotency_key = serializers.CharField(required=False, allow_blank=True)


class RequisitionCreateSerializer(serializers.Serializer):
    warehouse_id = serializers.UUIDField()
    purpose = serializers.CharField(required=False, allow_blank=True)
    required_date = serializers.DateField(required=False, allow_null=True)
    lines = serializers.ListField(child=serializers.DictField(), min_length=1)


class TransferCreateSerializer(serializers.Serializer):
    source_warehouse_id = serializers.UUIDField()
    destination_warehouse_id = serializers.UUIDField()
    note = serializers.CharField(required=False, allow_blank=True)
    lines = serializers.ListField(child=serializers.DictField(), min_length=1)


class AuditCreateSerializer(serializers.Serializer):
    warehouse_id = serializers.UUIDField()
    location_id = serializers.UUIDField(required=False, allow_null=True)
    auditor_ids = serializers.ListField(child=serializers.IntegerField(), min_length=1)


class ApprovalActionSerializer(serializers.Serializer):
    action = serializers.ChoiceField(choices=['APPROVE', 'REJECT', 'RETURN'])
    comment = serializers.CharField(required=False, allow_blank=True)


class IntegrationSystemSerializer(serializers.ModelSerializer):
    credentials = serializers.CharField(write_only=True, required=False, allow_blank=True)

    class Meta:
        model = IntegrationSystem
        fields = ['id', 'organization', 'name', 'code', 'base_url', 'authentication_type',
                  'credentials', 'is_enabled', 'created_at', 'updated_at']
        read_only_fields = ['id', 'organization', 'created_at', 'updated_at']

    def create(self, validated_data):
        credentials = validated_data.pop('credentials', '')
        if credentials:
            from .services import encrypt_secret
            validated_data['encrypted_credentials'] = encrypt_secret(credentials)
        else:
            validated_data['encrypted_credentials'] = ''
        org = self.context.get('organization')
        if org:
            validated_data['organization'] = org
        return super().create(validated_data)

    def update(self, instance, validated_data):
        credentials = validated_data.pop('credentials', None)
        if credentials is not None:
            from .services import encrypt_secret
            instance.encrypted_credentials = encrypt_secret(credentials) if credentials else ''
        return super().update(instance, validated_data)

    def to_representation(self, instance):
        data = super().to_representation(instance)
        data.pop('encrypted_credentials', None)
        data['has_credentials'] = bool(instance.encrypted_credentials)
        return data


class ExternalItemMappingSerializer(serializers.ModelSerializer):
    item_sku = serializers.CharField(source='item.sku', read_only=True)
    item_name = serializers.CharField(source='item.name_en', read_only=True)

    class Meta:
        model = ExternalItemMapping
        fields = ['id', 'integration_system', 'external_item_id', 'item', 'external_item_code',
                  'item_sku', 'item_name', 'last_synced_at', 'created_at', 'updated_at']
        read_only_fields = ['id', 'created_at', 'updated_at']


class ImportJobSerializer(serializers.ModelSerializer):
    class Meta:
        model = ImportJob
        fields = ['id', 'organization', 'integration_system', 'import_type', 'status',
                  'started_at', 'completed_at', 'total_records', 'success_records',
                  'failed_records', 'error_summary', 'file_attachment',
                  'created_at', 'updated_at']
        read_only_fields = ['id', 'organization', 'status', 'total_records', 'success_records',
                           'failed_records', 'error_summary', 'started_at', 'completed_at',
                           'created_at', 'updated_at']

    def create(self, validated_data):
        org = self.context.get('organization')
        if org and 'organization' not in validated_data:
            validated_data['organization'] = org
        return super().create(validated_data)


class OneTimePasswordSerializer(serializers.ModelSerializer):
    class Meta:
        model = OneTimePassword
        fields = ['id', 'organization', 'user', 'purpose', 'channel', 'expires_at',
                  'used_at', 'attempt_count', 'delivery_destination', 'created_at']
        read_only_fields = ['id', 'organization', 'code_hash', 'expires_at', 'attempt_count',
                           'delivery_destination', 'created_at']


class GatePassSerializer(serializers.ModelSerializer):
    item_sku = serializers.CharField(source='item.sku', read_only=True)
    item_name = serializers.CharField(source='item.name_en', read_only=True)
    warehouse_name = serializers.CharField(source='warehouse.name_en', read_only=True)
    approved_by_name = serializers.CharField(source='approved_by.username', read_only=True)

    class Meta:
        model = GatePass
        fields = ['id', 'organization', 'warehouse', 'warehouse_name', 'number',
                  'stock_transaction', 'item', 'item_sku', 'item_name', 'quantity',
                  'uom', 'direction', 'driver_name', 'driver_phone', 'vehicle_number',
                  'vehicle_type', 'receiver_name', 'receiver_phone', 'purpose', 'notes',
                  'status', 'approved_by', 'approved_by_name', 'approved_at',
                  'gate_in_at', 'gate_out_at', 'created_at', 'updated_at']
        read_only_fields = ['id', 'organization', 'number', 'status', 'approved_by',
                           'approved_at', 'gate_in_at', 'gate_out_at', 'created_at', 'updated_at']


class SecurityEventSerializer(serializers.ModelSerializer):
    class Meta:
        model = SecurityEvent
        fields = ['id', 'organization', 'user', 'event_type', 'ip_address',
                  'user_agent', 'details_json', 'severity', 'created_at']
        read_only_fields = ['id', 'organization', 'user', 'ip_address', 'user_agent',
                           'event_type', 'details_json', 'severity', 'created_at']


class FailedLoginAttemptSerializer(serializers.ModelSerializer):
    class Meta:
        model = FailedLoginAttempt
        fields = ['id', 'organization', 'username', 'email', 'ip_address',
                  'user_agent', 'succeeded', 'created_at']
        read_only_fields = ['id', 'organization', 'ip_address', 'user_agent',
                           'succeeded', 'created_at']


class KitSerializer(serializers.ModelSerializer):
    parent_sku = serializers.CharField(source='parent_item.sku', read_only=True)
    child_sku = serializers.CharField(source='child_item.sku', read_only=True)
    child_name = serializers.CharField(source='child_item.name_en', read_only=True)

    class Meta:
        model = Kit
        fields = ['id', 'organization', 'parent_item', 'parent_sku', 'child_item',
                  'child_sku', 'child_name', 'quantity', 'is_active', 'created_at', 'updated_at']
        read_only_fields = ['id', 'organization', 'created_at', 'updated_at']


class PalletSerializer(serializers.ModelSerializer):
    item_sku = serializers.CharField(source='item.sku', read_only=True)
    warehouse_name = serializers.CharField(source='warehouse.name_en', read_only=True)
    location_name = serializers.CharField(source='location.name_en', read_only=True)

    class Meta:
        model = Pallet
        fields = ['id', 'organization', 'warehouse', 'warehouse_name', 'code', 'location',
                  'location_name', 'item', 'item_sku', 'quantity', 'uom', 'status',
                  'height', 'weight', 'dimensions_json', 'created_at', 'updated_at']
        read_only_fields = ['id', 'organization', 'created_at', 'updated_at']


class ContainerSerializer(serializers.ModelSerializer):
    item_sku = serializers.CharField(source='item.sku', read_only=True)
    warehouse_name = serializers.CharField(source='warehouse.name_en', read_only=True)

    class Meta:
        model = Container
        fields = ['id', 'organization', 'warehouse', 'warehouse_name', 'code', 'location',
                  'item', 'item_sku', 'quantity', 'uom', 'status', 'seal_number',
                  'created_at', 'updated_at']
        read_only_fields = ['id', 'organization', 'created_at', 'updated_at']


class WarehouseTaskSerializer(serializers.ModelSerializer):
    assigned_to_name = serializers.CharField(source='assigned_to.username', read_only=True)
    warehouse_name = serializers.CharField(source='warehouse.name_en', read_only=True)

    class Meta:
        model = WarehouseTask
        fields = ['id', 'organization', 'warehouse', 'warehouse_name', 'task_type', 'status',
                  'assigned_to', 'assigned_to_name', 'priority', 'due_at', 'completed_at',
                  'reference_id', 'notes', 'created_at', 'updated_at']
        read_only_fields = ['id', 'organization', 'created_at', 'updated_at']


class PickingLineSerializer(serializers.ModelSerializer):
    item_sku = serializers.CharField(source='item.sku', read_only=True)
    location_name = serializers.CharField(source='location.name_en', read_only=True)

    class Meta:
        model = PickingLine
        fields = ['id', 'picking_list', 'item', 'item_sku', 'inventory_unit', 'location',
                  'location_name', 'quantity', 'picked_quantity', 'uom', 'is_verified',
                  'created_at', 'updated_at']
        read_only_fields = ['id', 'picking_list', 'item', 'quantity', 'uom', 'created_at', 'updated_at']


class PickingListSerializer(serializers.ModelSerializer):
    lines = PickingLineSerializer(many=True, read_only=True)
    warehouse_name = serializers.CharField(source='warehouse.name_en', read_only=True)

    class Meta:
        model = PickingList
        fields = ['id', 'organization', 'warehouse', 'warehouse_name', 'number', 'task',
                  'status', 'planned_at', 'completed_at', 'total_lines', 'picked_lines',
                  'lines', 'created_at', 'updated_at']
        read_only_fields = ['id', 'organization', 'number', 'created_at', 'updated_at']


class PackingListSerializer(serializers.ModelSerializer):
    picking_list_number = serializers.CharField(source='picking_list.number', read_only=True)
    warehouse_name = serializers.CharField(source='warehouse.name_en', read_only=True)

    class Meta:
        model = PackingList
        fields = ['id', 'organization', 'warehouse', 'warehouse_name', 'number',
                  'picking_list', 'picking_list_number', 'task', 'status', 'planned_at',
                  'completed_at', 'box_number', 'shipping_carrier', 'tracking_number',
                  'total_items', 'created_at', 'updated_at']
        read_only_fields = ['id', 'organization', 'number', 'created_at', 'updated_at']


class BatchLabelSerializer(serializers.ModelSerializer):
    item_sku = serializers.CharField(source='item.sku', read_only=True)
    warehouse_name = serializers.CharField(source='warehouse.name_en', read_only=True)
    location_name = serializers.CharField(source='location.name_en', read_only=True)

    class Meta:
        model = BatchLabel
        fields = ['id', 'organization', 'warehouse', 'warehouse_name', 'code', 'item',
                  'item_sku', 'quantity', 'uom', 'lot', 'location', 'location_name',
                  'batch_number', 'status', 'applied_to_transaction',
                  'created_at', 'updated_at']
        read_only_fields = ['id', 'organization', 'code', 'created_at', 'updated_at']


class CycleCountSerializer(serializers.ModelSerializer):
    item_sku = serializers.CharField(source='item.sku', read_only=True)
    item_name = serializers.CharField(source='item.name_en', read_only=True)
    location_name = serializers.CharField(source='location.name_en', read_only=True)
    recorded_by_name = serializers.CharField(source='recorded_by.username', read_only=True)

    class Meta:
        model = CycleCount
        fields = ['id', 'organization', 'warehouse', 'location', 'location_name', 'item',
                  'item_sku', 'item_name', 'count_frequency_days', 'next_count_date',
                  'last_count_date', 'last_counted_quantity', 'recorded_quantity',
                  'variance_quantity', 'status', 'recorded_by', 'recorded_by_name',
                  'recorded_at', 'discrepancy_adjusted', 'created_at', 'updated_at']
        read_only_fields = ['id', 'organization', 'created_at', 'updated_at']
