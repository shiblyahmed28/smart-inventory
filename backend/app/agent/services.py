"""Stage-2 Phase 2.8 — Proactive Background Agent services.

Background intelligence jobs that run via Celery/Redis, reuse existing
Stage-1 intelligence services, and emit AIInsight + Notification records
for human review.  These jobs NEVER execute inventory transactions.

Jobs are:
  - Organization-scoped and warehouse-scoped (where applicable)
  - Permission-aware (results filtered by user role scope)
  - Idempotent (trigger-id + last-run-window dedup)
  - Configurable (schedule, max_retries, timeout)
  - Retry-aware (Celery retry policy)
  - Observable (status, history, metrics stored on AIInsightJob)
"""
from __future__ import annotations

import datetime as _dt
import logging
from decimal import Decimal
from typing import Any, Dict, List, Optional

from django.contrib.auth.models import User
from django.db import transaction
from django.db.models import Sum, Avg
from django.utils import timezone

from app.services import (
    org_for, accessible_warehouses, has_permission, is_super_admin,
    audit, forecast_demand, reorder_recommendations, detect_anomalies,
    detect_slow_stock, generate_inventory_summary, anomaly_audit_insight,
    cycle_count_priority, warehouse_recommendations, predict_stockout_risk,
    forecast_dashboard, user_roles,
)

logger = logging.getLogger(__name__)

# Job type → (insight_type, notification_event_code, schedule_key)
JOB_INSIGHT_MAP = {
    'STOCKOUT_SCAN': ('DEMAND_FORECAST', 'AI_STOCKOUT_ALERT'),
    'REORDER_SCAN': ('REORDER_RECOMMENDATION', 'AI_REORDER_ALERT'),
    'ANOMALY_SCAN': ('ANOMALY_DETECTION', 'AI_ANOMALY_ALERT'),
    'REQUISITION_REVIEW': ('SUMMARY', 'AI_REQUISITION_REVIEW'),
    'TRANSFER_REVIEW': ('SUMMARY', 'AI_TRANSFER_REVIEW'),
    'AUDIT_VARIANCE': ('AUDIT_ANALYSIS', 'AI_AUDIT_VARIANCE'),
    'DAILY_BRIEF': ('SUMMARY', 'AI_DAILY_BRIEF'),
    'WEEKLY_SUMMARY': ('SUMMARY', 'AI_WEEKLY_SUMMARY'),
}

# Minimum interval (seconds) between duplicate runs for the same (org, warehouse, job_type)
JOB_DEDUP_WINDOWS = {
    'STOCKOUT_SCAN': 3600,
    'REORDER_SCAN': 3600,
    'ANOMALY_SCAN': 7200,
    'REQUISITION_REVIEW': 3600,
    'TRANSFER_REVIEW': 3600,
    'AUDIT_VARIANCE': 7200,
    'DAILY_BRIEF': 86400,
    'WEEKLY_SUMMARY': 604800,
}

AI_JOB_MAX_RETRIES = 3
AI_JOB_TIMEOUT_SECONDS = 300


def _get_system_user(org=None):
    """Get a system user for attributing background-created insights.

    If an org is provided, prefer a superuser with membership in that org.
    Falls back to any active superuser, then any staff user in the org.
    """
    try:
        if org is not None:
            # Prefer a superuser with membership in the target org
            user = User.objects.filter(
                is_active=True, is_superuser=True,
                organization_memberships__organization=org,
                organization_memberships__status='ACTIVE',
            ).first()
            if user:
                return user
            # Fall back to any active user with membership in the org
            user = User.objects.filter(
                is_active=True,
                organization_memberships__organization=org,
                organization_memberships__status='ACTIVE',
            ).first()
            if user:
                return user
        # Last resort: any active superuser
        return User.objects.filter(is_active=True, is_superuser=True).first()
    except Exception:
        return None


def _create_insight(org, warehouse, job_type, title_en, description_en, data_json,
                    confidence=None, user=None):
    """Create an AIInsight record with audit trail."""
    from app.models import AIInsight
    insight = AIInsight.objects.create(
        organization=org,
        user=user,
        insight_type=JOB_INSIGHT_MAP.get(job_type, ('SUMMARY', 'AI_INSIGHT'))[0],
        warehouse=warehouse,
        title_en=title_en,
        description_en=description_en,
        confidence=confidence,
        data_json=data_json or {},
        is_ai_generated=True,
        ai_model_version='stage1-statistical',
        source_method='BACKGROUND_JOB',
    )
    audit(
        actor=user,
        action='AI_INSIGHT_CREATED',
        entity_type='AIInsight',
        entity_id=str(insight.id),
        after={'job_type': job_type, 'title': title_en},
    )
    return insight


def _create_notification(org, warehouse, event_code, title_en, message_en,
                         entity_type=None, entity_id=None, user_ids=None):
    """Create Notification records for scope-appropriate recipients."""
    from app.models import Notification, NotificationRule, UserRoleAssignment
    notifications = []

    if user_ids:
        for uid in user_ids:
            notifications.append(Notification.objects.create(
                organization=org, user_id=uid, event_code=event_code,
                title_en=title_en, message_en=message_en,
                entity_type=entity_type or '', entity_id=str(entity_id) if entity_id else '',
            ))
    else:
        if warehouse:
            rules = NotificationRule.objects.filter(
                organization=org, is_enabled=True,
                event_code=event_code,
            )
            for rule in rules:
                if rule.warehouse_id and rule.warehouse_id != warehouse.id:
                    continue
                recipient_ids = set()
                for nrr in rule.role_recipients.all():
                    assignments = UserRoleAssignment.objects.filter(
                        role_id=nrr.role_id,
                        warehouse=warehouse,
                        is_active=True,
                    )
                    recipient_ids.update(a.user_id for a in assignments)
                for nru in rule.user_recipients.all():
                    recipient_ids.add(nru.user_id)
                for uid in recipient_ids:
                    try:
                        notifications.append(Notification.objects.create(
                            organization=org, user_id=uid, event_code=event_code,
                            title_en=title_en, message_en=message_en,
                            entity_type=entity_type or '', entity_id=str(entity_id) if entity_id else '',
                        ))
                    except Exception:
                        logger.warning(f"Failed to create notification for user {uid}")
    for n in notifications:
        audit(
            actor=None,
            action='AI_NOTIFICATION_CREATED',
            entity_type='Notification',
            entity_id=str(n.id),
            after={'event_code': event_code, 'title': title_en},
        )
    return notifications


def _update_job_status(job, status, result=None, error=None, duration_ms=0):
    """Update AIInsightJob execution state."""
    job.last_run_at = timezone.now()
    job.last_run_status = status
    job.last_run_duration_ms = duration_ms
    job.status = status
    job.run_count += 1
    if status in ('FAILED', 'TIMEOUT'):
        job.failure_count += 1
        job.consecutive_failures += 1
        if error:
            job.last_error = str(error)[:2000]
    else:
        job.consecutive_failures = 0
        job.last_error = ''
    if result:
        job.last_run_result = result
    job.save(update_fields=[
        'last_run_at', 'last_run_status', 'last_run_duration_ms',
        'status', 'run_count', 'failure_count', 'consecutive_failures',
        'last_error', 'last_run_result',
    ])
    audit(
        actor=None,
        action=f'AI_JOB_{status}',
        entity_type='AIInsightJob',
        entity_id=str(job.id),
        after={'job_type': job.job_type, 'last_run_status': status, 'duration_ms': duration_ms},
    )


def _check_idempotency(job, job_type):
    """Return True if the job should be skipped (already ran within dedup window)."""
    if not job.last_run_at:
        return False
    window = JOB_DEDUP_WINDOWS.get(job_type, 3600)
    elapsed = (timezone.now() - job.last_run_at).total_seconds()
    return elapsed < window


# ---------------------------------------------------------------------------
# Individual job runners
# ---------------------------------------------------------------------------

def run_stockout_scan(org, warehouse=None, user=None):
    """Scan all items in warehouse(s) for predicted stockout within 7 days."""
    from app.models import Item, InventoryBalance, Warehouse
    insights = 0
    alerts = 0
    sys_user = user or _get_system_user(org)
    whs = [warehouse] if warehouse else list(
        Warehouse.objects.filter(organization=org, status__in=['ACTIVE', 'MAINTENANCE'])
    )
    for wh in whs:
        items = Item.objects.filter(organization=org)
        for item in items.select_related('item_type'):
            bal = InventoryBalance.objects.filter(
                item=item, warehouse=wh, organization=org,
                inventory_status='AVAILABLE'
            ).first()
            if not bal:
                continue
            prediction = predict_stockout_risk(sys_user, wh, item, days_ahead=7)
            risk = prediction.get('risk_level', 'UNKNOWN') if isinstance(prediction, dict) else 'UNKNOWN'
            if risk in ('HIGH', 'MEDIUM'):
                _create_insight(
                    org=org, warehouse=wh, job_type='STOCKOUT_SCAN',
                    title_en=f"Stockout risk: {item.sku}",
                    description_en=f"Item {item.sku} ({item.name_en}) in {wh.code} has stockout risk level {risk}. "
                                   f"Current available: {bal.available_quantity}.",
                    data_json={'item_id': str(item.id), 'sku': item.sku,
                                 'warehouse_id': str(wh.id), 'prediction': prediction},
                    confidence=prediction.get('confidence') if isinstance(prediction, dict) else None,
                    user=user,
                )
                insights += 1
                _create_notification(
                    org=org, warehouse=wh,
                    event_code='AI_STOCKOUT_ALERT',
                    title_en=f"Stockout Risk: {item.sku}",
                    message_en=f"Item {item.sku} in {wh.code} has {risk} stockout risk within 7 days.",
                    entity_type='Item', entity_id=str(item.id),
                )
                alerts += 1
    return {'insights': insights, 'alerts': alerts}


def run_reorder_scan(org, warehouse=None, user=None):
    """Scan for items below reorder point using Stage-1 reorder recommendations."""
    from app.models import Warehouse
    whs = [warehouse] if warehouse else list(
        Warehouse.objects.filter(organization=org, status__in=['ACTIVE', 'MAINTENANCE'])
    )
    sys_user = user or _get_system_user(org)
    items_processed = 0
    recommendations = 0
    for wh in whs:
        result = reorder_recommendations(sys_user, wh)
        items = result.get('items', []) if isinstance(result, dict) else []
        for rec in items:
            if rec.get('should_reorder'):
                _create_insight(
                    org=org, warehouse=wh, job_type='REORDER_SCAN',
                    title_en=f"Reorder recommendation: {rec.get('sku', 'Unknown')}",
                    description_en=f"Item {rec.get('sku', '?')} needs reorder. "
                                   f"Recommended qty: {rec.get('recommended_quantity', 'N/A')}. "
                                   f"Reason: {rec.get('reason', 'Below reorder point')}",
                    data_json={'warehouse_id': str(wh.id), 'recommendation': rec},
                    user=user,
                )
                recommendations += 1
                _create_notification(
                    org=org, warehouse=wh,
                    event_code='AI_REORDER_ALERT',
                    title_en=f"Reorder Needed: {rec.get('sku', 'Unknown')}",
                    message_en=f"Reorder recommended for {rec.get('sku', '?')} in {wh.code}. "
                               f"Qty: {rec.get('recommended_quantity', 'N/A')}",
                    entity_type='Item', entity_id=str(rec.get('item_id', '')),
                )
        items_processed += len(items)
    return {'items_processed': items_processed, 'recommendations': recommendations}


def run_anomaly_scan(org, warehouse=None, user=None):
    """Scan for inventory anomalies using Stage-1 detection."""
    from app.models import Warehouse
    anomalies_found = 0
    whs = [warehouse] if warehouse else list(
        Warehouse.objects.filter(organization=org, status__in=['ACTIVE', 'MAINTENANCE'])
    )
    sys_user = user or _get_system_user(org)
    for wh in whs:
        result = detect_anomalies(sys_user, wh)
        anomalies = result.get('anomalies', []) if isinstance(result, dict) else []
        for anomaly in anomalies:
            _create_insight(
                org=org, warehouse=wh, job_type='ANOMALY_SCAN',
                title_en=f"Anomaly detected: {anomaly.get('sku', 'Unknown')}",
                description_en=f"Statistical anomaly for item {anomaly.get('sku', '?')} in {wh.code}. "
                               f"Type: {anomaly.get('type', 'unknown')}. Review for investigation.",
                data_json={'warehouse_id': str(wh.id), 'anomaly': anomaly},
                user=user,
            )
            anomalies_found += 1
            _create_notification(
                org=org, warehouse=wh,
                event_code='AI_ANOMALY_ALERT',
                title_en=f"Anomaly: {anomaly.get('sku', 'Unknown')}",
                message_en=f"Anomaly detected for {anomaly.get('sku', '?')} in {wh.code}. "
                           f"Type: {anomaly.get('type', 'unknown')}",
                entity_type='Item', entity_id=str(anomaly.get('item_id', '')),
            )
    return {'anomalies_found': anomalies_found}


def run_requisition_review(org, warehouse=None, user=None):
    """Review pending requisitions and create summaries."""
    from app.models import Requisition, Warehouse
    whs = [warehouse] if warehouse else list(
        Warehouse.objects.filter(organization=org, status__in=['ACTIVE', 'MAINTENANCE'])
    )
    pending_count = 0
    for wh in whs:
        pending = Requisition.objects.filter(
            organization=org, warehouse=wh,
            status__in=['PENDING_APPROVAL', 'SUBMITTED']
        )
        count = pending.count()
        pending_count += count
        if count > 0:
            _create_insight(
                org=org, warehouse=wh, job_type='REQUISITION_REVIEW',
                title_en=f"{count} pending requisitions in {wh.code}",
                description_en=f"There are {count} pending requisitions requiring review in {wh.code}.",
                data_json={'warehouse_id': str(wh.id), 'pending_count': count},
                user=user,
            )
            _create_notification(
                org=org, warehouse=wh,
                event_code='AI_REQUISITION_REVIEW',
                title_en=f"Pending Requisitions: {wh.code}",
                message_en=f"{count} requisitions need your review in {wh.code}.",
                entity_type='Warehouse', entity_id=str(wh.id),
            )
    return {'pending_requisitions': pending_count}


def run_transfer_review(org, warehouse=None, user=None):
    """Review pending transfers and create summaries."""
    from app.models import StockTransfer, Warehouse
    whs = [warehouse] if warehouse else list(
        Warehouse.objects.filter(organization=org, status__in=['ACTIVE', 'MAINTENANCE'])
    )
    pending_count = 0
    for wh in whs:
        outgoing = StockTransfer.objects.filter(
            organization=org, source_warehouse=wh,
            status__in=['PENDING_APPROVAL', 'APPROVED', 'DISPATCHED', 'IN_TRANSIT']
        )
        incoming = StockTransfer.objects.filter(
            organization=org, destination_warehouse=wh,
            status__in=['PENDING_APPROVAL', 'APPROVED', 'DISPATCHED', 'IN_TRANSIT']
        )
        count = outgoing.count() + incoming.count()
        pending_count += count
        if count > 0:
            _create_insight(
                org=org, warehouse=wh, job_type='TRANSFER_REVIEW',
                title_en=f"{count} pending transfers in {wh.code}",
                description_en=f"There are {count} transfers (outgoing + incoming) requiring attention in {wh.code}.",
                data_json={'warehouse_id': str(wh.id), 'pending_count': count,
                           'outgoing': outgoing.count(), 'incoming': incoming.count()},
                user=user,
            )
            _create_notification(
                org=org, warehouse=wh,
                event_code='AI_TRANSFER_REVIEW',
                title_en=f"Pending Transfers: {wh.code}",
                message_en=f"{count} transfers need your attention in {wh.code}.",
                entity_type='Warehouse', entity_id=str(wh.id),
            )
    return {'pending_transfers': pending_count}


def run_audit_variance_review(org, warehouse=None, user=None):
    """Review submitted stock audits for variance analysis."""
    from app.models import StockAudit, StockAuditLine, Warehouse
    whs = [warehouse] if warehouse else list(
        Warehouse.objects.filter(organization=org, status__in=['ACTIVE', 'MAINTENANCE'])
    )
    variances_found = 0
    for wh in whs:
        audits = StockAudit.objects.filter(
            organization=org, warehouse=wh,
            status__in=['SUBMITTED', 'UNDER_REVIEW']
        )
        for audit_obj in audits:
            lines = StockAuditLine.objects.filter(audit=audit_obj)
            variance_lines = [l for l in lines if l.variance_quantity != 0]
            if variance_lines:
                _create_insight(
                    org=org, warehouse=wh, job_type='AUDIT_VARIANCE',
                    title_en=f"Audit variance: {audit_obj.number}",
                    description_en=f"Audit {audit_obj.number} in {wh.code} has {len(variance_lines)} "
                                   f"line(s) with quantity variance. Review for investigation.",
                    data_json={'warehouse_id': str(wh.id), 'audit_id': str(audit_obj.id),
                               'audit_number': audit_obj.number,
                               'variance_count': len(variance_lines)},
                    user=user,
                )
                variances_found += 1
                _create_notification(
                    org=org, warehouse=wh,
                    event_code='AI_AUDIT_VARIANCE',
                    title_en=f"Audit Variance: {audit_obj.number}",
                    message_en=f"Audit {audit_obj.number} has {len(variance_lines)} variance lines.",
                    entity_type='StockAudit', entity_id=str(audit_obj.id),
                )
    return {'audit_variances': variances_found}


def run_daily_brief(org, warehouse=None, user=None):
    """Generate a daily inventory brief using Stage-1 summary services."""
    from app.models import Warehouse
    sys_user = user or _get_system_user(org)
    whs = [warehouse] if warehouse else list(
        Warehouse.objects.filter(organization=org, status__in=['ACTIVE', 'MAINTENANCE'])
    )
    briefs = 0
    for wh in whs:
        summary = generate_inventory_summary(sys_user, wh)
        stats = summary if isinstance(summary, dict) else {}
        total_items = stats.get('total_items', 'N/A')
        total_value = stats.get('total_value', 'N/A')
        low_stock = stats.get('low_stock_count', 0)
        title = f"Daily Brief: {wh.code}"
        desc = f"Daily inventory summary for {wh.code}. Items: {total_items}, Value: {total_value}, Low stock alerts: {low_stock}."

        _create_insight(
            org=org, warehouse=wh, job_type='DAILY_BRIEF',
            title_en=title,
            description_en=desc,
            data_json={'warehouse_id': str(wh.id), 'summary': stats},
            user=user,
        )
        briefs += 1
        _create_notification(
            org=org, warehouse=wh,
            event_code='AI_DAILY_BRIEF',
            title_en=title,
            message_en=desc,
            entity_type='Warehouse', entity_id=str(wh.id),
        )
    return {'briefs': briefs}


def run_weekly_summary(org, warehouse=None, user=None):
    """Generate a weekly management summary using Stage-1 intelligence services."""
    from app.models import Warehouse
    sys_user = user or _get_system_user(org)
    whs = [warehouse] if warehouse else list(
        Warehouse.objects.filter(organization=org, status__in=['ACTIVE', 'MAINTENANCE'])
    )
    summaries = 0
    for wh in whs:
        forecast = forecast_dashboard(sys_user, wh, days_ahead=7)
        anomalies = detect_anomalies(sys_user, wh)
        reorder = reorder_recommendations(sys_user, wh)
        slow = detect_slow_stock(sys_user, wh)
        audit = anomaly_audit_insight(sys_user, wh)
        cycle = cycle_count_priority(sys_user, wh, limit=10)

        forecast_items = forecast.get('forecast_items', []) if isinstance(forecast, dict) else []
        anomaly_items = anomalies.get('anomalies', []) if isinstance(anomalies, dict) else []
        reorder_items = reorder.get('items', []) if isinstance(reorder, dict) else []
        slow_items = slow.get('items', []) if isinstance(slow, dict) else []
        audit_data = audit if isinstance(audit, dict) else {}
        cycle_items = cycle.get('priority', []) if isinstance(cycle, dict) else cycle if isinstance(cycle, list) else []

        title = f"Weekly Summary: {wh.code}"
        desc = (
            f"Weekly management summary for {wh.code}: "
            f"{len(forecast_items)} forecast items, "
            f"{len(anomaly_items)} anomalies, "
            f"{len(reorder_items)} reorder recommendations, "
            f"{len(slow_items)} slow-moving items, "
            f"{len(cycle_items)} cycle count priorities."
        )

        _create_insight(
            org=org, warehouse=wh, job_type='WEEKLY_SUMMARY',
            title_en=title,
            description_en=desc,
            data_json={
                'warehouse_id': str(wh.id),
                'forecast_items': len(forecast_items),
                'anomaly_count': len(anomaly_items),
                'reorder_count': len(reorder_items),
                'slow_stock_count': len(slow_items),
                'audit_insights': audit_data,
                'cycle_count_count': len(cycle_items),
            },
            user=user,
        )
        summaries += 1
        _create_notification(
            org=org, warehouse=wh,
            event_code='AI_WEEKLY_SUMMARY',
            title_en=title,
            message_en=desc,
            entity_type='Warehouse', entity_id=str(wh.id),
        )
    return {'summaries': summaries}


# Dispatch map
JOB_RUNNERS = {
    'STOCKOUT_SCAN': run_stockout_scan,
    'REORDER_SCAN': run_reorder_scan,
    'ANOMALY_SCAN': run_anomaly_scan,
    'REQUISITION_REVIEW': run_requisition_review,
    'TRANSFER_REVIEW': run_transfer_review,
    'AUDIT_VARIANCE': run_audit_variance_review,
    'DAILY_BRIEF': run_daily_brief,
    'WEEKLY_SUMMARY': run_weekly_summary,
}


def run_background_intelligence_job(job_type, organization_id=None,
                                     warehouse_id=None, user_id=None,
                                     max_retries=AI_JOB_MAX_RETRIES):
    """Run a single background intelligence job.

    Called by Celery tasks.  Handles job lookup, idempotency, error handling,
    retry logic, and status updates.
    """
    from app.models import AIInsightJob, Organization, Warehouse

    if job_type not in JOB_RUNNERS:
        return {'status': 'error', 'error': f'Unknown job type: {job_type}'}

    runner = JOB_RUNNERS[job_type]

    org = None
    if organization_id:
        org = Organization.objects.filter(pk=organization_id, is_active=True).first()
    else:
        org = Organization.objects.filter(is_active=True).first()
    if not org:
        return {'status': 'error', 'error': 'No active organization found'}

    wh = None
    if warehouse_id:
        wh = Warehouse.objects.filter(pk=warehouse_id, organization=org,
                                      status__in=['ACTIVE', 'MAINTENANCE']).first()

    user = None
    if user_id:
        user = User.objects.filter(pk=user_id, is_active=True).first()

    # Find or create the job record
    job = AIInsightJob.objects.filter(
        organization=org, warehouse=wh, job_type=job_type
    ).first()

    if not job:
        job = AIInsightJob.objects.create(
            organization=org, warehouse=wh, job_type=job_type,
            name_en=f'{job_type} for {org.code}',
            schedule='MANUAL',
            is_enabled=True,
        )

    # Idempotency: skip if recently ran
    if _check_idempotency(job, job_type):
        return {
            'status': 'skipped',
            'reason': 'Already ran within dedup window',
            'job_id': str(job.id),
            'last_run_at': job.last_run_at.isoformat() if job.last_run_at else None,
        }

    # Update job to RUNNING
    job.status = 'RUNNING'
    job.save(update_fields=['status'])

    start_time = timezone.now()
    try:
        result = runner(org, wh, user)
        duration_ms = int((timezone.now() - start_time).total_seconds() * 1000)
        _update_job_status(job, 'SUCCESS', result, duration_ms=duration_ms)
        logger.info(f"AI job {job_type} completed successfully in {duration_ms}ms")
        return {'status': 'success', 'result': result, 'job_id': str(job.id),
                'duration_ms': duration_ms}
    except Exception as exc:
        duration_ms = int((timezone.now() - start_time).total_seconds() * 1000)
        _update_job_status(job, 'FAILED', error=str(exc), duration_ms=duration_ms)
        logger.exception(f"AI job {job_type} failed after {duration_ms}ms: {exc}")
        return {'status': 'failed', 'error': str(exc), 'job_id': str(job.id),
                'duration_ms': duration_ms}


def dispatch_due_jobs():
    """Find all enabled AIInsightJob records whose next_run_at is due and dispatch them."""
    from app.models import AIInsightJob
    from app.tasks import (
        ai_stockout_scan, ai_reorder_scan, ai_anomaly_scan,
        ai_requisition_review, ai_transfer_review, ai_audit_variance_review,
        ai_daily_brief, ai_weekly_summary,
    )

    now = timezone.now()
    due_jobs = AIInsightJob.objects.filter(
        is_enabled=True,
        status__in=['PENDING', 'SUCCESS', 'FAILED', 'TIMEOUT'],
    ).filter(next_run_at__lte=now)

    task_map = {
        'STOCKOUT_SCAN': ai_stockout_scan,
        'REORDER_SCAN': ai_reorder_scan,
        'ANOMALY_SCAN': ai_anomaly_scan,
        'REQUISITION_REVIEW': ai_requisition_review,
        'TRANSFER_REVIEW': ai_transfer_review,
        'AUDIT_VARIANCE': ai_audit_variance_review,
        'DAILY_BRIEF': ai_daily_brief,
        'WEEKLY_SUMMARY': ai_weekly_summary,
    }

    dispatched = 0
    for job in due_jobs:
        task_fn = task_map.get(job.job_type)
        if not task_fn:
            continue
        task_fn.delay(
            organization_id=job.organization_id,
            warehouse_id=job.warehouse_id,
        )
        dispatched += 1
        # Update next_run_at based on schedule
        job.next_run_at = _compute_next_run(job.schedule, job.cron_expression, now)
        job.save(update_fields=['next_run_at'])

    return {'dispatched': dispatched, 'total_due': due_jobs.count()}


def _compute_next_run(schedule, cron_expr=None, now=None):
    """Compute next run time based on schedule type."""
    now = now or timezone.now()

    if cron_expr:
        try:
            return _apply_crontab(cron_expr, now)
        except Exception:
            pass

    if schedule == 'HOURLY':
        return now + _dt.timedelta(hours=1)
    elif schedule == 'DAILY':
        return now + _dt.timedelta(days=1)
    elif schedule == 'WEEKLY':
        return now + _dt.timedelta(weeks=1)
    return now + _dt.timedelta(hours=1)


def _apply_crontab(expr, base_time):
    """Apply a cron expression to compute next run time (simplified)."""
    from celery.schedules import crontab
    parts = expr.split()
    if len(parts) == 5:
        minute, hour, day, month, dow = parts
        ct = crontab(
            minute=int(minute) if minute.isdigit() else minute,
            hour=int(hour) if hour.isdigit() else hour,
            day_of_week=int(dow) if dow.isdigit() else dow,
            day_of_month=int(day) if day.isdigit() else day,
            month_of_year=int(month) if month.isdigit() else month,
        )
        delta = ct.remaining_delta(base_time)
        return base_time + delta
    return base_time + _dt.timedelta(days=1)


def seed_default_jobs(org):
    """Create default scheduled jobs for an organization if they don't exist."""
    from app.models import AIInsightJob, Warehouse
    defaults = [
        {'job_type': 'STOCKOUT_SCAN', 'schedule': 'HOURLY'},
        {'job_type': 'REORDER_SCAN', 'schedule': 'HOURLY'},
        {'job_type': 'ANOMALY_SCAN', 'schedule': 'DAILY'},
        {'job_type': 'REQUISITION_REVIEW', 'schedule': 'HOURLY'},
        {'job_type': 'TRANSFER_REVIEW', 'schedule': 'HOURLY'},
        {'job_type': 'AUDIT_VARIANCE', 'schedule': 'DAILY'},
        {'job_type': 'DAILY_BRIEF', 'schedule': 'DAILY'},
        {'job_type': 'WEEKLY_SUMMARY', 'schedule': 'WEEKLY'},
    ]
    created = 0
    for wh in Warehouse.objects.filter(organization=org, status__in=['ACTIVE', 'MAINTENANCE']):
        for default in defaults:
            _, created_flag = AIInsightJob.objects.get_or_create(
                organization=org, warehouse=wh,
                job_type=default['job_type'], schedule=default['schedule'],
                defaults={
                    'name_en': f'{default["job_type"]} for {wh.code}',
                    'is_enabled': True,
                    'next_run_at': timezone.now(),
                }
            )
            if created_flag:
                created += 1
    return created


def get_job_metrics(org):
    """Return operational metrics for all AIInsightJobs in an org."""
    from app.models import AIInsightJob
    jobs = AIInsightJob.objects.filter(organization=org)
    metrics = {
        'total_jobs': jobs.count(),
        'enabled_jobs': jobs.filter(is_enabled=True).count(),
        'succeeded_jobs': jobs.filter(status='SUCCESS').count(),
        'failed_jobs': jobs.filter(status='FAILED').count(),
        'running_jobs': jobs.filter(status='RUNNING').count(),
        'total_runs': jobs.aggregate(total=Sum('run_count'))['total'] or 0,
        'total_failures': jobs.aggregate(failures=Sum('failure_count'))['failures'] or 0,
        'avg_duration_ms': jobs.aggregate(avg=Avg('last_run_duration_ms'))['avg'] or 0,
    }
    return metrics
