from decimal import Decimal
from datetime import timedelta
import io
from celery import shared_task
from django.db import transaction
from django.db.models import Sum
from .models import Organization, InventoryMonthlySnapshot, InventoryMonthlySnapshotLine, InventoryBalance, ItemWarehousePolicy, ReorderEvent, Notification, NotificationRule, NotificationRuleRole, UserRoleAssignment, Role, RoleWarehouseScope

@shared_task
def create_monthly_snapshots():
    month = timezone.localdate().replace(day=1)
    created_count = 0
    for org in Organization.objects.filter(is_active=True):
        snapshot, created = InventoryMonthlySnapshot.objects.get_or_create(organization=org, snapshot_month=month)
        if not created and snapshot.status == 'FINAL':
            continue
        with transaction.atomic():
            InventoryMonthlySnapshotLine.objects.filter(snapshot=snapshot).delete()
            for b in InventoryBalance.objects.filter(organization=org).select_related('item','warehouse','location','lot'):
                InventoryMonthlySnapshotLine.objects.create(
                    snapshot=snapshot, warehouse=b.warehouse, location=b.location, item=b.item, lot=b.lot,
                    inventory_status=b.inventory_status, quantity=b.quantity,
                    reserved_quantity=b.reserved_quantity, available_quantity=b.available_quantity,
                    unit_cost=b.unit_cost, total_value=b.quantity*b.unit_cost
                )
            snapshot.status='FINAL'; snapshot.save(update_fields=['status','updated_at'])
            created_count += 1
    return created_count


@shared_task
def check_reorder_notifications():
    from django.utils import timezone
    triggered_count = 0
    for org in Organization.objects.filter(is_active=True):
        policies = ItemWarehousePolicy.objects.filter(organization=org).select_related('item','warehouse')
        for policy in policies:
            balances = InventoryBalance.objects.filter(organization=org, item=policy.item, warehouse=policy.warehouse,
                inventory_status='AVAILABLE').aggregate(total=Sum('available_quantity'))
            available = balances['total'] or Decimal('0')
            if available <= policy.reorder_point:
                existing = ReorderEvent.objects.filter(organization=org, item=policy.item, warehouse=policy.warehouse,
                    triggered_at__gte=timezone.now() - timedelta(hours=24), status='OPEN').first()
                if not existing:
                    ev = ReorderEvent.objects.create(
                        organization=org, item=policy.item, warehouse=policy.warehouse,
                        quantity_at_trigger=available, reorder_point=policy.reorder_point, status='OPEN')
                    triggered_count += 1
                    # Fire notifications to warehouse-scoped role recipients
                    rules = NotificationRule.objects.filter(organization=org, event_code='REORDER', is_enabled=True)
                    for rule in rules:
                        users = set()
                        for nrr in rule.role_recipients.all():
                            assignments = UserRoleAssignment.objects.filter(role=nrr.role, warehouse=policy.warehouse, is_active=True)
                            for a in assignments:
                                users.add(a.user_id)
                        for nru in rule.user_recipients.all():
                            users.add(nru.user_id)
                        for uid in users:
                            Notification.objects.create(
                                organization=org, user_id=uid, event_code='REORDER',
                                title_en=f'Reorder needed: {policy.item.name_en or policy.item.sku}',
                                message_en=f'Item {policy.item.sku} ({policy.item.name_en}) in warehouse {policy.warehouse.code} has {available} available. Reorder point is {policy.reorder_point}.',
                                entity_type='ItemWarehousePolicy', entity_id=str(policy.id))
    return triggered_count


@shared_task
def process_import_job_task(import_job_id, user_id=None):
    from django.contrib.auth.models import User
    from django.utils import timezone
    user = User.objects.get(pk=user_id) if user_id else None
    from .services import process_import_job
    return process_import_job(import_job_id, user=user)


@shared_task
def send_email_report(report_definition_id, recipient_email, user_id=None):
    from django.utils import timezone
    from django.core.mail import EmailMessage
    from django.template.loader import render_to_string
    from .models import ReportDefinition, ReportExecution
    from .services import org_for
    user = User.objects.get(pk=user_id) if user_id else None
    org = org_for(user) if user else None
    if not org:
        return {'error': 'No organization'}
    report_def = ReportDefinition.objects.filter(organization=org, pk=report_definition_id).first()
    if not report_def:
        return {'error': 'Report definition not found'}
    exec_record = ReportExecution.objects.create(
        organization=org, report_definition=report_def,
        requested_by=user if user else None, format='pdf', status='STARTED',
        started_at=timezone.now()
    )
    try:
        from .views import ReportView
        buf = io.BytesIO()
        from reportlab.lib.pagesizes import A4, landscape
        from reportlab.lib import colors
        from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer
        from reportlab.lib.styles import getSampleStyleSheet
        doc = SimpleDocTemplate(buf, pagesize=landscape(A4))
        styles = getSampleStyleSheet()
        data = [['Field', 'Value']]
        for line in report_def.columns.all().order_by('display_order'):
            data.append([line.label_en, line.column_key])
        table = Table(data)
        table.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (-1, 0), colors.grey),
            ('TEXTCOLOR', (0, 0), (-1, 0), colors.whitesmoke),
            ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
            ('FONTSIZE', (0, 0), (-1, -1), 8),
            ('GRID', (0, 0), (-1, -1), 0.5, colors.grey),
            ('ROWBACKGROUNDS', (0, 1), (-1, -1), [colors.white, colors.aliceblue]),
        ]))
        elements = [Paragraph(report_def.name_en, styles['Heading2']), Spacer(6, 12), table]
        doc.build(elements)
        exec_record.status = 'COMPLETED'
        exec_record.completed_at = timezone.now()
        exec_record.save(update_fields=['status', 'completed_at'])
        msg = EmailMessage(
            subject=f'Inventory Report: {report_def.name_en}',
            body=f'Please find the attached report for {report_def.name_en}.',
            to=[recipient_email],
        )
        msg.attach(f'report_{report_def.code}.pdf', buf.getvalue(), 'application/pdf')
        msg.send(fail_silently=True)
        return {'status': 'sent', 'recipient': recipient_email, 'report': report_def.code}
    except Exception as e:
        exec_record.status = 'FAILED'
        exec_record.error_message = str(e)
        exec_record.completed_at = timezone.now()
        exec_record.save(update_fields=['status', 'error_message', 'completed_at'])
        return {'error': str(e)}


@shared_task
def poll_external_items_task(integration_system_id):
    import requests
    from .models import IntegrationSystem, ExternalItemMapping, Item, Organization
    from .services import decrypt_secret, org_for
    system = IntegrationSystem.objects.select_related('organization').get(pk=integration_system_id)
    if not system.is_enabled or not system.base_url:
        return {'status': 'skipped', 'reason': 'Integration system not enabled or no base_url'}
    credentials = decrypt_secret(system.encrypted_credentials) if system.encrypted_credentials else ''
    headers = {'Accept': 'application/json'}
    if system.authentication_type == 'API_KEY':
        headers['Authorization'] = f'Bearer {credentials}'
    try:
        resp = requests.get(f'{system.base_url.rstrip("/")}/items/', headers=headers, timeout=30)
        resp.raise_for_status()
        external_items = resp.json()
        org = system.organization
        imported = 0
        for ext_item in external_items:
            ext_id = str(ext_item.get('id', ''))
            ext_code = ext_item.get('sku', ext_item.get('code', ''))
            mapping = ExternalItemMapping.objects.filter(integration_system=system, external_item_id=ext_id).first()
            if mapping:
                item = mapping.item
                item.name_en = ext_item.get('name', item.name_en)
                item.name_bn = ext_item.get('name_bn', item.name_bn)
                item.save(update_fields=['name_en', 'name_bn', 'updated_at'])
            else:
                item = Item.objects.filter(organization=org, sku=ext_code).first()
                if item:
                    ExternalItemMapping.objects.create(
                        integration_system=system, external_item_id=ext_id,
                        item=item, external_item_code=ext_code,
                        last_synced_at=timezone.now()
                    )
            if mapping:
                mapping.last_synced_at = timezone.now()
                mapping.save(update_fields=['last_synced_at'])
            imported += 1
        return {'status': 'polled', 'imported': imported}
    except Exception as e:
        return {'status': 'error', 'error': str(e)}


@shared_task
def poll_all_external_systems():
    from .models import IntegrationSystem
    systems = IntegrationSystem.objects.filter(is_enabled=True, base_url__isnull=False)
    results = []
    for system in systems:
        results.append(poll_external_items_task.delay(system.id))
    return {'status': 'queued', 'count': len(results)}
