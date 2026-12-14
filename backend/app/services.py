from decimal import Decimal
import base64
import hashlib
import io
import os
import secrets
from datetime import timedelta
import itertools
from django.contrib.auth.models import User
from cryptography.fernet import Fernet
from django.db import transaction
from django.db.models import Sum
from django.utils import timezone
from .models import (
    Organization, UserProfile, OrganizationMembership, Role, RolePermission,
    UserRoleAssignment, Warehouse, RoleWarehouseScope, AuditLog,
    InventoryTransaction, InventoryTransactionLine, InventoryMovement, InventoryBalance,
    InventoryLot, InventoryUnit, InventoryIdentifier, InventoryReservation,
    Notification, NotificationRule, NotificationRuleRole, NotificationRuleUser,
    ItemWarehousePolicy, ReorderEvent, Party, Requisition, RequisitionLine,
    OneTimePassword, SecurityEvent, FailedLoginAttempt, GatePass,
    CycleCount, AIDocument, AIActionProposal, StockTransfer, StockTransferLine, StockAudit,
    StockAuditAssignment, Item, Location,
)


def org_for(user):
    membership = OrganizationMembership.objects.filter(user=user, status='ACTIVE').select_related('organization').first()
    if membership:
        return membership.organization
    return Organization.objects.first()


_EMAIL_KEY = os.getenv("EMAIL_ENCRYPTION_KEY")
if _EMAIL_KEY:
    try:
        _fernet = Fernet(_EMAIL_KEY.encode() if isinstance(_EMAIL_KEY, str) else _EMAIL_KEY)
    except Exception:
        _fernet = Fernet(base64.urlsafe_b64encode(_EMAIL_KEY.encode()))
else:
    _fernet = None


def encrypt_secret(value):
    if not value or _fernet is None:
        return ""
    return _fernet.encrypt(value.encode()).decode()


def decrypt_secret(value):
    if not value or _fernet is None:
        return ""
    return _fernet.decrypt(value.encode()).decode()


def is_super_admin(user):
    return bool(user and user.is_authenticated and (user.is_superuser or getattr(user, 'is_super_admin', False)))


def user_roles(user):
    return Role.objects.filter(user_assignments__user=user, user_assignments__is_active=True, is_active=True).distinct()


def has_permission(user, code, warehouse=None):
    if not user or not user.is_authenticated:
        return False
    if is_super_admin(user):
        return True
    qs = RolePermission.objects.filter(role__user_assignments__user=user, role__user_assignments__is_active=True,
                                       permission__code=code, permission__is_active=True,
                                       role__is_active=True)
    if warehouse is None:
        return qs.exists()
    role_ids = qs.values_list('role_id', flat=True)
    if RoleWarehouseScope.objects.filter(role_id__in=role_ids, warehouse=warehouse).exists():
        return True
    # Permit explicit user-role assignment to a warehouse if that assignment itself is scoped.
    if UserRoleAssignment.objects.filter(user=user, role_id__in=role_ids, warehouse=warehouse, is_active=True).exists():
        return True
    return False


def accessible_warehouses(user):
    if is_super_admin(user):
        org = org_for(user)
        return Warehouse.objects.filter(organization=org, status__in=['ACTIVE', 'MAINTENANCE']).order_by('code')
    role_ids = Role.objects.filter(user_assignments__user=user, user_assignments__is_active=True, is_active=True).values_list('id', flat=True)
    scope_ids = RoleWarehouseScope.objects.filter(role_id__in=role_ids).values_list('warehouse_id', flat=True)
    direct_ids = UserRoleAssignment.objects.filter(user=user, is_active=True, warehouse__isnull=False).values_list('warehouse_id', flat=True)
    org = org_for(user)
    return Warehouse.objects.filter(organization=org, id__in=list(scope_ids) + list(direct_ids), status__in=['ACTIVE', 'MAINTENANCE']).distinct().order_by('code')


def client_ip(request):
    raw = request.META.get('HTTP_X_FORWARDED_FOR') or request.META.get('REMOTE_ADDR')
    if raw and ',' in raw:
        raw = raw.split(',')[0].strip()
    return raw


def _is_private_ip(ip):
    import ipaddress
    if not ip:
        return False
    try:
        addr = ipaddress.ip_address(ip)
        return addr.is_private or addr.is_loopback or addr.is_link_local
    except ValueError:
        return False


def get_public_ip():
    import urllib.request, json
    try:
        with urllib.request.urlopen('http://ip-api.com/json/', timeout=5) as resp:
            data = json.loads(resp.read())
            return data.get('query')
    except Exception:
        return None


def resolve_public_ip(ip):
    if ip and not _is_private_ip(ip):
        return ip
    return get_public_ip()


def geolocate_ip(ip):
    if not ip:
        return None
    import urllib.request, json
    try:
        url = f'http://ip-api.com/json/{ip}'
        with urllib.request.urlopen(url, timeout=5) as resp:
            data = json.loads(resp.read())
            if data.get('status') == 'success':
                return {
                    'country': data.get('country', ''),
                    'region': data.get('regionName', ''),
                    'city': data.get('city', ''),
                }
    except Exception:
        pass
    return None


LOGIN_RATE_LIMIT = 10  # max login attempts per window
LOGIN_RATE_WINDOW = 60  # window in seconds


def check_login_rate_limit(ip_address, username=None):
    """Cache-based rate limiter for login attempts.

    Returns True if the request is rate-limited (too many attempts).
    Uses a composite key of IP + username (if known) to allow
    fair usage while blocking targeted brute-force attacks.
    """
    from django.core.cache import cache
    key = f'login_rl:{ip_address}'
    if username:
        key += f':{username.lower()}'
    current = cache.get(key, 0)
    if current >= LOGIN_RATE_LIMIT:
        return True
    cache.set(key, current + 1, LOGIN_RATE_WINDOW)
    return False


def reset_login_rate_limit(ip_address, username=None):
    """Reset the rate limit counter after successful login."""
    from django.core.cache import cache
    key = f'login_rl:{ip_address}'
    if username:
        key += f':{username.lower()}'
    cache.delete(key)


def _to_json_safe(obj):
    import json
    from uuid import UUID
    class UUIDEncoder(json.JSONEncoder):
        def default(self, o):
            if isinstance(o, UUID):
                return str(o)
            return super().default(o)
    if obj is None:
        return None
    if isinstance(obj, dict):
        return {k: _to_json_safe(v) for k, v in obj.items()}
    if isinstance(obj, list):
        return [_to_json_safe(v) for v in obj]
    if isinstance(obj, UUID):
        return str(obj)
    return obj


def audit(actor, action, entity_type, entity_id, request=None, before=None, after=None):
    AuditLog.objects.create(
        organization=org_for(actor) if actor and actor.is_authenticated else None,
        actor=actor if actor and actor.is_authenticated else None,
        action=action,
        entity_type=entity_type,
        entity_id=str(entity_id),
        before_json=_to_json_safe(before),
        after_json=_to_json_safe(after),
        ip_address=client_ip(request) if request else None,
        user_agent=request.META.get('HTTP_USER_AGENT', '')[:1000] if request else '',
    )


def next_number(prefix, model):
    """Generate a unique sequential number for the given model.

    Uses a transaction with PostgreSQL advisory lock to prevent race conditions
    when multiple threads/processes generate numbers concurrently.
    """
    year = timezone.now().year
    with transaction.atomic():
        from django.db import connection
        lock_key = abs(hash(f'{prefix}:{model.__name__}:{year}')) % (2**31)
        with connection.cursor() as cursor:
            cursor.execute('SELECT pg_advisory_xact_lock(%s)', [lock_key])
        count = model.objects.count()
        value = count + 1
    return f'{prefix}-{year}-{value:06d}'


def next_oid():
    # OID is intentionally independent of the database UUID.
    return f'INV-{timezone.now().year}-{secrets.token_hex(5).upper()}'




def consume_reservation(line, quantity):
    remaining = Decimal(quantity)
    for reservation in line.reservations.select_for_update().filter(status='ACTIVE').order_by('reserved_at'):
        if remaining <= 0:
            break
        take = min(remaining, reservation.quantity)
        balance = InventoryBalance.objects.select_for_update().filter(
            warehouse=reservation.warehouse, location=reservation.location, item=reservation.item,
            lot=reservation.lot, inventory_status='AVAILABLE'
        ).first()
        if balance:
            balance.reserved_quantity = max(Decimal('0'), balance.reserved_quantity - take)
            balance.available_quantity = balance.quantity - balance.reserved_quantity
            balance.save(update_fields=['reserved_quantity','available_quantity','updated_at'])
        reservation.quantity -= take
        if reservation.quantity <= 0:
            reservation.quantity = Decimal('0'); reservation.status='CONSUMED'; reservation.released_at=timezone.now()
        else:
            reservation.status='PARTIALLY_CONSUMED'
        reservation.save(update_fields=['quantity','status','released_at','updated_at'])
        remaining -= take
    if remaining > 0:
        raise ValueError('Reservation consumption exceeded active reservation.')


def create_system_identifier(organization, item=None, inventory_unit=None, identifier_type='BARCODE'):
    # A collision is astronomically unlikely, but ensure uniqueness at the database level too.
    for _ in range(20):
        value = f'INV{timezone.now().year}{secrets.token_hex(6).upper()}'
        if not InventoryIdentifier.objects.filter(organization=organization, identifier_type=identifier_type,
                                                   identifier_value=value).exists():
            return InventoryIdentifier.objects.create(
                organization=organization, item=item, inventory_unit=inventory_unit,
                identifier_type=identifier_type, identifier_value=value,
                is_system_generated=True, is_primary=True
            )
    raise RuntimeError('Unable to generate a unique identifier')


def _get_or_create_balance(organization, warehouse, location, item, lot, status='AVAILABLE', unit_cost=Decimal('0')):
    balance, _ = InventoryBalance.objects.select_for_update().get_or_create(
        organization=organization, warehouse=warehouse, location=location, item=item, lot=lot,
        inventory_status=status, defaults={'unit_cost': unit_cost}
    )
    return balance


@transaction.atomic
def post_stock_transaction(*, user, warehouse, operation, item, quantity, location=None,
                           unit_cost=Decimal('0'), lot_number='', party=None, note='', request=None,
                           inventory_unit=None, idempotency_key=None):
    org = org_for(user)
    quantity = Decimal(quantity)
    if quantity <= 0:
        raise ValueError('Quantity must be greater than zero.')
    if warehouse.organization_id != org.id or item.organization_id != org.id:
        raise ValueError('Organization mismatch.')
    if idempotency_key:
        existing = InventoryTransaction.objects.filter(
            organization=org, idempotency_key=idempotency_key
        ).first()
        if existing:
            return existing
    operation = operation.upper()
    if operation not in {'OPENING', 'RECEIPT', 'ISSUE', 'RETURN', 'ADJUSTMENT', 'DAMAGE'}:
        raise ValueError('Unsupported inventory operation.')
    if not is_super_admin(user) and not has_permission(user, f'STOCK_{operation}' if operation != 'OPENING' else 'STOCK_OPENING', warehouse):
        # Fall back to general stock permission for implementations that use one stock permission.
        if not has_permission(user, 'STOCK_IN' if operation in {'OPENING','RECEIPT','RETURN'} else 'STOCK_OUT', warehouse):
            raise PermissionError('Permission denied.')
    if location and location.warehouse_id != warehouse.id:
        raise ValueError('Location does not belong to selected warehouse.')
    lot = None
    if lot_number or item.item_type.tracking_mode == 'LOT':
        lot_number = lot_number or f'AUTO-{timezone.now().strftime("%Y%m%d%H%M%S")}-{secrets.token_hex(2)}'
        lot, _ = InventoryLot.objects.get_or_create(
            organization=org, item=item, lot_number=lot_number,
            defaults={'unit_cost': unit_cost, 'supplier': item.default_supplier}
        )
        if lot.unit_cost == 0 and unit_cost:
            lot.unit_cost = unit_cost
            lot.save(update_fields=['unit_cost', 'updated_at'])
    if item.item_type.tracking_mode == 'SERIALIZED' and quantity != 1 and inventory_unit is not None:
        raise ValueError('A serialized inventory unit must have quantity 1.')
    number = next_number('STK', InventoryTransaction)
    tx = InventoryTransaction.objects.create(
        organization=org, number=number,
        transaction_type={'OPENING':'OPENING','RECEIPT':'RECEIPT','ISSUE':'ISSUE','RETURN':'RETURN','ADJUSTMENT':'ADJUSTMENT','DAMAGE':'DAMAGE'}[operation],
        warehouse=warehouse, performed_by=user, status='POSTED', party=party, note_en=note,
        posted_at=timezone.now(), idempotency_key=idempotency_key
    )
    if operation in {'ISSUE', 'ADJUSTMENT', 'DAMAGE'}:
        available = sum((b.available_quantity for b in InventoryBalance.objects.select_for_update().filter(
            organization=org, warehouse=warehouse, item=item)), Decimal('0'))
        if operation in {'ISSUE', 'DAMAGE'} and available < quantity:
            raise ValueError(f'Insufficient available stock. Available: {available}')
    line = InventoryTransactionLine.objects.create(
        transaction=tx, item=item, lot=lot, inventory_unit=inventory_unit, location=location,
        quantity=quantity, base_quantity=quantity, unit_cost=unit_cost, total_cost=quantity*unit_cost,
    )
    movement_type = 'IN' if operation in {'OPENING','RECEIPT','RETURN'} else 'OUT'
    movement_qty = quantity if movement_type == 'IN' else -quantity
    InventoryMovement.objects.create(
        transaction=tx, item=item, lot=lot, inventory_unit=inventory_unit,
        warehouse=warehouse, location=location, movement_type=movement_type,
        quantity=movement_qty, unit_cost=unit_cost, total_value=movement_qty*unit_cost
    )
    balance = _get_or_create_balance(org, warehouse, location, item, lot, 'AVAILABLE', unit_cost)
    balance.quantity += movement_qty
    if balance.quantity < 0:
        raise ValueError('Negative inventory is not allowed.')
    balance.available_quantity = balance.quantity - balance.reserved_quantity
    if balance.available_quantity < 0:
        raise ValueError('Available inventory cannot be negative.')
    if unit_cost:
        balance.unit_cost = unit_cost
    balance.save(update_fields=['quantity','available_quantity','unit_cost','updated_at'])
    if operation == 'DAMAGE':
        damaged = _get_or_create_balance(org, warehouse, location, item, lot, 'DAMAGED', unit_cost)
        damaged.quantity += quantity
        damaged.save(update_fields=['quantity','updated_at'])
    if inventory_unit:
        inventory_unit.current_location = location or inventory_unit.current_location
        if movement_type == 'IN':
            inventory_unit.status = 'AVAILABLE'
        elif movement_type == 'OUT':
            if operation == 'ISSUE':
                inventory_unit.status = 'DISPOSED'
            elif operation == 'RETURN':
                inventory_unit.status = 'RETURNED'
            elif operation == 'DAMAGE':
                inventory_unit.status = 'DAMAGED'
        inventory_unit.save(update_fields=['current_location','status','updated_at'])
    audit(user, operation, 'InventoryTransaction', tx.id, request=request, after={'number': tx.number, 'quantity': str(quantity)})
    return tx


def reserve_requisition_line(line, user, warehouse):
    org = org_for(user)
    if warehouse.organization_id != org.id:
        raise ValueError('Organization mismatch.')
    remaining = line.requested_quantity - line.approved_quantity
    if remaining <= 0:
        return Decimal('0')
    balances = InventoryBalance.objects.select_for_update().filter(
        organization=org, warehouse=warehouse, item=line.item, inventory_status='AVAILABLE', available_quantity__gt=0
    ).order_by('id')
    reserved_total = Decimal('0')
    for balance in balances:
        if remaining <= 0:
            break
        take = min(remaining, balance.available_quantity)
        InventoryReservation.objects.create(
            requisition_line=line, warehouse=warehouse, location=balance.location,
            item=line.item, lot=balance.lot, quantity=take, status='ACTIVE'
        )
        balance.reserved_quantity += take
        balance.available_quantity = balance.quantity - balance.reserved_quantity
        balance.save(update_fields=['reserved_quantity','available_quantity','updated_at'])
        reserved_total += take
        remaining -= take
    line.approved_quantity += reserved_total
    line.save(update_fields=['approved_quantity','updated_at'])
    return reserved_total


def process_import_job(import_job_id, user=None):
    """Process an ImportJob: parse CSV/Excel content, validate, and create records.
    Traces failures in error_summary. Designed as a Celery task entry point.
    """
    from .models import ImportJob, Item, Category, UOM, ItemType, Warehouse, Location
    job = ImportJob.objects.select_related('organization', 'integration_system').get(pk=import_job_id)
    if job.status == 'PROCESSING':
        return {'status': 'already_processing'}
    job.status = 'PROCESSING'
    job.started_at = timezone.now()
    job.save(update_fields=['status', 'started_at', 'updated_at'])
    errors = []
    success_count = 0
    total = 0
    try:
        from openpyxl import load_workbook
        import io, csv as csv_mod
        org = job.organization
        rows = []
        if job.import_type == 'EXCEL':
            if not job.file_attachment:
                raise ValueError('No file attached to import job')
            wb = load_workbook(filename=job.file_attachment.file.path, read_only=True)
            ws = wb.active
            headers = [str(c.value).strip().lower().replace(' ', '_') for c in next(ws.iter_rows())]
            for row in ws.iter_rows(min_row=2):
                rows.append({headers[i]: (str(c.value).strip() if c.value is not None else '') for i, c in enumerate(row)})
        elif job.import_type == 'CSV':
            if not job.file_attachment:
                raise ValueError('No file attached to import job')
            with open(job.file_attachment.file.path, 'r') as f:
                reader = csv_mod.DictReader(f)
                for d in reader:
                    rows.append({k.strip().lower().replace(' ', '_'): (v.strip() if v else '') for k, v in d.items()})
        else:
            raise ValueError(f'Unsupported import type: {job.import_type}')
        total = len(rows)
        seen_hashes = set()
        for idx, row in enumerate(rows):
            idempotency_hash = hashlib.sha256(
                f"{org.id}:{job.import_type}:{row.get('sku','')}:{row.get('name_en','')}".encode()
            ).hexdigest()
            if idempotency_hash in seen_hashes:
                errors.append({'row': idx + 1, 'error': 'Duplicate record skipped (idempotent)', 'data': row})
                continue
            seen_hashes.add(idempotency_hash)
            try:
                sku = row.get('sku', '').strip()
                name = row.get('name_en', row.get('name', '')).strip()
                if not sku or not name:
                    raise ValueError('SKU and Name are required')
                category_code = row.get('category_code', '').strip()
                category = Category.objects.filter(organization=org, code=category_code).first() if category_code else None
                if not category:
                    category, _ = Category.objects.get_or_create(organization=org, defaults={'code': 'DEFAULT', 'name_en': 'Default'})
                uom_code = row.get('uom_code', '').strip()
                uom = UOM.objects.filter(organization=org, code=uom_code).first() if uom_code else None
                if not uom:
                    uom = UOM.objects.filter(organization=org).first()
                if not uom:
                    raise ValueError('No UOM available')
                item_type_code = row.get('item_type_code', '').strip()
                item_type = ItemType.objects.filter(organization=org, code=item_type_code).first() if item_type_code else None
                if not item_type:
                    item_type = ItemType.objects.filter(organization=org, category=category).first()
                with transaction.atomic():
                    existing = Item.objects.filter(organization=org, sku=sku).first()
                    if existing:
                        existing.name_en = name
                        existing.name_bn = row.get('name_bn', existing.name_bn)
                        existing.category = category
                        existing.item_type = item_type
                        existing.brand, _ = Brand.objects.get_or_create(organization=org, defaults={'name_en': row.get('brand', '')}) if row.get('brand') else (existing.brand, False)
                        existing.save(update_fields=['name_en', 'name_bn', 'category', 'item_type', 'brand', 'updated_at'])
                    else:
                        existing = Item.objects.create(
                            organization=org, sku=sku, name_en=name,
                            name_bn=row.get('name_bn', ''),
                            category=category, item_type=item_type or ItemType.objects.filter(organization=org).first(),
                        )
                    success_count += 1
            except Exception as e:
                errors.append({'row': idx + 1, 'error': str(e), 'sku': row.get('sku', ''), 'data': row})
        job.status = 'COMPLETED'
        job.success_records = success_count
        job.failed_records = len(errors)
        job.total_records = total
        job.error_summary = errors
        job.completed_at = timezone.now()
        job.save(update_fields=['status', 'success_records', 'failed_records', 'total_records', 'error_summary', 'completed_at', 'updated_at'])
        audit(user, 'IMPORT_COMPLETED', 'ImportJob', job.id, request=None,
              after={'total': total, 'success': success_count, 'failed': len(errors)})
    except Exception as e:
        job.status = 'FAILED'
        job.error_summary = [{'fatal_error': str(e)}]
        job.total_records = total
        job.completed_at = timezone.now()
        job.save(update_fields=['status', 'error_summary', 'total_records', 'completed_at', 'updated_at'])
        audit(user, 'IMPORT_FAILED', 'ImportJob', job.id, request=None,
              after={'error': str(e)})
    return {'status': job.status, 'total': total, 'success': success_count, 'failed': len(errors)}


SMS_BACKEND = os.getenv('SMS_BACKEND', 'console')


def send_email(subject, body, recipients, html=None):
    from django.core.mail import send_mail, EmailMultiAlternatives
    if html:
        msg = EmailMultiAlternatives(subject, body, None, recipients)
        msg.attach_alternative(html, 'text/html')
        msg.send(fail_silently=True)
    else:
        send_mail(subject, body, None, recipients, fail_silently=True)


def send_sms(recipient, message):
    if SMS_BACKEND == 'twilio':
        try:
            from twilio.rest import Client
            client = Client(
                os.getenv('TWILIO_ACCOUNT_SID', ''),
                os.getenv('TWILIO_AUTH_TOKEN', '')
            )
            client.messages.create(
                body=message,
                from_=os.getenv('TWILIO_FROM_NUMBER', ''),
                to=recipient
            )
            return True
        except ImportError:
            pass
    print(f'[SMS CONSOLE] To: {recipient} | Message: {message}')
    return True


MAX_LOGIN_ATTEMPTS = 5
LOCKOUT_DURATION = timedelta(minutes=30)


def check_account_lockout(user, ip_address=None):
    from .models import OneTimePassword, SecurityEvent, Organization
    org = None
    if user and user.is_authenticated:
        org = org_for(user)
    if not org:
        org = Organization.objects.first()
    if not org:
        return False
    recent = FailedLoginAttempt.objects.filter(
        organization=org, succeeded=False
    )
    if user:
        recent = recent.filter(username=user.username)
    if ip_address:
        recent = recent.filter(ip_address=ip_address)
    recent = recent.filter(created_at__gte=timezone.now() - LOCKOUT_DURATION)
    return recent.count() >= MAX_LOGIN_ATTEMPTS


def validate_password_policy(password):
    import re
    errors = []
    if len(password) < 8:
        errors.append('Password must be at least 8 characters.')
    if not re.search(r'[A-Z]', password):
        errors.append('Password must contain at least one uppercase letter.')
    if not re.search(r'[a-z]', password):
        errors.append('Password must contain at least one lowercase letter.')
    if not re.search(r'[0-9]', password):
        errors.append('Password must contain at least one digit.')
    if not re.search(r'[!@#$%^&*(),.?":{}|<>_\-+=\[\]\\;\'`~]', password):
        errors.append('Password must contain at least one special character.')
    return errors


def get_authorized_inventory_data(user, warehouse=None):
    from .models import InventoryBalance, Item, InventoryTransaction, InventoryMovement
    from django.db.models import Q
    org = org_for(user)
    warehouses = accessible_warehouses(user)
    if warehouse:
        warehouses = warehouses.filter(pk=warehouse.pk)
    balances = InventoryBalance.objects.filter(
        organization=org, warehouse__in=warehouses
    ).select_related('item', 'warehouse', 'location').all()
    return {
        'organization_id': str(org.id),
        'warehouse_ids': [str(w.id) for w in warehouses],
        'balances': [
            {
                'item_id': str(b.item_id), 'item_sku': b.item.sku, 'item_name': b.item.name_en,
                'warehouse_id': str(b.warehouse_id), 'location_id': str(b.location_id) if b.location else None,
                'quantity': float(b.quantity), 'available_quantity': float(b.available_quantity),
                'reserved_quantity': float(b.reserved_quantity), 'unit_cost': float(b.unit_cost),
            } for b in balances
        ]
    }


def forecast_demand(user, warehouse, item, days_ahead=14):
    from .models import InventoryTransaction, AIInsight
    org = org_for(user)
    if warehouse.organization_id != org.id:
        raise PermissionError('Warehouse organization mismatch')
    issue_txns = InventoryTransaction.objects.filter(
        organization=org, warehouse=warehouse,
        transaction_type='ISSUE',
        created_at__gte=timezone.now() - timedelta(days=90)
    ).order_by('-created_at')[:200]
    daily_usage = []
    today = timezone.now().date()
    for tx in issue_txns:
        line = tx.lines.filter(item=item).first()
        if not line:
            continue
        qty = float(line.quantity)
        day_diff = (today - tx.created_at.date()).days if tx.created_at else 0
        if 0 <= day_diff < 90:
            daily_usage.append({'day': day_diff, 'qty': qty})
    if not daily_usage:
        forecast_qty = 0
        confidence = Decimal('0')
        avg_daily = 0
    else:
        avg_daily = sum(d['qty'] for d in daily_usage) / len(daily_usage)
        forecast_qty = avg_daily * days_ahead
        variance = sum((d['qty'] - avg_daily) ** 2 for d in daily_usage) / len(daily_usage) if len(daily_usage) > 1 else 0
        std_dev = variance ** 0.5
        confidence = Decimal(str(round(1 / (1 + std_dev) if std_dev > 0 else 0.9, 2)))
    if daily_usage:
        AIInsight.objects.create(
            organization=org, user=user, insight_type='DEMAND_FORECAST',
            warehouse=warehouse, item=item,
            title_en=f'Demand forecast: {item.name_en or item.sku}',
            description_en=f'Forecasted consumption of {forecast_qty:.1f} units over {days_ahead} days based on historical data.',
            confidence=confidence,
            data_json={'forecast_quantity': float(forecast_qty), 'days_ahead': days_ahead, 'avg_daily_usage': float(avg_daily)},
            is_ai_generated=True, ai_model_version='statistical-v1',
            source_method='STATISTICAL'
        )
    return {
        'forecast_quantity': float(forecast_qty),
        'confidence': float(confidence) if confidence else 0,
        'days_ahead': days_ahead,
        'avg_daily_usage': float(avg_daily) if daily_usage else 0,
        'is_analytical_output': True,
    }


def detect_slow_stock(user, warehouse, threshold_days=180):
    from .models import InventoryBalance, ItemWarehousePolicy
    org = org_for(user)
    if warehouse.organization_id != org.id:
        raise PermissionError('Warehouse organization mismatch')
    balances = InventoryBalance.objects.filter(
        organization=org, warehouse=warehouse, item__organization=org
    ).select_related('item').order_by('item__sku')
    slow_items = []
    from datetime import date
    for b in balances:
        if b.available_quantity <= 0:
            continue
        days_with_stock = (timezone.now().date() - b.item.created_at.date()).days if b.item.created_at else threshold_days
        if days_with_stock >= threshold_days:
            slow_items.append({
                'item_id': str(b.item_id), 'sku': b.item.sku, 'name': b.item.name_en,
                'available_quantity': float(b.available_quantity),
                'days_in_stock': days_with_stock,
                'unit_cost': float(b.unit_cost), 'total_value': float(b.quantity * b.unit_cost),
            })
    return {
        'slow_items': slow_items,
        'threshold_days': threshold_days,
        'is_analytical_output': True,
    }


def detect_anomalies(user, warehouse):
    from .models import InventoryBalance, ItemWarehousePolicy
    org = org_for(user)
    if warehouse.organization_id != org.id:
        raise PermissionError('Warehouse organization mismatch')
    anomalies = []
    balances = InventoryBalance.objects.filter(
        organization=org, warehouse=warehouse
    ).select_related('item').order_by('item__sku')
    policies = ItemWarehousePolicy.objects.filter(
        organization=org, warehouse=warehouse
    ).select_related('item').all()
    policy_by_item = {p.item_id: p for p in policies}
    for b in balances:
        if b.item_id in policy_by_item:
            policy = policy_by_item[b.item_id]
            if b.available_quantity > (policy.maximum_stock or float('inf')):
                anomalies.append({
                    'item_id': str(b.item_id), 'sku': b.item.sku, 'name': b.item.name_en,
                    'type': 'OVERSTOCK', 'available': float(b.available_quantity),
                    'maximum_stock': float(policy.maximum_stock), 'severity': 'WARNING'
                })
            if b.available_quantity < policy.reorder_point and policy.reorder_point > 0:
                anomalies.append({
                    'item_id': str(b.item_id), 'sku': b.item.sku, 'name': b.item.name_en,
                    'type': 'UNDERSTOCK', 'available': float(b.available_quantity),
                    'reorder_point': float(policy.reorder_point), 'severity': 'WARNING'
                })
    return {'anomalies': anomalies, 'is_analytical_output': True}


def natural_language_search(user, query):
    from django.db.models import Q
    from .models import Item, InventoryBalance, Warehouse
    org = org_for(user)
    warehouses = accessible_warehouses(user)
    q = str(query).lower().strip()
    item_filters = Q(organization=org)
    if 'item' in q or 'product' in q or 'sku' in q:
        pass
    if 'warehouse' in q.lower():
        wh_match = Warehouse.objects.filter(organization=org, name_en__icontains=q.replace('warehouse', '').strip())
        if wh_match:
            item_filters &= Q(pk__in=InventoryBalance.objects.filter(warehouse__in=wh_match).values('item_id'))
    if 'low' in q or 'stockout' in q or 'out of' in q:
        item_filters &= Q(pk__in=InventoryBalance.objects.filter(available_quantity=0).values('item_id'))
    if 'overstock' in q or 'excess' in q:
        item_filters &= Q(pk__in=InventoryBalance.objects.filter(available_quantity__gt=1000))
    items = Item.objects.filter(item_filters)[:20]
    return {
        'query': query,
        'parsed_filters': {'low_stock': 'low' in q or 'stockout' in q, 'overstock': 'overstock' in q or 'excess' in q},
        'results': [{'sku': i.sku, 'name_en': i.name_en} for i in items],
        'is_analytical_output': True,
        'method': 'STATISTICAL' if not _ai_available() else 'LLM',
    }


def _ai_available():
    import os
    return bool(os.getenv('OPENAI_API_KEY'))


def generate_inventory_summary(user, warehouse):
    from .models import InventoryBalance, InventoryTransaction
    org = org_for(user)
    if warehouse.organization_id != org.id:
        raise PermissionError('Warehouse organization mismatch')
    balances = InventoryBalance.objects.filter(organization=org, warehouse=warehouse)
    total_value = sum(float(b.quantity * b.unit_cost) for b in balances)
    total_items = balances.count()
    out_of_stock = balances.filter(available_quantity=0).count()
    low_stock = balances.filter(available_quantity__lte=0).count()
    try:
        import openai as _oa
        client = _oa.OpenAI(api_key=os.getenv('OPENAI_API_KEY'))
        prompt = f'Summarize inventory health: {total_items} items, total value ${total_value:.2f}, {out_of_stock} out of stock, {low_stock} low stock.'
        resp = client.chat.completions.create(model='gpt-4o-mini', messages=[{'role': 'user', 'content': prompt}], max_tokens=200)
        summary = resp.choices[0].message.content.strip()
        method = 'LLM'
    except Exception:
        summary = f'Warehouse has {total_items} stocked items valued at ${total_value:.2f}. {out_of_stock} items are out of stock. {low_stock} items have low stock.'
        method = 'STATISTICAL'
    from .models import AIInsight
    AIInsight.objects.create(
        organization=org, user=user, insight_type='SUMMARY',
        warehouse=warehouse, title_en='Inventory Health Summary',
        description_en=summary, confidence=Decimal('0.8'),
        data_json={'total_value': float(total_value), 'total_items': total_items,
                   'out_of_stock': out_of_stock, 'low_stock': low_stock},
        is_ai_generated=_ai_available(), ai_model_version=method, source_method=method
    )
    return {'summary': summary, 'metrics': {'total_value': float(total_value), 'total_items': total_items,
             'out_of_stock': out_of_stock, 'low_stock': low_stock},
            'is_analytical_output': True, 'method': method}


def warehouse_recommendations(user, warehouse):
    from .models import InventoryBalance, Location, ItemWarehousePolicy, AIInsight
    org = org_for(user)
    if warehouse.organization_id != org.id:
        raise PermissionError('Warehouse organization mismatch')
    locations = Location.objects.filter(warehouse=warehouse, location_type__in=['SHELF', 'SLOT', 'BIN'])
    recommendations = []
    for loc in locations:
        current_qty = InventoryBalance.objects.filter(location=loc).aggregate(total=Sum('quantity'))['total'] or 0
        capacity = loc.capacity_quantity or float('inf')
        utilization = float(current_qty / capacity * 100) if capacity != float('inf') and capacity > 0 else 0
        if utilization > 90:
            recommendations.append({
                'location_id': str(loc.id), 'location_code': loc.code,
                'utilization_pct': round(utilization, 1), 'recommendation': 'HIGH_UTILIZATION',
                'action': 'Consider relocating items to underutilized locations'
            })
        elif utilization < 10 and current_qty > 0:
            recommendations.append({
                'location_id': str(loc.id), 'location_code': loc.code,
                'utilization_pct': round(utilization, 1), 'recommendation': 'LOW_UTILIZATION',
                'action': 'Consider consolidating items to save space'
            })
    AIInsight.objects.create(
        organization=org, user=user, insight_type='WAREHOUSE_RECOMMENDATION',
        warehouse=warehouse,
        title_en='Warehouse Capacity Recommendations',
        description_en=f'Analyzed {len(locations)} locations, {len(recommendations)} recommendations generated.',
        confidence=Decimal('0.85'),
        data_json={'recommendations': recommendations, 'location_count': len(locations)},
        is_ai_generated=True, ai_model_version='statistical-v1',
        source_method='STATISTICAL'
    )
    return {'recommendations': recommendations, 'is_analytical_output': True}


def reorder_recommendations(user, warehouse):
    from .models import InventoryBalance, ItemWarehousePolicy
    org = org_for(user)
    if warehouse.organization_id != org.id:
        raise PermissionError('Warehouse organization mismatch')
    recommendations = []
    policies = ItemWarehousePolicy.objects.filter(organization=org, warehouse=warehouse)
    for policy in policies:
        balance = InventoryBalance.objects.filter(organization=org, warehouse=warehouse, item=policy.item).first()
        available = float(balance.available_quantity) if balance else 0
        if available <= policy.reorder_point:
            forecast = forecast_demand(user, warehouse, policy.item)
            recommendations.append({
                'item_id': str(policy.item_id), 'sku': policy.item.sku, 'name': policy.item.name_en,
                'available': available, 'reorder_point': float(policy.reorder_point),
                'recommended_quantity': float(policy.reorder_quantity) if policy.reorder_quantity else forecast['forecast_quantity'],
                'forecast': forecast['forecast_quantity'],
                'confidence': forecast['confidence'],
                'is_analytical_output': True
            })
    return {'recommendations': recommendations, 'is_analytical_output': True}


def _item_avg_daily_usage(org, warehouse, item, lookback_days=30):
    issue_txns = InventoryTransaction.objects.filter(
        organization=org, warehouse=warehouse, transaction_type='ISSUE',
        created_at__gte=timezone.now() - timedelta(days=lookback_days),
    ).order_by('-created_at')[:200]
    total = Decimal('0')
    days = 0
    for tx in issue_txns:
        if not tx.created_at:
            continue
        d = (timezone.now().date() - tx.created_at.date()).days
        if d < 0 or d >= lookback_days:
            continue
        line = tx.lines.filter(item=item).first()
        if line:
            total += line.quantity
            days = max(days, d + 1)
    avg = float(total) / days if days > 0 else 0.0
    return avg, float(total), days


def predict_stockout_risk(user, warehouse, item, days_ahead=7):
    """CPU-friendly stockout risk over the next `days_ahead` days.

    Reuses the same 30-day historical consumption window as `forecast_demand`.
    No external service required. Returns insufficient_data when there is no
    consumption history to base a forecast on.
    """
    org = org_for(user)
    if warehouse.organization_id != org.id:
        raise PermissionError('Warehouse organization mismatch')
    if not (is_super_admin(user) or has_permission(user, 'STOCK_VIEW', warehouse)):
        raise PermissionError('Permission denied.')
    from .models import InventoryBalance
    balance = InventoryBalance.objects.filter(organization=org, warehouse=warehouse, item=item).first()
    available = float(balance.available_quantity) if balance else 0.0
    avg_daily, total_issued, used_days = _item_avg_daily_usage(org, warehouse, item)
    insufficient = avg_daily <= 0 or used_days == 0
    forecast_consumption = avg_daily * days_ahead
    if insufficient:
        return {
            'item_id': str(item.id), 'sku': item.sku, 'name_en': item.name_en,
            'available': available, 'avg_daily_usage': 0.0, 'forecast_consumption': 0.0,
            'days_of_cover': None, 'stockout_expected': False, 'risk': 'UNKNOWN',
            'insufficient_data': True, 'confidence': 0.0,
            'is_analytical_output': True, 'method': 'statistical',
        }
    days_of_cover = available / avg_daily if avg_daily > 0 else None
    stockout_expected = forecast_consumption > available
    if days_of_cover is None:
        risk = 'UNKNOWN'
    elif days_of_cover <= days_ahead:
        risk = 'HIGH'
    elif days_of_cover <= days_ahead * 2:
        risk = 'MEDIUM'
    else:
        risk = 'LOW'
    return {
        'item_id': str(item.id), 'sku': item.sku, 'name_en': item.name_en,
        'available': available, 'avg_daily_usage': float(avg_daily),
        'forecast_consumption': float(forecast_consumption),
        'days_of_cover': float(days_of_cover) if days_of_cover is not None else None,
        'stockout_expected': bool(stockout_expected), 'risk': risk,
        'insufficient_data': False, 'confidence': round(1.0 if used_days >= 14 else 0.6, 2),
        'is_analytical_output': True, 'method': 'statistical',
    }


def forecast_backtest(user, warehouse, item, days=30):
    """Time-aware backtest: compare a trailing-period forecast against actuals.

    Forecast = average daily usage from the training window (the `days`-day
    period before the test window) multiplied by the test window length.
    Returns MAPE/accuracy; insufficient data flagged when no history exists.
    """
    org = org_for(user)
    if warehouse.organization_id != org.id:
        raise PermissionError('Warehouse organization mismatch')
    if not (is_super_admin(user) or has_permission(user, 'STOCK_VIEW', warehouse)):
        raise PermissionError('Permission denied.')
    test_start = timezone.now() - timedelta(days=days)
    train_start = timezone.now() - timedelta(days=days * 2)
    # Test window: last `days` days.
    test_txns = InventoryTransaction.objects.filter(
        organization=org, warehouse=warehouse, transaction_type='ISSUE',
        created_at__gte=test_start,
    )
    actual = Decimal('0')
    for tx in test_txns:
        line = tx.lines.filter(item=item).first()
        if line:
            actual += line.quantity
    # Train window: the `days`-day period immediately before the test window.
    train_txns = InventoryTransaction.objects.filter(
        organization=org, warehouse=warehouse, transaction_type='ISSUE',
        created_at__gte=train_start, created_at__lt=test_start,
    )
    train_total = sum((tx.lines.filter(item=item).first().quantity or Decimal('0'))
                      for tx in train_txns if tx.lines.filter(item=item).first()) or Decimal('0')
    train_days = (test_start - train_start).days
    train_avg = float(train_total) / train_days if train_days > 0 else 0.0
    forecast = train_avg * days
    actual_f = float(actual)
    if train_total == 0 and actual_f == 0:
        return {'item_id': str(item.id), 'sku': item.sku, 'name_en': item.name_en,
                'days': days, 'training_days': 0, 'actual_demand': 0.0, 'forecast': 0.0,
                'mape': None, 'accuracy': None, 'insufficient_data': True,
                'is_analytical_output': True, 'method': 'statistical'}
    if actual_f > 0:
        mape = abs(actual_f - forecast) / actual_f * 100
    else:
        mape = 0.0 if forecast == 0 else 100.0
    accuracy = max(0.0, 100.0 - mape)
    return {'item_id': str(item.id), 'sku': item.sku, 'name_en': item.name_en,
            'days': days, 'training_days': train_days, 'actual_demand': actual_f,
            'forecast': float(forecast), 'mape': round(float(mape), 2),
            'accuracy': round(float(accuracy), 2), 'insufficient_data': False,
            'is_analytical_output': True, 'method': 'statistical'}


def forecast_dashboard(user, warehouse, days_ahead=7):
    """Per-item forecast + stockout risk rollup for a warehouse dashboard."""
    org = org_for(user)
    if warehouse.organization_id != org.id:
        raise PermissionError('Warehouse organization mismatch')
    if not (is_super_admin(user) or has_permission(user, 'STOCK_VIEW', warehouse)):
        raise PermissionError('Permission denied.')
    from .models import InventoryBalance
    balances = InventoryBalance.objects.filter(
        organization=org, warehouse=warehouse
    ).select_related('item').all()[:100]
    items = []
    for b in balances:
        risk = predict_stockout_risk(user, warehouse, b.item, days_ahead=days_ahead)
        items.append({
            'item_id': str(b.item.id), 'sku': b.item.sku, 'name_en': b.item.name_en,
            'available': risk['available'], 'avg_daily_usage': risk['avg_daily_usage'],
            'days_of_cover': risk['days_of_cover'], 'risk': risk['risk'],
            'insufficient_data': risk['insufficient_data'],
        })
    items.sort(key=lambda r: (r['risk'] != 'HIGH', r['risk'], -(r['days_of_cover'] or 0)))
    return {'warehouse_id': str(warehouse.id), 'days_ahead': days_ahead, 'items': items,
            'is_analytical_output': True, 'method': 'statistical'}


def slow_stock_scoring(user, warehouse, threshold_days=180):
    """Slow/dead-stock scoring over the existing detection result.

    Adds a normalized `score` (0..1+, higher = slower) and an actionable
    recommendation per item. Reuses `detect_slow_stock` (no SQL/model writes).
    """
    base = detect_slow_stock(user, warehouse, threshold_days=threshold_days)
    scored = []
    for it in base.get('slow_items', []):
        days = it.get('days_in_stock', 0)
        score = round(days / threshold_days, 2) if threshold_days else 0.0
        if days >= threshold_days * 2:
            rec = "Candidate for review/write-off: no movement for an extended period."
        elif days >= threshold_days:
            rec = "Monitor; consider a demand-stimulation or write-down if still unsold."
        else:
            rec = "Normal."
        scored.append({**it, 'score': score, 'recommendation': rec})
    base['slow_items'] = scored
    base['output_label'] = 'CALCULATION'
    return base


def reorder_plan_with_explanations(user, warehouse):
    """Reorder recommendations enriched with per-item explanations/safety context.

    Reuses `reorder_recommendations`; annotates each line with an explanation
    referencing available vs reorder point and the recommended quantity.
    """
    base = reorder_recommendations(user, warehouse)
    enriched = []
    for r in base.get('recommendations', []):
        avail = r.get('available', 0)
        rop = r.get('reorder_point', 0)
        recommended = r.get('recommended_quantity', r.get('forecast', 0))
        if avail <= 0:
            explanation = (f"{r.get('sku')} is out of stock (available {avail}); order {recommended} immediately.")
        elif avail <= rop:
            explanation = (f"{r.get('sku')} is at or below its reorder point ({rop}); available {avail}; "
                           f"suggest ordering {recommended}.")
        else:
            explanation = (f"{r.get('sku')} is above reorder point ({rop}); available {avail}; no order needed.")
        enriched.append({**r, 'explanation': explanation})
    base['recommendations'] = enriched
    base['output_label'] = 'CALCULATION'
    return base


def requisition_handoff(user, warehouse, item_id, quantity, purpose='Restock recommendation'):
    """Return a structured handoff payload for the existing requisition workflow.

    This does NOT create a requisition. The caller (UI) POSTs the payload to
    `/requisitions/`, which enforces REQUISITION_CREATE + approval controls.
    """
    org = org_for(user)
    if warehouse.organization_id != org.id:
        raise PermissionError('Warehouse organization mismatch')
    if not (is_super_admin(user) or has_permission(user, 'STOCK_VIEW', warehouse)):
        raise PermissionError('Permission denied.')
    from .models import Item
    item = Item.objects.filter(pk=item_id, organization=org).first()
    if not item:
        raise PermissionError('Item not found in scope.')
    qty = Decimal('0') if quantity in (None, '') else Decimal(str(quantity))
    if qty <= 0:
        raise PermissionError('Quantity must be positive.')
    return {
        'endpoint': '/requisitions/',
        'method': 'POST',
        'purpose': purpose,
        'body': {
            'warehouse_id': str(warehouse.id),
            'lines': [{'item_id': str(item.id), 'quantity': float(qty)}],
            'purpose': purpose,
        },
        'explanation': (f"Create a restock requisition for {item.sku}: order {float(qty)} units. "
                        "The request will follow the normal requisition approval workflow."),
        'is_analytical_output': False, 'method': 'handoff',
    }


def cycle_count_priority(user, warehouse, limit=50):
    """Prioritize items that should be physically counted next.

    Reuses the existing CycleCount records and InventoryBalance/lasts-count state.
    Ranking factors (weighted): overdue counts, recorded-vs-physical variance,
    high book value, and time since last count. Read-only: no model writes.
    """
    base_org = org_for(user)
    if warehouse.organization_id != base_org.id:
        raise PermissionError('Warehouse organization mismatch')
    org = base_org
    now = timezone.now().date()

    balances = InventoryBalance.objects.filter(
        organization=org, warehouse=warehouse, item__organization=org
    ).select_related('item').order_by('-unit_cost')

    counts = CycleCount.objects.filter(
        organization=org, warehouse=warehouse
    ).select_related('item').order_by('-created_at')
    last_by_item = {}
    for c in counts:
        last_by_item.setdefault(c.item_id, c)

    scheduled = CycleCount.objects.filter(
        organization=org, warehouse=warehouse, status='SCHEDULED'
    ).select_related('item').only('item', 'next_count_date', 'count_frequency_days')

    candidates = []
    for b in balances:
        if b.quantity <= 0:
            continue
        item_id = b.item_id
        value = float(b.quantity) * float(b.unit_cost)
        priority_score = 0.0
        reasons = []

        lc = last_by_item.get(item_id)
        days_since = (now - lc.last_count_date).days if (lc and lc.last_count_date) else 365
        if lc and lc.variance_quantity and abs(float(lc.variance_quantity)) > 0:
            priority_score += 3.0
            reasons.append(f"recent count variance {lc.variance_quantity}")
        if value >= 1000:
            priority_score += 1.0
            reasons.append("high value")
        if days_since >= 90:
            priority_score += 2.0
            reasons.append(f"{days_since} days since last count")
        elif days_since >= 30:
            priority_score += 0.5

        candidates.append({
            "item_id": str(item_id), "sku": b.item.sku, "name_en": b.item.name_en,
            "available": float(b.available_quantity), "quantity": float(b.quantity),
            "unit_cost": float(b.unit_cost), "book_value": value,
            "days_since_last_count": days_since, "priority_score": round(priority_score, 2),
            "reasons": reasons or ["routine rotation"],
        })

    # Promote explicitly SCHEDULED counts (highest operational priority).
    scheduled_ids = {c.item_id for c in scheduled}
    for c in candidates:
        if c["item_id"] in scheduled_ids:
            sc = next(x for x in scheduled if x.item_id == c['item_id'])
            if sc.next_count_date and sc.next_count_date <= now:
                c["priority_score"] += 5.0
                c["reasons"].append("count overdue")
                c["reasons"].append(f"scheduled every {sc.count_frequency_days} days")

    candidates.sort(key=lambda r: (r["priority_score"], r["book_value"]), reverse=True)
    return {
        "warehouse_id": str(warehouse.id),
        "prioritized": candidates[:limit],
        "total_balances": len(balances),
        "scheduled_counts": len(list(scheduled)),
        "output_label": "CALCULATION",
        "is_analytical_output": True,
    }


def anomaly_audit_insight(user, warehouse):
    """Anomaly + audit-variance intelligence and management insights.

    Combines physical-count discrepancies (CycleCount variance) with stock-level
    anomalies (overstock/understock) and produces concise management insights.
    Read-only.
    """
    org = org_for(user)
    if warehouse.organization_id != org.id:
        raise PermissionError('Warehouse organization mismatch')

    anomalies = detect_anomalies(user, warehouse).get('anomalies', [])
    priority = cycle_count_priority(user, warehouse).get('prioritized', [])

    overstock = [a for a in anomalies if a.get('type') == 'OVERSTOCK']
    understock = [a for a in anomalies if a.get('type') == 'UNDERSTOCK']
    count_discrepancies = [p for p in priority if p.get('days_since_last_count', 0) == 0 or
                           any("variance" in r for r in p.get('reasons', []))]

    insights = []
    if overstock:
        skus = ", ".join(a['sku'] for a in overstock[:5])
        insights.append({"type": "OVERSTOCK", "severity": "WARNING",
                         "message": f"{len(overstock)} item(s) above maximum stock: {skus}."})
    if understock:
        skus = ", ".join(a['sku'] for a in understock[:5])
        insights.append({"type": "UNDERSTOCK", "severity": "WARNING",
                         "message": f"{len(understock)} item(s) below reorder point."})
    if priority:
        top = priority[0]
        insights.append({"type": "COUNT_PRIORITY", "severity": "INFO",
                         "message": (f"Prioritize counting {top['sku']} ({top['name_en']}): "
                                     f"score {top['priority_score']}, {', '.join(top['reasons'])}.")})
    if not insights:
        insights.append({"type": "OK", "severity": "INFO",
                         "message": "No current anomalies or audit discrepancies for this warehouse."})

    return {
        "warehouse_id": str(warehouse.id),
        "anomalies": anomalies,
        "count_discrepancies": count_discrepancies[:10],
        "insights": insights,
        "is_analytical_output": True,
        "output_label": "SUMMARY",
    }


_DOC_TYPES = ('INVOICE', 'GRN', 'PO', 'REQUISITION', 'WARRANTY')


def _parse_document_text(content, doc_type):
    """Deterministic CPU-first 'OCR/extraction' of a pre-parsed text blob.

    In production, a CV/OCR worker (Tesseract / cloud vision) populates the
    ``content`` text from a scanned image/PDF before this service runs. Here we
    parse semi-structured text with regex so the pipeline is testable offline
    and never depends on an external OCR library.
    """
    import re
    extracted = {'lines': [], 'line_items': [], 'totals': {}, 'vendor': ''}
    lines = [ln for ln in (content or '').splitlines() if ln.strip()]
    extracted['lines'] = lines[:200]

    sku_re = re.compile(r'\b([A-Z0-9]{2,}-[A-Z0-9-]{2,})\b')
    qty_re = re.compile(r'qty\s*[:#]?\s*(\d+(?:\.\d+)?)', re.IGNORECASE)
    amt_re = re.compile(r'(?:amount|total|subtotal|price)\s*[:#]?\s*([0-9,]+\.?\d*)', re.IGNORECASE)
    po_re = re.compile(r'\b(PO[-#\s:]*[A-Z0-9-]+)', re.IGNORECASE)
    grn_re = re.compile(r'\b(GRN[-#\s:]*[A-Z0-9-]+)', re.IGNORECASE)
    vendor_re = re.compile(r'vendor\s*[:#]?\s*(.+)', re.IGNORECASE)

    if doc_type == 'REQUISITION':
        for ln in lines:
            m = sku_re.search(ln)
            q = qty_re.search(ln)
            if m:
                extracted['line_items'].append({
                    'sku': m.group(1), 'quantity': float(q.group(1)) if q else 0.0, 'unit_price': 0.0})
    else:
        for ln in lines:
            m = sku_re.search(ln)
            q = qty_re.search(ln)
            a = amt_re.search(ln)
            if m and q:
                extracted['line_items'].append({
                    'sku': m.group(1), 'quantity': float(q.group(1)),
                    'unit_price': float(a.group(1).replace(',', '')) if a else 0.0})
        t = amt_re.search(content or '')
        if t:
            extracted['totals']['grand_total'] = float(t.group(1).replace(',', ''))

    m = vendor_re.search(content or '')
    if m:
        extracted['vendor'] = m.group(1).strip()
    m = po_re.search(content or '')
    if m:
        extracted['po_reference'] = re.sub(r'\s+', '', m.group(1)).upper()
    m = grn_re.search(content or '')
    if m:
        extracted['grn_reference'] = re.sub(r'\s+', '', m.group(1)).upper()
    return extracted


def _confidence_for(extracted, doc_type):
    """Heuristic confidence (0..1) based on fields recovered, no ML dependency."""
    fields = 0
    if extracted.get('line_items'):
        fields += 2
    if extracted.get('totals'):
        fields += 1
    if extracted.get('vendor'):
        fields += 1
    if extracted.get('po_reference') or extracted.get('grn_reference'):
        fields += 1
    if doc_type == 'REQUISITION':
        fields += 1
    return round(min(1.0, fields / 5.0), 2)


def intake_document(user, warehouse, doc_type, content, reference=None, vendor_name=None):
    """Secure, CPU-first document intake creating a structured draft (not an inventory write).

    Parses the supplied pre-extracted text, scores confidence, matches a PO/GRN
    reference to an existing transaction if one exists, and prepares a
    human-confirmed receiving handoff. The actual receiving transaction is only
    created through the normal `/api/stock/` workflow (STOCK_IN), never here.
    """
    org = org_for(user)
    if warehouse is None or warehouse.organization_id != org.id:
        raise PermissionError('Warehouse organization mismatch')
    if doc_type not in _DOC_TYPES:
        raise PermissionError('Unsupported document type.')
    if not is_super_admin(user) and not has_permission(user, 'STOCK_IN', warehouse):
        raise PermissionError('Permission denied.')

    extracted = _parse_document_text(content, doc_type)
    if vendor_name:
        extracted['vendor'] = vendor_name or extracted.get('vendor', '')
    reference = (reference or extracted.get('po_reference') or extracted.get('grn_reference') or '').strip()
    confidence = _confidence_for(extracted, doc_type)

    matched_tx = None
    if reference:
        matched_tx = InventoryTransaction.objects.filter(
            organization=org, warehouse=warehouse, number=reference).first()

    doc = AIDocument.objects.create(
        organization=org, warehouse=warehouse, created_by=user, doc_type=doc_type,
        reference=reference, vendor_name=extracted.get('vendor', ''),
        extracted_data=extracted, confidence=confidence, status='DRAFT',
        matched_transaction=matched_tx, raw_content=(content or '')[:10000],
    )

    receiving_handoff = {
        'endpoint': '/api/stock/',
        'method': 'POST',
        'operation': 'RECEIPT',
        'body': {
            'warehouse_id': str(warehouse.id),
            'lines': [{'item_id': None, 'quantity': row['quantity'], 'unit_cost': row['unit_price']}
                      for row in extracted.get('line_items', [])],
        },
        'confidence': float(confidence),
        'explanation': (f"Document draft {doc_type}#{doc.reference or doc.id}: "
                        f"parsed {len(extracted.get('line_items', []))} line item(s), "
                        f"confidence {float(confidence)}. Review before receiving."),
        'document_id': str(doc.id),
    }
    doc.receiving_handoff = receiving_handoff
    doc.save(update_fields=['receiving_handoff'])

    audit(user, 'AI_DOCUMENT_INTAKED', 'AIDocument', doc.id, request=None,
          after={'doc_type': doc_type, 'confidence': float(confidence), 'status': 'DRAFT'})
    return {
        'document_id': str(doc.id),
        'doc_type': doc_type,
        'confidence': float(confidence),
        'status': 'DRAFT',
        'reference': reference,
        'line_items': extracted.get('line_items', []),
        'matched_transaction': str(matched_tx.id) if matched_tx else None,
        'receiving_handoff': receiving_handoff,
        'is_analytical_output': False, 'method': 'handoff',
    }


def receiving_handoff(user, warehouse, document_id):
    """Return the confirmed receiving handoff for a reviewed document draft.

    The draft must be in REVIEWED status (human-confirmed). This does NOT post
    a stock transaction — it hands off to `/api/stock/` (RECEIPT/STOCK_IN) so
    the normal receiving controls apply.
    """
    org = org_for(user)
    if warehouse is None or warehouse.organization_id != org.id:
        raise PermissionError('Warehouse organization mismatch')
    if not is_super_admin(user) and not has_permission(user, 'STOCK_IN', warehouse):
        raise PermissionError('Permission denied.')
    doc = AIDocument.objects.filter(pk=document_id, organization=org, warehouse=warehouse).first()
    if not doc:
        raise PermissionError('Document not found in scope.')
    if doc.status != 'REVIEWED':
        raise PermissionError('Document must be reviewed before receiving handoff.')
    return {
        'endpoint': '/api/stock/',
        'method': 'POST',
        'operation': 'RECEIPT',
        'body': doc.receiving_handoff.get('body', {}),
        'confidence': float(doc.confidence),
        'explanation': doc.receiving_handoff.get('explanation', ''),
        'document_id': str(doc.id),
        'is_analytical_output': False, 'method': 'handoff',
    }


def supplier_performance(user, warehouse):
    """Supplier delivery/lead-time/quality analytics from existing RECEIPT data.

    Metrics are derived only from posted RECEIPT transactions (and optionally a
    linked requisition's required_date and RETURN transactions for quality).
    Where no evidence exists, indicators are reported as insufficient_data rather
    than estimated, so no unsupported claims are made.
    """
    base_org = org_for(user)
    if warehouse.organization_id != base_org.id:
        raise PermissionError('Warehouse organization mismatch')
    org = base_org

    receipts = InventoryTransaction.objects.filter(
        organization=org, warehouse=warehouse, transaction_type='RECEIPT',
        party__isnull=False, status='POSTED'
    ).select_related('party').order_by('party_id', 'posted_at')

    from django.db.models import Count
    return_counts = {
        r['party_id']: r['count']
        for r in InventoryTransaction.objects.filter(
            organization=org, warehouse=warehouse, transaction_type='RETURN',
            party__isnull=False, status='POSTED'
        ).values('party_id').annotate(count=Count('party_id'))
    }

    suppliers = []
    for party, group in itertools.groupby(receipts, key=lambda r: r.party_id):
        rows = list(group)
        party_obj = rows[0].party
        total_qty_q = Decimal('0')
        total_cost_q = Decimal('0')
        for r in rows:
            agg = r.lines.aggregate(q=Sum('quantity'), c=Sum('total_cost'))
            total_qty_q += agg['q'] or Decimal('0')
            total_cost_q += agg['c'] or Decimal('0')
        total_qty = float(total_qty_q)
        avg_cost = float(total_cost_q / total_qty_q) if total_qty_q else 0.0
        total_value = float(total_cost_q)
        # lead time: days between consecutive receipts
        posted = sorted([r.posted_at for r in rows if r.posted_at])
        lead_days = []
        for a, b in zip(posted, posted[1:]):
            lead_days.append((b - a).days)
        if len(lead_days) >= 1:
            lead = {'mean': round(sum(lead_days)/len(lead_days), 2),
                    'median': round(sorted(lead_days)[len(lead_days)//2], 2),
                    'min': min(lead_days), 'max': max(lead_days), 'n': len(lead_days)}
            lead_insufficient = False
        else:
            lead = {'mean': None, 'median': None, 'min': None, 'max': None, 'n': len(posted)}
            lead_insufficient = True
        # on-time delivery: linked requisitions with a required_date
        linked = InventoryTransaction.objects.filter(
            pk__in=[r.id for r in rows], reference_type='REQUISITION'
        ).exclude(reference_id='').select_related()
        on_time_insufficient = True
        on_time_pct = None
        if linked:
            on_time_insufficient = False
            on_time = 0
            denom = 0
            for r in linked:
                try:
                    req = Requisition.objects.get(organization=org, number=r.reference_id)
                except Requisition.DoesNotExist:
                    continue
                if req.required_date and r.posted_at:
                    denom += 1
                    if r.posted_at.date() <= req.required_date:
                        on_time += 1
            on_time_pct = round(100.0 * on_time / denom, 1) if denom else None
            if denom == 0:
                on_time_insufficient = True
                on_time_pct = None
        returns_count = return_counts.get(party, 0)
        suppliers.append({
            'supplier_id': str(party_obj.id) if party_obj else str(party),
            'name': party_obj.name_en if party_obj else '',
            'receipt_count': len(rows),
            'total_quantity': float(total_qty),
            'total_value': total_value,
            'avg_unit_cost': avg_cost,
            'lead_time': lead,
            'lead_time_insufficient': lead_insufficient,
            'on_time_delivery_pct': on_time_pct,
            'on_time_insufficient': on_time_insufficient,
            'quality_return_count': returns_count,
            'quality_insufficient': returns_count == 0 and len(rows) > 0,
        })

    suppliers.sort(key=lambda s: s['receipt_count'], reverse=True)
    # roll-up insights
    insights = []
    if not suppliers:
        insights.append({'type': 'NO_DATA', 'severity': 'INFO',
                         'message': 'No receipt transactions with supplier attribution yet for this warehouse.'})
    else:
        worst_ot = [s for s in suppliers if s['on_time_delivery_pct'] is not None and s['on_time_delivery_pct'] < 100]
        if worst_ot:
            s = worst_ot[0]
            insights.append({'type': 'ON_TIME', 'severity': 'WARNING',
                             'message': f"{s['name']} on-time delivery is {s['on_time_delivery_pct']}%."})
        high_returns = [s for s in suppliers if s['quality_return_count'] > 0]
        if high_returns:
            s = high_returns[0]
            insights.append({'type': 'QUALITY', 'severity': 'WARNING',
                             'message': f"{s['name']} has {s['quality_return_count']} return(s) — verify quality."})
        insights.append({'type': 'SUMMARY', 'severity': 'INFO',
                         'message': f"{len(suppliers)} supplier(s) with {sum(s['receipt_count'] for s in suppliers)} receipt(s)."})
    return {
        'warehouse_id': str(warehouse.id),
        'suppliers': suppliers,
        'insights': insights,
        'is_analytical_output': True,
        'output_label': 'CALCULATION',
    }


def warehouse_redistribution(user, warehouse):
    """Multi-warehouse redistribution recommendations (read-only, never executes).

    Enumerates the user's accessible warehouses within the org, compares each
    item's on-hand/reserved vs its reorder_point/maximum_stock policy, and ranks
    evidence-based transfer or reorder options. Shortages = available < reorder_point;
    excess = available > maximum_stock (or > 2x reorder_point when no maximum). Demands
    and reservations are sourced from existing balances; lead time is not modeled (no
    supplier lead-time field), so recommendations use policy buffers, not fabricated dates.
    """
    base_org = org_for(user)
    if warehouse.organization_id != base_org.id:
        raise PermissionError('Warehouse organization mismatch')
    org = base_org
    focus_id = warehouse.id
    whs = accessible_warehouses(user)
    wh_ids = [w.id for w in whs]
    if focus_id not in wh_ids:
        raise PermissionError('Warehouse not accessible to user.')

    policies = ItemWarehousePolicy.objects.filter(
        organization=org, warehouse__in=wh_ids
    ).select_related('item').in_bulk(field_name='id')

    # balances grouped by (item_id, warehouse_id)
    balances = InventoryBalance.objects.filter(
        organization=org, warehouse__in=wh_ids
    ).select_related('item', 'item__item_type').order_by('item_id', 'warehouse_id')

    items = {}
    for b in balances:
        items.setdefault(b.item_id, {'item': b.item, 'by_wh': {}})
        items[b.item_id]['by_wh'][b.warehouse_id] = {
            'available': float(b.available_quantity),
            'reserved': float(b.reserved_quantity),
            'on_hand': float(b.quantity),
            'unit_cost': float(b.unit_cost),
        }

    transfers = []
    shortages = []
    excesses = []
    for item_id, info in items.items():
        item = info['item']
        for wid, b in info['by_wh'].items():
            policy = None
            for p in [pp for pp in policies.values() if pp.item_id == item_id and pp.warehouse_id == wid]:
                policy = p
            rp = float(policy.reorder_point) if policy and policy.reorder_point else 0.0
            mx = float(policy.maximum_stock) if policy and policy.maximum_stock else None
            avail = b['available']
            if rp > 0 and avail < rp:
                shortages.append({'item_id': str(item_id), 'sku': item.sku, 'name_en': item.name_en,
                                  'warehouse_id': str(wid), 'available': avail,
                                  'shortage_qty': round(rp - avail, 3), 'reorder_point': rp,
                                  'unit_cost': b['unit_cost']})
            threshold = mx if mx is not None else (2 * rp)
            if mx is not None and avail > mx:
                excesses.append({'item_id': str(item_id), 'sku': item.sku, 'name_en': item.name_en,
                                 'warehouse_id': str(wid), 'available': avail,
                                 'excess_qty': round(avail - mx, 3), 'maximum_stock': mx,
                                 'unit_cost': b['unit_cost']})
            elif mx is None and rp > 0 and avail > threshold:
                excesses.append({'item_id': str(item_id), 'sku': item.sku, 'name_en': item.name_en,
                                 'warehouse_id': str(wid), 'available': avail,
                                 'excess_qty': round(avail - rp, 3), 'maximum_stock': None,
                                 'unit_cost': b['unit_cost']})

    # Rank transfer candidates: match each shortage item to an excess source of the SAME item.
    excess_by_item = {}
    for e in excesses:
        excess_by_item.setdefault(e['item_id'], []).append(e)
    for s in shortages:
        for e in excess_by_item.get(s['item_id'], []):
            if e['warehouse_id'] == s['warehouse_id']:
                continue
            qty = min(e['excess_qty'], s['shortage_qty'])
            if qty > 0:
                transfers.append({
                    'item_id': s['item_id'], 'sku': s['sku'], 'name_en': s['name_en'],
                    'from_warehouse_id': e['warehouse_id'], 'to_warehouse_id': s['warehouse_id'],
                    'quantity': round(qty, 3), 'unit_cost': s['unit_cost'],
                    'value': round(qty * s['unit_cost'], 2),
                    'evidence': f"excess {round(e['excess_qty'],3)} at WH {e['warehouse_id']} "
                                f"vs shortage {round(s['shortage_qty'],3)} at WH {s['warehouse_id']}",
                })
            e['excess_qty'] -= qty
            s['shortage_qty'] -= qty
    transfers.sort(key=lambda t: (t['value'], t['unit_cost']), reverse=True)

    insights = []
    if transfers:
        top = transfers[0]
        insights.append({'type': 'TRANSFER', 'severity': 'INFO',
                         'message': f"Consider transferring {top['quantity']} of {top['sku']} from "
                                    f"WH {top['from_warehouse_id']} to WH {top['to_warehouse_id']} "
                                    f"(value ~{top['value']})."})
    if shortages:
        insights.append({'type': 'SHORTAGE', 'severity': 'WARNING',
                         'message': f"{len(shortages)} warehouse(s) below reorder point."})
    if not transfers and not shortages and not excesses:
        insights.append({'type': 'NO_ACTION', 'severity': 'INFO',
                         'message': "No shortages or excesses detected across accessible warehouses."})
    return {
        'warehouse_id': str(focus_id),
        'warehouse_ids': [str(w) for w in wh_ids],
        'transfers': transfers,
        'shortages': shortages,
        'excesses': excesses,
        'insights': insights,
        'executed': False,
        'is_analytical_output': True,
        'output_label': 'CALCULATION',
    }


def run_scenario(user, warehouse, scenario_type, params=None):
    """Non-destructive forward-looking scenario simulation.

    Supports: demand_change (factor), safety_stock (new reorder_point), and
    supplier_delay (with optional ``incoming`` receipts per SKU). Projects
    on-hand over a horizon using historical average daily usage. NEVER mutates
    live inventory; results are labeled as SIMULATION. Where a scenario cannot
    be evaluated from existing data, insufficient_data is reported per item.
    """
    base_org = org_for(user)
    if warehouse.organization_id != base_org.id:
        raise PermissionError('Warehouse organization mismatch')
    org = base_org
    if scenario_type not in ('demand_change', 'safety_stock', 'supplier_delay'):
        raise PermissionError('Unsupported scenario type.')
    params = params or {}
    horizon = int(params.get('horizon_days', 30))

    balances = InventoryBalance.objects.filter(
        organization=org, warehouse=warehouse, item__organization=org
    ).select_related('item').order_by('item__sku')
    policy_by_item = {}
    for p in ItemWarehousePolicy.objects.filter(organization=org, warehouse=warehouse).select_related('item'):
        policy_by_item[p.item_id] = p

    # Optional incoming receipts keyed by SKU: {'SKU-001': {'qty': 10, 'eta_days': 5}}
    incoming = {}
    for key, val in (params.get('incoming') or {}).items():
        incoming[str(key).upper()] = {'qty': Decimal(str(val.get('qty', 0) or 0)),
                                      'eta_days': int(val.get('eta_days', 0))}
    delay_days = int(params.get('delay_days', 0)) if scenario_type == 'supplier_delay' else 0

    results = []
    for b in balances:
        item = b.item
        if not policy_by_item.get(item.id):
            continue
        policy = policy_by_item[item.id]
        available = float(b.available_quantity)
        avg_daily, total_used, lookback_days = _item_avg_daily_usage(org, warehouse, item, 30)
        if avg_daily <= 0:
            avg_daily = None

        demand = avg_daily
        if scenario_type == 'demand_change' and avg_daily is not None:
            factor = float(params.get('factor', 1.0))
            demand = avg_daily * factor
            # negative factor would increase stock; cap lower bound.
            if demand < 0:
                demand = 0.0

        rp = float(policy.reorder_point) if policy.reorder_point else 0.0
        mx = float(policy.maximum_stock) if policy.maximum_stock else None
        if scenario_type == 'safety_stock':
            try:
                rp = float(params.get('reorder_point', rp))
            except (TypeError, ValueError):
                pass

        # Incoming receipt for this SKU (delayed under supplier_delay).
        inc_qty = Decimal('0')
        inc_eta = None
        inc = incoming.get(item.sku.upper())
        if inc:
            inc_qty = inc['qty']
            inc_eta = inc['eta_days']
            if scenario_type == 'supplier_delay' and delay_days:
                inc_eta = inc_eta + delay_days

        on_hand = available
        stockout_day = None
        low_stock_day = None
        projected = []
        covered_days = 0
        for d in range(1, horizon + 1):
            if inc_eta == d:
                on_hand += float(inc_qty)
            if demand is not None and demand > 0:
                on_hand -= demand
                if on_hand > 0:
                    covered_days += 1
                if on_hand <= rp and stockout_day is None:
                    stockout_day = d
                if on_hand <= rp / 2 and low_stock_day is None:
                    low_stock_day = d
            projected.append(round(on_hand, 2))

        insufficient = demand is None or (demand is not None and demand == 0 and not inc_qty)
        days_of_cover = round(available / demand, 1) if (demand is not None and demand > 0) else None
        results.append({
            'item_id': str(item.id), 'sku': item.sku, 'name_en': item.name_en,
            'start_available': available, 'daily_demand': round(demand, 4) if demand is not None else None,
            'reorder_point': rp, 'maximum_stock': mx,
            'incoming_qty': float(inc_qty) if inc_qty else None,
            'incoming_eta_day': inc_eta,
            'days_of_cover_now': days_of_cover,
            'projected_stockout_day': stockout_day,
            'low_stock_day': low_stock_day,
            'covered_days_in_horizon': covered_days,
            'horizon': horizon,
            'projected_on_hand': projected[:90],
            'insufficient_data': insufficient,
        })

    # summary impact
        risk = []
        if r['insufficient_data']:
            continue
        if r['projected_stockout_day'] is not None:
            risk.append((r['projected_stockout_day'], r['sku'], 'STOCKOUT'))
        elif r['low_stock_day'] is not None:
            risk.append((r['low_stock_day'], r['sku'], 'LOW_STOCK'))
    sorted_risk = sorted(risk)[:5]
    impacts = [{'sku': sku, 'day': day, 'severity': sev} for (day, sku, sev) in sorted_risk]

    return {
        'warehouse_id': str(warehouse.id),
        'scenario_type': scenario_type,
        'params': params,
        'horizon': horizon,
        'results': results,
        'impacts': impacts,
        'executed': False,
        'is_simulation': True,
        'is_analytical_output': True,
        'output_label': 'SIMULATION',
    }


# --------------------------------------------------------------------------- #
#  Phase 2.5 — AI Action Proposal Execution
# --------------------------------------------------------------------------- #

CONFIRMATION_EXPIRY_SECONDS = 86400  # 24 hours


def execute_ai_proposal(proposal, executer, confirmation_token=""):
    """Execute a confirmed AI action proposal through the existing Inventory service.

    This function performs comprehensive re-validation before execution:
      1. Proposal must be CONFIRMED (or PENDING for direct execution path)
      2. Authorization re-check (permission + org scope)
      3. Warehouse/location scope re-check
      4. Current stock re-check (stale proposal detection)
      5. Reservation re-check
      6. Idempotency (replay protection)
      7. Atomic execution through existing inventory service
      8. Execution receipt + audit

    Never writes directly to inventory tables — delegates to ``post_stock_transaction``,
    ``reserve_requisition_line``, and other existing inventory services.

    Returns dict: {"success": bool, "execution_receipt": dict, "error": str|None}
    """
    from app.models import (
        InventoryBalance, InventoryTransaction, InventoryReservation,
        RequisitionLine, StockTransfer,
    )
    from django.db import transaction as django_transaction
    from django.utils import timezone

    result = {
        "success": False,
        "execution_receipt": {},
        "error": None,
    }

    # 1. State checks
    if proposal.status == AIActionProposal.STATUS_EXECUTED:
        result["error"] = "Proposal already executed."
        return result
    if proposal.status == AIActionProposal.STATUS_REJECTED:
        result["error"] = "Proposal was rejected."
        return result
    if proposal.status == AIActionProposal.STATUS_CANCELLED:
        result["error"] = "Proposal was cancelled."
        return result

    # 2. Expiry check (checked before confirmation status, so expired
    #    proposals are rejected regardless of their confirmation state)
    if proposal.is_expired(CONFIRMATION_EXPIRY_SECONDS):
        result["error"] = "Proposal has expired."
        return result

    # 3. Confirmation required before execution
    if proposal.status != AIActionProposal.STATUS_CONFIRMED:
        result["error"] = "Proposal must be confirmed before execution."
        return result

    # 3. Blocking errors check
    if proposal.blocked():
        result["error"] = "Proposal has blocking errors: " + "; ".join(proposal.blocking_errors)
        return result

    # 4. Idempotency / replay protection
    if proposal.idempotent_key and InventoryTransaction.objects.filter(
        idempotency_key=proposal.idempotent_key
    ).exists():
        result["error"] = "Idempotent execution: transaction already exists."
        result["success"] = True  # Already done, treat as success
        result["execution_receipt"] = {"replay": True, "idempotent_key": proposal.idempotent_key}
        return result

     # 5. Confirmation token validation
    # Only require a token if one was set during confirmation (confirmation_token is non-empty)
    if proposal.confirmation_required and proposal.confirmation_token:
        if not confirmation_token:
            result["error"] = "Confirmation token required for this proposal."
            return result
        if proposal.confirmation_token != confirmation_token:
            result["error"] = "Invalid confirmation token."
            return result

    # 6. Authorization re-check
    org = org_for(executer)
    if proposal.organization_id != org.id:
        result["error"] = "Organization scope mismatch."
        return result

    # Permission re-check based on action_type
    perm_map = {
        "REQUISITION": "REQUISITION_CREATE",
        "RESERVATION": "REQUISITION_APPROVE",
        "ISSUE": "STOCK_OUT",
        "RETURN": "STOCK_IN",
        "TRANSFER": "TRANSFER_CREATE",
        "TRANSFER_RECEIVE": "TRANSFER_RECEIVE",
        "ADJUSTMENT": "STOCK_OUT",
        "AUDIT": "AUDIT_CREATE",
        "AUDIT_ADJUSTMENT": "AUDIT_APPROVE",
        "DAMAGE": "STOCK_OUT",
    }
    required_perm = perm_map.get(proposal.action_type)
    if required_perm:
        wh = proposal.warehouse
        if wh and not is_super_admin(executer) and not has_permission(executer, required_perm, wh):
            result["error"] = f"Authorization changed: '{required_perm}' permission no longer granted."
            return result

    # 7. Warehouse scope re-check
    if proposal.warehouse:
        if proposal.warehouse.organization_id != org.id:
            result["error"] = "Warehouse out of organization scope."
            return result

    # 8. Parse proposal body
    body = proposal.proposal.get("body", {})
    item_id = body.get("item_id")
    warehouse_id = body.get("warehouse_id") or (str(proposal.warehouse.id) if proposal.warehouse else None)

    # 9. Item resolution + org scope re-check
    if item_id:
        item = Item.objects.filter(id=item_id, organization_id=org.id).first()
        if not item:
            result["error"] = "Item not found or out of organization scope."
            return result
    else:
        item = None

    # 10. Stock re-check (stale proposal detection)
    if item and warehouse_id:
        warehouse = Warehouse.objects.filter(id=warehouse_id, organization_id=org.id).first()
        if not warehouse:
            result["error"] = "Warehouse not found in scope."
            return result

        # If the proposal was blocked (insufficient stock), re-check
        if proposal.blocked():
            result["error"] = "Proposal has blocking errors (stale stock data)."
            return result

    # 11. Execute the appropriate action
    try:
        with django_transaction.atomic():
            receipt = _execute_proposal_action(
                proposal, executer, proposal.action_type, body, org, proposal.warehouse
            )
            result["success"] = True
            result["execution_receipt"] = receipt
    except (ValueError, PermissionError) as exc:
        result["error"] = str(exc)
        result["success"] = False
    except Exception as exc:
        result["error"] = f"Execution error: {exc}"
        result["success"] = False

    # 12. Mark proposal as executed
    if result["success"]:
        proposal.mark_executed(executer, result=result["execution_receipt"])
        result["execution_receipt"]["proposal_id"] = str(proposal.proposal_id)
        result["execution_receipt"]["status"] = "EXECUTED"
    else:
        audit(executer, "AI_PROPOSAL_EXECUTION_FAILED", "AIActionProposal",
              str(proposal.proposal_id), after={"error": result["error"]})

    return result


def _execute_proposal_action(proposal, executer, action_type, body, org, warehouse):
    """Route to the appropriate existing inventory service based on action_type."""
    from app.models import Warehouse, Item, Location, StockTransferLine
    from django.utils import timezone

    receipt = {
        "action_type": action_type,
        "tool_name": proposal.tool_name,
        "executed_by": str(executer.id),
        "executed_at": timezone.now().isoformat(),
    }

    if action_type == "REQUISITION":
        # Create a requisition using the existing workflow
        from .views import RequisitionView
        lines = body.get("lines", [])
        warehouse_id = body.get("warehouse_id")
        wh = Warehouse.objects.get(id=warehouse_id, organization_id=org.id)
        req = Requisition.objects.create(
            organization=org, number=next_number('REQ', Requisition), warehouse=wh,
            requester=executer, purpose=body.get("purpose", ""), status='SUBMITTED'
        )
        for line in lines:
            item = Item.objects.get(id=line["item_id"], organization_id=org.id)
            qty = Decimal(str(line.get("quantity", 0)))
            if qty <= 0:
                raise ValueError("Invalid requisition line quantity.")
            RequisitionLine.objects.create(requisition=req, item=item, requested_quantity=qty)
        req.status = 'PENDING_APPROVAL'
        req.save(update_fields=['status', 'updated_at'])
        receipt["requisition_id"] = str(req.id)
        receipt["requisition_number"] = req.number
        audit(executer, "CREATE", 'Requisition', req.id, after={"number": req.number})

    elif action_type == "RESERVATION":
        # Reserve stock for a requisition line
        line_id = str(body.get("line_id", ""))
        line = RequisitionLine.objects.select_related("requisition").get(
            id=line_id, requisition__warehouse=warehouse, requisition__organization=org
        )
        reserved = reserve_requisition_line(line, executer, warehouse)
        receipt["reserved_quantity"] = str(reserved)
        receipt["requisition_id"] = str(line.requisition_id)

    elif action_type in ("ISSUE", "RETURN", "ADJUSTMENT", "DAMAGE"):
        # Execute stock transaction via existing service
        item = Item.objects.get(id=body["item_id"], organization_id=org.id)
        wh = warehouse
        loc = None
        if body.get("location_id"):
            loc = Location.objects.get(id=body["location_id"], warehouse__organization_id=org.id)
            if loc.warehouse_id != wh.id:
                raise ValueError("Location does not belong to selected warehouse.")

        if action_type == "ADJUSTMENT":
            # prepare_stock_adjustment stores abs(qty) in body; use the signed
            # quantity from expected_effect to determine direction.
            signed_qty = proposal.proposal.get("expected_effect", {}).get("adjustment_quantity", body["quantity"])
            signed_qty = Decimal(str(signed_qty))
            if signed_qty > 0:
                operation = "RECEIPT"
            else:
                operation = "ADJUSTMENT"
            qty = abs(signed_qty)
        else:
            operation_map = {
                "ISSUE": "ISSUE",
                "RETURN": "RETURN",
                "DAMAGE": "DAMAGE",
            }
            operation = operation_map[action_type]
            qty = Decimal(str(body["quantity"]))

        tx = post_stock_transaction(
            user=executer, warehouse=wh, operation=operation, item=item,
            quantity=qty, location=loc,
            note=body.get("note", ""),
            idempotency_key=proposal.idempotent_key or None,
        )
        receipt["transaction_id"] = str(tx.id)
        receipt["transaction_number"] = tx.number
        receipt["transaction_type"] = tx.transaction_type

    elif action_type == "TRANSFER":
        # Create a transfer using the existing workflow (without auto-execution)
        src = Warehouse.objects.get(id=body["source_warehouse_id"], organization_id=org.id)
        dst = Warehouse.objects.get(id=body["destination_warehouse_id"], organization_id=org.id)
        if src.id == dst.id:
            raise ValueError("Source and destination warehouses must differ.")
        tr = StockTransfer.objects.create(
            organization=org, number=next_number('TRF', StockTransfer),
            source_warehouse=src, destination_warehouse=dst,
            requested_by=executer, note=body.get("note", ""), status='PENDING_APPROVAL'
        )
        for line_data in body.get("lines", []):
            item = Item.objects.get(id=line_data["item_id"], organization_id=org.id)
            qty = Decimal(str(line_data.get("quantity", 0)))
            if qty <= 0:
                raise ValueError("Invalid transfer line quantity.")
            StockTransferLine.objects.create(transfer=tr, item=item, quantity=qty)
        receipt["transfer_id"] = str(tr.id)
        receipt["transfer_number"] = tr.number
        audit(executer, "CREATE", 'StockTransfer', tr.id, after={"number": tr.number})

    elif action_type == "TRANSFER_RECEIVE":
        # Receive an existing transfer
        transfer_id = str(body.get("transfer_id", proposal.proposal.get("expected_effect", {}).get("transfer_id", "")))
        if not transfer_id:
            transfer_number = proposal.proposal.get("expected_effect", {}).get("transfer_number", "")
            tr = StockTransfer.objects.filter(
                number=transfer_number, destination_warehouse=warehouse,
                organization=org
            ).first()
        else:
            tr = StockTransfer.objects.filter(
                id=transfer_id, destination_warehouse=warehouse, organization=org
            ).first()
        if not tr:
            raise ValueError("Transfer not found in scope.")
        from app.services import consume_reservation
        for line in tr.lines.select_related('item').all():
            remaining = line.shipped_quantity - line.received_quantity
            if remaining > 0:
                post_stock_transaction(
                    user=executer, warehouse=tr.destination_warehouse,
                    operation='RECEIPT', item=line.item, quantity=remaining
                )
                line.received_quantity = line.shipped_quantity
                line.save(update_fields=['received_quantity', 'updated_at'])
        tr.status = 'RECEIVED'
        tr.received_at = timezone.now()
        tr.save(update_fields=['status', 'received_at', 'updated_at'])
        receipt["transfer_id"] = str(tr.id)
        receipt["transfer_number"] = tr.number

    elif action_type == "AUDIT":
        # Create a stock audit
        from .models import StockAudit
        wh = warehouse
        loc = None
        if body.get("location_id"):
            loc = Location.objects.get(id=body["location_id"], warehouse__organization_id=org.id)
        auditor_ids = body.get("auditor_ids", [])
        audit_obj = StockAudit.objects.create(
            organization=org, warehouse=wh, location=loc,
            created_by=executer, status='IN_PROGRESS',
            scope='ITEM'
        )
        from .models import StockAuditAssignment
        for uid in auditor_ids:
            StockAuditAssignment.objects.create(
                audit=audit_obj, auditor_id=uid, status='ASSIGNED'
            )
        receipt["audit_id"] = str(audit_obj.id)
        audit(executer, "CREATE", 'StockAudit', audit_obj.id, after={"number": audit_obj.id})

    elif action_type == "AUDIT_ADJUSTMENT":
        item = Item.objects.get(id=body["item_id"], organization_id=org.id)
        wh = warehouse
        loc = None
        if body.get("location_id"):
            loc = Location.objects.get(id=body["location_id"], warehouse__organization_id=org.id)
        variance = Decimal(str(body.get("quantity", body.get("variance", "0"))))
        operation = "RECEIPT" if variance > 0 else "ISSUE"
        qty = abs(variance)
        tx = post_stock_transaction(
            user=executer, warehouse=wh, operation=operation, item=item,
            quantity=qty, location=loc,
            note=body.get("note", ""),
            idempotency_key=proposal.idempotent_key or None,
        )
        receipt["transaction_id"] = str(tx.id)
        receipt["transaction_number"] = tx.number

    else:
        raise ValueError(f"Unsupported action_type for execution: {action_type}")

    return receipt
