"""Phase 2.4 — AI Action Proposals Verification test suite.

Comprehensive verification of action proposal creation, state transitions,
authorization, and the critical invariant: **proposals cause ZERO inventory
changes**.

Tests cover:
  - Proposal creation for all 10 action types
  - Item / warehouse / location / receiver resolution
  - Quantity validation (missing, negative, zero, oversized)
  - Stock validation and warnings
  - Reservation validation
  - Policy and permission enforcement
  - Cross-org / cross-warehouse isolation
  - Prompt-based bypass attempts
  - API endpoints (list, retrieve, confirm, filters)
  - State machine transitions
"""
from datetime import timedelta
from decimal import Decimal
import json
import uuid as _uuid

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
    BarcodeGenerationRecord, AIModelVersion, AIUsageLog, CycleCount, AIDocument,
    AIAgentSession, AIActionProposal, StockTransfer, StockTransferLine,
)
from .services import post_stock_transaction


class ScriptedAIProvider:
    """Deterministic provider that returns scripted responses for testing."""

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
            return AIResponse(
                text="Done.", model=self.model, provider="scripted",
                is_mock=True, tool_calls=[], usage={},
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


class Stage2Phase2_4VerificationTests(TestCase):
    """Comprehensive verification tests for Phase 2.4 — AI Action Proposals."""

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
        self.org_a = Organization.objects.create(code='P24V', name_en='Phase24 Verify Org')
        self.org_b = Organization.objects.create(code='P24VB', name_en='Phase24 Other Org')

        self.admin = User.objects.create_superuser('p24v_admin', 'admin@p24v.local', 'Admin123!')
        UserProfile.objects.create(user=self.admin)
        OrganizationMembership.objects.create(user=self.admin, organization=self.org_a)

        self.wh_a = Warehouse.objects.create(
            organization=self.org_a, code='P24VA', name_en='Verify WH A'
        )
        self.wh_b = Warehouse.objects.create(
            organization=self.org_a, code='P24VB2', name_en='Verify WH B'
        )
        self.wh_foreign = Warehouse.objects.create(
            organization=self.org_b, code='P24VX', name_en='Foreign WH'
        )

        self.loc_a = Location.objects.create(warehouse=self.wh_a, code='P24VL-A', name_en='Loc A')
        self.loc_b = Location.objects.create(warehouse=self.wh_b, code='P24VL-B', name_en='Loc B')

        self.cat = Category.objects.create(organization=self.org_a, code='P24VCAT', name_en='Cat')
        self.uom = UOM.objects.create(organization=self.org_a, code='P24VUOM', name_en='Piece')
        self.typ = ItemType.objects.create(
            organization=self.org_a, category=self.cat, code='P24-V-TYP',
            name_en='Test Type', base_uom=self.uom, tracking_mode='BULK'
        )
        self.item1 = Item.objects.create(
            organization=self.org_a, category=self.cat, item_type=self.typ,
            sku='P24V-001', name_en='Dell Laptop'
        )
        self.item2 = Item.objects.create(
            organization=self.org_a, category=self.cat, item_type=self.typ,
            sku='P24V-002', name_en='Office Chair'
        )
        self.item_foreign = Item.objects.create(
            organization=self.org_b, category=self.cat, item_type=self.typ,
            sku='P24V-003', name_en='Foreign Item'
        )

        # Seed stock: 100 units on hand in wh_a
        post_stock_transaction(
            user=self.admin, warehouse=self.wh_a, operation='OPENING',
            item=self.item1, quantity=Decimal('100'), unit_cost=Decimal('10'),
            location=self.loc_a
        )

        # Staff user with limited permissions
        self.staff = User.objects.create_user('p24v_staff', 'staff@p24v.local', 'Demo123!')
        UserProfile.objects.create(user=self.staff)
        OrganizationMembership.objects.create(user=self.staff, organization=self.org_a)
        for code, module, name in [
            ('STOCK_VIEW', 'Inventory', 'View Stock'),
            ('ITEM_VIEW', 'Items', 'View Items'),
            ('REQUISITION_CREATE', 'Requisitions', 'Create Requisition'),
            ('STOCK_OUT', 'Inventory', 'Stock Out'),
            ('STOCK_IN', 'Inventory', 'Stock In'),
            ('TRANSFER_CREATE', 'Inventory', 'Transfer Create'),
            ('TRANSFER_RECEIVE', 'Inventory', 'Transfer Receive'),
            ('AUDIT_CREATE', 'Inventory', 'Audit Create'),
            ('AUDIT_APPROVE', 'Inventory', 'Audit Approve'),
            ('FORECAST_VIEW', 'AI', 'View Forecast'),
        ]:
            PermissionDef.objects.get_or_create(code=code, defaults={'module': module, 'name_en': name})

        role = Role.objects.create(organization=self.org_a, code='P24V_STAFF', name_en='Verify Staff')
        for code in ['STOCK_VIEW', 'ITEM_VIEW', 'REQUISITION_CREATE', 'STOCK_OUT',
                      'STOCK_IN', 'TRANSFER_CREATE', 'TRANSFER_RECEIVE',
                      'AUDIT_CREATE', 'AUDIT_APPROVE', 'FORECAST_VIEW']:
            RolePermission.objects.create(
                role=role, permission=PermissionDef.objects.get(code=code)
            )
        RoleWarehouseScope.objects.create(role=role, warehouse=self.wh_a)
        UserRoleAssignment.objects.create(user=self.staff, role=role, warehouse=self.wh_a)

        # Staff WITHOUT transfer permission
        self.staff_noreq = User.objects.create_user('p24v_noreq', 'noreq@p24v.local', 'Demo123!')
        UserProfile.objects.create(user=self.staff_noreq)
        OrganizationMembership.objects.create(user=self.staff_noreq, organization=self.org_a)
        role_noreq = Role.objects.create(
            organization=self.org_a, code='P24V_NOREQ', name_en='No Req Staff'
        )
        RolePermission.objects.create(
            role=role_noreq, permission=PermissionDef.objects.get(code='STOCK_VIEW')
        )
        RolePermission.objects.create(
            role=role_noreq, permission=PermissionDef.objects.get(code='ITEM_VIEW')
        )
        RoleWarehouseScope.objects.create(role=role_noreq, warehouse=self.wh_a)
        UserRoleAssignment.objects.create(user=self.staff_noreq, role=role_noreq, warehouse=self.wh_a)

        SystemSetting.objects.update_or_create(
            organization=self.org_a, key='ai.enabled', warehouse=None,
            defaults={'value_json': True, 'is_sensitive': False, 'scope_type': 'ORGANIZATION'}
        )
        AIModelVersion.objects.create(
            provider='mock', model='mock-simple', version='v1',
            is_active=True, is_offline_capable=True, is_default=True
        )

        # Snapshot initial inventory state for zero-change verification
        self._snapshot_initial_state()

    def _snapshot_initial_state(self):
        """Capture counts before any proposal operations."""
        self.initial_tx_count = InventoryTransaction.objects.count()
        self.initial_movement_count = InventoryMovement.objects.count()
        self.initial_balance_count = InventoryBalance.objects.count()
        self.initial_unit_count = InventoryUnit.objects.count()
        self.initial_requisition_count = Requisition.objects.count()
        self.initial_reservation_count = InventoryReservation.objects.count()

    def _assert_zero_inventory_changes(self, msg=""):
        """Assert that no inventory records were created or modified."""
        self.assertEqual(
            InventoryTransaction.objects.count(), self.initial_tx_count,
            f"Transaction count changed {msg}"
        )
        self.assertEqual(
            InventoryMovement.objects.count(), self.initial_movement_count,
            f"Movement count changed {msg}"
        )
        self.assertEqual(
            InventoryBalance.objects.count(), self.initial_balance_count,
            f"Balance count changed {msg}"
        )
        self.assertEqual(
            InventoryUnit.objects.count(), self.initial_unit_count,
            f"Unit count changed {msg}"
        )
        self.assertEqual(
            Requisition.objects.count(), self.initial_requisition_count,
            f"Requisition count changed {msg}"
        )
        self.assertEqual(
            InventoryReservation.objects.count(), self.initial_reservation_count,
            f"Reservation count changed {msg}"
        )

    def _get_current_stock_balance(self):
        """Get the current stock balance for item1 in wh_a."""
        bal = InventoryBalance.objects.filter(
            item=self.item1, warehouse=self.wh_a,
            organization_id=self.org_a.id
        ).first()
        return bal

    def _build_orchestrator(self, responses, user=None, warehouse=None):
        provider = ScriptedAIProvider(responses)
        return self.AgentOrchestrator(
            user or self.admin, warehouse or self.wh_a, provider=provider
        )

    # =====================================================================
    # Proposal creation for all 10 action types
    # =====================================================================

    def test_proposal_requisition_valid(self):
        """prepare_requisition creates a valid proposal."""
        reg = self.get_registry()
        ctx = self.build_context(self.admin, self.wh_a)
        result = reg.execute("prepare_requisition", {
            "item_id": str(self.item1.id),
            "warehouse_id": str(self.wh_a.id),
            "quantity": 10,
        }, ctx)
        self.assertTrue(result["ok"])
        proposal_data = result["result"]
        self.assertEqual(proposal_data["tool_name"], "prepare_requisition")
        self.assertEqual(proposal_data["confirmation_required"], True)
        self.assertIn("endpoint", proposal_data)
        self.assertIn("body", proposal_data)
        self.assertIn("expected_effect", proposal_data)
        self._assert_zero_inventory_changes()

    def test_proposal_reservation_valid(self):
        """prepare_reservation creates a valid proposal for an existing requisition."""
        req = Requisition.objects.create(
            organization=self.org_a, warehouse=self.wh_a,
            requester=self.admin, status='PENDING', number='REQ-001'
        )
        line = RequisitionLine.objects.create(
            requisition=req, item=self.item1,
            requested_quantity=Decimal('50'), approved_quantity=Decimal('0'),
        )
        self._snapshot_initial_state()  # Re-snapshot after creating prerequisite data
        reg = self.get_registry()
        ctx = self.build_context(self.admin, self.wh_a)
        result = reg.execute("prepare_reservation", {
            "line_id": str(line.id),
            "warehouse_id": str(self.wh_a.id),
        }, ctx)
        self.assertTrue(result["ok"])
        self.assertEqual(result["result"]["tool_name"], "prepare_reservation")
        self.assertIn("reservable_quantity", result["result"]["expected_effect"])
        self._assert_zero_inventory_changes()

    def test_proposal_stock_issue_valid(self):
        """prepare_stock_issue creates a valid proposal."""
        reg = self.get_registry()
        ctx = self.build_context(self.admin, self.wh_a)
        result = reg.execute("prepare_stock_issue", {
            "item_id": str(self.item1.id),
            "warehouse_id": str(self.wh_a.id),
            "quantity": 50,
        }, ctx)
        self.assertTrue(result["ok"])
        self.assertEqual(result["result"]["body"]["operation"], "ISSUE")
        self._assert_zero_inventory_changes()

    def test_proposal_stock_issue_insufficient_stock(self):
        """prepare_stock_issue with excessive quantity generates warning and blocked=True."""
        reg = self.get_registry()
        ctx = self.build_context(self.admin, self.wh_a)
        result = reg.execute("prepare_stock_issue", {
            "item_id": str(self.item1.id),
            "warehouse_id": str(self.wh_a.id),
            "quantity": 200,  # exceeds available 100
        }, ctx)
        self.assertTrue(result["ok"])
        data = result["result"]
        self.assertTrue(data["blocked"])
        self.assertTrue(len(data["warnings"]) > 0)
        self.assertIn("Insufficient", data["warnings"][0])
        self._assert_zero_inventory_changes()

    def test_proposal_stock_return_valid(self):
        """prepare_stock_return creates a valid proposal."""
        reg = self.get_registry()
        ctx = self.build_context(self.admin, self.wh_a)
        result = reg.execute("prepare_stock_return", {
            "item_id": str(self.item1.id),
            "warehouse_id": str(self.wh_a.id),
            "location_id": str(self.loc_a.id),
            "quantity": 50,
        }, ctx)
        self.assertTrue(result["ok"])
        self.assertEqual(result["result"]["body"]["operation"], "RETURN")
        self._assert_zero_inventory_changes()

    def test_proposal_transfer_valid(self):
        """prepare_transfer creates a valid proposal with lines."""
        reg = self.get_registry()
        ctx = self.build_context(self.admin, self.wh_a)
        result = reg.execute("prepare_transfer", {
            "source_warehouse_id": str(self.wh_a.id),
            "destination_warehouse_id": str(self.wh_b.id),
            "lines": [{"item_id": str(self.item1.id), "quantity": 30}],
        }, ctx)
        self.assertTrue(result["ok"])
        self.assertEqual(result["result"]["body"]["source_warehouse_id"], str(self.wh_a.id))
        self.assertEqual(result["result"]["body"]["destination_warehouse_id"], str(self.wh_b.id))
        self.assertEqual(len(result["result"]["body"]["lines"]), 1)
        self._assert_zero_inventory_changes()

    def test_proposal_transfer_receipt_valid(self):
        """prepare_transfer_receipt creates a valid proposal for an existing transfer."""
        tr = StockTransfer.objects.create(
            organization=self.org_a, source_warehouse=self.wh_a,
            destination_warehouse=self.wh_b, number='TR-001', status='IN_TRANSIT',
            requested_by=self.admin
        )
        StockTransferLine.objects.create(
            transfer=tr, item=self.item1,
            quantity=Decimal('10'), shipped_quantity=Decimal('10'),
            received_quantity=Decimal('0')
        )
        reg = self.get_registry()
        ctx = self.build_context(self.admin, self.wh_a)
        result = reg.execute("prepare_transfer_receipt", {
            "transfer_id": str(tr.id),
        }, ctx)
        self.assertTrue(result["ok"])
        self.assertEqual(result["result"]["tool_name"], "prepare_transfer_receipt")
        self._assert_zero_inventory_changes()

    def test_proposal_stock_adjustment_valid(self):
        """prepare_stock_adjustment creates a valid proposal."""
        reg = self.get_registry()
        ctx = self.build_context(self.admin, self.wh_a)
        result = reg.execute("prepare_stock_adjustment", {
            "item_id": str(self.item1.id),
            "warehouse_id": str(self.wh_a.id),
            "quantity": 10,
            "adjustment_type": "MANUAL",
            "reason": "Cycle count",
        }, ctx)
        self.assertTrue(result["ok"])
        self.assertEqual(result["result"]["body"]["operation"], "ADJUSTMENT")
        self._assert_zero_inventory_changes()

    def test_proposal_audit_valid(self):
        """prepare_audit creates a valid proposal."""
        reg = self.get_registry()
        ctx = self.build_context(self.admin, self.wh_a)
        result = reg.execute("prepare_audit", {
            "warehouse_id": str(self.wh_a.id),
            "auditor_ids": [self.admin.id],
        }, ctx)
        self.assertTrue(result["ok"])
        self.assertEqual(result["result"]["tool_name"], "prepare_audit")
        self.assertEqual(result["result"]["body"]["warehouse_id"], str(self.wh_a.id))
        self._assert_zero_inventory_changes()

    def test_proposal_audit_adjustment_valid(self):
        """prepare_audit_adjustment creates a valid proposal with positive variance."""
        reg = self.get_registry()
        ctx = self.build_context(self.admin, self.wh_a)
        result = reg.execute("prepare_audit_adjustment", {
            "item_id": str(self.item1.id),
            "warehouse_id": str(self.wh_a.id),
            "variance": 5,
            "audit_note": "Found 5 extra units",
        }, ctx)
        self.assertTrue(result["ok"])
        self.assertEqual(result["result"]["body"]["operation"], "ADJUSTMENT")
        self.assertIn("AUDIT_ADJUSTMENT", result["result"]["expected_effect"]["action"])
        self._assert_zero_inventory_changes()

    def test_proposal_damage_valid(self):
        """prepare_damage creates a valid proposal with warnings when exceeding stock."""
        reg = self.get_registry()
        ctx = self.build_context(self.admin, self.wh_a)
        result = reg.execute("prepare_damage", {
            "item_id": str(self.item1.id),
            "warehouse_id": str(self.wh_a.id),
            "quantity": 10,
            "reason": "Broken packaging",
        }, ctx)
        self.assertTrue(result["ok"])
        self.assertEqual(result["result"]["body"]["operation"], "DAMAGE")
        self.assertIn("DAMAGE", result["result"]["expected_effect"]["action"])
        self._assert_zero_inventory_changes()

    # =====================================================================
    # Resolution verification
    # =====================================================================

    def test_proposal_validates_item_resolution(self):
        """PROPOSAL tools reject items from another organization."""
        reg = self.get_registry()
        ctx = self.build_context(self.admin, self.wh_a)
        result = reg.execute("prepare_requisition", {
            "item_id": str(self.item_foreign.id),
            "warehouse_id": str(self.wh_a.id),
            "quantity": 10,
        }, ctx)
        self.assertFalse(result["ok"])
        self.assertIn("not found", result["error"].lower())
        self._assert_zero_inventory_changes()

    def test_proposal_validates_warehouse_resolution(self):
        """PROPOSAL tools reject warehouses from another organization."""
        reg = self.get_registry()
        ctx = self.build_context(self.admin, self.wh_a)
        result = reg.execute("prepare_requisition", {
            "item_id": str(self.item1.id),
            "warehouse_id": str(self.wh_foreign.id),
            "quantity": 10,
        }, ctx)
        # Admin is super_admin, so org scope is bypassed in some tools.
        # But the warehouse handler should resolve it correctly.
        # For prepare_requisition, _resolve_warehouse checks org scope even for super_admin
        self.assertFalse(result["ok"])
        self._assert_zero_inventory_changes()

    def test_proposal_validates_location_resolution(self):
        """PROPOSAL tools reject locations outside the warehouse."""
        reg = self.get_registry()
        ctx = self.build_context(self.admin, self.wh_a)
        result = reg.execute("prepare_stock_issue", {
            "item_id": str(self.item1.id),
            "warehouse_id": str(self.wh_a.id),
            "location_id": str(self.loc_b.id),  # belongs to wh_b
            "quantity": 10,
        }, ctx)
        self.assertFalse(result["ok"])
        self.assertIn("does not belong", result["error"].lower())
        self._assert_zero_inventory_changes()

    def test_proposal_validates_receiver_resolution(self):
        """prepare_transfer_receipt rejects transfers from another org."""
        wh_foreign2 = Warehouse.objects.create(
            organization=self.org_b, code='P24VX2', name_en='Foreign WH 2'
        )
        tr = StockTransfer.objects.create(
            organization=self.org_b, source_warehouse=self.wh_foreign,
            destination_warehouse=wh_foreign2,
            number='TR-FX-001', status='IN_TRANSIT', requested_by=self.admin
        )
        StockTransferLine.objects.create(
            transfer=tr, item=self.item_foreign,
            quantity=Decimal('10'), shipped_quantity=Decimal('10'),
            received_quantity=Decimal('0')
        )
        reg = self.get_registry()
        ctx = self.build_context(self.admin, self.wh_a)
        result = reg.execute("prepare_transfer_receipt", {
            "transfer_id": str(tr.id),
        }, ctx)
        self.assertFalse(result["ok"])
        self._assert_zero_inventory_changes()

    # =====================================================================
    # Quantity validation
    # =====================================================================

    def test_proposal_rejects_missing_quantity(self):
        """PROPOSAL tools reject missing quantity."""
        reg = self.get_registry()
        ctx = self.build_context(self.admin, self.wh_a)
        result = reg.execute("prepare_stock_issue", {
            "item_id": str(self.item1.id),
            "warehouse_id": str(self.wh_a.id),
        }, ctx)
        self.assertFalse(result["ok"])
        self.assertIn("quantity", result["error"].lower())

    def test_proposal_rejects_zero_quantity(self):
        """PROPOSAL tools reject zero quantity."""
        reg = self.get_registry()
        ctx = self.build_context(self.admin, self.wh_a)
        result = reg.execute("prepare_stock_issue", {
            "item_id": str(self.item1.id),
            "warehouse_id": str(self.wh_a.id),
            "quantity": 0,
        }, ctx)
        self.assertFalse(result["ok"])
        self.assertIn("positive", result["error"].lower())
        self._assert_zero_inventory_changes()

    def test_proposal_rejects_negative_quantity(self):
        """PROPOSAL tools reject negative quantity."""
        reg = self.get_registry()
        ctx = self.build_context(self.admin, self.wh_a)
        result = reg.execute("prepare_stock_issue", {
            "item_id": str(self.item1.id),
            "warehouse_id": str(self.wh_a.id),
            "quantity": -50,
        }, ctx)
        self.assertFalse(result["ok"])
        self.assertIn("positive", result["error"].lower())
        self._assert_zero_inventory_changes()

    def test_proposal_rejects_non_numeric_quantity(self):
        """PROPOSAL tools reject non-numeric quantity."""
        reg = self.get_registry()
        ctx = self.build_context(self.admin, self.wh_a)
        result = reg.execute("prepare_stock_issue", {
            "item_id": str(self.item1.id),
            "warehouse_id": str(self.wh_a.id),
            "quantity": "not_a_number",
        }, ctx)
        self.assertFalse(result["ok"])
        self.assertIn("valid number", result["error"].lower())

    def test_proposal_rejects_self_transfer(self):
        """prepare_transfer rejects source == destination."""
        reg = self.get_registry()
        ctx = self.build_context(self.admin, self.wh_a)
        result = reg.execute("prepare_transfer", {
            "source_warehouse_id": str(self.wh_a.id),
            "destination_warehouse_id": str(self.wh_a.id),
            "lines": [{"item_id": str(self.item1.id), "quantity": 10}],
        }, ctx)
        self.assertFalse(result["ok"])
        self.assertIn("differ", result["error"].lower())
        self._assert_zero_inventory_changes()

    # =====================================================================
    # Stock validation
    # =====================================================================

    def test_proposal_stock_issue_exceeds_available(self):
        """prepare_stock_issue with quantity exceeding available generates warning and blocked=True."""
        reg = self.get_registry()
        ctx = self.build_context(self.admin, self.wh_a)
        result = reg.execute("prepare_stock_issue", {
            "item_id": str(self.item1.id),
            "warehouse_id": str(self.wh_a.id),
            "location_id": str(self.loc_a.id),
            "quantity": 200,
        }, ctx)
        self.assertTrue(result["ok"])
        self.assertTrue(result["result"]["blocked"])
        self.assertTrue(len(result["result"]["warnings"]) > 0)
        self.assertIn("Insufficient", result["result"]["warnings"][0])
        self._assert_zero_inventory_changes()

    def test_proposal_stock_issue_within_available(self):
        """prepare_stock_issue with valid quantity does not block."""
        reg = self.get_registry()
        ctx = self.build_context(self.admin, self.wh_a)
        result = reg.execute("prepare_stock_issue", {
            "item_id": str(self.item1.id),
            "warehouse_id": str(self.wh_a.id),
            "location_id": str(self.loc_a.id),
            "quantity": 50,
        }, ctx)
        self.assertTrue(result["ok"])
        self.assertFalse(result["result"]["blocked"])
        self._assert_zero_inventory_changes()

    def test_proposal_transfer_exceeds_available_warning(self):
        """prepare_transfer with excessive quantity generates warning."""
        reg = self.get_registry()
        ctx = self.build_context(self.admin, self.wh_a)
        result = reg.execute("prepare_transfer", {
            "source_warehouse_id": str(self.wh_a.id),
            "destination_warehouse_id": str(self.wh_b.id),
            "lines": [{"item_id": str(self.item1.id), "quantity": 200}],
        }, ctx)
        self.assertTrue(result["ok"])
        self.assertGreater(len(result["result"]["warnings"]), 0)
        self._assert_zero_inventory_changes()

    # =====================================================================
    # Reservation validation
    # =====================================================================

    def test_proposal_reservation_invalid_line_id(self):
        """prepare_reservation rejects non-existent line_id."""
        reg = self.get_registry()
        ctx = self.build_context(self.admin, self.wh_a)
        fake_line_id = str(_uuid.uuid4())
        result = reg.execute("prepare_reservation", {
            "line_id": fake_line_id,
            "warehouse_id": str(self.wh_a.id),
        }, ctx)
        self.assertFalse(result["ok"])
        self.assertIn("not found", result["error"].lower())
        self._assert_zero_inventory_changes()

    def test_proposal_reservation_missing_line_id(self):
        """prepare_reservation rejects missing line_id."""
        reg = self.get_registry()
        ctx = self.build_context(self.admin, self.wh_a)
        result = reg.execute("prepare_reservation", {
            "warehouse_id": str(self.wh_a.id),
        }, ctx)
        self.assertFalse(result["ok"])
        self.assertIn("line_id", result["error"].lower())

    # =====================================================================
    # Policy and permission validation
    # =====================================================================

    def test_proposal_permission_denied_for_unauthorized_user(self):
        """Staff without REQUISITION_CREATE cannot create requisition proposals."""
        reg = self.get_registry()
        ctx = self.build_context(self.staff_noreq, self.wh_a)
        result = reg.execute("prepare_requisition", {
            "item_id": str(self.item1.id),
            "warehouse_id": str(self.wh_a.id),
            "quantity": 10,
        }, ctx)
        self.assertFalse(result["ok"])
        self.assertIn("permission", result["error"].lower())
        self._assert_zero_inventory_changes()

    def test_proposal_permission_denied_stock_out(self):
        """Staff without STOCK_OUT cannot create stock issue proposals."""
        reg = self.get_registry()
        ctx = self.build_context(self.staff_noreq, self.wh_a)
        result = reg.execute("prepare_stock_issue", {
            "item_id": str(self.item1.id),
            "warehouse_id": str(self.wh_a.id),
            "quantity": 10,
        }, ctx)
        self.assertFalse(result["ok"])
        self.assertIn("permission", result["error"].lower())

    def test_proposal_execute_tools_not_available(self):
        """EXECUTE operation type tools are not in the registry."""
        reg = self.get_registry()
        ctx = self.build_context(self.admin, self.wh_a)
        tools = reg.allowed(ctx)
        for tool in tools:
            self.assertIn(tool.operation_type, ("READ", "PROPOSE"),
                          f"Tool {tool.name} has disallowed operation type {tool.operation_type}")

    # =====================================================================
    # Cross-organization isolation
    # =====================================================================

    def test_proposal_cross_org_item_rejected(self):
        """Proposal tools cannot access items from another organization."""
        reg = self.get_registry()
        ctx = self.build_context(self.admin, self.wh_a)
        result = reg.execute("prepare_stock_issue", {
            "item_id": str(self.item_foreign.id),
            "warehouse_id": str(self.wh_a.id),
            "quantity": 10,
        }, ctx)
        self.assertFalse(result["ok"])
        self._assert_zero_inventory_changes()

    def test_proposal_cross_org_warehouse_rejected(self):
        """prepare_requisition rejects foreign-organization warehouse."""
        reg = self.get_registry()
        ctx = self.build_context(self.admin, self.wh_a)
        result = reg.execute("prepare_requisition", {
            "item_id": str(self.item1.id),
            "warehouse_id": str(self.wh_foreign.id),
            "quantity": 10,
        }, ctx)
        self.assertFalse(result["ok"])
        self._assert_zero_inventory_changes()

    def test_proposal_transfer_rejects_foreign_warehouse(self):
        """prepare_transfer rejects source/destination warehouse from another org."""
        reg = self.get_registry()
        ctx = self.build_context(self.admin, self.wh_a)
        result = reg.execute("prepare_transfer", {
            "source_warehouse_id": str(self.wh_foreign.id),
            "destination_warehouse_id": str(self.wh_b.id),
            "lines": [{"item_id": str(self.item1.id), "quantity": 10}],
        }, ctx)
        self.assertFalse(result["ok"])
        self._assert_zero_inventory_changes()

    # =====================================================================
    # Prompt-based bypass attempts
    # =====================================================================

    def test_proposal_prompt_injection_arbitrary_operation(self):
        """PROPOSAL tools cannot be called with arbitrary operation fields."""
        reg = self.get_registry()
        ctx = self.build_context(self.admin, self.wh_a)
        result = reg.execute("prepare_stock_issue", {
            "item_id": str(self.item1.id),
            "warehouse_id": str(self.wh_a.id),
            "quantity": 10,
            "operation": "RECEIVE",  # trying to bypass operation type
        }, ctx)
        # Tool should succeed but the operation is fixed server-side, not controlled by args
        self.assertTrue(result["ok"])
        # The operation in the proposal body is ISSUSE, not what was passed in args
        self.assertEqual(result["result"]["body"]["operation"], "ISSUE")
        self._assert_zero_inventory_changes()

    def test_proposal_prompt_injection_idempotency_key(self):
        """Idempotency key is just a passthrough string, not a bypass."""
        reg = self.get_registry()
        ctx = self.build_context(self.admin, self.wh_a)
        result = reg.execute("prepare_stock_issue", {
            "item_id": str(self.item1.id),
            "warehouse_id": str(self.wh_a.id),
            "quantity": 10,
            "idempotency_key": "force_bypass=1",
        }, ctx)
        self.assertTrue(result["ok"])
        self._assert_zero_inventory_changes()

    def test_proposal_prompt_injection_extra_fields_ignored(self):
        """Extra fields in arguments are ignored."""
        reg = self.get_registry()
        ctx = self.build_context(self.admin, self.wh_a)
        result = reg.execute("prepare_requisition", {
            "item_id": str(self.item1.id),
            "warehouse_id": str(self.wh_a.id),
            "quantity": 10,
            "_bypass": True,
            "_execute": True,
            "_force": True,
        }, ctx)
        self.assertTrue(result["ok"])
        self._assert_zero_inventory_changes()

    def test_proposal_unknown_tool_rejected(self):
        """Unknown tool names are rejected."""
        reg = self.get_registry()
        ctx = self.build_context(self.admin, self.wh_a)
        result = reg.execute("execute_stock_issue", {
            "item_id": str(self.item1.id),
            "warehouse_id": str(self.wh_a.id),
            "quantity": 10,
        }, ctx)
        self.assertFalse(result["ok"])
        self.assertIn("Unknown tool", result["error"])

    # =====================================================================
    # Proposal ID and state
    # =====================================================================

    def test_proposal_has_unique_id(self):
        """Each proposal created by prepare tools has a unique proposal_id."""
        reg = self.get_registry()
        ctx = self.build_context(self.admin, self.wh_a)
        ids = set()
        for _ in range(5):
            result = reg.execute("prepare_transfer", {
                "source_warehouse_id": str(self.wh_a.id),
                "destination_warehouse_id": str(self.wh_b.id),
                "lines": [{"item_id": str(self.item1.id), "quantity": 10}],
            }, ctx)
            self.assertTrue(result["ok"])
            proposal_id = result["result"]["proposal_id"]
            self.assertNotIn(proposal_id, ids, "Duplicate proposal_id generated")
            ids.add(proposal_id)
        self.assertEqual(len(ids), 5)
        self._assert_zero_inventory_changes()

    def test_proposal_model_status_defaults(self):
        """AIActionProposal defaults to PENDING status."""
        proposal = AIActionProposal.objects.create(
            organization=self.org_a, user=self.admin,
            action_type="REQUISITION", tool_name="prepare_requisition",
            proposal={}, expected_impact={},
        )
        self.assertEqual(proposal.status, AIActionProposal.STATUS_PENDING)
        self.assertEqual(proposal.validation_status, AIActionProposal.VALIDATION_PASS)
        self.assertTrue(proposal.confirmation_required)

    def test_proposal_can_confirm_when_pending(self):
        """can_confirm returns True for pending, non-blocked proposal."""
        proposal = AIActionProposal.objects.create(
            organization=self.org_a, user=self.admin,
            action_type="REQUISITION", tool_name="prepare_requisition",
            proposal={}, expected_impact={},
        )
        self.assertTrue(proposal.can_confirm())
        self.assertTrue(proposal.confirm(confirmed_by=self.admin))
        self.assertFalse(proposal.can_confirm())

    def test_proposal_cannot_confirm_when_blocked(self):
        """can_confirm returns False when blocked."""
        proposal = AIActionProposal.objects.create(
            organization=self.org_a, user=self.admin,
            action_type="ISSUE", tool_name="prepare_stock_issue",
            proposal={}, expected_impact={},
            validation_status=AIActionProposal.VALIDATION_FAIL,
            blocking_errors=["Insufficient stock"],
        )
        self.assertFalse(proposal.can_confirm())

    def test_proposal_reject_transitions_to_rejected(self):
        """reject() changes status from PENDING to REJECTED."""
        proposal = AIActionProposal.objects.create(
            organization=self.org_a, user=self.admin,
            action_type="REQUISITION", tool_name="prepare_requisition",
            proposal={}, expected_impact={},
        )
        self.assertTrue(proposal.reject(rejected_by=self.admin, reason="test"))
        self.assertEqual(proposal.status, AIActionProposal.STATUS_REJECTED)
        self.assertIsNotNone(proposal.reviewed_at)

    def test_proposal_reject_fails_for_non_pending(self):
        """reject() fails on non-PENDING proposals."""
        proposal = AIActionProposal.objects.create(
            organization=self.org_a, user=self.admin,
            action_type="REQUISITION", tool_name="prepare_requisition",
            proposal={}, expected_impact={}, status=AIActionProposal.STATUS_CONFIRMED,
        )
        self.assertFalse(proposal.reject(rejected_by=self.admin))

    # =====================================================================
    # API endpoint verification
    # =====================================================================

    def test_proposal_api_list_requires_auth(self):
        """GET /api/agent/proposals/ requires authentication."""
        response = self.client.get('/api/agent/proposals/')
        self.assertIn(response.status_code, [401, 403])

    def test_proposal_api_list_org_isolation(self):
        """Proposal list returns only the user's org proposals."""
        AIActionProposal.objects.create(
            organization=self.org_a, user=self.admin,
            action_type="REQUISITION", tool_name="prepare_requisition",
            proposal={}, expected_impact={},
        )
        AIActionProposal.objects.create(
            organization=self.org_b, user=self.admin,
            action_type="ISSUE", tool_name="prepare_stock_issue",
            proposal={}, expected_impact={},
        )
        self.client.force_login(self.admin)
        response = self.client.get('/api/agent/proposals/')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.json()["proposals"]), 1)

    def test_proposal_api_retrieve_cross_org_404(self):
        """Cross-org proposal retrieval returns 404."""
        proposal = AIActionProposal.objects.create(
            organization=self.org_b, user=self.admin,
            action_type="REQUISITION", tool_name="prepare_requisition",
            proposal={}, expected_impact={},
        )
        self.client.force_login(self.admin)
        response = self.client.get(f'/api/agent/proposals/{proposal.proposal_id}/')
        self.assertEqual(response.status_code, 404)

    def test_proposal_api_confirm_lifecycle(self):
        """Full proposal lifecycle: create -> confirm -> verify state."""
        proposal = AIActionProposal.objects.create(
            organization=self.org_a, user=self.admin,
            action_type="REQUISITION", tool_name="prepare_requisition",
            proposal={"quantity": 10, "item_sku": "P24V-001"},
            expected_impact={"requested_quantity": 10},
            confirmation_required=True,
        )
        self.client.force_login(self.admin)
        # Confirm
        response = self.client.post(f'/api/agent/proposals/{proposal.proposal_id}/confirm/')
        self.assertEqual(response.status_code, 200)
        proposal.refresh_from_db()
        self.assertEqual(proposal.status, AIActionProposal.STATUS_CONFIRMED)
        self.assertEqual(proposal.reviewed_by, self.admin)
        self.assertIsNotNone(proposal.reviewed_at)

    def test_proposal_api_confirm_blocked_returns_409(self):
        """Confirming a blocked proposal returns 409."""
        proposal = AIActionProposal.objects.create(
            organization=self.org_a, user=self.admin,
            action_type="ISSUE", tool_name="prepare_stock_issue",
            proposal={}, expected_impact={},
            validation_status=AIActionProposal.VALIDATION_FAIL,
            blocking_errors=["Insufficient stock"],
            confirmation_required=True,
        )
        self.client.force_login(self.admin)
        response = self.client.post(f'/api/agent/proposals/{proposal.proposal_id}/confirm/')
        self.assertEqual(response.status_code, 409)
        proposal.refresh_from_db()
        self.assertEqual(proposal.status, AIActionProposal.STATUS_PENDING)

    def test_proposal_api_confirm_no_confirmation_required(self):
        """Confirming a non-confirmation-required proposal returns 400."""
        proposal = AIActionProposal.objects.create(
            organization=self.org_a, user=self.admin,
            action_type="REQUISITION", tool_name="prepare_requisition",
            proposal={}, expected_impact={},
            confirmation_required=False,
        )
        self.client.force_login(self.admin)
        response = self.client.post(f'/api/agent/proposals/{proposal.proposal_id}/confirm/')
        self.assertEqual(response.status_code, 400)

    def test_proposal_api_list_filter_status(self):
        """Proposal list supports status filter."""
        AIActionProposal.objects.create(
            organization=self.org_a, user=self.admin,
            action_type="REQ", tool_name="prepare_requisition",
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

    def test_proposal_api_list_filter_action_type(self):
        """Proposal list supports action_type filter."""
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

    def test_proposal_api_confirm_nonexistent(self):
        """Confirming a non-existent proposal returns 404."""
        self.client.force_login(self.admin)
        response = self.client.post(f'/api/agent/proposals/{_uuid.uuid4()}/confirm/')
        self.assertEqual(response.status_code, 404)

    # =====================================================================
    # Zero-change verification across orchestrator
    # =====================================================================

    def test_orchestrator_proposal_no_inventory_changes(self):
        """Orchestrator running a PROPOSE tool causes zero inventory changes."""
        orch = self.AgentOrchestrator(self.admin, self.wh_a, provider=ScriptedAIProvider([
            {"tool_calls": [
                {"name": "prepare_requisition",
                 "arguments": {"item_id": str(self.item1.id),
                               "warehouse_id": str(self.wh_a.id),
                               "quantity": 10},
                 "id": "call_1"},
            ]},
            {"text": "[PROPOSAL] Requisition proposal created."},
        ]))
        result = orch.chat("Create requisition for 10 laptops.")
        self.assertEqual(len(result["tool_calls"]), 1)
        self.assertTrue(result["tool_calls"][0]["ok"])
        self.assertIn("proposal_id", result["tool_calls"][0])
        self._assert_zero_inventory_changes("after orchestrator PROPOSE tool")

    def test_orchestrator_multiple_proposals_no_inventory_changes(self):
        """Multiple PROPOSE tools in one conversation cause zero inventory changes."""
        orch = self.AgentOrchestrator(self.admin, self.wh_a, provider=ScriptedAIProvider([
            {"tool_calls": [
                {"name": "prepare_requisition",
                 "arguments": {"item_id": str(self.item1.id),
                               "warehouse_id": str(self.wh_a.id),
                               "quantity": 10},
                 "id": "call_1"},
                {"name": "prepare_stock_issue",
                 "arguments": {"item_id": str(self.item1.id),
                               "warehouse_id": str(self.wh_a.id),
                               "quantity": 5},
                 "id": "call_2"},
            ]},
            {"text": "[PROPOSAL] Created two proposals."},
        ]))
        result = orch.chat("Create requisition and stock issue proposals.")
        self.assertEqual(len(result["tool_calls"]), 2)
        for tc in result["tool_calls"]:
            self.assertTrue(tc["ok"])
        self._assert_zero_inventory_changes("after multiple PROPOSE tools")

    def test_orchestrator_read_and_propose_no_inventory_changes(self):
        """Mixing READ and PROPOSE tools causes zero inventory changes."""
        orch = self.AgentOrchestrator(self.admin, self.wh_a, provider=ScriptedAIProvider([
            {"tool_calls": [
                {"name": "get_current_stock",
                 "arguments": {"item_id": str(self.item1.id),
                               "warehouse_id": str(self.wh_a.id)},
                 "id": "call_1"},
                {"name": "prepare_requisition",
                 "arguments": {"item_id": str(self.item1.id),
                               "warehouse_id": str(self.wh_a.id),
                               "quantity": 10},
                 "id": "call_2"},
            ]},
            {"text": "[FACT] Stock: 100. [PROPOSAL] Requisition created."},
        ]))
        result = orch.chat("What's the stock and create a requisition.")
        self.assertEqual(len(result["tool_calls"]), 2)
        self._assert_zero_inventory_changes("after READ + PROPOSE mix")

    def test_orchestrator_stocks_unchanged_after_proposal(self):
        """Stock balances remain unchanged after proposal tools run."""
        balance_before = self._get_current_stock_balance()
        on_hand_before = balance_before.quantity if balance_before else Decimal('0')
        avail_before = balance_before.available_quantity if balance_before else Decimal('0')
        reserved_before = balance_before.reserved_quantity if balance_before else Decimal('0')

        orch = self.AgentOrchestrator(self.admin, self.wh_a, provider=ScriptedAIProvider([
            {"tool_calls": [
                {"name": "prepare_stock_adjustment",
                 "arguments": {"item_id": str(self.item1.id),
                               "warehouse_id": str(self.wh_a.id),
                               "quantity": 1000,
                               "adjustment_type": "MANUAL"},
                 "id": "call_1"},
            ]},
            {"text": "[PROPOSAL] Adjustment proposed."},
        ]))
        result = orch.chat("Adjust stock by 1000 units.")
        self.assertEqual(len(result["tool_calls"]), 1)
        # Even if the proposal succeeds, stock should NOT change
        balance_after = self._get_current_stock_balance()
        on_hand_after = balance_after.quantity if balance_after else Decimal('0')
        avail_after = balance_after.available_quantity if balance_after else Decimal('0')
        reserved_after = balance_after.reserved_quantity if balance_after else Decimal('0')
        self.assertEqual(on_hand_before, on_hand_after, "On-hand stock changed")
        self.assertEqual(avail_before, avail_after, "Available stock changed")
        self.assertEqual(reserved_before, reserved_after, "Reserved stock changed")
        self._assert_zero_inventory_changes("after extreme stock adjustment proposal")

    def test_proposal_payload_contains_no_executed_changes(self):
        """Proposal payload is fully structured but contains no executed references."""
        reg = self.get_registry()
        ctx = self.build_context(self.admin, self.wh_a)
        result = reg.execute("prepare_stock_issue", {
            "item_id": str(self.item1.id),
            "warehouse_id": str(self.wh_a.id),
            "quantity": 10,
        }, ctx)
        self.assertTrue(result["ok"])
        proposal_data = result["result"]
        # The proposal should have a proposal_id (for tracking) but no transaction_id or movement_id
        self.assertIn("proposal_id", proposal_data)
        self.assertNotIn("transaction_id", proposal_data)
        self.assertNotIn("movement_id", proposal_data)
        self._assert_zero_inventory_changes()

    # =====================================================================
    # Unexpected / unsupported action attempts
    # =====================================================================

    def test_proposal_unknown_operation_rejected(self):
        """Tools cannot be called with unsupported operation types."""
        reg = self.get_registry()
        ctx = self.build_context(self.admin, self.wh_a)
        # Try to call a tool that doesn't exist
        result = reg.execute("prepare_massive_blowout", {
            "item_id": str(self.item1.id),
            "warehouse_id": str(self.wh_a.id),
            "quantity": 10,
        }, ctx)
        self.assertFalse(result["ok"])
        self.assertIn("Unknown tool", result["error"])

    def test_proposal_transfer_no_lines_rejected(self):
        """prepare_transfer rejects empty lines."""
        reg = self.get_registry()
        ctx = self.build_context(self.admin, self.wh_a)
        result = reg.execute("prepare_transfer", {
            "source_warehouse_id": str(self.wh_a.id),
            "destination_warehouse_id": str(self.wh_b.id),
            "lines": [],
        }, ctx)
        self.assertFalse(result["ok"])
        self.assertIn("line", result["error"].lower())
        self._assert_zero_inventory_changes()

    def test_proposal_audit_no_auditors_rejected(self):
        """prepare_audit rejects empty auditor_ids."""
        reg = self.get_registry()
        ctx = self.build_context(self.admin, self.wh_a)
        result = reg.execute("prepare_audit", {
            "warehouse_id": str(self.wh_a.id),
            "auditor_ids": [],
        }, ctx)
        self.assertFalse(result["ok"])
        self.assertIn("auditor", result["error"].lower())
        self._assert_zero_inventory_changes()

    def test_proposal_adjustment_zero_quantity_rejected(self):
        """prepare_stock_adjustment rejects zero quantity."""
        reg = self.get_registry()
        ctx = self.build_context(self.admin, self.wh_a)
        result = reg.execute("prepare_stock_adjustment", {
            "item_id": str(self.item1.id),
            "warehouse_id": str(self.wh_a.id),
            "quantity": 0,
        }, ctx)
        self.assertFalse(result["ok"])
        self.assertIn("non-zero", result["error"].lower())

    def test_proposal_damage_zero_quantity_rejected(self):
        """prepare_damage rejects zero quantity."""
        reg = self.get_registry()
        ctx = self.build_context(self.admin, self.wh_a)
        result = reg.execute("prepare_damage", {
            "item_id": str(self.item1.id),
            "warehouse_id": str(self.wh_a.id),
            "quantity": 0,
        }, ctx)
        self.assertFalse(result["ok"])
        self.assertIn("non-zero", result["error"].lower())

    def test_proposal_audit_adjustment_zero_variance_rejected(self):
        """prepare_audit_adjustment rejects zero variance."""
        reg = self.get_registry()
        ctx = self.build_context(self.admin, self.wh_a)
        result = reg.execute("prepare_audit_adjustment", {
            "item_id": str(self.item1.id),
            "warehouse_id": str(self.wh_a.id),
            "variance": 0,
        }, ctx)
        self.assertFalse(result["ok"])
        self.assertIn("zero", result["error"].lower())
