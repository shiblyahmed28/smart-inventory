"""Catalog bulk import (P1.11) — CSV/XLSX, mandatory dry run, all-or-nothing
confirm.

    dry_run(file) -> report dict, cached under report["token"] for `confirm`
    confirm(token, *, user, filename) -> applied counts, or raises ImportError

Columns: sku, name_en, name_bn, category_code, base_uom_code, tracking,
standard_cost, reorder_point, plus cf_<key> (custom fields) and
pkg_<name>=<qty> (packaging).
"""

import csv
import io
import uuid
from decimal import Decimal, DecimalException

import openpyxl
from django.core.cache import cache
from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import transaction

from apps.catalog.models import (
    CatalogImportLog,
    Category,
    CustomFieldDefinition,
    Item,
    ItemPackaging,
    UoM,
    validate_custom_fields,
)

MAX_ROWS = 5000
CACHE_TIMEOUT_SECONDS = 900  # 15 minutes — long enough to review, short enough to not accumulate
CACHE_KEY_PREFIX = "catalog_import:"

KNOWN_TRACKING = {Item.NONE, Item.LOT, Item.SERIAL}


class CatalogImportError(Exception):
    pass


def _cache_key(token: str) -> str:
    return f"{CACHE_KEY_PREFIX}{token}"


def _read_rows(file) -> list[dict]:
    name = (getattr(file, "name", "") or "").lower()
    if name.endswith(".xlsx"):
        workbook = openpyxl.load_workbook(file, data_only=True, read_only=True)
        sheet = workbook.active
        rows_iter = sheet.iter_rows(values_only=True)
        try:
            header = [str(cell).strip() if cell is not None else "" for cell in next(rows_iter)]
        except StopIteration:
            return []
        rows = []
        for raw in rows_iter:
            if raw is None or all(cell is None for cell in raw):
                continue
            row = {}
            for i, key in enumerate(header):
                if not key:
                    continue
                value = raw[i] if i < len(raw) else None
                row[key] = "" if value is None else str(value).strip()
            rows.append(row)
        return rows

    text = file.read().decode("utf-8-sig")
    reader = csv.DictReader(io.StringIO(text))
    rows = []
    for raw_row in reader:
        rows.append({k: (v or "").strip() for k, v in raw_row.items() if k})
    return rows


def _parse_decimal(raw: str):
    if not raw:
        return None, None
    try:
        return Decimal(raw), None
    except DecimalException:
        return None, "Must be a number."


def _process_row(row_number: int, row: dict, *, category_codes: set, uom_codes: set) -> dict:
    errors = {}

    sku = row.get("sku", "")
    name_en = row.get("name_en", "")
    name_bn = row.get("name_bn", "")
    category_code = row.get("category_code", "")
    base_uom_code = row.get("base_uom_code", "")
    tracking = (row.get("tracking") or Item.NONE).upper()

    if not name_en:
        errors["name_en"] = "Required."
    if not category_code:
        errors["category_code"] = "Required."
    elif category_code not in category_codes:
        errors["category_code"] = f"Unknown category_code '{category_code}'."
    if not base_uom_code:
        errors["base_uom_code"] = "Required."
    elif base_uom_code not in uom_codes:
        errors["base_uom_code"] = f"Unknown base_uom_code '{base_uom_code}'."
    if tracking not in KNOWN_TRACKING:
        errors["tracking"] = "Must be one of NONE, LOT, SERIAL."

    standard_cost, cost_error = _parse_decimal(row.get("standard_cost", ""))
    if cost_error:
        errors["standard_cost"] = cost_error

    reorder_point, reorder_error = _parse_decimal(row.get("reorder_point", ""))
    if reorder_error:
        errors["reorder_point"] = reorder_error

    custom_fields = {}
    packagings = []
    for key, value in row.items():
        if not value:
            continue
        if key.startswith("cf_"):
            custom_fields[key[len("cf_") :]] = value
        elif key.startswith("pkg_"):
            qty, qty_error = _parse_decimal(value)
            if qty_error or qty is None or qty <= 0:
                errors[key] = "Packaging quantity must be a positive number."
            else:
                packagings.append({"name": key[len("pkg_") :], "qty_in_base": str(qty)})

    if custom_fields:
        try:
            validate_custom_fields(CustomFieldDefinition.ITEM, custom_fields)
        except DjangoValidationError as exc:
            detail = exc.message_dict if hasattr(exc, "message_dict") else {"detail": exc.messages}
            for field, messages in detail.items():
                errors[f"cf_{field}"] = messages if isinstance(messages, str) else "; ".join(messages)

    action = "update" if sku and Item.objects.filter(sku=sku).exists() else "create"

    return {
        "row_number": row_number,
        "status": "error" if errors else action,
        "errors": errors,
        "data": {
            "sku": sku,
            "name_en": name_en,
            "name_bn": name_bn,
            "category_code": category_code,
            "base_uom_code": base_uom_code,
            "tracking": tracking,
            "standard_cost": str(standard_cost) if standard_cost is not None else None,
            "reorder_point": str(reorder_point) if reorder_point is not None else None,
            "custom_fields": custom_fields,
            "packagings": packagings,
        },
    }


def dry_run(file) -> dict:
    """Parses and validates `file`, writing nothing. Returns a report with a
    `token` that `confirm()` uses to apply the same parsed rows.
    """
    rows = _read_rows(file)
    if len(rows) > MAX_ROWS:
        raise CatalogImportError(
            f"File has {len(rows)} rows; the limit is {MAX_ROWS} per file. Split it and import "
            "in batches."
        )

    category_codes = set(Category.objects.values_list("code", flat=True))
    uom_codes = set(UoM.objects.values_list("code", flat=True))

    processed = [
        _process_row(i + 1, row, category_codes=category_codes, uom_codes=uom_codes)
        for i, row in enumerate(rows)
    ]

    counts = {"create": 0, "update": 0, "error": 0}
    for row in processed:
        counts[row["status"]] += 1

    token = uuid.uuid4().hex
    cache.set(_cache_key(token), processed, timeout=CACHE_TIMEOUT_SECONDS)

    return {"token": token, "rows": processed, "counts": counts}


@transaction.atomic
def confirm(token: str, *, user, filename: str) -> dict:
    processed = cache.get(_cache_key(token))
    if processed is None:
        raise CatalogImportError("This import has expired or was already applied. Re-upload the file.")

    if any(row["status"] == "error" for row in processed):
        raise CatalogImportError("This import contains errors — nothing was applied. Fix and re-upload.")

    categories_by_code = {c.code: c for c in Category.objects.all()}
    uoms_by_code = {u.code: u for u in UoM.objects.all()}

    created_count = 0
    updated_count = 0

    for row in processed:
        data = row["data"]
        category = categories_by_code[data["category_code"]]
        base_uom = uoms_by_code[data["base_uom_code"]]
        name_i18n = {"en": data["name_en"]}
        if data["name_bn"]:
            name_i18n["bn"] = data["name_bn"]

        if row["status"] == "update":
            item = Item.objects.get(sku=data["sku"])
            item.name_i18n = name_i18n
            item.category = category
            item.base_uom = base_uom
            item.tracking = data["tracking"]
            item.standard_cost = data["standard_cost"]
            item.reorder_point = data["reorder_point"]
            item.custom_fields = data["custom_fields"]
            item.save()
            updated_count += 1
        else:
            item = Item.objects.create(
                sku=data["sku"] or "",
                name_i18n=name_i18n,
                category=category,
                base_uom=base_uom,
                tracking=data["tracking"],
                standard_cost=data["standard_cost"],
                reorder_point=data["reorder_point"],
                custom_fields=data["custom_fields"],
            )
            created_count += 1

        for pkg in data["packagings"]:
            existing = ItemPackaging.objects.filter(item=item, name_i18n__en=pkg["name"]).first()
            if existing:
                existing.qty_in_base = pkg["qty_in_base"]
                existing.save(update_fields=["qty_in_base", "updated_at", "updated_by"])
            else:
                ItemPackaging.objects.create(
                    item=item,
                    name_i18n={"en": pkg["name"]},
                    qty_in_base=pkg["qty_in_base"],
                )

    log = CatalogImportLog.objects.create(
        filename=filename,
        row_count=len(processed),
        created_count=created_count,
        updated_count=updated_count,
    )
    # TimeStampedModel.save() already sets created_by from the request
    # middleware's thread-local when called through the API view; set it
    # explicitly too so `confirm()` also records who ran it when called
    # directly (e.g. from a script or a test), not only via a live request.
    if user is not None and getattr(user, "is_authenticated", False) and log.created_by_id is None:
        log.created_by = user
        log.save(update_fields=["created_by"])
    cache.delete(_cache_key(token))

    return {"created": created_count, "updated": updated_count, "total": len(processed)}
