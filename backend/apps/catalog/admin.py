from django.contrib import admin

from apps.catalog.models import (
    CatalogImportLog,
    Category,
    CustomFieldDefinition,
    Identifier,
    Item,
    ItemPackaging,
    LabelTemplate,
    UoM,
)


@admin.register(Category)
class CategoryAdmin(admin.ModelAdmin):
    list_display = ("path", "is_active")
    search_fields = ("code", "path")


@admin.register(UoM)
class UoMAdmin(admin.ModelAdmin):
    list_display = ("code", "category", "ratio_to_base", "is_base_for_category")
    list_filter = ("category",)


class ItemPackagingInline(admin.TabularInline):
    model = ItemPackaging
    extra = 0


@admin.register(Item)
class ItemAdmin(admin.ModelAdmin):
    list_display = ("sku", "category", "base_uom", "tracking", "is_active")
    list_filter = ("category", "tracking", "is_active")
    search_fields = ("sku",)
    inlines = [ItemPackagingInline]


@admin.register(Identifier)
class IdentifierAdmin(admin.ModelAdmin):
    list_display = ("kind", "value", "item", "source", "is_primary", "valid_to")
    list_filter = ("kind", "source")
    search_fields = ("value", "item__sku")


@admin.register(LabelTemplate)
class LabelTemplateAdmin(admin.ModelAdmin):
    list_display = ("name", "page_size", "columns", "rows", "label_width_mm", "label_height_mm", "is_active")


@admin.register(CatalogImportLog)
class CatalogImportLogAdmin(admin.ModelAdmin):
    list_display = ("filename", "row_count", "created_count", "updated_count", "created_by", "created_at")
    readonly_fields = [f.name for f in CatalogImportLog._meta.fields]

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False


@admin.register(CustomFieldDefinition)
class CustomFieldDefinitionAdmin(admin.ModelAdmin):
    list_display = ("applies_to", "key", "datatype", "is_required", "is_unique", "is_active")
    list_filter = ("applies_to", "datatype", "is_active")

    def save_model(self, request, obj, form, change):
        super().save_model(request, obj, form, change)
        path = getattr(obj, "_generated_migration_path", None)
        if path is not None:
            self.message_user(
                request,
                f"is_unique=True generated a migration at {path.relative_to(path.parents[2])} "
                "that is NOT yet applied. Review it, then run `manage.py migrate` to enforce "
                "uniqueness at the database level.",
                level=admin.messages.WARNING,
            )
