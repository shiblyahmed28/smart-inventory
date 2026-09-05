from django.contrib import admin

from apps.locations.models import Location, Warehouse


@admin.register(Warehouse)
class WarehouseAdmin(admin.ModelAdmin):
    list_display = ("code", "is_active")
    search_fields = ("code",)


@admin.register(Location)
class LocationAdmin(admin.ModelAdmin):
    list_display = ("path", "kind", "warehouse", "parent", "is_active")
    list_filter = ("kind", "warehouse", "is_active")
    search_fields = ("code", "path")
