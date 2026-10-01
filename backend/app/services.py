from decimal import Decimal
import base64
import hashlib
import io
import os
import secrets
from datetime import timedelta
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
    ItemWarehousePolicy, ReorderEvent, Party, RequisitionLine,
    OneTimePassword, SecurityEvent, FailedLoginAttempt, GatePass
)


def org_for(user):
    profile = getattr(user, 'profile', None)
    if profile:
        membership = OrganizationMembership.objects.filter(user=user, status='ACTIVE').select_related('organization').first()
        if membership:
            return membership.organization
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
    if operation not in {'OPENING', 'RECEIPT', 'ISSUE', 'RETURN', 'ADJUSTMENT'}:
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
        transaction_type={'OPENING':'OPENING','RECEIPT':'RECEIPT','ISSUE':'ISSUE','RETURN':'RETURN','ADJUSTMENT':'ADJUSTMENT'}[operation],
        warehouse=warehouse, performed_by=user, status='POSTED', party=party, note_en=note,
        posted_at=timezone.now(), idempotency_key=idempotency_key
    )
    if operation in {'ISSUE', 'ADJUSTMENT'}:
        available = sum((b.available_quantity for b in InventoryBalance.objects.select_for_update().filter(
            organization=org, warehouse=warehouse, item=item)), Decimal('0'))
        if operation == 'ISSUE' and available < quantity:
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
    if inventory_unit:
        inventory_unit.current_location = location or inventory_unit.current_location
        if movement_type == 'IN':
            inventory_unit.status = 'AVAILABLE'
        elif movement_type == 'OUT':
            if operation == 'ISSUE':
                inventory_unit.status = 'DISPOSED'
            elif operation == 'RETURN':
                inventory_unit.status = 'RETURNED'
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
