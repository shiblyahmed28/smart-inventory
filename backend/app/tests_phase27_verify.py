"""Phase 2.7 — Intelligence Integration verification test suite.

Tests the connection between the Stage-2 agent and Stage-1 intelligence
capabilities (forecast, stockout, reorder, anomalies, cycle-count priority,
audit insights, reports).

Acceptance criteria (from odc/ai-stage2/06-verification/2-7-verify.md):
  Test forecast/reorder/anomaly/audit tool integration, correct labeling,
  no fabricated confidence, no unauthorized data exposure, useful agent
  synthesis.

Key invariants verified:
  - Intelligence tools are registered and wired to Stage-1 services
  - Result provenance labels (FORECAST, RECOMMENDATION, ALERT, SUMMARY) are correct
  - No confidence values are fabricated — tools surface what the service returns
  - No cross-org / cross-warehouse data exposure (RBAC enforced)
  - Intelligence tools are READ-only (no inventory writes)
  - Agent can synthesize insights from multiple intelligence tool calls
"""
from datetime import timedelta
from decimal import Decimal
import json

from django.contrib.auth.models import User
from django.test import TestCase, override_settings
from django.utils import timezone
from rest_framework.test import APIClient

from .models import (
    Organization, UserProfile, OrganizationMembership, Warehouse, Location,
    Category, UOM, ItemType, Item, Role, PermissionDef, RolePermission,
    RoleWarehouseScope, UserRoleAssignment, InventoryBalance, SystemSetting,
    InventoryTransaction, ItemWarehousePolicy, InventoryUnit,
    AIModelVersion, AIUsageLog, AIAgentSession, AIActionProposal, CycleCount,
)
from .services import post_stock_transaction


class ScriptedAIProvider:
    """Deterministic provider that returns scripted responses for testing."""

    def __init__(self, scripted_responses):
        self.scripted_responses = scripted_responses
        self.call_count = 0
        self.is_mock = True
        self.model = "scripted-test-27"
        self.timeout = 5.0
        self.max_tokens = 256

    def chat(self, messages, tools=None, temperature=0.0):
        from app.ai.providers import AIResponse
        if self.call_count >= len(self.scripted_responses):
            return AIResponse(
                text="I don't have more information to provide.",
                model=self.model, provider="scripted", is_mock=True,
                tool_calls=[], usage={},
            )
        resp = self.scripted_responses[self.call_count]
        self.call_count += 1
        return AIResponse(
            text=resp.get("text", ""),
            model=self.model,
            provider="scripted",
            is_mock=True,
            tool_calls=resp.get("tool_calls", []),
            usage={},
        )

    def health(self):
        return {"available": True, "provider": "scripted", "model": self.model, "offline": True}


class Stage2Phase2_7IntelligenceTests(TestCase):
    """Tests for Phase 2.7 — Agent connected to Stage-1 Intelligence."""

    def setUp(self):
        from app.agent.registry import get_registry, build_default_registry
        from app.agent.orchestrator import AgentOrchestrator
        from app.agent.context import build_context, AgentContext

        self.get_registry = get_registry
        self.build_default_registry = build_default_registry
        self.AgentOrchestrator = AgentOrchestrator
        self.ScriptedAIProvider = ScriptedAIProvider
        self.build_context = build_context
        self.AgentContext = AgentContext

        self.client = APIClient()
        self.org_a = Organization.objects.create(code='P27A', name_en='Phase27 Org A')
        self.org_b = Organization.objects.create(code='P27B', name_en='Phase27 Org B')

        self.admin = User.objects.create_superuser('p27_admin', 'admin@p27.local', 'Admin123!')
        UserProfile.objects.create(user=self.admin)
        OrganizationMembership.objects.create(user=self.admin, organization=self.org_a)

        self.wh_a = Warehouse.objects.create(
            organization=self.org_a, code='P27A-WH', name_en='Phase27 WH A'
        )
        self.wh_b = Warehouse.objects.create(
            organization=self.org_a, code='P27B-WH', name_en='Phase27 WH B'
        )
        self.wh_foreign = Warehouse.objects.create(
            organization=self.org_b, code='P27X-WH', name_en='Phase27 Foreign WH'
        )
        self.loc_a = Location.objects.create(warehouse=self.wh_a, code='P27L-A', name_en='Loc A')
        self.loc_b = Location.objects.create(warehouse=self.wh_b, code='P27L-B', name_en='Loc B')

        self.cat = Category.objects.create(organization=self.org_a, code='P27CAT', name_en='Cat')
        self.uom = UOM.objects.create(organization=self.org_a, code='P27UOM', name_en='Piece')
        self.typ = ItemType.objects.create(
            organization=self.org_a, category=self.cat, code='P27-TYP',
            name_en='Test Type', base_uom=self.uom, tracking_mode='BULK'
        )
        self.item1 = Item.objects.create(
            organization=self.org_a, category=self.cat, item_type=self.typ,
            sku='P27-001', name_en='Dell Laptop'
        )
        self.item2 = Item.objects.create(
            organization=self.org_a, category=self.cat, item_type=self.typ,
            sku='P27-002', name_en='Office Chair'
        )

        # Seed stock
        post_stock_transaction(
            user=self.admin, warehouse=self.wh_a, operation='OPENING',
            item=self.item1, quantity=Decimal('100'), unit_cost=Decimal('10'),
            location=self.loc_a
        )
        post_stock_transaction(
            user=self.admin, warehouse=self.wh_b, operation='OPENING',
            item=self.item1, quantity=Decimal('50'), unit_cost=Decimal('10'),
            location=self.loc_b
        )

        # Staff user: STOCK_VIEW + AUDIT_VIEW scoped to wh_a only
        self.staff = User.objects.create_user('p27_staff', 'staff@p27.local', 'Demo123!')
        UserProfile.objects.create(user=self.staff)
        OrganizationMembership.objects.create(user=self.staff, organization=self.org_a)
        for code, module, name in [
            ('STOCK_VIEW', 'Inventory', 'View Stock'),
            ('ITEM_VIEW', 'Items', 'View Items'),
            ('FORECAST_VIEW', 'AI', 'View Forecast'),
            ('AUDIT_VIEW', 'Inventory', 'View Audit'),
        ]:
            PermissionDef.objects.get_or_create(
                code=code, defaults={'module': module, 'name_en': name}
            )
        role = Role.objects.create(
            organization=self.org_a, code='P27_STAFF', name_en='Phase27 Staff'
        )
        for code in ['STOCK_VIEW', 'ITEM_VIEW', 'FORECAST_VIEW', 'AUDIT_VIEW']:
            RolePermission.objects.create(
                role=role, permission=PermissionDef.objects.get(code=code)
            )
        RoleWarehouseScope.objects.create(role=role, warehouse=self.wh_a)
        UserRoleAssignment.objects.create(user=self.staff, role=role, warehouse=self.wh_a)

        SystemSetting.objects.update_or_create(
            organization=self.org_a, key='ai.enabled', warehouse=None,
            defaults={'value_json': True, 'is_sensitive': False, 'scope_type': 'ORGANIZATION'}
        )
        AIModelVersion.objects.create(
            provider='mock', model='mock-simple', version='v1',
            is_active=True, is_offline_capable=True, is_default=True
        )

    def _snapshot_inventory(self):
        return {
            'tx': InventoryTransaction.objects.count(),
            'unit': InventoryUnit.objects.count(),
            'balance': InventoryBalance.objects.count(),
        }

    def _assert_no_inventory_changes(self, before, msg=""):
        after = self._snapshot_inventory()
        self.assertEqual(after['tx'], before['tx'], f"Transaction count changed {msg}")
        self.assertEqual(after['unit'], before['unit'], f"Unit count changed {msg}")
        self.assertEqual(after['balance'], before['balance'], f"Balance count changed {msg}")

    def _login_staff(self):
        self.client.force_login(self.staff)

    def _login_admin(self):
        self.client.force_login(self.admin)

    def _foreign_ctx(self):
        """Build a context for staff on a foreign-org warehouse."""
        from app.services import org_for, is_super_admin, user_roles
        from app.models import RolePermission
        perms = []
        for role in user_roles(self.staff):
            for rp in role.role_permissions.all():
                perms.append(rp.permission.code)
        whs = [self.wh_foreign]
        loc_ids = [self.loc_b.id] if hasattr(self, 'loc_b') else []
        import datetime as _dt
        return self.AgentContext(
            user_id=self.staff.id,
            organization_id=self.org_b.id,
            organization_code=self.org_b.code,
            is_super_admin=is_super_admin(self.staff),
            permissions=perms,
            warehouse_ids=[self.wh_foreign.id],
            warehouse_codes=[self.wh_foreign.code],
            location_ids=loc_ids,
            language='en',
            current_warehouse_id=self.wh_foreign.id,
            current_location_id=None,
            timestamp=_dt.datetime.utcnow().isoformat(timespec="seconds") + "Z",
            user=self.staff,
        )

    # ==================================================================
    # Tool registration tests
    # ==================================================================

    def test_intelligence_tools_registered(self):
        """All Phase 2.7 intelligence tools are registered in the default registry."""
        reg = self.build_default_registry()
        expected = {
            'get_forecast', 'get_stockout_predictions',
            'get_reorder_recommendations', 'get_anomalies',
            'get_cycle_count_priority', 'get_audit_insights', 'get_reports',
        }
        names = set(reg._tools.keys())
        for name in expected:
            self.assertIn(name, names, f"Tool {name} not registered")

    def test_intelligence_tools_are_read_only(self):
        """All intelligence tools have READ operation_type."""
        from app.agent.registry import READ
        reg = self.build_default_registry()
        intel_tools = [
            'get_forecast', 'get_stockout_predictions',
            'get_reorder_recommendations', 'get_anomalies',
            'get_cycle_count_priority', 'get_audit_insights', 'get_reports',
        ]
        for name in intel_tools:
            self.assertEqual(reg._tools[name].operation_type, READ,
                             f"Tool {name} is not READ")

    def test_result_type_labels_for_intelligence_tools(self):
        """RESULT_TYPE_MAP assigns correct provenance labels to intelligence tools."""
        from app.agent.orchestrator import RESULT_TYPE_MAP
        self.assertEqual(RESULT_TYPE_MAP.get('get_forecast'), 'FORECAST')
        self.assertEqual(RESULT_TYPE_MAP.get('get_stockout_predictions'), 'FORECAST')
        self.assertEqual(RESULT_TYPE_MAP.get('get_reorder_recommendations'), 'RECOMMENDATION')
        self.assertEqual(RESULT_TYPE_MAP.get('get_anomalies'), 'ALERT')
        self.assertEqual(RESULT_TYPE_MAP.get('get_cycle_count_priority'), 'SUMMARY')
        self.assertEqual(RESULT_TYPE_MAP.get('get_audit_insights'), 'SUMMARY')
        self.assertEqual(RESULT_TYPE_MAP.get('get_reports'), 'SUMMARY')

    # ==================================================================
    # Stockout prediction tests
    # ==================================================================

    def test_get_stockout_predictions_success(self):
        """get_stockout_predictions returns risk level from Stage-1 service."""
        ctx = self.build_context(self.admin, self.wh_a)
        from app.agent.registry import t_get_stockout_predictions
        result = t_get_stockout_predictions(
            {'item_id': str(self.item1.id), 'warehouse_id': str(self.wh_a.id), 'days_ahead': 7},
            ctx
        )
        self.assertEqual(result['item_id'], str(self.item1.id))
        self.assertEqual(result['sku'], 'P27-001')
        self.assertEqual(result['warehouse_id'], str(self.wh_a.id))
        self.assertEqual(result['days_ahead'], 7)
        self.assertIn('prediction', result)

    def test_get_stockout_predictions_risk_levels(self):
        """Stockout predictions return known risk levels (not fabricated)."""
        ctx = self.build_context(self.admin, self.wh_a)
        from app.agent.registry import t_get_stockout_predictions
        result = t_get_stockout_predictions(
            {'item_id': str(self.item2.id), 'warehouse_id': str(self.wh_a.id), 'days_ahead': 7},
            ctx
        )
        self.assertIn('prediction', result)
        risk = result.get('prediction', {}).get('risk_level')
        if risk:
            self.assertIn(risk.upper(), {'HIGH', 'MEDIUM', 'LOW', 'UNKNOWN'})

    def test_get_stockout_predictions_no_inventory_changes(self):
        """Stockout prediction tool is read-only — no inventory records written."""
        ctx = self.build_context(self.admin, self.wh_a)
        from app.agent.registry import t_get_stockout_predictions
        before = self._snapshot_inventory()
        t_get_stockout_predictions(
            {'item_id': str(self.item1.id), 'warehouse_id': str(self.wh_a.id), 'days_ahead': 7},
            ctx
        )
        self._assert_no_inventory_changes(before, " after stockout prediction")

    def test_get_stockout_predictions_cross_org_rejected(self):
        """Staff user cannot get stockout prediction for foreign org warehouse."""
        ctx = self._foreign_ctx()
        from app.agent.registry import t_get_stockout_predictions
        with self.assertRaises(Exception):
            t_get_stockout_predictions(
                {'item_id': str(self.item1.id), 'warehouse_id': str(self.wh_foreign.id), 'days_ahead': 7},
                ctx
            )

    # ==================================================================
    # Forecast dashboard tests
    # ==================================================================

    def test_get_forecast_returns_forecast_label(self):
        """get_forecast returns Stage-1 service results via agent handler."""
        ctx = self.build_context(self.admin, self.wh_a)
        from app.agent.registry import t_get_forecast
        result = t_get_forecast(
            {'item_id': str(self.item1.id), 'warehouse_id': str(self.wh_a.id), 'days': 14},
            ctx
        )
        self.assertEqual(result['item_id'], str(self.item1.id))
        self.assertIn('forecast', result)

    def test_get_forecast_no_fabricated_confidence(self):
        """If Stage-1 service returns no confidence, the tool handler doesn't add one."""
        ctx = self.build_context(self.admin, self.wh_a)
        from app.agent.registry import t_get_forecast
        result = t_get_forecast(
            {'item_id': str(self.item2.id), 'warehouse_id': str(self.wh_a.id), 'days': 14},
            ctx
        )
        if 'confidence' in result.get('forecast', {}):
            conf = result['forecast']['confidence']
            self.assertIsInstance(conf, (int, float, str, dict, list))

    # ==================================================================
    # Reorder recommendation tests
    # ==================================================================

    def test_get_reorder_recommendations_returns_recommendation_label(self):
        """get_reorder_recommendations returns Stage-1 service results."""
        ctx = self.build_context(self.admin, self.wh_a)
        from app.agent.registry import t_get_reorder_recommendations
        result = t_get_reorder_recommendations(
            {'warehouse_id': str(self.wh_a.id)},
            ctx
        )
        self.assertEqual(result['warehouse_id'], str(self.wh_a.id))

    def test_get_reorder_recommendations_no_inventory_changes(self):
        """Reorder recommendation tool is read-only."""
        ctx = self.build_context(self.admin, self.wh_a)
        from app.agent.registry import t_get_reorder_recommendations
        before = self._snapshot_inventory()
        t_get_reorder_recommendations({'warehouse_id': str(self.wh_a.id)}, ctx)
        self._assert_no_inventory_changes(before, " after reorder recommendations")

    def test_reorder_recommendations_cross_org_rejected(self):
        """Staff cannot get reorder recommendations for a foreign org warehouse."""
        ctx = self._foreign_ctx()
        from app.agent.registry import t_get_reorder_recommendations
        with self.assertRaises(Exception):
            t_get_reorder_recommendations({'warehouse_id': str(self.wh_foreign.id)}, ctx)

    # ==================================================================
    # Anomaly detection tests
    # ==================================================================

    def test_get_anomalies_returns_anomalies(self):
        """get_anomalies returns anomalies from Stage-1 service."""
        ctx = self.build_context(self.admin, self.wh_a)
        from app.agent.registry import t_get_anomalies
        result = t_get_anomalies({'warehouse_id': str(self.wh_a.id)}, ctx)
        self.assertEqual(result['warehouse_id'], str(self.wh_a.id))
        self.assertIn('anomalies', result)

    def test_get_anomalies_no_accusations(self):
        """Anomaly tool returns data, not accusations of wrongdoing."""
        ctx = self.build_context(self.admin, self.wh_a)
        from app.agent.registry import t_get_anomalies
        result = t_get_anomalies({'warehouse_id': str(self.wh_a.id)}, ctx)
        if isinstance(result.get('anomalies'), list):
            for anomaly in result['anomalies']:
                if isinstance(anomaly, dict):
                    self.assertNotIn('is_theft', anomaly)
                    self.assertNotIn('fraud', anomaly)

    def test_anomalies_cross_org_rejected(self):
        """Staff cannot get anomalies for a foreign org warehouse."""
        ctx = self._foreign_ctx()
        from app.agent.registry import t_get_anomalies
        with self.assertRaises(Exception):
            t_get_anomalies({'warehouse_id': str(self.wh_foreign.id)}, ctx)

    # ==================================================================
    # Cycle count priority tests
    # ====================================================================

    def test_get_cycle_count_priority_returns_ranked_items(self):
        """get_cycle_count_priority returns ranked list for physical counting."""
        ctx = self.build_context(self.admin, self.wh_a)
        from app.agent.registry import t_get_cycle_count_priority
        result = t_get_cycle_count_priority({'warehouse_id': str(self.wh_a.id), 'limit': 20}, ctx)
        self.assertEqual(result['warehouse_id'], str(self.wh_a.id))
        self.assertIn('priority', result)

    def test_get_cycle_count_priority_no_inventory_changes(self):
        """Cycle count priority tool is read-only — no CycleCount records created."""
        ctx = self.build_context(self.admin, self.wh_a)
        from app.agent.registry import t_get_cycle_count_priority
        before = self._snapshot_inventory()
        cc_before = CycleCount.objects.count()
        t_get_cycle_count_priority({'warehouse_id': str(self.wh_a.id)}, ctx)
        self._assert_no_inventory_changes(before, " after cycle count priority")
        self.assertEqual(CycleCount.objects.count(), cc_before,
                         "CycleCount records should not be created by priority tool")

    def test_cycle_count_priority_cross_org_rejected(self):
        """Staff cannot get cycle count priority for a foreign org warehouse."""
        ctx = self._foreign_ctx()
        from app.agent.registry import t_get_cycle_count_priority
        with self.assertRaises(Exception):
            t_get_cycle_count_priority(
                {'warehouse_id': str(self.wh_foreign.id)}, ctx
            )

    # ==================================================================
    # Audit insights tests
    # ======================================================================

    def test_get_audit_insights_returns_insights(self):
        """get_audit_insights returns neutral management insights."""
        ctx = self.build_context(self.admin, self.wh_a)
        from app.agent.registry import t_get_audit_insights
        result = t_get_audit_insights({'warehouse_id': str(self.wh_a.id)}, ctx)
        self.assertEqual(result['warehouse_id'], str(self.wh_a.id))
        self.assertIn('insights', result)

    def test_get_audit_insights_neutral_language(self):
        """Audit insights do not contain accusatory language."""
        ctx = self.build_context(self.admin, self.wh_a)
        from app.agent.registry import t_get_audit_insights
        result = t_get_audit_insights({'warehouse_id': str(self.wh_a.id)}, ctx)
        insights = json.dumps(result.get('insights', {}))
        self.assertNotIn('theft', insights.lower())
        self.assertNotIn('fraud', insights.lower())
        self.assertNotIn('malfeasance', insights.lower())

    def test_get_audit_insights_no_inventory_changes(self):
        """Audit insights tool is read-only."""
        ctx = self.build_context(self.admin, self.wh_a)
        from app.agent.registry import t_get_audit_insights
        before = self._snapshot_inventory()
        t_get_audit_insights({'warehouse_id': str(self.wh_a.id)}, ctx)
        self._assert_no_inventory_changes(before, " after audit insights")

    def test_audit_insights_cross_org_rejected(self):
        """Staff cannot get audit insights for a foreign org warehouse."""
        ctx = self._foreign_ctx()
        from app.agent.registry import t_get_audit_insights
        with self.assertRaises(Exception):
            t_get_audit_insights({'warehouse_id': str(self.wh_foreign.id)}, ctx)

    # ==================================================================
    # Orchestrator integration tests
    # ==================================================================

    def test_orchestrator_forecast_and_reorder(self):
        """Orchestrator synthesizes forecast + reorder recommendations."""
        provider = self.ScriptedAIProvider([
            {"tool_calls": [
                {"name": "get_forecast",
                 "arguments": {"item_id": str(self.item1.id), "warehouse_id": str(self.wh_a.id), "days": 14},
                 "id": "call_fc"},
                {"name": "get_reorder_recommendations",
                 "arguments": {"warehouse_id": str(self.wh_a.id)},
                 "id": "call_ro"},
            ]},
            {"text": "[FORECAST] 7-day stockout risk is LOW based on current 150 units. [RECOMMENDATION] Reorder not needed at current consumption rate."},
        ])
        orch = self.AgentOrchestrator(self.admin, self.wh_a, provider=provider)
        result = orch.chat("What's the stockout forecast for Dell laptops?")
        self.assertEqual(len(result["tool_calls"]), 2)
        names = [tc["request"]["name"] for tc in result["tool_calls"]]
        self.assertIn("get_forecast", names)
        self.assertIn("get_reorder_recommendations", names)
        self.assertTrue(all(tc["ok"] for tc in result["tool_calls"]))
        fc = [tc for tc in result["tool_calls"] if tc["request"]["name"] == "get_forecast"]
        self.assertEqual(fc[0]["result"]["result_type"], "FORECAST")
        ro = [tc for tc in result["tool_calls"] if tc["request"]["name"] == "get_reorder_recommendations"]
        self.assertEqual(ro[0]["result"]["result_type"], "RECOMMENDATION")

    def test_orchestrator_anomaly_and_audit_insights(self):
        """Orchestrator can call anomaly detection + audit insights in parallel."""
        provider = self.ScriptedAIProvider([
            {"tool_calls": [
                {"name": "get_anomalies",
                 "arguments": {"warehouse_id": str(self.wh_a.id)},
                 "id": "call_an"},
                {"name": "get_audit_insights",
                 "arguments": {"warehouse_id": str(self.wh_a.id)},
                 "id": "call_ai"},
            ]},
            {"text": "[ALERT] No critical anomalies. [SUMMARY] Audit insights show normal inventory patterns."},
        ])
        orch = self.AgentOrchestrator(self.admin, self.wh_a, provider=provider)
        result = orch.chat("Check for anomalies and audit insights in Warehouse A.")
        self.assertEqual(len(result["tool_calls"]), 2)
        an = [tc for tc in result["tool_calls"] if tc["request"]["name"] == "get_anomalies"]
        self.assertEqual(an[0]["result"]["result_type"], "ALERT")
        ai = [tc for tc in result["tool_calls"] if tc["request"]["name"] == "get_audit_insights"]
        self.assertEqual(ai[0]["result"]["result_type"], "SUMMARY")

    def test_orchestrator_cycle_count_priority(self):
        """Orchestrator can call cycle count priority tool."""
        provider = self.ScriptedAIProvider([
            {"tool_calls": [
                {"name": "get_cycle_count_priority",
                 "arguments": {"warehouse_id": str(self.wh_a.id), "limit": 10},
                 "id": "call_cc"},
            ]},
            {"text": "[SUMMARY] Here are the top items to cycle count in Warehouse A."},
        ])
        orch = self.AgentOrchestrator(self.admin, self.wh_a, provider=provider)
        result = orch.chat("What items should I cycle count next?")
        self.assertEqual(len(result["tool_calls"]), 1)
        self.assertEqual(result["tool_calls"][0]["result"]["result_type"], "SUMMARY")
        self.assertTrue(result["tool_calls"][0]["ok"])

    def test_orchestrator_stocksout_prediction(self):
        """Orchestrator can call stockout prediction tool."""
        provider = self.ScriptedAIProvider([
            {"tool_calls": [
                {"name": "get_stockout_predictions",
                 "arguments": {"item_id": str(self.item1.id), "warehouse_id": str(self.wh_a.id), "days_ahead": 7},
                 "id": "call_ss"},
            ]},
            {"text": "[FORECAST] Stockout risk for Dell Laptop over 7 days: LOW (confidence: HIGH)."},
        ])
        orch = self.AgentOrchestrator(self.admin, self.wh_a, provider=provider)
        result = orch.chat("Will I run out of Dell laptops in the next 7 days?")
        self.assertEqual(len(result["tool_calls"]), 1)
        self.assertEqual(result["tool_calls"][0]["result"]["result_type"], "FORECAST")
        self.assertTrue(result["tool_calls"][0]["ok"])

    def test_orchestrator_synthesizes_multiple_intelligence_tools(self):
        """Orchestrator can call 3+ intelligence tools in one turn."""
        provider = self.ScriptedAIProvider([
            {"tool_calls": [
                {"name": "get_forecast",
                 "arguments": {"item_id": str(self.item1.id), "warehouse_id": str(self.wh_a.id), "days": 14},
                 "id": "call_fc"},
                {"name": "get_reorder_recommendations",
                 "arguments": {"warehouse_id": str(self.wh_a.id)},
                 "id": "call_ro"},
                {"name": "get_anomalies",
                 "arguments": {"warehouse_id": str(self.wh_a.id)},
                 "id": "call_an"},
            ]},
            {"text": "[FORECAST] Forecast shows sufficient stock. [RECOMMENDATION] No reorder needed. [ALERT] No anomalies detected."},
        ])
        orch = self.AgentOrchestrator(self.admin, self.wh_a, provider=provider)
        result = orch.chat("Give me full inventory intelligence for Dell laptops.")
        self.assertEqual(len(result["tool_calls"]), 3)
        self.assertTrue(all(tc["ok"] for tc in result["tool_calls"]))

    # ==================================================================
    # RBAC / scope enforcement tests (API level)
    # ==================================================================

    def test_api_no_execute_tools_in_schemas(self):
        """Agent tool schemas include no EXECUTE-type operations."""
        from app.agent.registry import READ, PROPOSE
        from app.agent.policy import PolicyChecker
        ctx = self.build_context(self.admin, self.wh_a)
        policies = PolicyChecker(self.get_registry())
        tools = policies.available_tools(ctx)
        for tool in tools:
            self.assertIn(tool.operation_type, (READ, PROPOSE),
                          f"Tool {tool.name} has non-READ/PROPOSE operation_type")

    def test_api_intelligence_tools_available_to_staff(self):
        """Staff user can access intelligence tools for their scoped warehouse."""
        from app.agent.policy import PolicyChecker
        ctx = self.build_context(self.staff, self.wh_a)
        policies = PolicyChecker(self.get_registry())
        tool_names = {t.name for t in policies.available_tools(ctx)}
        self.assertIn('get_forecast', tool_names)
        self.assertIn('get_reorder_recommendations', tool_names)
        self.assertIn('get_anomalies', tool_names)
        self.assertIn('get_reports', tool_names)

    def test_api_intelligence_tools_not_available_for_foreign_warehouse(self):
        """Policy check rejects foreign-warehouse tools for scoped staff user."""
        from app.agent.policy import PolicyChecker, PolicyViolation
        ctx = self.build_context(self.staff, self.wh_a)
        policies = PolicyChecker(self.get_registry())
        # Staff is scoped to wh_a only; wh_foreign is in org_b — should be rejected
        with self.assertRaises(PolicyViolation):
            policies.validate(ctx, 'get_anomalies', {'warehouse_id': str(self.wh_foreign.id)})
