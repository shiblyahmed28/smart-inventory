from django.core.exceptions import ValidationError
from django.db import models

from apps.core.i18n import I18nField
from apps.core.models import TimeStampedModel
from apps.core.scoping import ScopedQuerySet


class Warehouse(TimeStampedModel):
    code = models.CharField(max_length=20, unique=True)
    name_i18n = I18nField()
    address_i18n = I18nField(blank=True, default=dict)
    is_active = models.BooleanField(default=True)

    # A warehouse scopes itself: "is this row's id in the accessible set".
    WAREHOUSE_PATH = "id"
    objects = ScopedQuerySet.as_manager()

    def __str__(self):
        return self.code


class LocationQuerySet(ScopedQuerySet):
    def _scope_q(self, ids):
        # TRANSIT/QUARANTINE/DAMAGED/SCRAP are virtual locations (warehouse=NULL)
        # shared across the whole deployment — visible regardless of warehouse
        # access, by explicit OR rather than as an accident of the filter.
        return models.Q(warehouse_id__in=ids) | models.Q(warehouse_id__isnull=True)


class Location(TimeStampedModel):
    ZONE = "ZONE"
    SHED = "SHED"
    RACK = "RACK"
    SHELF = "SHELF"
    BIN = "BIN"
    RECEIVING = "RECEIVING"
    STAGING = "STAGING"
    TRANSIT = "TRANSIT"
    QUARANTINE = "QUARANTINE"
    DAMAGED = "DAMAGED"
    SCRAP = "SCRAP"

    KIND_CHOICES = [
        (ZONE, "Zone"),
        (SHED, "Shed"),
        (RACK, "Rack"),
        (SHELF, "Shelf"),
        (BIN, "Bin"),
        (RECEIVING, "Receiving"),
        (STAGING, "Staging"),
        (TRANSIT, "Transit"),
        (QUARANTINE, "Quarantine"),
        (DAMAGED, "Damaged"),
        (SCRAP, "Scrap"),
    ]
    VIRTUAL_KINDS = {TRANSIT, QUARANTINE, DAMAGED, SCRAP}

    warehouse = models.ForeignKey(
        Warehouse, null=True, blank=True, on_delete=models.PROTECT, related_name="locations"
    )
    parent = models.ForeignKey(
        "self", null=True, blank=True, on_delete=models.PROTECT, related_name="children"
    )
    code = models.CharField(max_length=50)
    name_i18n = I18nField()
    kind = models.CharField(max_length=20, choices=KIND_CHOICES)
    capacity = models.DecimalField(max_digits=18, decimal_places=6, null=True, blank=True)
    is_active = models.BooleanField(default=True)
    path = models.TextField(db_index=True, editable=False)

    WAREHOUSE_PATH = "warehouse_id"
    objects = LocationQuerySet.as_manager()

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=~models.Q(pk=models.F("parent_id")),
                name="location_not_own_parent",
            ),
        ]

    def __str__(self):
        return self.path or self.code

    def clean(self):
        if self.parent_id is not None:
            if self.pk is not None and self.parent_id == self.pk:
                raise ValidationError({"parent": "A location cannot be its own parent."})
            if self.parent.warehouse_id != self.warehouse_id:
                raise ValidationError(
                    {"parent": "A location's parent must belong to the same warehouse."}
                )

    def save(self, *args, **kwargs):
        old_path = None
        if self.pk:
            old_path = (
                Location.objects.filter(pk=self.pk).values_list("path", flat=True).first()
            )

        if self.parent_id:
            prefix = self.parent.path
        elif self.warehouse_id:
            prefix = self.warehouse.code
        else:
            prefix = None
        self.path = f"{prefix}/{self.code}" if prefix else self.code

        super().save(*args, **kwargs)

        if old_path is not None and old_path != self.path:
            self._cascade_path_update(old_path, self.path)

    def _cascade_path_update(self, old_path, new_path):
        prefix = f"{old_path}/"
        for descendant in Location.objects.filter(path__startswith=prefix):
            updated_path = new_path + descendant.path[len(old_path) :]
            Location.objects.filter(pk=descendant.pk).update(path=updated_path)

    def descendants(self):
        return Location.objects.filter(path__startswith=f"{self.path}/")

    def ancestors(self):
        result = []
        node = self.parent
        while node is not None:
            result.append(node)
            node = node.parent
        return list(reversed(result))
