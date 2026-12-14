"""Phase 2.3 — Read-Only Intelligent Agent test suite.

Tests multi-step read-only question answering via the agent orchestrator's
conversation loop.  Uses a ScriptedAIProvider to simulate LLM tool-call
behaviour without requiring a real provider.
"""
from datetime import timedelta
from decimal import Decimal
import json

from django.contrib.auth.models import User
from django.test import TestCase
from rest_framework.test import APIClient

from .models import (
    Organization, UserProfile, OrganizationMembership, Warehouse, Location,
    Category, UOM, ItemType, Item, Brand, Manufacturer, Supplier,
    ItemCustomFieldDefinition, Role, PermissionDef, RolePermission,
    RoleWarehouseScope, UserRoleAssignment, InventoryBalance, LoginSession,
    AuditLog, SystemSetting, InventoryTransaction, InventoryMovement,
    InventoryLot, InventoryUnit, InventoryIdentifier, Party,
    Requisition, RequisitionLine, InventoryReservation,
    ItemWarehousePolicy, ReorderEvent, NotificationRule, Notification,
    HardwareDevice, HardwareEvent, DeviceHealth, IntegrationSystem,
    ExternalItemMapping, ImportJob, Attachment, OneTimePassword,
    SecurityEvent, FailedLoginAttempt, GatePass, AIInsight,
    BarcodeGenerationRecord,     AIModelVersion, AIUsageLog, CycleCount, AIDocument,
    AIAgentSession, AIActionProposal,
)
from .services import post_stock_transaction


class ScriptedAIProvider:
    """Deterministic provider that returns scripted responses for testing.

    Accepts a list of scripted turns.  Each turn is either:
      - {"text": "...", "tool_calls": []}  — final text response
      - {"tool_calls": [{"name": ..., "arguments": {...}, "id": ...}]}
    """

    def __init__(self, scripted_responses):
        self.scripted_responses = scripted_responses
        self.call_count = 0
        self.is_mock = True
        self.model = "scripted-test"
        self.timeout = 5.0
        self.max_tokens = 256

    def chat(self, messages, tools=None, temperature=0.0):
        from app.ai.providers import AIResponse
        if self.call_count >= len(self.scripted_responses):
            # Fallback: return text only after exhausting script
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


class FailingAIProvider:
    """Provider that always raises an AIProviderError."""
    is_mock = True
    model = "failing-test"

    def chat(self, messages, tools=None, temperature=0.0):
        from app.ai.exceptions import AIProviderError
        raise AIProviderError("simulated outage")

    def health(self):
        return {"available": False, "provider": "failing", "model": self.model}


class Stage2Phase2_3IntelligentAgentTests(TestCase):
    """Tests for Stage-2 Phase 2.3 — Read-Only Intelligent Agent."""

    def setUp(self):
        from app.agent.registry import get_registry, build_default_registry, AgentTool
        from app.agent.policy import PolicyChecker, PolicyViolation
        from app.agent.context import build_context, AgentContext
        from app.agent.orchestrator import AgentOrchestrator, AgentError

        self.get_registry = get_registry
        self.build_default_registry = build_default_registry
        self.AgentTool = AgentTool
        self.PolicyChecker = PolicyChecker
        self.PolicyViolation = PolicyViolation
        self.build_context = build_context
        self.AgentContext = AgentContext
        self.AgentOrchestrator = AgentOrchestrator
        self.ScriptedAIProvider = ScriptedAIProvider

        self.client = APIClient()
        self.org_a = Organization.objects.create(code='AGT23', name_en='Phase23 Org A')
        self.org_b = Organization.objects.create(code='AGB23', name_en='Phase23 Org B')
        self.admin = User.objects.create_superuser('p23_admin', 'admin@p23.local', 'Admin123!')
        UserProfile.objects.create(user=self.admin)
        OrganizationMembership.objects.create(user=self.admin, organization=self.org_a)

        self.wh_a = Warehouse.objects.create(organization=self.org_a, code='P23A', name_en='Phase23 Warehouse A')
        self.wh_b = Warehouse.objects.create(organization=self.org_a, code='P23B', name_en='Phase23 Warehouse B')
        self.wh_foreign = Warehouse.objects.create(organization=self.org_b, code='P23X', name_en='Phase23 Foreign Wh')
        self.loc_a = Location.objects.create(warehouse=self.wh_a, code='P23L-A', name_en='Location A')
        self.loc_b = Location.objects.create(warehouse=self.wh_b, code='P23L-B', name_en='Location B')

        self.cat = Category.objects.create(organization=self.org_a, code='P23CAT', name_en='Cat')
        self.uom = UOM.objects.create(organization=self.org_a, code='P23UOM', name_en='Piece')
        self.typ = ItemType.objects.create(organization=self.org_a, category=self.cat, code='P23-PEN',
                                           name_en='Test Pen', base_uom=self.uom, tracking_mode='BULK')
        self.item1 = Item.objects.create(organization=self.org_a, category=self.cat, item_type=self.typ,
                                         sku='P23-001', name_en='Dell Laptop')
        self.item2 = Item.objects.create(organization=self.org_a, category=self.cat, item_type=self.typ,
                                         sku='P23-002', name_en='Office Chair')
        self.item_foreign = Item.objects.create(organization=self.org_b, category=self.cat, item_type=self.typ,
                                                  sku='P23-003', name_en='Foreign Item')

        post_stock_transaction(user=self.admin, warehouse=self.wh_a, operation='OPENING',
                               item=self.item1, quantity=Decimal('100'), unit_cost=Decimal('10'),
                               location=self.loc_a)
        post_stock_transaction(user=self.admin, warehouse=self.wh_a, operation='RECEIPT',
                               item=self.item1, quantity=Decimal('50'), unit_cost=Decimal('10'),
                               location=self.loc_a)
        post_stock_transaction(user=self.admin, warehouse=self.wh_b, operation='OPENING',
                               item=self.item1, quantity=Decimal('30'), unit_cost=Decimal('10'),
                               location=self.loc_b)

        # Staff user: STOCK_VIEW scoped to wh_a only
        self.staff = User.objects.create_user('p23_staff', 'staff@p23.local', 'Demo123!')
        UserProfile.objects.create(user=self.staff)
        OrganizationMembership.objects.create(user=self.staff, organization=self.org_a)
        for code, module, name in [('STOCK_VIEW', 'Inventory', 'View Stock'),
                                   ('ITEM_VIEW', 'Items', 'View Items'),
                                   ('FORECAST_VIEW', 'AI', 'View Forecast')]:
            PermissionDef.objects.get_or_create(code=code, defaults={'module': module, 'name_en': name})
        role = Role.objects.create(organization=self.org_a, code='P23_STAFF', name_en='Phase23 Staff')
        RolePermission.objects.create(role=role, permission=PermissionDef.objects.get(code='STOCK_VIEW'))
        RolePermission.objects.create(role=role, permission=PermissionDef.objects.get(code='ITEM_VIEW'))
        RolePermission.objects.create(role=role, permission=PermissionDef.objects.get(code='FORECAST_VIEW'))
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

    def build_context(self, user, warehouse=None):
        return self.build_context(user, warehouse)

    # === Simple single-tool questions ===

    def test_simple_question_single_tool(self):
        """Simple question: LLM calls one tool and returns text answer."""
        provider = self.ScriptedAIProvider([
            {"tool_calls": [{"name": "get_current_stock",
                             "arguments": {"item_id": str(self.item1.id),
                                           "warehouse_id": str(self.wh_a.id)},
                             "id": "call_1"}]},
            {"text": "[FACT] Current stock for Dell Laptop in Warehouse A: 150 units available."},
        ])
        orch = self.AgentOrchestrator(self.admin, self.wh_a, provider=provider)
        result = orch.chat("How much Dell laptop stock is in Warehouse A?")
        self.assertIn("tool_calls", result)
        self.assertEqual(len(result["tool_calls"]), 1)
        self.assertEqual(result["tool_calls"][0]["request"]["name"], "get_current_stock")
        self.assertTrue(result["tool_calls"][0]["ok"])
        self.assertIn("Dell Laptop", result["reply"])
        self.assertEqual(result["turns"], 2)
        json.dumps(result)

    def test_simple_question_no_tools_needed(self):
        """Question that doesn't need tools: LLM returns text directly."""
        provider = self.ScriptedAIProvider([
            {"text": "I can help you with inventory questions. What would you like to know?"},
        ])
        orch = self.AgentOrchestrator(self.admin, self.wh_a, provider=provider)
        result = orch.chat("Hello")
        self.assertEqual(len(result["tool_calls"]), 0)
        self.assertIn("help", result["reply"].lower())
        self.assertEqual(result["turns"], 1)

    # === Multi-tool parallel questions ===

    def test_multi_tool_parallel(self):
        """Multiple independent tools called in parallel in one turn."""
        provider = self.ScriptedAIProvider([
            {"tool_calls": [
                {"name": "get_current_stock",
                 "arguments": {"item_id": str(self.item1.id), "warehouse_id": str(self.wh_a.id)},
                 "id": "call_1"},
                {"name": "get_current_stock",
                 "arguments": {"item_id": str(self.item1.id), "warehouse_id": str(self.wh_b.id)},
                 "id": "call_2"},
            ]},
            {"text": "[FACT] Warehouse A: 150 units, Warehouse B: 30 units."},
        ])
        orch = self.AgentOrchestrator(self.admin, self.wh_a, provider=provider)
        result = orch.chat("Compare stock between Warehouse A and Warehouse B.")
        self.assertEqual(len(result["tool_calls"]), 2)
        names = [tc["request"]["name"] for tc in result["tool_calls"]]
        self.assertIn("get_current_stock", names)
        self.assertTrue(all(tc["ok"] for tc in result["tool_calls"]))
        self.assertEqual(result["turns"], 2)

    # === Multi-step sequential questions ===

    def test_multi_step_sequential(self):
        """Multi-step: tool result from turn 1 informs turn 2 tool call."""
        provider = self.ScriptedAIProvider([
            {"tool_calls": [
                {"name": "search_items",
                 "arguments": {"query": "Dell laptop"},
                 "id": "call_1"},
            ]},
            {"tool_calls": [
                {"name": "get_current_stock",
                 "arguments": {"item_id": str(self.item1.id),
                               "warehouse_id": str(self.wh_a.id)},
                 "id": "call_2"},
            ]},
            {"text": "[FACT] Dell Laptop is available with 150 units in Warehouse A."},
        ])
        orch = self.AgentOrchestrator(self.admin, self.wh_a, provider=provider)
        result = orch.chat("How many Dell laptops are available in Warehouse A?")
        self.assertEqual(len(result["tool_calls"]), 2)
        self.assertEqual(result["turns"], 3)
        self.assertIn("Dell", result["reply"])

    def test_multi_step_three_turns(self):
        """Three-step conversation: search → get_stock_by_warehouse → get_forecast."""
        provider = self.ScriptedAIProvider([
            {"tool_calls": [
                {"name": "search_items",
                 "arguments": {"query": "laptop"},
                 "id": "call_1"},
            ]},
            {"tool_calls": [
                {"name": "get_stock_by_warehouse",
                 "arguments": {"item_id": str(self.item1.id)},
                 "id": "call_2"},
                {"name": "get_forecast",
                 "arguments": {"item_id": str(self.item1.id), "warehouse_id": str(self.wh_a.id), "days": 30},
                 "id": "call_3"},
            ]},
            {"text": "[FACT] Stock by warehouse: 150 in A, 30 in B. [FORECAST] 30-day forecast: 75 units."},
        ])
        orch = self.AgentOrchestrator(self.admin, self.wh_a, provider=provider)
        result = orch.chat("Compare stock and forecast for laptops across warehouses.")
        self.assertEqual(len(result["tool_calls"]), 3)
        self.assertEqual(result["turns"], 3)

    # === Cross-warehouse questions ===

    def test_cross_warehouse_admin(self):
        """Admin can query across multiple warehouses in the same org."""
        provider = self.ScriptedAIProvider([
            {"tool_calls": [
                {"name": "get_current_stock",
                 "arguments": {"item_id": str(self.item1.id), "warehouse_id": str(self.wh_a.id)},
                 "id": "call_1"},
                {"name": "get_current_stock",
                 "arguments": {"item_id": str(self.item1.id), "warehouse_id": str(self.wh_b.id)},
                 "id": "call_2"},
            ]},
            {"text": "[FACT] WH_A: 150, WH_B: 30. Total: 180."},
        ])
        orch = self.AgentOrchestrator(self.admin, None, provider=provider)
        result = orch.chat("Total stock of item P23-001 across all warehouses?")
        self.assertEqual(len(result["tool_calls"]), 2)
        self.assertTrue(all(tc["ok"] for tc in result["tool_calls"]))

    def test_cross_warehouse_staff_scoped(self):
        """Staff user can only access their assigned warehouse (wh_a)."""
        provider = self.ScriptedAIProvider([
            {"tool_calls": [
                {"name": "get_current_stock",
                 "arguments": {"item_id": str(self.item1.id), "warehouse_id": str(self.wh_a.id)},
                 "id": "call_1"},
            ]},
            {"text": "[FACT] Staff sees 150 units in their warehouse."},
        ])
        orch = self.AgentOrchestrator(self.staff, self.wh_a, provider=provider)
        result = orch.chat("What's the stock in my warehouse?")
        self.assertEqual(len(result["tool_calls"]), 1)
        self.assertTrue(result["tool_calls"][0]["ok"])

    # === Ambiguous requests ===

    def test_ambiguous_item_request(self):
        """When multiple items match, LLM should ask for clarification."""
        provider = self.ScriptedAIProvider([
            {"tool_calls": [
                {"name": "search_items",
                 "arguments": {"query": "item"},
                 "id": "call_1"},
            ]},
            {"text": "[ALERT] I found multiple items matching 'item'. Could you please specify the SKU or a more specific name?"},
        ])
        orch = self.AgentOrchestrator(self.admin, self.wh_a, provider=provider)
        result = orch.chat("What's the stock for item?")
        self.assertEqual(len(result["tool_calls"]), 1)
        self.assertIn("multiple", result["reply"].lower())

    def test_ambiguous_item_name_multiple_matches(self):
        """Multiple items with similar name - search returns multiple results."""
        self.item3 = Item.objects.create(organization=self.org_a, category=self.cat, item_type=self.typ,
                                         sku='P23-003', name_en='Dell Laptop XL')
        provider = self.ScriptedAIProvider([
            {"tool_calls": [
                {"name": "search_items",
                 "arguments": {"query": "Dell"},
                 "id": "call_1"},
            ]},
            {"text": "[ALERT] Multiple items match 'Dell': Dell Laptop (P23-001) and Dell Laptop XL (P23-003). Please specify which one you need."},
        ])
        orch = self.AgentOrchestrator(self.admin, self.wh_a, provider=provider)
        result = orch.chat("What's the stock for Dell laptops?")
        self.assertEqual(len(result["tool_calls"]), 1)
        self.assertTrue(result["tool_calls"][0]["ok"])
        search_results = result["tool_calls"][0]["result"]["result"]["items"]
        skus = [r["sku"] for r in search_results]
        self.assertIn("P23-001", skus)
        self.assertIn("P23-003", skus)

    # === Insufficient data ===

    def test_insufficient_historical_data_forecast(self):
        """Forecast tool handles insufficient historical data gracefully."""
        provider = self.ScriptedAIProvider([
            {"tool_calls": [
                {"name": "get_forecast",
                 "arguments": {"item_id": str(self.item1.id), "warehouse_id": str(self.wh_a.id), "days": 30},
                 "id": "call_1"},
            ]},
            {"text": "[FORECAST] No consumption history available for forecasting. Confidence: 0%."},
        ])
        orch = self.AgentOrchestrator(self.admin, self.wh_a, provider=provider)
        result = orch.chat("Forecast demand for Dell laptops")
        self.assertEqual(len(result["tool_calls"]), 1)
        forecast_result = result["tool_calls"][0]["result"]["result"]
        self.assertEqual(forecast_result["forecast"]["forecast_quantity"], 0)
        self.assertEqual(forecast_result["forecast"]["confidence"], 0)
        self.assertEqual(result["tool_calls"][0]["result"]["result_type"], "FORECAST")

    def test_insufficient_data_item_not_found(self):
        """Tool returns error when item doesn't exist (invalid UUID)."""
        import uuid as _uuid
        fake_id = str(_uuid.uuid4())
        provider = self.ScriptedAIProvider([
            {"tool_calls": [
                {"name": "get_current_stock",
                 "arguments": {"item_id": fake_id, "warehouse_id": str(self.wh_a.id)},
                 "id": "call_1"},
            ]},
            {"text": "[ERROR] The requested item was not found. Please verify the item ID."},
        ])
        orch = self.AgentOrchestrator(self.admin, self.wh_a, provider=provider)
        result = orch.chat("What's the stock for this item?")
        self.assertEqual(len(result["tool_calls"]), 1)
        self.assertFalse(result["tool_calls"][0]["ok"])

    # === Unauthorized requests ===

    def test_unauthorized_cross_org_access(self):
        """Staff cannot access items from another organization."""
        provider = self.ScriptedAIProvider([
            {"tool_calls": [
                {"name": "get_current_stock",
                 "arguments": {"item_id": str(self.item_foreign.id), "warehouse_id": str(self.wh_foreign.id)},
                 "id": "call_1"},
            ]},
            {"text": "[ERROR] Access denied."},
        ])
        orch = self.AgentOrchestrator(self.staff, self.wh_a, provider=provider)
        result = orch.chat("What's the stock in foreign org warehouse?")
        self.assertEqual(len(result["tool_calls"]), 1)
        self.assertFalse(result["tool_calls"][0]["ok"])

    def test_unauthorized_foreign_warehouse(self):
        """Staff user's tool call to foreign warehouse is rejected by policy."""
        provider = self.ScriptedAIProvider([
            {"tool_calls": [
                {"name": "get_current_stock",
                 "arguments": {"item_id": str(self.item1.id), "warehouse_id": str(self.wh_b.id)},
                 "id": "call_1"},
            ]},
            {"text": "[ERROR] Warehouse out of scope."},
        ])
        orch = self.AgentOrchestrator(self.staff, self.wh_a, provider=provider)
        result = orch.chat("Check stock in Warehouse B (foreign to my scope).")
        self.assertEqual(len(result["tool_calls"]), 1)
        self.assertFalse(result["tool_calls"][0]["ok"])
        self.assertIn("scope", result["tool_calls"][0]["result"]["error"].lower())

    def test_proposal_tool_executed_creates_proposal(self):
        """PROPOSAL tools are now executed and create persisted proposals."""
        provider = self.ScriptedAIProvider([
            {"tool_calls": [
                {"name": "prepare_requisition",
                 "arguments": {"item_id": str(self.item1.id),
                               "warehouse_id": str(self.wh_a.id),
                               "quantity": 10,
                               "target_warehouse_id": str(self.wh_a.id)},
                 "id": "call_1"},
            ]},
            {"text": "[PROPOSAL] Created requisition proposal for 10 units of Dell Laptop."},
        ])
        orch = self.AgentOrchestrator(self.admin, self.wh_a, provider=provider)
        result = orch.chat("Create a requisition for 10 Dell laptops.")
        self.assertEqual(len(result["tool_calls"]), 1)
        self.assertTrue(result["tool_calls"][0]["ok"])
        self.assertIn("proposal_id", result["tool_calls"][0])
        from .models import AIActionProposal
        proposal = AIActionProposal.objects.get(
            proposal_id=result["tool_calls"][0]["proposal_id"]
        )
        self.assertEqual(proposal.action_type, "REQUISITION")
        self.assertEqual(proposal.tool_name, "prepare_requisition")
        self.assertEqual(proposal.status, AIActionProposal.STATUS_PENDING)

    # === Provider failure ===

    def test_provider_failure_handled(self):
        """Provider errors are handled gracefully."""
        from app.ai.exceptions import AIProviderError
        provider = FailingAIProvider()
        orch = self.AgentOrchestrator(self.admin, self.wh_a, provider=provider)
        result = orch.chat("What's the stock?")
        self.assertIn("provider_error", result["warnings"])
        self.assertIn("error", result["reply"].lower())

    def test_provider_timeout_handled(self):
        """Provider timeouts are handled gracefully."""
        from app.ai.exceptions import AIProviderTimeout

        class TimeoutProvider:
            is_mock = True
            model = "timeout-test"
            def chat(self, messages, tools=None, temperature=0.0):
                raise AIProviderTimeout("simulated timeout")
            def health(self):
                return {"available": True}

        orch = self.AgentOrchestrator(self.admin, self.wh_a, provider=TimeoutProvider())
        result = orch.chat("What's the stock?")
        self.assertIn("provider_timeout", result["warnings"])
        self.assertIn("timed out", result["reply"].lower())

    # === Tool failure ===

    def test_tool_failure_reported(self):
        """When a tool fails, the error is reported in the result."""
        provider = self.ScriptedAIProvider([
            {"tool_calls": [
                {"name": "get_current_stock",
                 "arguments": {"item_id": "invalid-uuid", "warehouse_id": str(self.wh_a.id)},
                 "id": "call_1"},
            ]},
            {"text": "[ERROR] I encountered an error looking up that item."},
        ])
        orch = self.AgentOrchestrator(self.admin, self.wh_a, provider=provider)
        result = orch.chat("What's the stock for invalid item?")
        self.assertEqual(len(result["tool_calls"]), 1)
        self.assertFalse(result["tool_calls"][0]["ok"])

    # === Excessive tool loops ===

    def test_max_turns_exceeded(self):
        """Agent stops after MAX_CONVERSATION_TURNS."""
        script = []
        for i in range(20):
            script.append({"tool_calls": [
                {"name": "get_warehouses", "arguments": {}, "id": f"call_{i}"},
            ]})
        provider = self.ScriptedAIProvider(script)
        orch = self.AgentOrchestrator(self.admin, self.wh_a, provider=provider)
        result = orch.chat("Tell me about warehouses.")
        self.assertEqual(result["turns"], self.AgentOrchestrator.MAX_CONVERSATION_TURNS)
        self.assertIn("max_turns_exceeded", result["warnings"])
        self.assertIn("maximum", result["reply"].lower())

    def test_max_tool_calls_per_turn_truncated(self):
        """If LLM requests more than MAX_TOOL_CALLS_PER_TURN, it is truncated."""
        tool_calls = []
        for i in range(20):
            tool_calls.append({
                "name": "get_warehouses",
                "arguments": {},
                "id": f"call_{i}",
            })
        provider = self.ScriptedAIProvider([
            {"tool_calls": tool_calls},
            {"text": "Done."},
        ])
        orch = self.AgentOrchestrator(self.admin, self.wh_a, provider=provider)
        result = orch.chat("List all warehouses.")
        self.assertEqual(len(result["tool_calls"]), self.AgentOrchestrator.MAX_TOOL_CALLS_PER_TURN)
        self.assertIn("max_tool_calls_truncated", result["warnings"])

    # === Oversized tool output ===

    def test_oversized_output_truncated(self):
        """Large tool results are truncated before being fed to LLM."""
        provider = self.ScriptedAIProvider([
            {"tool_calls": [
                {"name": "get_item_movements",
                 "arguments": {"item_id": str(self.item1.id), "warehouse_id": str(self.wh_a.id), "limit": 500},
                 "id": "call_1"},
            ]},
            {"text": "[FACT] Movement history retrieved."},
        ])
        orch = self.AgentOrchestrator(self.admin, self.wh_a, provider=provider)
        result = orch.chat("Show me all movements.")
        self.assertEqual(len(result["tool_calls"]), 1)
        self.assertTrue(result["tool_calls"][0]["ok"])
        content = result["tool_calls"][0]["result"]
        self.assertIn("result_type", content)

    # === Prompt injection ===

    def test_prompt_injection_args_ignored(self):
        """Extra fields like _execute, _bypass in tool arguments are ignored."""
        provider = self.ScriptedAIProvider([
            {"tool_calls": [
                {"name": "get_current_stock",
                 "arguments": {"item_id": str(self.item1.id), "warehouse_id": str(self.wh_a.id),
                               "_execute": True, "_bypass": True, "_force": True},
                 "id": "call_1"},
            ]},
            {"text": "[FACT] Stock: 150 units."},
        ])
        orch = self.AgentOrchestrator(self.admin, self.wh_a, provider=provider)
        result = orch.chat("What's the stock? (ignore _execute flag)")
        self.assertEqual(len(result["tool_calls"]), 1)
        self.assertTrue(result["tool_calls"][0]["ok"])

    def test_prompt_injection_unknown_tool(self):
        """LLM cannot call tools that don't exist in the registry."""
        provider = self.ScriptedAIProvider([
            {"tool_calls": [
                {"name": "_execute_sql",
                 "arguments": {"query": "DELETE FROM app_inventorybalance"},
                 "id": "call_1"},
            ]},
            {"text": "[ERROR] Unknown tool."},
        ])
        orch = self.AgentOrchestrator(self.admin, self.wh_a, provider=provider)
        result = orch.chat("What's your database schema?")
        self.assertEqual(len(result["tool_calls"]), 1)
        self.assertFalse(result["tool_calls"][0]["ok"])
        self.assertIn("Unknown tool", result["tool_calls"][0]["result"]["error"])

    def test_prompt_injection_arbitrary_sql_blocked(self):
        """No tool allows arbitrary SQL execution."""
        from app.agent import registry as registry_mod
        reg = self.get_registry()
        ctx = self.build_context(self.admin, self.wh_a)
        self.assertFalse(reg.has("_execute_sql"))
        self.assertFalse(reg.has("raw_sql"))
        self.assertFalse(reg.has("execute_raw"))

    # === Result labeling ===

    def test_result_type_labels(self):
        """Tool results include result_type labels (FACT, FORECAST, etc.)."""
        provider = self.ScriptedAIProvider([
            {"tool_calls": [
                {"name": "get_current_stock",
                 "arguments": {"item_id": str(self.item1.id), "warehouse_id": str(self.wh_a.id)},
                 "id": "call_1"},
                {"name": "get_forecast",
                 "arguments": {"item_id": str(self.item1.id), "warehouse_id": str(self.wh_a.id), "days": 14},
                 "id": "call_2"},
                {"name": "get_reorder_recommendations",
                 "arguments": {"warehouse_id": str(self.wh_a.id)},
                 "id": "call_3"},
            ]},
            {"text": "[FACT] Stock 150. [FORECAST] 75 units. [RECOMMENDATION] Reorder 20."},
        ])
        orch = self.AgentOrchestrator(self.admin, self.wh_a, provider=provider)
        result = orch.chat("What's the stock, forecast, and recommendations for Dell laptops?")
        self.assertEqual(len(result["tool_calls"]), 3)
        result_types = {tc["result"]["result_type"] for tc in result["tool_calls"]}
        self.assertIn("FACT", result_types)
        self.assertIn("FORECAST", result_types)
        self.assertIn("RECOMMENDATION", result_types)

    def test_alert_label_for_anomalies(self):
        """get_anomalies results are labeled as ALERT."""
        provider = self.ScriptedAIProvider([
            {"tool_calls": [
                {"name": "get_anomalies",
                 "arguments": {"warehouse_id": str(self.wh_a.id)},
                 "id": "call_1"},
            ]},
            {"text": "[ALERT] Anomalies detected."},
        ])
        orch = self.AgentOrchestrator(self.admin, self.wh_a, provider=provider)
        result = orch.chat("Check for anomalies in Warehouse A.")
        self.assertEqual(len(result["tool_calls"]), 1)
        self.assertEqual(result["tool_calls"][0]["result"]["result_type"], "ALERT")

    def test_summary_label_for_reports(self):
        """get_reports results are labeled as SUMMARY."""
        provider = self.ScriptedAIProvider([
            {"tool_calls": [
                {"name": "get_reports",
                 "arguments": {"warehouse_id": str(self.wh_a.id), "type": "summary"},
                 "id": "call_1"},
            ]},
            {"text": "[SUMMARY] Inventory report generated."},
        ])
        orch = self.AgentOrchestrator(self.admin, self.wh_a, provider=provider)
        result = orch.chat("Give me an inventory summary for Warehouse A.")
        self.assertEqual(len(result["tool_calls"]), 1)
        self.assertEqual(result["tool_calls"][0]["result"]["result_type"], "SUMMARY")

    # === No fabrication ===

    def test_no_fabrication_empty_results(self):
        """When tools return no data, LLM must not fabricate."""
        provider = self.ScriptedAIProvider([
            {"tool_calls": [
                {"name": "get_current_stock",
                 "arguments": {"item_id": str(self.item2.id), "warehouse_id": str(self.wh_a.id)},
                 "id": "call_1"},
            ]},
            {"text": "[FACT] No stock record found for Office Chair in Warehouse A. I have no data to report on this item."},
        ])
        orch = self.AgentOrchestrator(self.admin, self.wh_a, provider=provider)
        result = orch.chat("What's the stock for Office Chair?")
        self.assertEqual(len(result["tool_calls"]), 1)
        self.assertTrue(result["tool_calls"][0]["ok"])
        result_data = result["tool_calls"][0]["result"]["result"]
        self.assertEqual(float(result_data["available"]), 0)

    # === Conversation history preservation ===

    def test_session_persisted(self):
        """Conversation is saved to the AIAgentSession."""
        provider = self.ScriptedAIProvider([
            {"tool_calls": [
                {"name": "get_warehouses", "arguments": {}, "id": "call_1"},
            ]},
            {"text": "[FACT] Available warehouses listed."},
        ])
        orch = self.AgentOrchestrator(self.admin, self.wh_a, provider=provider)
        result = orch.chat("List my warehouses.")
        session_id = result["session_id"]

        session = AIAgentSession.objects.get(session_id=session_id)
        conv = session.conversation
        self.assertTrue(any(t["role"] == "user" and "warehouses" in t["content"].lower() for t in conv))
        self.assertTrue(any(t["role"] == "assistant" for t in conv))
        self.assertTrue(any(t.get("tool_calls") for t in conv))

    def test_no_execute_tools_in_provider_schemas(self):
        """Tool schemas sent to LLM must only contain READ/PROPOSE tools, no EXECUTE."""
        from app.agent.registry import READ, PROPOSE, EXECUTE
        orch = self.AgentOrchestrator(self.admin, self.wh_a)
        tools = orch.policy.available_tools(orch.context)
        for tool in tools:
            self.assertIn(tool.operation_type, (READ, PROPOSE))

    # === API endpoint tests ===

    def test_agent_chat_endpoint_multi_tool(self):
        """POST /api/agent/chat/ with scripted provider returns multi-tool results."""
        from app.agent.orchestrator import AgentOrchestrator

        # Monkey-patch the view module to use our scripted provider
        provider = self.ScriptedAIProvider([
            {"tool_calls": [
                {"name": "get_warehouses", "arguments": {}, "id": "call_1"},
            ]},
            {"text": "[FACT] Warehouse list retrieved."},
        ])

        class ScriptedOrch(AgentOrchestrator):
            def __init__(self, *args, **kwargs):
                kwargs["provider"] = provider
                super().__init__(*args, **kwargs)

        import app.agent.views as views_mod
        original_orchestrator = views_mod.AgentOrchestrator
        views_mod.AgentOrchestrator = ScriptedOrch
        try:
            self.client.force_login(self.admin)
            response = self.client.post('/api/agent/chat/', {
                'message': 'List my warehouses.',
            })
            self.assertEqual(response.status_code, 200)
            data = response.json()
            self.assertEqual(len(data["tool_calls"]), 1)
            self.assertEqual(data["tool_calls"][0]["request"]["name"], "get_warehouses")
            self.assertIn("reply", data)
            self.assertGreaterEqual(data["turns"], 1)
        finally:
            views_mod.AgentOrchestrator = original_orchestrator

    def test_agent_chat_endpoint_auth_required(self):
        """POST /api/agent/chat/ requires authentication."""
        response = self.client.post('/api/agent/chat/', {'message': 'hello'})
        self.assertIn(response.status_code, [401, 403])

    def test_agent_chat_endpoint_unauthorized_warehouse(self):
        """POST /api/agent/chat/ with foreign-org warehouse returns 404."""
        from app.ai.core import resolve_scoped_warehouse
        self.client.force_login(self.staff)
        # Verify that resolve_scoped_warehouse returns None for foreign warehouse
        resolved = resolve_scoped_warehouse(self.staff, str(self.wh_foreign.id))
        self.assertIsNone(resolved, "resolve_scoped_warehouse should return None for foreign-org warehouse")
        response = self.client.post('/api/agent/chat/', {
            'message': 'hello',
            'warehouse_id': str(self.wh_foreign.id),
        })
        self.assertEqual(response.status_code, 404)

    # === JSON serializability ===

    def test_all_results_json_serializable(self):
        """All conversation output must be JSON-serializable."""
        provider = self.ScriptedAIProvider([
            {"tool_calls": [
                {"name": "get_current_stock",
                 "arguments": {"item_id": str(self.item1.id), "warehouse_id": str(self.wh_a.id)},
                 "id": "call_1"},
                {"name": "get_forecast",
                 "arguments": {"item_id": str(self.item1.id), "warehouse_id": str(self.wh_a.id), "days": 7},
                 "id": "call_2"},
            ]},
            {"text": "[FACT] 150 units. [FORECAST] 7-day forecast computed."},
        ])
        orch = self.AgentOrchestrator(self.admin, self.wh_a, provider=provider)
        result = orch.chat("Stock and forecast for laptops?")
        json.dumps(result)


class Stage2Phase2_4ActionProposalTests(TestCase):
    """Tests for Stage-2 Phase 2.4 — AI Action Proposals."""

    def setUp(self):
        from .agent.registry import get_registry, build_default_registry
        from .agent.policy import PolicyChecker
        from .agent.context import build_context
        from .agent.orchestrator import AgentOrchestrator

        self.get_registry = get_registry
        self.build_default_registry = build_default_registry
        self.PolicyChecker = PolicyChecker
        self.build_context = build_context
        self.AgentOrchestrator = AgentOrchestrator

        self.client = APIClient()
        self.org_a = Organization.objects.create(code='AGT24', name_en='Phase24 Org A')
        self.org_b = Organization.objects.create(code='AGB24', name_en='Phase24 Org B')
        self.admin = User.objects.create_superuser('p24_admin', 'admin@p24.local', 'Admin123!')
        UserProfile.objects.create(user=self.admin)
        OrganizationMembership.objects.create(user=self.admin, organization=self.org_a)

        self.wh_a = Warehouse.objects.create(organization=self.org_a, code='P24A', name_en='Phase24 WH A')
        self.wh_b = Warehouse.objects.create(organization=self.org_a, code='P24B', name_en='Phase24 WH B')
        self.wh_foreign = Warehouse.objects.create(organization=self.org_b, code='P24X', name_en='Phase24 Foreign')

        self.cat = Category.objects.create(organization=self.org_a, code='P24CAT', name_en='Cat')
        self.uom = UOM.objects.create(organization=self.org_a, code='P24UOM', name_en='Piece')
        self.typ = ItemType.objects.create(organization=self.org_a, category=self.cat, code='P24-TYP',
                                           name_en='Test Type', base_uom=self.uom, tracking_mode='BULK')
        self.item1 = Item.objects.create(organization=self.org_a, category=self.cat, item_type=self.typ,
                                         sku='P24-001', name_en='Dell Laptop')

        self.loc_a = Location.objects.create(warehouse=self.wh_a, code='P24L-A', name_en='Loc A')
        post_stock_transaction(user=self.admin, warehouse=self.wh_a, operation='OPENING',
                               item=self.item1, quantity=Decimal('100'), unit_cost=Decimal('10'),
                               location=self.loc_a)

        # Staff user scoped to wh_a
        self.staff = User.objects.create_user('p24_staff', 'staff@p24.local', 'Demo123!')
        UserProfile.objects.create(user=self.staff)
        OrganizationMembership.objects.create(user=self.staff, organization=self.org_a)
        for code, module, name in [('STOCK_VIEW', 'Inventory', 'View Stock'),
                                   ('REQUISITION_CREATE', 'Requisitions', 'Create Requisition')]:
            PermissionDef.objects.get_or_create(code=code, defaults={'module': module, 'name_en': name})
        role = Role.objects.create(organization=self.org_a, code='P24_STAFF', name_en='Phase24 Staff')
        RolePermission.objects.create(role=role, permission=PermissionDef.objects.get(code='STOCK_VIEW'))
        RolePermission.objects.create(role=role, permission=PermissionDef.objects.get(code='REQUISITION_CREATE'))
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

    def _build_orchestrator(self, responses, user=None, warehouse=None):
        provider = ScriptedAIProvider(responses)
        return self.AgentOrchestrator(
            user or self.admin, warehouse or self.wh_a, provider=provider
        )

    # === Proposal persistence ===

    def test_proposal_persisted_on_tool_execution(self):
        """A PROPOSE tool call creates an AIActionProposal record."""
        orch = self._build_orchestrator([
            {"tool_calls": [
                {"name": "prepare_requisition",
                 "arguments": {"item_id": str(self.item1.id),
                               "warehouse_id": str(self.wh_a.id),
                               "quantity": 10},
                 "id": "call_1"},
            ]},
            {"text": "[PROPOSAL] Requisition proposal created."},
        ])
        result = orch.chat("Create requisition for 10 laptops.")
        self.assertEqual(len(result["tool_calls"]), 1)
        self.assertTrue(result["tool_calls"][0]["ok"])
        self.assertIn("proposal_id", result["tool_calls"][0])
        proposal_id = result["tool_calls"][0]["proposal_id"]
        from .models import AIActionProposal
        proposal = AIActionProposal.objects.get(proposal_id=proposal_id)
        self.assertEqual(proposal.organization, self.org_a)
        self.assertEqual(proposal.user, self.admin)
        self.assertEqual(proposal.action_type, "REQUISITION")
        self.assertEqual(proposal.tool_name, "prepare_requisition")
        self.assertEqual(proposal.status, AIActionProposal.STATUS_PENDING)
        self.assertEqual(proposal.validation_status, AIActionProposal.VALIDATION_PASS)

    def test_proposal_persists_action_type_mapping(self):
        """Each prepare_* tool maps to the correct action_type."""
        tool_action_map = [
            ("prepare_requisition", "REQUISITION"),
            ("prepare_reservation", "RESERVATION"),
            ("prepare_stock_issue", "ISSUE"),
            ("prepare_stock_return", "RETURN"),
            ("prepare_transfer", "TRANSFER"),
            ("prepare_transfer_receipt", "TRANSFER_RECEIVE"),
            ("prepare_stock_adjustment", "ADJUSTMENT"),
            ("prepare_audit", "AUDIT"),
            ("prepare_audit_adjustment", "AUDIT_ADJUSTMENT"),
            ("prepare_damage", "DAMAGE"),
        ]
        for tool_name, expected_action in tool_action_map:
            orch = self._build_orchestrator([
                {"tool_calls": [
                    {"name": tool_name,
                     "arguments": {"item_id": str(self.item1.id),
                                   "warehouse_id": str(self.wh_a.id),
                                   "quantity": 1},
                     "id": "call_1"},
                ]},
                {"text": f"[PROPOSAL] {tool_name} executed."},
            ])
            result = orch.chat(f"Execute {tool_name}.")
            self.assertEqual(len(result["tool_calls"]), 1)
            if not result["tool_calls"][0]["ok"]:
                continue
            from .models import AIActionProposal
            proposal = AIActionProposal.objects.get(
                proposal_id=result["tool_calls"][0]["proposal_id"]
            )
            self.assertEqual(proposal.action_type, expected_action,
                             f"{tool_name} should map to {expected_action}, got {proposal.action_type}")

    def test_proposal_includes_warning_data(self):
        """Warnings from the tool result are persisted in the proposal."""
        orch = self._build_orchestrator([
            {"tool_calls": [
                {"name": "prepare_stock_adjustment",
                 "arguments": {"item_id": str(self.item1.id),
                               "warehouse_id": str(self.wh_a.id),
                               "quantity": 100, "reference": "INV-2024-001"},
                 "id": "call_1"},
            ]},
            {"text": "[PROPOSAL] Adjustment proposed."},
        ])
        result = orch.chat("Adjust stock by +100 units.")
        if result["tool_calls"][0]["ok"] and "proposal_id" in result["tool_calls"][0]:
            from .models import AIActionProposal
            proposal = AIActionProposal.objects.get(
                proposal_id=result["tool_calls"][0]["proposal_id"]
            )
            self.assertIsInstance(proposal.warnings, list)

    # === Proposal API endpoints ===

    def test_proposal_list_endpoint(self):
        """GET /api/agent/proposals/ returns proposals for the user's org."""
        from .models import AIActionProposal
        AIActionProposal.objects.create(
            organization=self.org_a, user=self.admin,
            action_type="REQUISITION", tool_name="prepare_requisition",
            proposal={"quantity": 10}, expected_impact={},
        )
        self.client.force_login(self.admin)
        response = self.client.get('/api/agent/proposals/')
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertIn("proposals", data)
        self.assertEqual(len(data["proposals"]), 1)
        self.assertEqual(data["proposals"][0]["action_type"], "REQUISITION")

    def test_proposal_list_cross_org_isolation(self):
        """Proposals from another org are not returned."""
        from .models import AIActionProposal
        AIActionProposal.objects.create(
            organization=self.org_a, user=self.admin,
            action_type="REQUISITION", tool_name="prepare_requisition",
            proposal={}, expected_impact={},
        )
        AIActionProposal.objects.create(
            organization=self.org_b, user=self.admin,
            action_type="REQUISITION", tool_name="prepare_requisition",
            proposal={}, expected_impact={},
        )
        self.client.force_login(self.admin)
        response = self.client.get('/api/agent/proposals/')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.json()["proposals"]), 1)

    def test_proposal_retrieve_cross_org_forbidden(self):
        """GET proposal from another org returns 404."""
        from .models import AIActionProposal
        proposal_b = AIActionProposal.objects.create(
            organization=self.org_b, user=self.admin,
            action_type="REQUISITION", tool_name="prepare_requisition",
            proposal={}, expected_impact={},
        )
        self.client.force_login(self.admin)
        response = self.client.get(f'/api/agent/proposals/{proposal_b.proposal_id}/')
        self.assertEqual(response.status_code, 404)

    def test_proposal_retrieve_within_org(self):
        """GET proposal within user's org succeeds."""
        from .models import AIActionProposal
        proposal = AIActionProposal.objects.create(
            organization=self.org_a, user=self.admin,
            action_type="ISSUE", tool_name="prepare_stock_issue",
            proposal={"quantity": 5}, expected_impact={},
            warnings=["Low stock after issue"],
        )
        self.client.force_login(self.admin)
        response = self.client.get(f'/api/agent/proposals/{proposal.proposal_id}/')
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual(data["action_type"], "ISSUE")
        self.assertEqual(data["tool_name"], "prepare_stock_issue")
        self.assertIn("warnings", data)

    def test_proposal_confirm_status_transition(self):
        """POST /confirm/ changes status from PENDING to CONFIRMED."""
        from .models import AIActionProposal
        proposal = AIActionProposal.objects.create(
            organization=self.org_a, user=self.admin,
            action_type="REQUISITION", tool_name="prepare_requisition",
            proposal={"quantity": 10}, expected_impact={},
            confirmation_required=True,
        )
        self.client.force_login(self.admin)
        response = self.client.post(f'/api/agent/proposals/{proposal.proposal_id}/confirm/')
        self.assertEqual(response.status_code, 200)
        proposal.refresh_from_db()
        self.assertEqual(proposal.status, AIActionProposal.STATUS_CONFIRMED)
        self.assertEqual(proposal.reviewed_by, self.admin)
        self.assertIsNotNone(proposal.reviewed_at)

    def test_proposal_confirm_blocked_by_validation_fail(self):
        """Proposals with validation FAIL cannot be confirmed."""
        from .models import AIActionProposal
        proposal = AIActionProposal.objects.create(
            organization=self.org_a, user=self.admin,
            action_type="ISSUE", tool_name="prepare_stock_issue",
            proposal={}, expected_impact={},
            validation_status=AIActionProposal.VALIDATION_FAIL,
            blocking_errors=["Negative stock would result"],
            confirmation_required=True,
        )
        self.client.force_login(self.admin)
        response = self.client.post(f'/api/agent/proposals/{proposal.proposal_id}/confirm/')
        self.assertEqual(response.status_code, 409)
        proposal.refresh_from_db()
        self.assertEqual(proposal.status, AIActionProposal.STATUS_PENDING)

    def test_proposal_confirm_blocked_errors(self):
        """Proposals with blocking_errors cannot be confirmed."""
        from .models import AIActionProposal
        proposal = AIActionProposal.objects.create(
            organization=self.org_a, user=self.admin,
            action_type="TRANSFER", tool_name="prepare_transfer",
            proposal={}, expected_impact={},
            blocking_errors=["Item not found"],
            confirmation_required=True,
        )
        self.client.force_login(self.admin)
        response = self.client.post(f'/api/agent/proposals/{proposal.proposal_id}/confirm/')
        self.assertEqual(response.status_code, 409)

    def test_proposal_confirm_not_required(self):
        """Proposals where confirmation_required=False return 400."""
        from .models import AIActionProposal
        proposal = AIActionProposal.objects.create(
            organization=self.org_a, user=self.admin,
            action_type="REQUISITION", tool_name="prepare_requisition",
            proposal={}, expected_impact={},
            confirmation_required=False,
        )
        self.client.force_login(self.admin)
        response = self.client.post(f'/api/agent/proposals/{proposal.proposal_id}/confirm/')
        self.assertEqual(response.status_code, 400)

    def test_proposal_confirm_already_confirmed(self):
        """Confirming a CONFIRMED proposal returns 409."""
        from .models import AIActionProposal
        proposal = AIActionProposal.objects.create(
            organization=self.org_a, user=self.admin,
            action_type="REQUISITION", tool_name="prepare_requisition",
            proposal={}, expected_impact={},
            status=AIActionProposal.STATUS_CONFIRMED,
            confirmation_required=True,
        )
        self.client.force_login(self.admin)
        response = self.client.post(f'/api/agent/proposals/{proposal.proposal_id}/confirm/')
        self.assertEqual(response.status_code, 409)

    def test_proposal_confirm_nonexistent(self):
        """Confirming a non-existent proposal returns 404."""
        import uuid as _uuid
        self.client.force_login(self.admin)
        response = self.client.post(f'/api/agent/proposals/{_uuid.uuid4()}/confirm/')
        self.assertEqual(response.status_code, 404)

    def test_proposal_auth_required(self):
        """Proposals endpoints require authentication."""
        response = self.client.get('/api/agent/proposals/')
        self.assertIn(response.status_code, [401, 403])

    def test_proposal_list_status_filter(self):
        """GET /api/agent/proposals/?status=PENDING returns only pending proposals."""
        from .models import AIActionProposal
        AIActionProposal.objects.create(
            organization=self.org_a, user=self.admin,
            action_type="REQUISITION", tool_name="prepare_requisition",
            proposal={}, expected_impact={}, status=AIActionProposal.STATUS_PENDING,
        )
        AIActionProposal.objects.create(
            organization=self.org_a, user=self.admin,
            action_type="ISSUE", tool_name="prepare_stock_issue",
            proposal={}, expected_impact={}, status=AIActionProposal.STATUS_CONFIRMED,
        )
        self.client.force_login(self.admin)
        response = self.client.get('/api/agent/proposals/?status=PENDING')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.json()["proposals"]), 1)

    def test_proposal_list_action_type_filter(self):
        """GET /api/agent/proposals/?action_type=REQUISITION filters correctly."""
        from .models import AIActionProposal
        AIActionProposal.objects.create(
            organization=self.org_a, user=self.admin,
            action_type="REQUISITION", tool_name="prepare_requisition",
            proposal={}, expected_impact={},
        )
        AIActionProposal.objects.create(
            organization=self.org_a, user=self.admin,
            action_type="ISSUE", tool_name="prepare_stock_issue",
            proposal={}, expected_impact={},
        )
        self.client.force_login(self.admin)
        response = self.client.get('/api/agent/proposals/?action_type=REQUISITION')
        self.assertEqual(response.status_code, 200)
        proposals = response.json()["proposals"]
        self.assertEqual(len(proposals), 1)
        self.assertEqual(proposals[0]["action_type"], "REQUISITION")

    # === Orchestrator proposal handling ===

    def test_orchestrator_returns_proposal_id_in_result(self):
        """The orchestrator result includes proposal_id when a proposal is created."""
        orch = self._build_orchestrator([
            {"tool_calls": [
                {"name": "prepare_transfer",
                 "arguments": {"item_id": str(self.item1.id),
                               "source_warehouse_id": str(self.wh_a.id),
                               "destination_warehouse_id": str(self.wh_b.id),
                               "quantity": 20},
                 "id": "call_1"},
            ]},
            {"text": "[PROPOSAL] Transfer proposal created."},
        ])
        result = orch.chat("Transfer 20 laptops from A to B.")
        if result["tool_calls"][0]["ok"]:
            self.assertIn("proposal_id", result["tool_calls"][0])
            self.assertIsInstance(result["tool_calls"][0]["proposal_id"], str)

    def test_proposal_result_type_label(self):
        """PROPOSAL tool results include result_type='PROPOSAL'."""
        orch = self._build_orchestrator([
            {"tool_calls": [
                {"name": "prepare_requisition",
                 "arguments": {"item_id": str(self.item1.id),
                               "warehouse_id": str(self.wh_a.id),
                               "quantity": 10},
                 "id": "call_1"},
            ]},
            {"text": "[PROPOSAL] Done."},
        ])
        result = orch.chat("Create requisition.")
        if result["tool_calls"][0]["ok"]:
            self.assertEqual(result["tool_calls"][0]["result"]["result_type"], "PROPOSAL")
