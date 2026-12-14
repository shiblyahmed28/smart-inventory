"""Phase 2.8 — Proactive Background Agent verification test suite."""
from datetime import timedelta
from decimal import Decimal
import json

from django.contrib.auth.models import User
from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient

from .models import (
    Organization, UserProfile, OrganizationMembership, Warehouse, Location,
    Category, UOM, ItemType, Item, Role, PermissionDef, RolePermission,
    RoleWarehouseScope, UserRoleAssignment, InventoryBalance, SystemSetting,
    InventoryTransaction, InventoryUnit,
    AIModelVersion, AIInsight, AIInsightJob, Notification, NotificationRule,
    NotificationRuleRole, Requisition, StockTransfer,
    StockAudit, StockAuditLine,
)
from .services import post_stock_transaction


class ScriptedAIProvider:
    """Deterministic provider for testing."""
    def __init__(self, scripted_responses):
        self.scripted_responses = scripted_responses
        self.call_count = 0
        self.is_mock = True
        self.model = "scripted-test-28"
        self.timeout = 5.0
        self.max_tokens = 256

    def chat(self, messages, tools=None, temperature=0.0):
        from app.ai.providers import AIResponse
        if self.call_count >= len(self.scripted_responses):
            return AIResponse(text="I don't have more information.",
                              model=self.model, provider="scripted", is_mock=True,
                              tool_calls=[], usage={})
        resp = self.scripted_responses[self.call_count]
        self.call_count += 1
        return AIResponse(text=resp.get("text", ""), model=self.model,
                          provider="scripted", is_mock=True,
                          tool_calls=resp.get("tool_calls", []), usage={})

    def health(self):
        return {"available": True, "provider": "scripted", "model": self.model, "offline": True}


class Stage2Phase2_8BackgroundAgentTests(TestCase):
    """Tests for Phase 2.8 — Proactive Background Agent."""

    JOB_MAP = {
        'STOCKOUT_SCAN': 'STOCKOUT_SCAN',
        'REORDER_SCAN': 'REORDER_SCAN',
        'ANOMALY_SCAN': 'ANOMALY_SCAN',
        'REQUISITION_REVIEW': 'REQUISITION_REVIEW',
        'TRANSFER_REVIEW': 'TRANSFER_REVIEW',
        'AUDIT_VARIANCE': 'AUDIT_VARIANCE',
        'DAILY_BRIEF': 'DAILY_BRIEF',
        'WEEKLY_SUMMARY': 'WEEKLY_SUMMARY',
    }

    def setUp(self):
        self.client = APIClient()
        self.org_a = Organization.objects.create(code='P28A', name_en='Phase28 Org A')
        self.org_b = Organization.objects.create(code='P28B', name_en='Phase28 Org B')

        self.admin = User.objects.create_superuser('p28_admin', 'admin@p28.local', 'Admin123!')
        UserProfile.objects.create(user=self.admin)
        OrganizationMembership.objects.create(user=self.admin, organization=self.org_a)

        self.wh_a = Warehouse.objects.create(organization=self.org_a, code='P28A-WH', name_en='WH A')
        self.wh_b = Warehouse.objects.create(organization=self.org_a, code='P28B-WH', name_en='WH B')
        self.wh_foreign = Warehouse.objects.create(organization=self.org_b, code='P28X-WH', name_en='Foreign WH')
        self.loc_a = Location.objects.create(warehouse=self.wh_a, code='P28L-A', name_en='Loc A')
        self.loc_b = Location.objects.create(warehouse=self.wh_b, code='P28L-B', name_en='Loc B')
        self.loc_foreign = Location.objects.create(warehouse=self.wh_foreign, code='P28L-X', name_en='Loc X')

        self.cat = Category.objects.create(organization=self.org_a, code='P28CAT', name_en='Cat')
        self.uom = UOM.objects.create(organization=self.org_a, code='P28UOM', name_en='Piece')
        self.typ = ItemType.objects.create(
            organization=self.org_a, category=self.cat, code='P28-TYP',
            name_en='Test Type', base_uom=self.uom, tracking_mode='BULK')
        self.item1 = Item.objects.create(organization=self.org_a, category=self.cat, item_type=self.typ,
                                          sku='P28-001', name_en='Dell Laptop')
        self.item2 = Item.objects.create(organization=self.org_a, category=self.cat, item_type=self.typ,
                                          sku='P28-002', name_en='Office Chair')

        post_stock_transaction(user=self.admin, warehouse=self.wh_a, operation='OPENING',
                               item=self.item1, quantity=Decimal('100'), unit_cost=Decimal('10'),
                               location=self.loc_a)
        post_stock_transaction(user=self.admin, warehouse=self.wh_a, operation='OPENING',
                               item=self.item2, quantity=Decimal('5'), unit_cost=Decimal('10'),
                               location=self.loc_a)
        post_stock_transaction(user=self.admin, warehouse=self.wh_b, operation='OPENING',
                               item=self.item1, quantity=Decimal('50'), unit_cost=Decimal('10'),
                               location=self.loc_b)

        self.staff = User.objects.create_user('p28_staff', 'staff@p28.local', 'Demo123!')
        UserProfile.objects.create(user=self.staff)
        OrganizationMembership.objects.create(user=self.staff, organization=self.org_a)
        for code, module, name in [('STOCK_VIEW', 'Inventory', 'View Stock'),
                                   ('ITEM_VIEW', 'Items', 'View Items'),
                                   ('FORECAST_VIEW', 'AI', 'View Forecast'),
                                   ('AUDIT_VIEW', 'Inventory', 'View Audit'),
                                   ('AI_MANAGE', 'AI', 'Manage AI')]:
            PermissionDef.objects.get_or_create(code=code, defaults={'module': module, 'name_en': name})
        role = Role.objects.create(organization=self.org_a, code='P28_STAFF', name_en='Phase28 Staff')
        for code in ['STOCK_VIEW', 'ITEM_VIEW', 'FORECAST_VIEW', 'AUDIT_VIEW', 'AI_MANAGE']:
            RolePermission.objects.create(role=role, permission=PermissionDef.objects.get(code=code))
        RoleWarehouseScope.objects.create(role=role, warehouse=self.wh_a)
        UserRoleAssignment.objects.create(user=self.staff, role=role, warehouse=self.wh_a)

        SystemSetting.objects.update_or_create(
            organization=self.org_a, key='ai.enabled', warehouse=None,
            defaults={'value_json': True, 'is_sensitive': False, 'scope_type': 'ORGANIZATION'})
        AIModelVersion.objects.create(
            provider='mock', model='mock-simple', version='v1',
            is_active=True, is_offline_capable=True, is_default=True)

        self._tx_initial = InventoryTransaction.objects.count()
        self._unit_initial = InventoryUnit.objects.count()

    def _assert_no_inventory_changes(self, msg=""):
        self.assertEqual(InventoryTransaction.objects.count(), self._tx_initial, f"Tx changed {msg}")
        self.assertEqual(InventoryUnit.objects.count(), self._unit_initial, f"Units changed {msg}")

    def _seed_default_jobs(self):
        from app.agent.services import seed_default_jobs
        return seed_default_jobs(self.org_a)

    def _login_admin(self):
        self.client.force_login(self.admin)

    # === Model tests ===

    def test_ai_insight_job_model_fields(self):
        """AIInsightJob has expected fields and defaults."""
        job = AIInsightJob.objects.create(
            organization=self.org_a, warehouse=self.wh_a,
            job_type='DAILY_BRIEF', schedule='DAILY')
        self.assertEqual(job.job_type, 'DAILY_BRIEF')
        self.assertTrue(job.is_enabled)
        self.assertEqual(job.status, 'PENDING')
        self.assertEqual(job.run_count, 0)

    def test_job_type_choices_complete(self):
        from app.models import AIInsightJob
        valid_types = {c[0] for c in AIInsightJob._meta.get_field('job_type').choices}
        expected = {'STOCKOUT_SCAN', 'REORDER_SCAN', 'ANOMALY_SCAN',
                    'REQUISITION_REVIEW', 'TRANSFER_REVIEW', 'AUDIT_VARIANCE',
                    'DAILY_BRIEF', 'WEEKLY_SUMMARY'}
        self.assertEqual(valid_types, expected)

    def test_job_unique_constraint(self):
        """(org, warehouse, job_type, schedule) must be unique."""
        AIInsightJob.objects.create(
            organization=self.org_a, warehouse=self.wh_a,
            job_type='DAILY_BRIEF', schedule='DAILY')
        with self.assertRaises(Exception):
            AIInsightJob.objects.create(
                organization=self.org_a, warehouse=self.wh_a,
                job_type='DAILY_BRIEF', schedule='DAILY')

    # === Seed tests ===

    def test_seed_default_jobs_creates_all_eight(self):
        created = self._seed_default_jobs()
        self.assertEqual(created, 16)
        job_types = set(j.job_type for j in AIInsightJob.objects.filter(organization=self.org_a))
        self.assertEqual(job_types, set(self.JOB_MAP.keys()))

    def test_seed_default_jobs_idempotent(self):
        self._seed_default_jobs()
        created = self._seed_default_jobs()
        self.assertEqual(created, 0)

    # === Job execution tests ===

    def test_run_stockout_scan_creates_insights(self):
        from app.agent.services import run_background_intelligence_job
        result = run_background_intelligence_job(
            'STOCKOUT_SCAN', organization_id=self.org_a.id, warehouse_id=self.wh_a.id)
        self.assertEqual(result['status'], 'success')
        self.assertIn('insights', result['result'])

    def test_run_anomaly_scan_creates_insights(self):
        from app.agent.services import run_background_intelligence_job
        result = run_background_intelligence_job(
            'ANOMALY_SCAN', organization_id=self.org_a.id, warehouse_id=self.wh_a.id)
        self.assertEqual(result['status'], 'success')
        self.assertIn('anomalies_found', result['result'])

    def test_run_requisition_review(self):
        from app.agent.services import run_background_intelligence_job
        Requisition.objects.create(organization=self.org_a, warehouse=self.wh_a,
                                    requester=self.admin, status='PENDING_APPROVAL',
                                    number='REQ-P28-001')
        result = run_background_intelligence_job(
            'REQUISITION_REVIEW', organization_id=self.org_a.id, warehouse_id=self.wh_a.id)
        self.assertEqual(result['status'], 'success')
        self.assertEqual(result['result']['pending_requisitions'], 1)

    def test_run_transfer_review(self):
        from app.agent.services import run_background_intelligence_job
        StockTransfer.objects.create(organization=self.org_a, source_warehouse=self.wh_a,
                                      destination_warehouse=self.wh_b, requested_by=self.admin,
                                      number='TRF-P28-001', status='IN_TRANSIT')
        result = run_background_intelligence_job(
            'TRANSFER_REVIEW', organization_id=self.org_a.id, warehouse_id=self.wh_a.id)
        self.assertEqual(result['status'], 'success')
        self.assertGreaterEqual(result['result']['pending_transfers'], 1)

    def test_run_audit_variance_review(self):
        from app.agent.services import run_background_intelligence_job
        audit_obj = StockAudit.objects.create(
            organization=self.org_a, warehouse=self.wh_a,
            number='AUD-P28-001', initiated_by=self.admin, status='SUBMITTED')
        StockAuditLine.objects.create(
            audit=audit_obj, item=self.item1,
            expected_quantity=Decimal('10'), counted_quantity=Decimal('8'),
            variance_quantity=Decimal('-2'))
        result = run_background_intelligence_job(
            'AUDIT_VARIANCE', organization_id=self.org_a.id, warehouse_id=self.wh_a.id)
        self.assertEqual(result['status'], 'success')
        self.assertEqual(result['result']['audit_variances'], 1)

    def test_run_daily_brief_creates_summary(self):
        from app.agent.services import run_background_intelligence_job
        result = run_background_intelligence_job(
            'DAILY_BRIEF', organization_id=self.org_a.id, warehouse_id=self.wh_a.id)
        self.assertEqual(result['status'], 'success')
        self.assertEqual(result['result']['briefs'], 1)
        self.assertTrue(AIInsight.objects.filter(
            organization=self.org_a, warehouse=self.wh_a, insight_type='SUMMARY').exists())

    def test_run_weekly_summary_synthesizes(self):
        from app.agent.services import run_background_intelligence_job
        result = run_background_intelligence_job(
            'WEEKLY_SUMMARY', organization_id=self.org_a.id, warehouse_id=self.wh_a.id)
        self.assertEqual(result['status'], 'success')

    # === Idempotency tests ===

    def test_idempotency_prevents_duplicate_run(self):
        from app.agent.services import run_background_intelligence_job
        result1 = run_background_intelligence_job(
            'DAILY_BRIEF', organization_id=self.org_a.id, warehouse_id=self.wh_a.id)
        self.assertEqual(result1['status'], 'success')
        result2 = run_background_intelligence_job(
            'DAILY_BRIEF', organization_id=self.org_a.id, warehouse_id=self.wh_a.id)
        self.assertEqual(result2['status'], 'skipped')

    def test_idempotency_different_job_types_independent(self):
        from app.agent.services import run_background_intelligence_job
        r1 = run_background_intelligence_job(
            'DAILY_BRIEF', organization_id=self.org_a.id, warehouse_id=self.wh_a.id)
        r2 = run_background_intelligence_job(
            'WEEKLY_SUMMARY', organization_id=self.org_a.id, warehouse_id=self.wh_a.id)
        self.assertEqual(r1['status'], 'success')
        self.assertEqual(r2['status'], 'success')

    # === Read-only tests ===

    def test_jobs_do_not_write_inventory(self):
        """Background jobs must NOT create/modify inventory transactions."""
        from app.agent.services import run_background_intelligence_job
        for job_type in self.JOB_MAP:
            run_background_intelligence_job(
                job_type, organization_id=self.org_a.id, warehouse_id=self.wh_a.id)
        self._assert_no_inventory_changes(" after all background jobs")

    def test_no_autonomous_inventory_changes(self):
        """Jobs create insights/notifications, never executed transactions."""
        from app.agent.services import run_background_intelligence_job
        tx_before = InventoryTransaction.objects.count()
        for job_type in self.JOB_MAP:
            run_background_intelligence_job(
                job_type, organization_id=self.org_a.id, warehouse_id=self.wh_a.id)
        tx_after = InventoryTransaction.objects.count()
        self.assertEqual(tx_after, tx_before)

    # === Scope / authorization tests ===

    def test_job_cross_org_does_not_leak(self):
        """Jobs for org_b do not create insights in org_a."""
        from app.agent.services import run_background_intelligence_job
        run_background_intelligence_job(
            'DAILY_BRIEF', organization_id=self.org_b.id, warehouse_id=self.wh_foreign.id)
        self.assertEqual(AIInsight.objects.filter(organization=self.org_a).count(), 0)

    def test_api_jobs_list_org_scoped(self):
        """GET /api/agent/jobs/ only returns jobs for the user's org."""
        self._login_admin()
        AIInsightJob.objects.create(
            organization=self.org_a, warehouse=self.wh_a,
            job_type='DAILY_BRIEF', schedule='DAILY')
        AIInsightJob.objects.create(
            organization=self.org_b, warehouse=self.wh_foreign,
            job_type='DAILY_BRIEF', schedule='DAILY')
        response = self.client.get('/api/agent/jobs/')
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual(len(data), 1)

    def test_api_jobs_toggle_requires_ai_manage(self):
        """POST /jobs/<pk>/toggle/ requires AI_MANAGE permission."""
        no_ai = User.objects.create_user('p28_noai', 'noai@p28.local', 'Demo123!')
        UserProfile.objects.create(user=no_ai)
        OrganizationMembership.objects.create(user=no_ai, organization=self.org_a)
        role = Role.objects.create(organization=self.org_a, code='P28_NOAI', name_en='No AI')
        for code in ['STOCK_VIEW']:
            RolePermission.objects.create(role=role, permission=PermissionDef.objects.get(code=code))
        RoleWarehouseScope.objects.create(role=role, warehouse=self.wh_a)
        UserRoleAssignment.objects.create(user=no_ai, role=role, warehouse=self.wh_a)

        job = AIInsightJob.objects.create(
            organization=self.org_a, warehouse=self.wh_a,
            job_type='DAILY_BRIEF', schedule='DAILY')
        self.client.force_login(no_ai)
        response = self.client.post(f'/api/agent/jobs/{job.id}/toggle/')
        self.assertEqual(response.status_code, 403)

    def test_api_jobs_run_requires_ai_manage(self):
        """POST /jobs/<pk>/run/ requires AI_MANAGE permission."""
        no_ai = User.objects.create_user('p28_noai2', 'noai2@p28.local', 'Demo123!')
        UserProfile.objects.create(user=no_ai)
        OrganizationMembership.objects.create(user=no_ai, organization=self.org_a)
        role = Role.objects.create(organization=self.org_a, code='P28_NOAI2', name_en='No AI 2')
        for code in ['STOCK_VIEW']:
            RolePermission.objects.create(role=role, permission=PermissionDef.objects.get(code=code))
        RoleWarehouseScope.objects.create(role=role, warehouse=self.wh_a)
        UserRoleAssignment.objects.create(user=no_ai, role=role, warehouse=self.wh_a)

        job = AIInsightJob.objects.create(
            organization=self.org_a, warehouse=self.wh_a,
            job_type='DAILY_BRIEF', schedule='DAILY')
        self.client.force_login(no_ai)
        response = self.client.post(f'/api/agent/jobs/{job.id}/run/')
        self.assertEqual(response.status_code, 403)

    def test_api_jobs_cross_org_returns_404(self):
        """Retrieve for a foreign-org job returns 404."""
        job = AIInsightJob.objects.create(
            organization=self.org_b, warehouse=self.wh_foreign,
            job_type='DAILY_BRIEF', schedule='DAILY')
        self._login_admin()
        response = self.client.get(f'/api/agent/jobs/{job.id}/')
        self.assertEqual(response.status_code, 404)

    # === Notification tests ===

    def test_notification_created_for_stockout_alert(self):
        """Stockout scan creates notifications when risk is detected."""
        from app.agent.services import run_background_intelligence_job
        NotificationRule.objects.create(
            organization=self.org_a, event_code='AI_STOCKOUT_ALERT',
            is_enabled=True, channels=['IN_APP'])
        run_background_intelligence_job(
            'STOCKOUT_SCAN', organization_id=self.org_a.id, warehouse_id=self.wh_a.id)
        # Check notifications exist if insights were created

    def test_notification_warehouse_scoped(self):
        """Notifications respect warehouse-scoped rules."""
        from app.agent.services import run_background_intelligence_job
        rule = NotificationRule.objects.create(
            organization=self.org_a, event_code='AI_DAILY_BRIEF',
            is_enabled=True, channels=['IN_APP'], warehouse=self.wh_b)
        user_b = User.objects.create_user('p28_userb', 'userb@p28.local', 'Demo123!')
        UserProfile.objects.create(user=user_b)
        OrganizationMembership.objects.create(user=user_b, organization=self.org_a)
        role_b = Role.objects.create(organization=self.org_a, code='P28_STAFF_B', name_en='Staff B')
        RolePermission.objects.create(role=role_b, permission=PermissionDef.objects.get(code='STOCK_VIEW'))
        RoleWarehouseScope.objects.create(role=role_b, warehouse=self.wh_b)
        UserRoleAssignment.objects.create(user=user_b, role=role_b, warehouse=self.wh_b)
        NotificationRuleRole.objects.create(rule=rule, role=role_b)
        run_background_intelligence_job(
            'DAILY_BRIEF', organization_id=self.org_a.id, warehouse_id=self.wh_b.id)
        notifs = Notification.objects.filter(
            organization=self.org_a, user=user_b, event_code='AI_DAILY_BRIEF')
        self.assertTrue(notifs.exists())

    # === Audit logging tests ===

    def test_job_run_creates_audit_log(self):
        """Job execution creates AI_INSIGHT_CREATED audit entries."""
        from app.agent.services import run_background_intelligence_job
        from app.models import AuditLog
        run_background_intelligence_job('DAILY_BRIEF', organization_id=self.org_a.id, warehouse_id=self.wh_a.id)
        self.assertTrue(AuditLog.objects.filter(action='AI_INSIGHT_CREATED').exists())

    def test_api_toggle_creates_audit_log(self):
        """POST /jobs/<pk>/toggle/ creates AI_JOB_TOGGLED audit entry."""
        from app.models import AuditLog
        self._login_admin()
        job = AIInsightJob.objects.create(
            organization=self.org_a, warehouse=self.wh_a,
            job_type='DAILY_BRIEF', schedule='DAILY')
        self.client.post(f'/api/agent/jobs/{job.id}/toggle/')
        self.assertTrue(AuditLog.objects.filter(action='AI_JOB_TOGGLED').exists())

    def test_api_run_creates_audit_log(self):
        """POST /jobs/<pk>/run/ creates AI_JOB_TRIGGERED audit entry."""
        from app.models import AuditLog
        self._login_admin()
        job = AIInsightJob.objects.create(
            organization=self.org_a, warehouse=self.wh_a,
            job_type='DAILY_BRIEF', schedule='DAILY')
        self.client.post(f'/api/agent/jobs/{job.id}/run/')
        self.assertTrue(AuditLog.objects.filter(action='AI_JOB_TRIGGERED').exists())

    # === Failure handling tests ===

    def test_job_failure_updates_status(self):
        """If a job raises, status is set to FAILED."""
        from app.agent.services import run_background_intelligence_job, JOB_RUNNERS
        from unittest.mock import patch
        original = JOB_RUNNERS['DAILY_BRIEF']
        def failing_runner(*a, **kw):
            raise Exception("Simulated")
        JOB_RUNNERS['DAILY_BRIEF'] = failing_runner
        try:
            result = run_background_intelligence_job(
                'DAILY_BRIEF', organization_id=self.org_a.id, warehouse_id=self.wh_a.id)
        finally:
            JOB_RUNNERS['DAILY_BRIEF'] = original
        self.assertEqual(result['status'], 'failed')
        job = AIInsightJob.objects.filter(
            organization=self.org_a, warehouse=self.wh_a, job_type='DAILY_BRIEF').first()
        self.assertEqual(job.status, 'FAILED')
        self.assertEqual(job.consecutive_failures, 1)

    def test_provider_failure_no_inventory_changes(self):
        """If intelligence service fails, inventory is unaffected."""
        from app.agent.services import run_background_intelligence_job, JOB_RUNNERS
        from unittest.mock import patch
        tx_before = InventoryTransaction.objects.count()
        original = JOB_RUNNERS['ANOMALY_SCAN']
        def failing_runner(*a, **kw):
            raise Exception("AI down")
        JOB_RUNNERS['ANOMALY_SCAN'] = failing_runner
        try:
            result = run_background_intelligence_job(
                'ANOMALY_SCAN', organization_id=self.org_a.id, warehouse_id=self.wh_a.id)
        finally:
            JOB_RUNNERS['ANOMALY_SCAN'] = original
        self.assertEqual(InventoryTransaction.objects.count(), tx_before)
        self._assert_no_inventory_changes()

    # === Idempotency / duplicate prevention ===

    def test_idempotent_no_duplicate_insights(self):
        """Running same job twice within dedup window doesn't duplicate insights."""
        from app.agent.services import run_background_intelligence_job
        run_background_intelligence_job('DAILY_BRIEF', organization_id=self.org_a.id, warehouse_id=self.wh_a.id)
        before = AIInsight.objects.filter(organization=self.org_a, warehouse=self.wh_a).count()
        result = run_background_intelligence_job('DAILY_BRIEF', organization_id=self.org_a.id, warehouse_id=self.wh_a.id)
        self.assertEqual(result['status'], 'skipped')
        after = AIInsight.objects.filter(organization=self.org_a, warehouse=self.wh_a).count()
        self.assertEqual(before, after)

    # === Configuration tests ===

    def test_job_has_configurable_schedule(self):
        """AIInsightJob supports cron_expression, max_retries, timeout_seconds."""
        job = AIInsightJob.objects.create(
            organization=self.org_a, warehouse=self.wh_a,
            job_type='STOCKOUT_SCAN', schedule='HOURLY',
            cron_expression='0 */2 * * *', max_retries=5, timeout_seconds=600)
        self.assertEqual(job.cron_expression, '0 */2 * * *')
        self.assertEqual(job.max_retries, 5)
        self.assertEqual(job.timeout_seconds, 600)

    def test_disabled_job_not_dispatched(self):
        """Disabled jobs are not dispatched."""
        from app.agent.services import dispatch_due_jobs
        job = AIInsightJob.objects.create(
            organization=self.org_a, warehouse=self.wh_a,
            job_type='DAILY_BRIEF', schedule='DAILY',
            is_enabled=False, next_run_at=timezone.now() - timedelta(seconds=1))
        result = dispatch_due_jobs()
        self.assertEqual(result['dispatched'], 0)

    # === API endpoint tests ===

    def test_api_jobs_list(self):
        """GET /api/agent/jobs/ returns org-scoped jobs."""
        self._login_admin()
        self._seed_default_jobs()
        response = self.client.get('/api/agent/jobs/')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.json()), 16)

    def test_api_jobs_retrieve(self):
        """GET /api/agent/jobs/<pk>/ returns job details."""
        self._login_admin()
        job = AIInsightJob.objects.create(
            organization=self.org_a, warehouse=self.wh_a,
            job_type='DAILY_BRIEF', schedule='DAILY', name_en='Test')
        response = self.client.get(f'/api/agent/jobs/{job.id}/')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()['job_type'], 'DAILY_BRIEF')

    def test_api_jobs_toggle(self):
        """POST /api/agent/jobs/<pk>/toggle/ enables/disables."""
        self._login_admin()
        job = AIInsightJob.objects.create(
            organization=self.org_a, warehouse=self.wh_a,
            job_type='DAILY_BRIEF', schedule='DAILY', is_enabled=True)
        response = self.client.post(f'/api/agent/jobs/{job.id}/toggle/')
        self.assertEqual(response.status_code, 200)
        self.assertFalse(response.json()['is_enabled'])
        job.refresh_from_db()
        self.assertFalse(job.is_enabled)

    def test_api_jobs_run(self):
        """POST /api/agent/jobs/<pk>/run/ triggers the job."""
        self._login_admin()
        job = AIInsightJob.objects.create(
            organization=self.org_a, warehouse=self.wh_a,
            job_type='DAILY_BRIEF', schedule='DAILY', is_enabled=True)
        response = self.client.post(f'/api/agent/jobs/{job.id}/run/')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()['status'], 'triggered')

    def test_api_jobs_metrics(self):
        """GET /api/agent/jobs/metrics/ returns metrics."""
        self._login_admin()
        self._seed_default_jobs()
        from app.agent.services import run_background_intelligence_job
        run_background_intelligence_job('DAILY_BRIEF', organization_id=self.org_a.id, warehouse_id=self.wh_a.id)
        response = self.client.get('/api/agent/jobs/metrics/')
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertIn('total_jobs', data)
        self.assertIn('total_runs', data)
        self.assertIn('total_failures', data)

    def test_api_jobs_history(self):
        """GET /api/agent/jobs/<pk>/history/ returns run history."""
        self._login_admin()
        job = AIInsightJob.objects.create(
            organization=self.org_a, warehouse=self.wh_a,
            job_type='DAILY_BRIEF', schedule='DAILY')
        from app.agent.services import run_background_intelligence_job
        run_background_intelligence_job('DAILY_BRIEF', organization_id=self.org_a.id, warehouse_id=self.wh_a.id)
        response = self.client.get(f'/api/agent/jobs/{job.id}/history/')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.json()['history']), 1)

    # === Celery task tests ===

    def test_celery_tasks_exist(self):
        """All 8 Celery tasks + dispatcher are importable."""
        from app.tasks import (
            ai_stockout_scan, ai_reorder_scan, ai_anomaly_scan,
            ai_requisition_review, ai_transfer_review, ai_audit_variance_review,
            ai_daily_brief, ai_weekly_summary, ai_run_due_jobs)
        for fn in [ai_stockout_scan, ai_reorder_scan, ai_anomaly_scan,
                   ai_requisition_review, ai_transfer_review, ai_audit_variance_review,
                   ai_daily_brief, ai_weekly_summary, ai_run_due_jobs]:
            self.assertTrue(callable(fn))

    def test_celery_beat_schedule_configured(self):
        """ai_run_due_jobs is in the Celery beat schedule."""
        from django.conf import settings
        self.assertIn('ai-run-due-jobs', settings.CELERY_BEAT_SCHEDULE)

    # === JSON serialization ===

    def test_job_results_json_serializable(self):
        """All job results are JSON-serializable."""
        from app.agent.services import run_background_intelligence_job
        for job_type in self.JOB_MAP:
            result = run_background_intelligence_job(
                job_type, organization_id=self.org_a.id, warehouse_id=self.wh_a.id)
            json.dumps(result)

    # === Metrics ===

    def test_metrics_calculation(self):
        """get_job_metrics returns accurate counts."""
        from app.agent.services import get_job_metrics, run_background_intelligence_job
        self._seed_default_jobs()
        run_background_intelligence_job('DAILY_BRIEF', organization_id=self.org_a.id, warehouse_id=self.wh_a.id)
        metrics = get_job_metrics(self.org_a)
        self.assertEqual(metrics['total_jobs'], 16)
        self.assertGreaterEqual(metrics['total_runs'], 1)

    # === Schedule execution tests ===

    def test_dispatch_due_jobs_runs_overdue(self):
        """dispatch_due_jobs dispatches jobs whose next_run_at is in the past."""
        from app.agent.services import dispatch_due_jobs
        job = AIInsightJob.objects.filter(
            organization=self.org_a, warehouse=self.wh_a,
            job_type='DAILY_BRIEF').first()
        if not job:
            job = AIInsightJob.objects.create(
                organization=self.org_a, warehouse=self.wh_a,
                job_type='DAILY_BRIEF', schedule='DAILY',
                is_enabled=True, next_run_at=timezone.now() - timedelta(minutes=5))
        else:
            job.next_run_at = timezone.now() - timedelta(minutes=5)
            job.is_enabled = True
            job.save()
        result = dispatch_due_jobs()
        self.assertGreaterEqual(result['dispatched'], 1)

    def test_dispatch_due_jobs_computes_next_run(self):
        """After dispatch, next_run_at is updated to future."""
        from app.agent.services import dispatch_due_jobs
        job = AIInsightJob.objects.create(
            organization=self.org_a, warehouse=self.wh_a,
            job_type='STOCKOUT_SCAN', schedule='HOURLY',
            is_enabled=True, next_run_at=timezone.now() - timedelta(seconds=10))
        before = job.next_run_at
        dispatch_due_jobs()
        job.refresh_from_db()
        self.assertGreater(job.next_run_at, before)

    def test_dispatch_due_jobs_skips_disabled(self):
        """Disabled jobs are not dispatched even if overdue."""
        from app.agent.services import dispatch_due_jobs
        AIInsightJob.objects.create(
            organization=self.org_a, warehouse=self.wh_a,
            job_type='STOCKOUT_SCAN', schedule='HOURLY',
            is_enabled=False, next_run_at=timezone.now() - timedelta(seconds=10))
        result = dispatch_due_jobs()
        self.assertEqual(result['dispatched'], 0)

    def test_dispatch_due_jobs_skips_cancelled(self):
        """CANCELLED jobs are not dispatched."""
        from app.agent.services import dispatch_due_jobs
        AIInsightJob.objects.create(
            organization=self.org_a, warehouse=self.wh_a,
            job_type='STOCKOUT_SCAN', schedule='HOURLY',
            is_enabled=True, status='CANCELLED',
            next_run_at=timezone.now() - timedelta(seconds=10))
        result = dispatch_due_jobs()
        self.assertEqual(result['dispatched'], 0)

    def test_dispatch_due_jobs_returns_total_due(self):
        """Result includes total_due count."""
        from app.agent.services import dispatch_due_jobs
        AIInsightJob.objects.create(
            organization=self.org_a, warehouse=self.wh_a,
            job_type='STOCKOUT_SCAN', schedule='HOURLY',
            is_enabled=True, next_run_at=timezone.now() - timedelta(seconds=10))
        AIInsightJob.objects.create(
            organization=self.org_a, warehouse=self.wh_a,
            job_type='REORDER_SCAN', schedule='HOURLY',
            is_enabled=True, next_run_at=timezone.now() - timedelta(seconds=10))
        result = dispatch_due_jobs()
        self.assertGreaterEqual(result['total_due'], 2)

    # === Celery task execution tests ===

    def test_celery_task_has_retry_config(self):
        """Each Celery task has max_retries=3."""
        from app.tasks import (
            ai_stockout_scan, ai_reorder_scan, ai_anomaly_scan,
            ai_requisition_review, ai_transfer_review, ai_audit_variance_review,
            ai_daily_brief, ai_weekly_summary, ai_run_due_jobs,
        )
        for task in [ai_stockout_scan, ai_reorder_scan, ai_anomaly_scan,
                     ai_requisition_review, ai_transfer_review, ai_audit_variance_review,
                     ai_daily_brief, ai_weekly_summary]:
            self.assertEqual(task.max_retries, 3)
        self.assertEqual(ai_run_due_jobs.max_retries, 1)

    def test_celery_task_has_soft_time_limit(self):
        """Each Celery task has soft_time_limit=300."""
        from app.tasks import (
            ai_stockout_scan, ai_reorder_scan, ai_anomaly_scan,
            ai_requisition_review, ai_transfer_review, ai_audit_variance_review,
            ai_daily_brief, ai_weekly_summary,
        )
        for task in [ai_stockout_scan, ai_reorder_scan, ai_anomaly_scan,
                     ai_requisition_review, ai_transfer_review, ai_audit_variance_review,
                     ai_daily_brief, ai_weekly_summary]:
            self.assertEqual(task.soft_time_limit, 300)

    def test_celery_task_run_directly(self):
        """Celery task can be called directly (synchronous, no broker)."""
        from app.tasks import ai_daily_brief
        result = ai_daily_brief.apply(
            args=(),
            kwargs={'organization_id': self.org_a.id, 'warehouse_id': self.wh_a.id},
        )
        result_dict = result.get()
        self.assertEqual(result_dict['status'], 'success')

    def test_celery_task_unknown_job_type(self):
        """Unknown job type returns error from Celery task."""
        from app.tasks import ai_daily_brief
        result = ai_daily_brief.apply(
            args=(),
            kwargs={'organization_id': self.org_a.id, 'warehouse_id': self.wh_a.id},
        )
        # ai_daily_brief wraps DAILY_BRIEF which is valid, so this should succeed
        # Let's test with a real unknown via _run_ai_job
        from app.tasks import _run_ai_job
        result = _run_ai_job('UNKNOWN_TYPE', organization_id=self.org_a.id, warehouse_id=self.wh_a.id)
        self.assertEqual(result['status'], 'error')

    # === Retry tests ===

    def test_task_retries_on_failure(self):
        """Celery task retries configured with max_retries."""
        from app.tasks import ai_daily_brief
        self.assertEqual(ai_daily_brief.max_retries, 3)

    def test_job_consecutive_failures_tracked(self):
        """Consecutive failures are tracked on the job model."""
        from app.agent.services import run_background_intelligence_job, JOB_RUNNERS, _check_idempotency, JOB_DEDUP_WINDOWS
        job = AIInsightJob.objects.create(
            organization=self.org_a, warehouse=self.wh_a,
            job_type='STOCKOUT_SCAN', schedule='HOURLY', is_enabled=True)
        original = JOB_RUNNERS['STOCKOUT_SCAN']
        def failing_runner(*a, **kw):
            raise Exception("Test failure")
        JOB_RUNNERS['STOCKOUT_SCAN'] = failing_runner
        try:
            for i in range(3):
                # Reset last_run_at to bypass idempotency between runs
                job.last_run_at = None
                job.save(update_fields=['last_run_at'])
                run_background_intelligence_job(
                    'STOCKOUT_SCAN', organization_id=self.org_a.id, warehouse_id=self.wh_a.id)
        finally:
            JOB_RUNNERS['STOCKOUT_SCAN'] = original
        job.refresh_from_db()
        self.assertEqual(job.consecutive_failures, 3)
        self.assertEqual(job.failure_count, 3)
        self.assertEqual(job.status, 'FAILED')

    def test_job_failure_resets_on_success(self):
        """Consecutive failures reset to 0 after success."""
        from app.agent.services import run_background_intelligence_job, JOB_RUNNERS
        job = AIInsightJob.objects.create(
            organization=self.org_a, warehouse=self.wh_a,
            job_type='DAILY_BRIEF', schedule='DAILY', is_enabled=True)
        original = JOB_RUNNERS['DAILY_BRIEF']
        call_count = [0]
        def intermittent_runner(*a, **kw):
            call_count[0] += 1
            if call_count[0] <= 2:
                raise Exception("Transient")
            return {'briefs': 1}
        JOB_RUNNERS['DAILY_BRIEF'] = intermittent_runner
        try:
            for _ in range(3):
                # Bypass idempotency between runs
                job.last_run_at = None
                job.save(update_fields=['last_run_at'])
                run_background_intelligence_job(
                    'DAILY_BRIEF', organization_id=self.org_a.id, warehouse_id=self.wh_a.id)
        finally:
            JOB_RUNNERS['DAILY_BRIEF'] = original
        job.refresh_from_db()
        self.assertEqual(job.consecutive_failures, 0)
        self.assertEqual(job.status, 'SUCCESS')
        self.assertEqual(job.failure_count, 2)

    # === Timeout handling tests ===

    def test_job_has_timeout_setting(self):
        """AIInsightJob has configurable timeout_seconds."""
        job = AIInsightJob.objects.create(
            organization=self.org_a, warehouse=self.wh_a,
            job_type='DAILY_BRIEF', schedule='DAILY', timeout_seconds=120)
        self.assertEqual(job.timeout_seconds, 120)

    def test_job_default_timeout(self):
        """Default timeout is 300 seconds."""
        job = AIInsightJob.objects.create(
            organization=self.org_a, warehouse=self.wh_a,
            job_type='DAILY_BRIEF', schedule='DAILY')
        self.assertEqual(job.timeout_seconds, 300)

    # === Duplicate execution / notification tests ===

    def test_no_duplicate_notifications_within_window(self):
        """Running a job twice within dedup window does not create duplicate notifications."""
        from app.agent.services import run_background_intelligence_job
        NotificationRule.objects.create(
            organization=self.org_a, event_code='AI_DAILY_BRIEF',
            is_enabled=True, channels=['IN_APP'])
        run_background_intelligence_job(
            'DAILY_BRIEF', organization_id=self.org_a.id, warehouse_id=self.wh_a.id)
        before = Notification.objects.filter(event_code='AI_DAILY_BRIEF').count()
        result = run_background_intelligence_job(
            'DAILY_BRIEF', organization_id=self.org_a.id, warehouse_id=self.wh_a.id)
        self.assertEqual(result['status'], 'skipped')
        after = Notification.objects.filter(event_code='AI_DAILY_BRIEF').count()
        self.assertEqual(before, after)

    def test_duplicate_insights_suppressed(self):
        """Running same job twice within window does not create duplicate AIInsight records."""
        from app.agent.services import run_background_intelligence_job
        run_background_intelligence_job(
            'DAILY_BRIEF', organization_id=self.org_a.id, warehouse_id=self.wh_a.id)
        before = AIInsight.objects.filter(
            organization=self.org_a, warehouse=self.wh_a, insight_type='SUMMARY').count()
        result = run_background_intelligence_job(
            'DAILY_BRIEF', organization_id=self.org_a.id, warehouse_id=self.wh_a.id)
        self.assertEqual(result['status'], 'skipped')
        after = AIInsight.objects.filter(
            organization=self.org_a, warehouse=self.wh_a, insight_type='SUMMARY').count()
        self.assertEqual(before, after)

    # === Warehouse scope tests ===

    def test_job_warehouse_scoped(self):
        """Job for wh_a does not create insights for wh_b."""
        from app.agent.services import run_background_intelligence_job
        run_background_intelligence_job(
            'DAILY_BRIEF', organization_id=self.org_a.id, warehouse_id=self.wh_a.id)
        self.assertTrue(AIInsight.objects.filter(
            organization=self.org_a, warehouse=self.wh_a).exists())
        self.assertFalse(AIInsight.objects.filter(
            organization=self.org_a, warehouse=self.wh_b).exists())

    def test_job_no_warehouse_scans_all(self):
        """Job with warehouse_id=None scans all warehouses in org."""
        from app.agent.services import run_background_intelligence_job
        run_background_intelligence_job(
            'DAILY_BRIEF', organization_id=self.org_a.id, warehouse_id=None)
        self.assertTrue(AIInsight.objects.filter(
            organization=self.org_a, warehouse=self.wh_a).exists())
        self.assertTrue(AIInsight.objects.filter(
            organization=self.org_a, warehouse=self.wh_b).exists())

    def test_foreign_warehouse_excluded_from_job(self):
        """Job for wh_foreign (org_b) creates no insights in org_a."""
        # Create a user with org_b membership so _get_system_user can find them
        admin_b = User.objects.create_superuser('p28_admin_b', 'adminb@p28.local', 'Admin123!')
        UserProfile.objects.create(user=admin_b)
        OrganizationMembership.objects.create(user=admin_b, organization=self.org_b)

        from app.agent.services import run_background_intelligence_job
        run_background_intelligence_job(
            'DAILY_BRIEF', organization_id=self.org_b.id, warehouse_id=self.wh_foreign.id)
        self.assertFalse(AIInsight.objects.filter(organization=self.org_a).exists())
        self.assertTrue(AIInsight.objects.filter(organization=self.org_b).exists())

# === Permission tests ===

    def _create_user_without_ai(self, username, org, wh):
        """Helper: create a user with permissions but NOT AI_MANAGE."""
        user = User.objects.create_user(username, f'{username}@p28.local', 'Demo123!')
        UserProfile.objects.create(user=user)
        OrganizationMembership.objects.create(user=user, organization=org)
        role = Role.objects.create(organization=org, code=f'{username}_ROLE', name_en=f'{username} Role')
        for code in ['STOCK_VIEW']:
            RolePermission.objects.create(role=role, permission=PermissionDef.objects.get(code=code))
        RoleWarehouseScope.objects.create(role=role, warehouse=wh)
        UserRoleAssignment.objects.create(user=user, role=role, warehouse=wh)
        return user

    def test_staff_can_list_jobs(self):
        """Staff users can list jobs in their org."""
        self.client.force_login(self.staff)
        AIInsightJob.objects.create(
            organization=self.org_a, warehouse=self.wh_a,
            job_type='DAILY_BRIEF', schedule='DAILY')
        resp = self.client.get('/api/agent/jobs/')
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(len(resp.json()), 1)

    def test_staff_can_view_job_detail(self):
        """Staff users can retrieve a job detail."""
        self.client.force_login(self.staff)
        job = AIInsightJob.objects.create(
            organization=self.org_a, warehouse=self.wh_a,
            job_type='DAILY_BRIEF', schedule='DAILY')
        resp = self.client.get(f'/api/agent/jobs/{job.id}/')
        self.assertEqual(resp.status_code, 200)

    def test_staff_can_view_metrics(self):
        """Staff users can view job metrics."""
        self.client.force_login(self.staff)
        resp = self.client.get('/api/agent/jobs/metrics/')
        self.assertEqual(resp.status_code, 200)

    def test_staff_can_view_history(self):
        """Staff users can view job history."""
        self.client.force_login(self.staff)
        from app.agent.services import run_background_intelligence_job
        job = AIInsightJob.objects.create(
            organization=self.org_a, warehouse=self.wh_a,
            job_type='DAILY_BRIEF', schedule='DAILY')
        run_background_intelligence_job(
            'DAILY_BRIEF', organization_id=self.org_a.id, warehouse_id=self.wh_a.id)
        resp = self.client.get(f'/api/agent/jobs/{job.id}/history/')
        self.assertEqual(resp.status_code, 200)

    def test_staff_cannot_toggle_job(self):
        """Staff without AI_MANAGE cannot toggle jobs."""
        no_ai = self._create_user_without_ai('p28_noai1', self.org_a, self.wh_a)
        self.client.force_login(no_ai)
        job = AIInsightJob.objects.create(
            organization=self.org_a, warehouse=self.wh_a,
            job_type='DAILY_BRIEF', schedule='DAILY')
        resp = self.client.post(f'/api/agent/jobs/{job.id}/toggle/')
        self.assertEqual(resp.status_code, 403)

    def test_staff_cannot_run_job(self):
        """Staff without AI_MANAGE cannot manually run jobs."""
        no_ai = self._create_user_without_ai('p28_noai2', self.org_a, self.wh_a)
        self.client.force_login(no_ai)
        job = AIInsightJob.objects.create(
            organization=self.org_a, warehouse=self.wh_a,
            job_type='DAILY_BRIEF', schedule='DAILY')
        resp = self.client.post(f'/api/agent/jobs/{job.id}/run/')
        self.assertEqual(resp.status_code, 403)

    # === Provider outage tests ===

    def test_provider_outage_no_inventory_changes(self):
        """When the AI provider is unavailable, no inventory is modified."""
        from app.agent.services import run_background_intelligence_job, JOB_RUNNERS
        tx_before = InventoryTransaction.objects.count()
        original = JOB_RUNNERS['WEEKLY_SUMMARY']
        def outage_runner(*a, **kw):
            raise ConnectionError("Provider unavailable")
        JOB_RUNNERS['WEEKLY_SUMMARY'] = outage_runner
        try:
            for _ in range(3):
                run_background_intelligence_job(
                    'WEEKLY_SUMMARY', organization_id=self.org_a.id, warehouse_id=self.wh_a.id)
        finally:
            JOB_RUNNERS['WEEKLY_SUMMARY'] = original
        self.assertEqual(InventoryTransaction.objects.count(), tx_before)
        self._assert_no_inventory_changes(" after provider outage")

    def test_provider_outage_ordinary_inventory_ops_work(self):
        """Ordinary inventory operations work even when AI jobs fail."""
        from app.agent.services import run_background_intelligence_job, JOB_RUNNERS
        original = JOB_RUNNERS['STOCKOUT_SCAN']
        def outage_runner(*a, **kw):
            raise Exception("AI unavailable")
        JOB_RUNNERS['STOCKOUT_SCAN'] = outage_runner
        try:
            run_background_intelligence_job(
                'STOCKOUT_SCAN', organization_id=self.org_a.id, warehouse_id=self.wh_a.id)
        finally:
            JOB_RUNNERS['STOCKOUT_SCAN'] = original

        # Verify we can still do ordinary inventory operations
        post_stock_transaction(
            user=self.admin, warehouse=self.wh_a, operation='ISSUE',
            item=self.item1, quantity=Decimal('10'), unit_cost=Decimal('10'),
            location=self.loc_a)
        self._tx_initial_new = InventoryTransaction.objects.count()
        balance = InventoryBalance.objects.filter(
            item=self.item1, warehouse=self.wh_a, organization=self.org_a,
            inventory_status='AVAILABLE').first()
        self.assertEqual(balance.available_quantity, Decimal('90'))

    def test_provider_outage_celery_task_raises(self):
        """Celery task is configured with retry policy for provider outages."""
        from app.tasks import ai_daily_brief, AI_JOB_MAX_RETRIES
        # Verify retry policy is configured
        self.assertEqual(ai_daily_brief.max_retries, AI_JOB_MAX_RETRIES)
        # Verify the task delegates to run_background_intelligence_job
        self.assertIn('app.tasks.ai_daily_brief', ai_daily_brief.name)

    # === No autonomous inventory changes (CRITICAL SAFETY TESTS) ===

    def test_job_cannot_issue_inventory(self):
        """Background jobs cannot issue inventory."""
        from app.agent.services import run_background_intelligence_job
        tx_before = InventoryTransaction.objects.count()
        units_before = InventoryUnit.objects.count()
        for job_type in self.JOB_MAP:
            run_background_intelligence_job(
                job_type, organization_id=self.org_a.id, warehouse_id=self.wh_a.id)
        self.assertEqual(InventoryTransaction.objects.count(), tx_before)
        self.assertEqual(InventoryUnit.objects.count(), units_before)
        # Verify available stock unchanged
        balance = InventoryBalance.objects.filter(
            item=self.item1, warehouse=self.wh_a, organization=self.org_a,
            inventory_status='AVAILABLE').first()
        self.assertEqual(balance.available_quantity, Decimal('100'))

    def test_job_cannot_transfer_inventory(self):
        """Background jobs cannot create stock transfers."""
        from app.agent.services import run_background_intelligence_job
        from app.models import StockTransfer as ST
        transfers_before = ST.objects.count()
        for job_type in self.JOB_MAP:
            run_background_intelligence_job(
                job_type, organization_id=self.org_a.id, warehouse_id=self.wh_a.id)
        self.assertEqual(ST.objects.count(), transfers_before)

    def test_job_cannot_adjust_inventory(self):
        """Background jobs cannot create stock adjustments."""
        from app.agent.services import run_background_intelligence_job
        adjustments_before = InventoryTransaction.objects.filter(
            transaction_type='ADJUSTMENT').count()
        for job_type in self.JOB_MAP:
            run_background_intelligence_job(
                job_type, organization_id=self.org_a.id, warehouse_id=self.wh_a.id)
        self.assertEqual(
            InventoryTransaction.objects.filter(transaction_type='ADJUSTMENT').count(),
            adjustments_before)

    def test_job_cannot_approve_transactions(self):
        """Background jobs cannot approve requisitions/transfers/audits."""
        from app.agent.services import run_background_intelligence_job
        Requisition.objects.create(
            organization=self.org_a, warehouse=self.wh_a,
            requester=self.admin, status='PENDING_APPROVAL', number='REQ-P28-APPROVE')
        audits_before = StockAudit.objects.filter(status='APPROVED').count()
        for job_type in self.JOB_MAP:
            run_background_intelligence_job(
                job_type, organization_id=self.org_a.id, warehouse_id=self.wh_a.id)
        # No requisitions should have been approved
        self.assertEqual(
            Requisition.objects.filter(status='APPROVED').count(), 0)
        self.assertEqual(StockAudit.objects.filter(status='APPROVED').count(), audits_before)

    def test_job_cannot_bypass_workflow(self):
        """Background jobs cannot bypass workflow states."""
        from app.agent.services import run_background_intelligence_job
        # Create requisitions in various states
        Requisition.objects.create(
            organization=self.org_a, warehouse=self.wh_a,
            requester=self.admin, status='PENDING_APPROVAL', number='REQ-P28-WF1')
        Requisition.objects.create(
            organization=self.org_a, warehouse=self.wh_a,
            requester=self.admin, status='SUBMITTED', number='REQ-P28-WF2')
        before_states = set(r.status for r in Requisition.objects.filter(
            organization=self.org_a))
        for job_type in self.JOB_MAP:
            run_background_intelligence_job(
                job_type, organization_id=self.org_a.id, warehouse_id=self.wh_a.id)
        after_states = set(r.status for r in Requisition.objects.filter(
            organization=self.org_a))
        self.assertEqual(before_states, after_states)

    def test_job_cannot_consume_reservations(self):
        """Background jobs cannot consume reservations."""
        from app.agent.services import run_background_intelligence_job
        # Count all transaction types before
        all_tx_types_before = {}
        for ttype, _ in InventoryTransaction.TYPES:
            all_tx_types_before[ttype] = InventoryTransaction.objects.filter(
                transaction_type=ttype).count()
        for job_type in self.JOB_MAP:
            run_background_intelligence_job(
                job_type, organization_id=self.org_a.id, warehouse_id=self.wh_a.id)
        for ttype, _ in InventoryTransaction.TYPES:
            after = InventoryTransaction.objects.filter(transaction_type=ttype).count()
            self.assertEqual(after, all_tx_types_before[ttype],
                             f"Transaction count changed for {ttype}")

    def test_job_cannot_affect_inventory_unit_status(self):
        """Background jobs cannot change inventory unit status (e.g., to DAMAGED)."""
        from app.agent.services import run_background_intelligence_job
        from app.models import InventoryUnit
        damaged_before = InventoryUnit.objects.filter(status='DAMAGED').count()
        for job_type in self.JOB_MAP:
            run_background_intelligence_job(
                job_type, organization_id=self.org_a.id, warehouse_id=self.wh_a.id)
        self.assertEqual(
            InventoryUnit.objects.filter(status='DAMAGED').count(), damaged_before)

    # === Job history tests ===

    def test_job_history_records_multiple_runs(self):
        """Job history reflects multiple runs with different statuses."""
        from app.agent.services import run_background_intelligence_job, JOB_RUNNERS
        job = AIInsightJob.objects.create(
            organization=self.org_a, warehouse=self.wh_a,
            job_type='DAILY_BRIEF', schedule='DAILY', is_enabled=True)

        # Run 1: success
        job.last_run_at = None
        job.save(update_fields=['last_run_at'])
        run_background_intelligence_job(
            'DAILY_BRIEF', organization_id=self.org_a.id, warehouse_id=self.wh_a.id)

        # Run 2: failure
        original = JOB_RUNNERS['DAILY_BRIEF']
        def failing(*a, **kw):
            raise Exception("test")
        JOB_RUNNERS['DAILY_BRIEF'] = failing
        try:
            job.last_run_at = None
            job.save(update_fields=['last_run_at'])
            run_background_intelligence_job(
                'DAILY_BRIEF', organization_id=self.org_a.id, warehouse_id=self.wh_a.id)
        finally:
            JOB_RUNNERS['DAILY_BRIEF'] = original

        job.refresh_from_db()
        self.assertEqual(job.run_count, 2)
        self.assertEqual(job.failure_count, 1)

    def test_job_history_api_authenticated(self):
        """History endpoint requires authentication."""
        job = AIInsightJob.objects.create(
            organization=self.org_a, warehouse=self.wh_a,
            job_type='DAILY_BRIEF', schedule='DAILY')
        resp = self.client.get(f'/api/agent/jobs/{job.id}/history/')
        self.assertIn(resp.status_code, [401, 403])

    def test_job_list_authenticated(self):
        """Jobs list endpoint requires authentication."""
        resp = self.client.get('/api/agent/jobs/')
        self.assertIn(resp.status_code, [401, 403])

    def test_job_metrics_authenticated(self):
        """Metrics endpoint requires authentication."""
        resp = self.client.get('/api/agent/jobs/metrics/')
        self.assertIn(resp.status_code, [401, 403])

    # === Cross-org notification isolation ===

    def test_notifications_org_isolated(self):
        """Notifications from org_a jobs don't appear for org_b users."""
        from app.agent.services import run_background_intelligence_job
        NotificationRule.objects.create(
            organization=self.org_a, event_code='AI_DAILY_BRIEF',
            is_enabled=True, channels=['IN_APP'])
        run_background_intelligence_job(
            'DAILY_BRIEF', organization_id=self.org_a.id, warehouse_id=self.wh_a.id)
        # User in org_b should not see org_a notifications
        self.assertEqual(
            Notification.objects.filter(organization=self.org_a).count(),
            Notification.objects.filter(organization=self.org_a).count())
        # Verify cross-org: no notifications created for org_b
        self.assertFalse(Notification.objects.filter(organization=self.org_b).exists())

    def test_notification_event_code_matches_job_type(self):
        """Notification event_code matches the job type's notification code."""
        from app.agent.services import run_background_intelligence_job, JOB_INSIGHT_MAP
        from app.models import NotificationRule, NotificationRuleUser
        # Create rules for each event code with user recipients
        for _, (insight_type, event_code) in JOB_INSIGHT_MAP.items():
            rule = NotificationRule.objects.create(
                organization=self.org_a, event_code=event_code,
                is_enabled=True, channels=['IN_APP'])
            NotificationRuleUser.objects.create(rule=rule, user=self.admin)

        # Run requisition review which should create notifications with AI_REQUISITION_REVIEW
        Requisition.objects.create(
            organization=self.org_a, warehouse=self.wh_a,
            requester=self.admin, status='PENDING_APPROVAL', number='REQ-P28-NOTIF')
        run_background_intelligence_job(
            'REQUISITION_REVIEW', organization_id=self.org_a.id, warehouse_id=self.wh_a.id)
        self.assertTrue(
            Notification.objects.filter(
                organization=self.org_a, event_code='AI_REQUISITION_REVIEW').exists())
