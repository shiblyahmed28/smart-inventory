from django.core.exceptions import ValidationError as DjangoValidationError
from rest_framework import serializers
from rest_framework.exceptions import PermissionDenied

from apps.core.i18n import t
from apps.core.scoping import ALL_WAREHOUSES, accessible_warehouse_ids
from apps.locations.models import Location, Warehouse


class WarehouseSerializer(serializers.ModelSerializer):
    name = serializers.SerializerMethodField()

    class Meta:
        model = Warehouse
        fields = ["id", "code", "name_i18n", "name", "address_i18n", "is_active"]

    def get_name(self, obj):
        return t(obj.name_i18n)


class LocationSerializer(serializers.ModelSerializer):
    name = serializers.SerializerMethodField()

    class Meta:
        model = Location
        fields = [
            "id",
            "warehouse",
            "parent",
            "code",
            "name_i18n",
            "name",
            "kind",
            "capacity",
            "is_active",
            "path",
        ]
        read_only_fields = ["path"]

    def get_name(self, obj):
        return t(obj.name_i18n)

    def validate(self, attrs):
        request = self.context.get("request")
        warehouse = attrs.get("warehouse", getattr(self.instance, "warehouse", None))

        if request is not None and warehouse is not None:
            ids = accessible_warehouse_ids(request.user)
            if ids is not ALL_WAREHOUSES and warehouse.id not in ids:
                raise PermissionDenied("You do not have access to this warehouse.")

        candidate = self.instance or Location()
        for field in ("warehouse", "parent", "code", "kind"):
            if field in attrs:
                setattr(candidate, field, attrs[field])
        try:
            candidate.clean()
        except DjangoValidationError as exc:
            detail = exc.message_dict if hasattr(exc, "message_dict") else {"detail": exc.messages}
            raise serializers.ValidationError(detail) from exc

        return attrs
