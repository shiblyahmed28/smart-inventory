from django.core.exceptions import ValidationError as DjangoValidationError
from rest_framework import serializers
from rest_framework.validators import UniqueValidator

from apps.catalog.models import (
    Category,
    CustomFieldDefinition,
    Identifier,
    Item,
    ItemPackaging,
    LabelTemplate,
    UoM,
    validate_custom_fields,
)
from apps.core.i18n import t


class CategorySerializer(serializers.ModelSerializer):
    name = serializers.SerializerMethodField()

    class Meta:
        model = Category
        fields = ["id", "parent", "code", "name_i18n", "name", "is_active", "path"]
        read_only_fields = ["path"]

    def get_name(self, obj):
        return t(obj.name_i18n)

    def validate(self, attrs):
        candidate = self.instance or Category()
        for field in ("parent", "code"):
            if field in attrs:
                setattr(candidate, field, attrs[field])
        try:
            candidate.clean()
        except DjangoValidationError as exc:
            detail = exc.message_dict if hasattr(exc, "message_dict") else {"detail": exc.messages}
            raise serializers.ValidationError(detail) from exc
        return attrs


class UoMSerializer(serializers.ModelSerializer):
    name = serializers.SerializerMethodField()

    class Meta:
        model = UoM
        fields = [
            "id",
            "code",
            "name_i18n",
            "name",
            "category",
            "ratio_to_base",
            "is_base_for_category",
        ]

    def get_name(self, obj):
        return t(obj.name_i18n)

    def validate(self, attrs):
        candidate = self.instance or UoM()
        for field in ("ratio_to_base", "is_base_for_category"):
            if field in attrs:
                setattr(candidate, field, attrs[field])
        try:
            candidate.clean()
        except DjangoValidationError as exc:
            detail = exc.message_dict if hasattr(exc, "message_dict") else {"detail": exc.messages}
            raise serializers.ValidationError(detail) from exc
        return attrs


class LabelTemplateSerializer(serializers.ModelSerializer):
    class Meta:
        model = LabelTemplate
        fields = [
            "id",
            "name",
            "page_size",
            "columns",
            "rows",
            "label_width_mm",
            "label_height_mm",
            "margin_top_mm",
            "margin_left_mm",
            "gutter_x_mm",
            "gutter_y_mm",
            "show_sku",
            "show_name",
            "show_category",
            "show_price",
            "barcode_symbology",
            "barcode_height_mm",
            "module_width_mm",
            "is_active",
        ]


class ItemPackagingSerializer(serializers.ModelSerializer):
    name = serializers.SerializerMethodField()

    class Meta:
        model = ItemPackaging
        fields = [
            "id",
            "item",
            "name_i18n",
            "name",
            "qty_in_base",
            "barcode_prefix",
            "is_default_purchase",
            "is_default_issue",
        ]

    def get_name(self, obj):
        return t(obj.name_i18n)

    def validate_qty_in_base(self, value):
        if value <= 0:
            raise serializers.ValidationError("Must be greater than zero.")
        return value


class CustomFieldDefinitionSerializer(serializers.ModelSerializer):
    label = serializers.SerializerMethodField()

    class Meta:
        model = CustomFieldDefinition
        fields = [
            "id",
            "applies_to",
            "key",
            "label_i18n",
            "label",
            "datatype",
            "choices",
            "is_required",
            "is_unique",
            "help_text_i18n",
            "display_order",
            "is_active",
        ]

    def get_label(self, obj):
        return t(obj.label_i18n)

    def validate(self, attrs):
        candidate = self.instance or CustomFieldDefinition()
        for field in ("datatype", "choices"):
            if field in attrs:
                setattr(candidate, field, attrs[field])
        try:
            candidate.clean()
        except DjangoValidationError as exc:
            detail = exc.message_dict if hasattr(exc, "message_dict") else {"detail": exc.messages}
            raise serializers.ValidationError(detail) from exc
        return attrs


class IdentifierSerializer(serializers.ModelSerializer):
    class Meta:
        model = Identifier
        fields = [
            "id",
            "kind",
            "value",
            "item",
            "is_primary",
            "valid_from",
            "valid_to",
            "issued_by",
            "source",
        ]
        read_only_fields = ["valid_to", "issued_by"]


class ItemSerializer(serializers.ModelSerializer):
    name = serializers.SerializerMethodField()
    category_name = serializers.SerializerMethodField()
    # Blank on input triggers auto-generation in Item.save(); a manual value
    # must still be checked for uniqueness so a collision comes back as a
    # clean 400, not an unhandled IntegrityError.
    sku = serializers.CharField(
        required=False,
        allow_blank=True,
        max_length=50,
        validators=[
            UniqueValidator(
                queryset=Item.objects.all(), message="An item with this SKU already exists."
            )
        ],
    )
    packagings = ItemPackagingSerializer(many=True, read_only=True)
    identifiers = IdentifierSerializer(many=True, read_only=True)

    class Meta:
        model = Item
        fields = [
            "id",
            "sku",
            "name_i18n",
            "name",
            "description_i18n",
            "category",
            "category_name",
            "base_uom",
            "tracking",
            "standard_cost",
            "reorder_point",
            "min_qty",
            "max_qty",
            "lead_time_days",
            "shelf_life_days",
            "is_active",
            "custom_fields",
            "packagings",
            "identifiers",
        ]

    def get_name(self, obj):
        return t(obj.name_i18n)

    def get_category_name(self, obj):
        return t(obj.category.name_i18n)

    def to_representation(self, instance):
        data = super().to_representation(instance)
        request = self.context.get("request")
        if request is not None and not request.user.has_perm("core.view_costs"):
            data.pop("standard_cost", None)
        return data

    def validate(self, attrs):
        errors = {}
        instance = self.instance

        if instance is not None:
            new_tracking = attrs.get("tracking", instance.tracking)
            if new_tracking != instance.tracking and not instance.can_change_tracking():
                errors["tracking"] = "Tracking mode cannot change once stock exists for this item."

            new_base_uom = attrs.get("base_uom", instance.base_uom)
            if new_base_uom.id != instance.base_uom_id and not instance.can_change_base_uom():
                errors["base_uom"] = "Base UoM cannot change once stock exists for this item."

        custom_fields = attrs.get(
            "custom_fields", getattr(instance, "custom_fields", {}) if instance else {}
        )
        try:
            validate_custom_fields(CustomFieldDefinition.ITEM, custom_fields or {})
        except DjangoValidationError as exc:
            detail = exc.message_dict if hasattr(exc, "message_dict") else {"detail": exc.messages}
            errors.update(detail)

        if errors:
            raise serializers.ValidationError(errors)
        return attrs
