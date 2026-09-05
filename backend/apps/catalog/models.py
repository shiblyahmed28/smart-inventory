from datetime import date
from decimal import Decimal, InvalidOperation

from django.conf import settings
from django.contrib.postgres.indexes import GinIndex
from django.core.exceptions import ValidationError
from django.db import models, transaction
from django.utils import timezone

from apps.core.i18n import I18nField
from apps.core.models import TimeStampedModel


class Category(TimeStampedModel):
    """Recursive category tree. Global — the catalog is not warehouse-scoped.

    Same shape as Location's tree (parent FK, denormalised `path`, cascading
    rename), but duplicated rather than sharing a mixin: Location's path root
    is the warehouse code, which has no equivalent here, and Location's
    `clean()` enforces parent/warehouse consistency that doesn't apply to a
    global tree. Forcing both through one mixin would need a "root prefix"
    hook that only ever has one implementation per model — more indirection
    than the ~15 lines it saves.
    """

    parent = models.ForeignKey(
        "self", null=True, blank=True, on_delete=models.PROTECT, related_name="children"
    )
    code = models.CharField(max_length=50)
    name_i18n = I18nField()
    is_active = models.BooleanField(default=True)
    path = models.TextField(db_index=True, editable=False)

    class Meta:
        verbose_name_plural = "categories"
        constraints = [
            models.CheckConstraint(
                condition=~models.Q(pk=models.F("parent_id")),
                name="category_not_own_parent",
            ),
        ]

    def __str__(self):
        return self.path or self.code

    def clean(self):
        if self.parent_id is not None and self.pk is not None and self.parent_id == self.pk:
            raise ValidationError({"parent": "A category cannot be its own parent."})

    def save(self, *args, **kwargs):
        old_path = None
        if self.pk:
            old_path = Category.objects.filter(pk=self.pk).values_list("path", flat=True).first()

        self.path = f"{self.parent.path}/{self.code}" if self.parent_id else self.code

        super().save(*args, **kwargs)

        if old_path is not None and old_path != self.path:
            self._cascade_path_update(old_path, self.path)

    def _cascade_path_update(self, old_path, new_path):
        prefix = f"{old_path}/"
        for descendant in Category.objects.filter(path__startswith=prefix):
            updated_path = new_path + descendant.path[len(old_path) :]
            Category.objects.filter(pk=descendant.pk).update(path=updated_path)

    def descendants(self):
        return Category.objects.filter(path__startswith=f"{self.path}/").order_by("path")

    def ancestors(self):
        result = []
        node = self.parent
        while node is not None:
            result.append(node)
            node = node.parent
        return list(reversed(result))


class UoM(TimeStampedModel):
    """CLAUDE.md §8 (amended). Conversion within a category is a ratio to that
    category's base unit — not a graph of from/to pairs, which would allow
    inconsistent round-trips and require graph traversal.
    """

    COUNT = "COUNT"
    WEIGHT = "WEIGHT"
    VOLUME = "VOLUME"
    LENGTH = "LENGTH"
    AREA = "AREA"
    CATEGORY_CHOICES = [
        (COUNT, "Count"),
        (WEIGHT, "Weight"),
        (VOLUME, "Volume"),
        (LENGTH, "Length"),
        (AREA, "Area"),
    ]

    code = models.SlugField(max_length=20, unique=True)
    name_i18n = I18nField()
    category = models.CharField(max_length=10, choices=CATEGORY_CHOICES)
    ratio_to_base = models.DecimalField(max_digits=18, decimal_places=6)
    is_base_for_category = models.BooleanField(default=False)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["category"],
                condition=models.Q(is_base_for_category=True),
                name="one_base_uom_per_category",
            ),
        ]

    def __str__(self):
        return self.code

    def clean(self):
        if self.is_base_for_category and self.ratio_to_base != Decimal("1"):
            raise ValidationError(
                {"ratio_to_base": "The base unit of a category must have ratio_to_base = 1."}
            )


class UoMConversionError(ValueError):
    pass


def convert(qty, from_uom: UoM, to_uom: UoM) -> Decimal:
    """Convert `qty` (Decimal-coercible) from `from_uom` to `to_uom`.

    Raises UoMConversionError across categories.
    """
    if from_uom.category != to_uom.category:
        raise UoMConversionError(
            f"Cannot convert {from_uom.code} ({from_uom.category}) to "
            f"{to_uom.code} ({to_uom.category}): different UoM categories."
        )
    qty = Decimal(qty)
    return (qty * from_uom.ratio_to_base) / to_uom.ratio_to_base


DEFAULT_SKU_PATTERN = "{category_code}-{seq:05d}"


class SkuSequence(models.Model):
    """One counter per category, used by `generate_sku`. Kept as its own row
    (rather than a counter column on Category) so the increment can be done
    with `select_for_update()` — this row, not the Category or Item table, is
    the lock/contention point. `Item.category` is required, so there is no
    "global" (category-less) case to support.
    """

    category = models.OneToOneField(Category, on_delete=models.CASCADE, related_name="sku_sequence")
    pattern = models.CharField(max_length=100, default=DEFAULT_SKU_PATTERN)
    last_value = models.PositiveIntegerField(default=0)

    def __str__(self):
        return f"SkuSequence({self.category_id})"


def generate_sku(category) -> str:
    """Atomically issues the next SKU for `category`. Locks the category's
    counter row (creating it on first use) so two concurrent item creations
    in the same category never get the same number.
    """
    with transaction.atomic():
        sequence, _ = SkuSequence.objects.select_for_update().get_or_create(
            category=category, defaults={"pattern": DEFAULT_SKU_PATTERN}
        )
        sequence.last_value += 1
        sequence.save(update_fields=["last_value"])
        return sequence.pattern.format(category_code=category.code, seq=sequence.last_value)


class Item(TimeStampedModel):
    NONE = "NONE"
    LOT = "LOT"
    SERIAL = "SERIAL"
    TRACKING_CHOICES = [(NONE, "None"), (LOT, "Lot"), (SERIAL, "Serial")]

    sku = models.CharField(max_length=50, unique=True, db_index=True)
    name_i18n = I18nField()
    description_i18n = I18nField(blank=True, default=dict)
    category = models.ForeignKey(Category, on_delete=models.PROTECT, related_name="items")
    base_uom = models.ForeignKey(UoM, on_delete=models.PROTECT, related_name="items")
    tracking = models.CharField(max_length=10, choices=TRACKING_CHOICES, default=NONE)
    standard_cost = models.DecimalField(max_digits=18, decimal_places=4, null=True, blank=True)
    reorder_point = models.DecimalField(max_digits=18, decimal_places=6, null=True, blank=True)
    min_qty = models.DecimalField(max_digits=18, decimal_places=6, null=True, blank=True)
    max_qty = models.DecimalField(max_digits=18, decimal_places=6, null=True, blank=True)
    lead_time_days = models.PositiveIntegerField(null=True, blank=True)
    shelf_life_days = models.PositiveIntegerField(null=True, blank=True)
    is_active = models.BooleanField(default=True)
    custom_fields = models.JSONField(default=dict, blank=True)

    class Meta:
        indexes = [GinIndex(fields=["custom_fields"], name="catalog_item_custom_fields_gin")]

    def __str__(self):
        return self.sku

    def can_change_tracking(self):
        """Phase 1 has no stock ledger, so this always allows the change.
        TODO(Phase 2): return False once any StockMovementLine or ItemUnit
        references this item — tracking granularity cannot change once stock
        has been posted at the old granularity.
        """
        return True

    def can_change_base_uom(self):
        """TODO(Phase 2): return False once any stock exists for this item —
        the ledger's quantity_base is denominated in base_uom at post time.
        """
        return True

    def save(self, *args, **kwargs):
        if self.pk:
            previous = (
                Item.objects.filter(pk=self.pk).values("tracking", "base_uom_id").first()
            )
            if previous is not None:
                if previous["tracking"] != self.tracking and not self.can_change_tracking():
                    raise ValidationError(
                        {"tracking": "Tracking mode cannot change once stock exists for this item."}
                    )
                if previous["base_uom_id"] != self.base_uom_id and not self.can_change_base_uom():
                    raise ValidationError(
                        {"base_uom": "Base UoM cannot change once stock exists for this item."}
                    )

        if not self.sku:
            self.sku = generate_sku(self.category)

        validate_custom_fields(CustomFieldDefinition.ITEM, self.custom_fields or {})

        super().save(*args, **kwargs)


class ItemPackaging(TimeStampedModel):
    """CLAUDE.md §8 (amended) — a fact about the item, not a unit of measure."""

    # PROTECT, not CASCADE: P1.7 requires an item referenced by packaging to
    # be un-hard-deletable (soft delete via is_active is the only path).
    item = models.ForeignKey(Item, on_delete=models.PROTECT, related_name="packagings")
    name_i18n = I18nField()
    qty_in_base = models.DecimalField(max_digits=18, decimal_places=6)
    barcode_prefix = models.CharField(max_length=20, blank=True, default="")
    is_default_purchase = models.BooleanField(default=False)
    is_default_issue = models.BooleanField(default=False)

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=models.Q(qty_in_base__gt=0),
                name="item_packaging_qty_in_base_positive",
            ),
        ]

    def __str__(self):
        return f"{self.item.sku} / {self.name_i18n.get('en', '')}"


class CustomFieldDefinition(TimeStampedModel):
    """Defines an ad-hoc field validated into Item/Lot/ItemUnit.custom_fields.

    Only ITEM is enforced in Phase 1 — Lot and ItemUnit don't exist as real
    models yet (Phase 2/10), so `applies_to` is defined for the whole set now
    (a config enum is cheap and stable) but `validate_custom_fields` is only
    ever called for ITEM until those models land.
    """

    ITEM = "ITEM"
    LOT = "LOT"
    ITEM_UNIT = "ITEM_UNIT"
    APPLIES_TO_CHOICES = [(ITEM, "Item"), (LOT, "Lot"), (ITEM_UNIT, "Item Unit")]

    TEXT = "TEXT"
    NUMBER = "NUMBER"
    DATE = "DATE"
    BOOL = "BOOL"
    CHOICE = "CHOICE"
    DATATYPE_CHOICES = [
        (TEXT, "Text"),
        (NUMBER, "Number"),
        (DATE, "Date"),
        (BOOL, "Boolean"),
        (CHOICE, "Choice"),
    ]

    applies_to = models.CharField(max_length=10, choices=APPLIES_TO_CHOICES)
    key = models.SlugField(max_length=50)
    label_i18n = I18nField()
    datatype = models.CharField(max_length=10, choices=DATATYPE_CHOICES)
    choices = models.JSONField(null=True, blank=True)
    is_required = models.BooleanField(default=False)
    is_unique = models.BooleanField(default=False)
    help_text_i18n = I18nField(blank=True, default=dict)
    display_order = models.PositiveIntegerField(default=0)
    is_active = models.BooleanField(default=True)
    # Set once generate_unique_index_migration() has written the migration
    # file for the current is_unique=True state, so re-saving the definition
    # (e.g. editing its label) doesn't regenerate the file every time.
    unique_index_generated_at = models.DateTimeField(null=True, blank=True, editable=False)

    class Meta:
        ordering = ["applies_to", "display_order", "key"]
        constraints = [
            models.UniqueConstraint(
                fields=["applies_to", "key"], name="unique_custom_field_key_per_model"
            ),
        ]

    def __str__(self):
        return f"{self.applies_to}.{self.key}"

    def clean(self):
        if self.datatype == self.CHOICE and not self.choices:
            raise ValidationError(
                {"choices": "CHOICE fields must define a non-empty list of choices."}
            )

    def save(self, *args, **kwargs):
        needs_index = self.is_unique and self.unique_index_generated_at is None
        super().save(*args, **kwargs)
        if needs_index and self.applies_to == self.ITEM:
            from apps.catalog.migration_gen import generate_unique_index_migration

            path = generate_unique_index_migration(self)
            type(self).objects.filter(pk=self.pk).update(unique_index_generated_at=timezone.now())
            self.unique_index_generated_at = timezone.now()
            self._generated_migration_path = path


def _check_datatype(definition: "CustomFieldDefinition", value) -> None:
    if definition.datatype == CustomFieldDefinition.TEXT:
        if not isinstance(value, str):
            raise ValueError("Must be text.")
    elif definition.datatype == CustomFieldDefinition.NUMBER:
        if isinstance(value, bool):
            raise ValueError("Must be a number.")
        try:
            Decimal(str(value))
        except (InvalidOperation, ValueError, TypeError):
            raise ValueError("Must be a number.") from None
    elif definition.datatype == CustomFieldDefinition.DATE:
        if not isinstance(value, str):
            raise ValueError("Must be an ISO date string (YYYY-MM-DD).")
        try:
            date.fromisoformat(value)
        except ValueError:
            raise ValueError("Must be an ISO date string (YYYY-MM-DD).") from None
    elif definition.datatype == CustomFieldDefinition.BOOL:
        if not isinstance(value, bool):
            raise ValueError("Must be true or false.")
    elif definition.datatype == CustomFieldDefinition.CHOICE:
        if value not in (definition.choices or []):
            raise ValueError(f"Must be one of {definition.choices}.")


def validate_custom_fields(applies_to: str, values: dict) -> None:
    """Validates `values` (an Item/Lot/ItemUnit.custom_fields dict) against
    the active CustomFieldDefinition rows for `applies_to`. Raises
    django.core.exceptions.ValidationError naming every failing field.
    """
    definitions = {
        d.key: d
        for d in CustomFieldDefinition.objects.filter(applies_to=applies_to, is_active=True)
    }

    errors = {}
    for key in values:
        if key not in definitions:
            errors[key] = f"Unknown custom field '{key}'."

    for key, definition in definitions.items():
        if definition.is_required and key not in values:
            errors[key] = "This field is required."

    for key, value in values.items():
        definition = definitions.get(key)
        if definition is None:
            continue
        try:
            _check_datatype(definition, value)
        except ValueError as exc:
            errors[key] = str(exc)

    if errors:
        raise ValidationError(errors)


class Identifier(TimeStampedModel):
    """CLAUDE.md §9 — one table for barcode/QR/RFID/BLE.

    No `lot` FK: Lot doesn't exist until Phase 10 and CLAUDE.md explicitly
    says not to create a stub for it. No `item_unit` FK either, for the same
    reason one turn earlier in the phase plan — ItemUnit is a Phase 2 model
    (apps.stock is still an empty shell) and P1.4's own prompt says not to
    invent scope; adding a FK to a nonexistent model would mean stubbing it.
    Flagged as a judgment call, matching how P1.3 asked for one to be
    reported rather than chosen silently — see PHASE-1-LOG.md.
    """

    BARCODE = "BARCODE"
    QR = "QR"
    RFID_EPC = "RFID_EPC"
    BLE_MAC = "BLE_MAC"
    KIND_CHOICES = [
        (BARCODE, "Barcode"),
        (QR, "QR"),
        (RFID_EPC, "RFID EPC"),
        (BLE_MAC, "BLE MAC"),
    ]
    NORMALIZED_UPPERCASE_KINDS = {RFID_EPC, BLE_MAC}

    GENERATED = "GENERATED"
    MANUFACTURER = "MANUFACTURER"
    MANUAL = "MANUAL"
    SOURCE_CHOICES = [
        (GENERATED, "Generated"),
        (MANUFACTURER, "Manufacturer"),
        (MANUAL, "Manual"),
    ]

    kind = models.CharField(max_length=10, choices=KIND_CHOICES)
    value = models.CharField(max_length=255)
    # PROTECT, not CASCADE — same reasoning as ItemPackaging.item above.
    item = models.ForeignKey(Item, on_delete=models.PROTECT, related_name="identifiers")
    is_primary = models.BooleanField(default=False)
    valid_from = models.DateTimeField(default=timezone.now)
    valid_to = models.DateTimeField(null=True, blank=True)
    issued_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    source = models.CharField(max_length=15, choices=SOURCE_CHOICES)

    class Meta:
        indexes = [models.Index(fields=["kind", "value"])]
        constraints = [
            models.UniqueConstraint(
                fields=["kind", "value"],
                condition=models.Q(valid_to__isnull=True),
                name="identifier_unique_active_kind_value",
            ),
            models.UniqueConstraint(
                fields=["item", "kind"],
                condition=models.Q(is_primary=True, valid_to__isnull=True),
                name="identifier_one_active_primary_per_item_kind",
            ),
        ]

    def __str__(self):
        return f"{self.kind}:{self.value}"

    def save(self, *args, **kwargs):
        self.value = self.value.strip()
        if self.kind in self.NORMALIZED_UPPERCASE_KINDS:
            self.value = self.value.upper()
        super().save(*args, **kwargs)


class IdentifierSequence(models.Model):
    """Singleton counter (pk=1) for generated Code128 barcode values. Global,
    unlike SkuSequence's per-category counter — barcode value uniqueness must
    hold across the whole catalog.
    """

    last_value = models.PositiveIntegerField(default=0)

    def __str__(self):
        return f"IdentifierSequence(last_value={self.last_value})"


# Physical page sizes in mm — landscape/portrait not modeled; every label
# sheet in practice is used portrait.
PAGE_SIZES_MM = {
    "A4": (Decimal("210"), Decimal("297")),
    "LETTER": (Decimal("215.9"), Decimal("279.4")),
}


class LabelTemplate(TimeStampedModel):
    A4 = "A4"
    LETTER = "LETTER"
    PAGE_SIZE_CHOICES = [(A4, "A4"), (LETTER, "Letter")]

    name = models.CharField(max_length=100, unique=True)
    page_size = models.CharField(max_length=10, choices=PAGE_SIZE_CHOICES, default=A4)
    columns = models.PositiveIntegerField()
    rows = models.PositiveIntegerField()
    label_width_mm = models.DecimalField(max_digits=6, decimal_places=2)
    label_height_mm = models.DecimalField(max_digits=6, decimal_places=2)
    margin_top_mm = models.DecimalField(max_digits=6, decimal_places=2)
    margin_left_mm = models.DecimalField(max_digits=6, decimal_places=2)
    gutter_x_mm = models.DecimalField(max_digits=6, decimal_places=2, default=Decimal("0"))
    gutter_y_mm = models.DecimalField(max_digits=6, decimal_places=2, default=Decimal("0"))
    show_sku = models.BooleanField(default=True)
    show_name = models.BooleanField(default=True)
    show_category = models.BooleanField(default=False)
    show_price = models.BooleanField(default=False)
    barcode_symbology = models.CharField(max_length=10, default="CODE128")
    barcode_height_mm = models.DecimalField(max_digits=6, decimal_places=2, default=Decimal("12.0"))
    module_width_mm = models.DecimalField(max_digits=6, decimal_places=2, default=Decimal("0.33"))
    is_active = models.BooleanField(default=True)

    class Meta:
        constraints = [
            models.CheckConstraint(condition=models.Q(columns__gt=0), name="label_template_columns_positive"),
            models.CheckConstraint(condition=models.Q(rows__gt=0), name="label_template_rows_positive"),
        ]

    def __str__(self):
        return self.name

    @property
    def labels_per_page(self) -> int:
        return self.columns * self.rows

    def clean(self):
        page_width, page_height = PAGE_SIZES_MM[self.page_size]
        content_width = self.margin_left_mm + self.columns * self.label_width_mm + (
            self.columns - 1
        ) * self.gutter_x_mm
        content_height = self.margin_top_mm + self.rows * self.label_height_mm + (
            self.rows - 1
        ) * self.gutter_y_mm
        if content_width > page_width:
            raise ValidationError(
                {"columns": f"Grid is {content_width}mm wide but {self.page_size} is only {page_width}mm."}
            )
        if content_height > page_height:
            raise ValidationError(
                {"rows": f"Grid is {content_height}mm tall but {self.page_size} is only {page_height}mm."}
            )


class CatalogImportLog(TimeStampedModel):
    """P1.11 audit summary row. `created_by`/`created_at` (from
    TimeStampedModel) already cover "who" and "when"; this just adds the
    counts and filename.
    """

    filename = models.CharField(max_length=255)
    row_count = models.PositiveIntegerField()
    created_count = models.PositiveIntegerField()
    updated_count = models.PositiveIntegerField()

    def __str__(self):
        return f"{self.filename} ({self.row_count} rows)"
