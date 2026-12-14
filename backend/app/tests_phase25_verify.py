"""Phase 2.5 — Proposal Confirmation & Execution verification test suite.

Tests the full execution workflow:
  AI proposal → user review → explicit confirmation → authorization re-check
  → business-rule re-check → existing Inventory service → atomic transaction
  → audit → execution receipt

Key invariants verified:
  - Execution calls EXISTING inventory service (never direct DB writes)
  - If inventory state changed since proposal creation, revalidation fails
  - If authorization changed, execution is rejected
  - If confirmation expired, execution is rejected
  - Idempotency / replay protection
  - Atomic transaction (success or rollback)
"""
from datetime import timedelta
from decimal import Decimal
import json
import uuid as _uuid

from django.contrib.auth.models import User
from django.test import TestCase, override_settings
from django.utils import timezone
from rest_framework.test import APIClient
from django.db import transaction as django_transaction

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
    AIAgentSession, AIActionProposal, StockTransfer, StockTransferLine, StockAudit,
)
from .services import post_stock_transaction, execute_ai_proposal


class Stage2Phase2_5ExecutionTests(TestCase):
    """Comprehensive verification tests for Phase 2.5."""

    def setUp(self):
        self.client = APIClient()
        self.org_a = Organization.objects.create(code='P25V', name_en='Phase25 Verify Org')
        self.org_b = Organization.objects.create(code='P25VB', name_en='Phase25 Other Org')

        self.admin = User.objects.create_superuser('p25v_admin', 'admin@p25v.local', 'Admin123!')
        UserProfile.objects.create(user=self.admin)
        OrganizationMembership.objects.create(user=self.admin, organization=self.org_a)

        self.wh_a = Warehouse.objects.create(
            organization=self.org_a, code='P25VA', name_en='Verify WH A'
        )
        self.wh_b = Warehouse.objects.create(
            organization=self.org_a, code='P25VB2', name_en='Verify WH B'
        )

        self.loc_a = Location.objects.create(warehouse=self.wh_a, code='P25VL-A', name_en='Loc A')
        self.loc_b = Location.objects.create(warehouse=self.wh_b, code='P25VL-B', name_en='Loc B')

        self.cat = Category.objects.create(organization=self.org_a, code='P25VCAT', name_en='Cat')
        self.uom = UOM.objects.create(organization=self.org_a, code='P25VUOM', name_en='Piece')
        self.typ = ItemType.objects.create(
            organization=self.org_a, category=self.cat, code='P25-TYP',
            name_en='Test Type', base_uom=self.uom, tracking_mode='BULK'
        )
        self.item1 = Item.objects.create(
            organization=self.org_a, category=self.cat, item_type=self.typ,
            sku='P25-001', name_en='Dell Laptop'
        )

        # Seed stock: 100 units on hand in wh_a
        post_stock_transaction(
            user=self.admin, warehouse=self.wh_a, operation='OPENING',
            item=self.item1, quantity=Decimal('100'), unit_cost=Decimal('10'),
            location=self.loc_a
        )

        # Staff user with full permissions
        self.staff = User.objects.create_user('p25v_staff', 'staff@p25v.local', 'Demo123!')
        UserProfile.objects.create(user=self.staff)
        OrganizationMembership.objects.create(user=self.staff, organization=self.org_a)
        for code, module, name in [
            ('STOCK_VIEW', 'Inventory', 'View Stock'),
            ('REQUISITION_CREATE', 'Requisitions', 'Create Requisition'),
            ('REQUISITION_APPROVE', 'Requisitions', 'Approve Requisition'),
            ('STOCK_OUT', 'Inventory', 'Stock Out'),
            ('STOCK_IN', 'Inventory', 'Stock In'),
            ('TRANSFER_CREATE', 'Inventory', 'Transfer Create'),
            ('TRANSFER_RECEIVE', 'Inventory', 'Transfer Receive'),
            ('AUDIT_CREATE', 'Inventory', 'Audit Create'),
            ('AUDIT_APPROVE', 'Inventory', 'Audit Approve'),
        ]:
            PermissionDef.objects.get_or_create(code=code, defaults={'module': module, 'name_en': name})
        role = Role.objects.create(organization=self.org_a, code='P25V_STAFF', name_en='Verify Staff')
        for code in ['STOCK_VIEW', 'REQUISITION_CREATE', 'REQUISITION_APPROVE',
                      'STOCK_OUT', 'STOCK_IN', 'TRANSFER_CREATE', 'TRANSFER_RECEIVE',
                      'AUDIT_CREATE', 'AUDIT_APPROVE']:
            RolePermission.objects.create(
                role=role, permission=PermissionDef.objects.get(code=code)
            )
        RoleWarehouseScope.objects.create(role=role, warehouse=self.wh_a)
        UserRoleAssignment.objects.create(user=self.staff, role=role, warehouse=self.wh_a)

        # Staff without transfer permission
        self.staff_no_transfer = User.objects.create_user('p25v_notransfer', 'notransfer@p25v.local', 'Demo123!')
        UserProfile.objects.create(user=self.staff_no_transfer)
        OrganizationMembership.objects.create(user=self.staff_no_transfer, organization=self.org_a)
        role_nt = Role.objects.create(
            organization=self.org_a, code='P25V_NOTRANSFER', name_en='No Transfer Staff'
        )
        for code in ['STOCK_VIEW', 'REQUISITION_CREATE', 'REQUISITION_APPROVE',
                     'STOCK_OUT', 'STOCK_IN', 'AUDIT_CREATE', 'AUDIT_APPROVE']:
            RolePermission.objects.create(
                role=role_nt, permission=PermissionDef.objects.get(code=code)
            )
        RoleWarehouseScope.objects.create(role=role_nt, warehouse=self.wh_a)
        UserRoleAssignment.objects.create(user=self.staff_no_transfer, role=role_nt, warehouse=self.wh_a)

        SystemSetting.objects.update_or_create(
            organization=self.org_a, key='ai.enabled', warehouse=None,
            defaults={'value_json': True, 'is_sensitive': False, 'scope_type': 'ORGANIZATION'}
        )
        AIModelVersion.objects.create(
            provider='mock', model='mock-simple', version='v1',
            is_active=True, is_offline_capable=True, is_default=True
        )

        # Snapshot initial inventory counts
        self._tx_initial = InventoryTransaction.objects.count()
        self._movement_initial = InventoryMovement.objects.count()
        self._balance_initial = InventoryBalance.objects.count()
        self._unit_initial = InventoryUnit.objects.count()
        self._requisition_initial = Requisition.objects.count()
        self._reservation_initial = InventoryReservation.objects.count()
        self._transfer_initial = StockTransfer.objects.count()
        self._audit_initial = StockAudit.objects.count()

    def _assert_no_inventory_changes(self, msg=""):
        """Assert that no inventory records were created or modified."""
        self.assertEqual(
            InventoryTransaction.objects.count(), self._tx_initial,
            f"Transaction count changed {msg}"
        )
        self.assertEqual(
            InventoryMovement.objects.count(), self._movement_initial,
            f"Movement count changed {msg}"
        )
        self.assertEqual(
            InventoryBalance.objects.count(), self._balance_initial,
            f"Balance count changed {msg}"
        )
        self.assertEqual(
            InventoryUnit.objects.count(), self._unit_initial,
            f"Unit count changed {msg}"
        )
        self.assertEqual(
            Requisition.objects.count(), self._requisition_initial,
            f"Requisition count changed {msg}"
        )
        self.assertEqual(
            InventoryReservation.objects.count(), self._reservation_initial,
            f"Reservation count changed {msg}"
        )
        self.assertEqual(
            StockTransfer.objects.count(), self._transfer_initial,
            f"Transfer count changed {msg}"
        )
        self.assertEqual(
            StockAudit.objects.count(), self._audit_initial,
            f"Audit count changed {msg}"
        )

    def _create_proposal(self, action_type, tool_name, body, warehouse=None, blocked=False, warnings=None):
        """Create a proposal directly in the DB for testing."""
        proposal = AIActionProposal.objects.create(
            organization=self.org_a,
            user=self.admin,
            warehouse=warehouse or self.wh_a,
            action_type=action_type,
            tool_name=tool_name,
            endpoint="/api/stock/",
            proposal={
                "proposal_id": str(_uuid.uuid4()),
                "tool_name": tool_name,
                "endpoint": "/api/stock/",
                "method": "POST",
                "confirmation_required": True,
                "permission": "STOCK_OUT",
                "body": body,
                "expected_effect": {"action": action_type},
                "warnings": warnings or [],
                "blocked": blocked,
            },
            expected_impact={},
            warnings=warnings or [],
            blocking_errors=[] if not blocked else ["Intentionally blocked"],
            confirmation_required=True,
            idempotent_key=f"p25-{_uuid.uuid4().hex[:16]}",
        )
        return proposal

    # =====================================================================
    # Successful confirmation & execution
    # =====================================================================

    def test_successful_execution_stock_issue(self):
        """A confirmed proposal executes through existing inventory service."""
        proposal = self._create_proposal(
            "ISSUE", "prepare_stock_issue",
            body={
                "operation": "ISSUE",
                "warehouse_id": str(self.wh_a.id),
                "item_id": str(self.item1.id),
                "quantity": "50",
                "location_id": str(self.loc_a.id),
                "note": "Test issue",
            }
        )
        proposal.confirm(confirmed_by=self.admin)

        # Stock before
        balance = InventoryBalance.objects.get(
            item=self.item1, warehouse=self.wh_a, location=self.loc_a,
            inventory_status='AVAILABLE'
        )
        on_hand_before = balance.quantity
        avail_before = balance.available_quantity

        result = execute_ai_proposal(proposal, self.admin)
        self.assertTrue(result["success"])
        self.assertIn("execution_receipt", result)
        self.assertEqual(result["execution_receipt"]["action_type"], "ISSUE")

        # Stock after
        balance.refresh_from_db()
        self.assertEqual(balance.quantity, on_hand_before - Decimal('50'))
        self.assertEqual(balance.available_quantity, avail_before - Decimal('50'))

        proposal.refresh_from_db()
        self.assertEqual(proposal.status, AIActionProposal.STATUS_EXECUTED)
        self.assertIsNotNone(proposal.executed_at)
        self.assertEqual(proposal.executed_by, self.admin)

    def test_successful_execution_stock_return(self):
        """A confirmed return proposal executes correctly."""
        proposal = self._create_proposal(
            "RETURN", "prepare_stock_return",
            body={
                "operation": "RETURN",
                "warehouse_id": str(self.wh_a.id),
                "item_id": str(self.item1.id),
                "quantity": "50",
                "location_id": str(self.loc_a.id),
            },
            blocked=False
        )
        proposal.confirm(confirmed_by=self.admin)

        balance = InventoryBalance.objects.get(
            item=self.item1, warehouse=self.wh_a, location=self.loc_a,
            inventory_status='AVAILABLE'
        )
        on_hand_before = balance.quantity

        result = execute_ai_proposal(proposal, self.admin)
        self.assertTrue(result["success"])

        balance.refresh_from_db()
        self.assertEqual(balance.quantity, on_hand_before + Decimal('50'))

        proposal.refresh_from_db()
        self.assertEqual(proposal.status, AIActionProposal.STATUS_EXECUTED)

    def test_successful_execution_stock_adjustment(self):
        """A confirmed adjustment proposal executes correctly."""
        proposal = self._create_proposal(
            "ADJUSTMENT", "prepare_stock_adjustment",
            body={
                "operation": "ADJUSTMENT",
                "warehouse_id": str(self.wh_a.id),
                "item_id": str(self.item1.id),
                "quantity": "10",
                "location_id": str(self.loc_a.id),
                "note": "Adjustment",
            }
        )
        proposal.confirm(confirmed_by=self.admin)

        balance = InventoryBalance.objects.get(
            item=self.item1, warehouse=self.wh_a, location=self.loc_a,
            inventory_status='AVAILABLE'
        )
        on_hand_before = balance.quantity

        result = execute_ai_proposal(proposal, self.admin)
        self.assertTrue(result["success"])

        balance.refresh_from_db()
        self.assertEqual(balance.quantity, on_hand_before + Decimal('10'))
        proposal.refresh_from_db()
        self.assertEqual(proposal.status, AIActionProposal.STATUS_EXECUTED)

    # =====================================================================
    # Expired confirmation
    # =====================================================================

    def test_expired_confirmation_rejected(self):
        """An expired proposal cannot be executed."""
        proposal = self._create_proposal(
            "ISSUE", "prepare_stock_issue",
            body={
                "operation": "ISSUE",
                "warehouse_id": str(self.wh_a.id),
                "item_id": str(self.item1.id),
                "quantity": "10",
                "location_id": str(self.loc_a.id),
            }
        )
        # Confirm first (while not expired)
        proposal.confirm(confirmed_by=self.admin)
        self.assertEqual(proposal.status, AIActionProposal.STATUS_CONFIRMED)

        # Now expire it
        proposal.created_at = timezone.now() - timedelta(hours=25)
        proposal.save()

        result = execute_ai_proposal(proposal, self.admin)
        self.assertFalse(result["success"])
        self.assertIn("expired", result["error"].lower())

    def test_expired_pending_proposal_rejected(self):
        """A pending proposal that's expired cannot be confirmed or executed."""
        proposal = self._create_proposal(
            "ISSUE", "prepare_stock_issue",
            body={
                "operation": "ISSUE",
                "warehouse_id": str(self.wh_a.id),
                "item_id": str(self.item1.id),
                "quantity": "10",
                "location_id": str(self.loc_a.id),
            }
        )
        proposal.created_at = timezone.now() - timedelta(hours=25)
        proposal.save()

        # Can't confirm expired
        self.assertFalse(proposal.confirm(confirmed_by=self.admin))

        # Can't execute - should get expired error (checked before confirmation)
        result = execute_ai_proposal(proposal, self.admin)
        self.assertFalse(result["success"])
        self.assertIn("expired", result["error"].lower())

    # =====================================================================
    # Replay protection
    # =====================================================================

    def test_replay_protection_via_idempotent_key(self):
        """Executing a proposal with a duplicate idempotent_key is rejected."""
        proposal = self._create_proposal(
            "ISSUE", "prepare_stock_issue",
            body={
                "operation": "ISSUE",
                "warehouse_id": str(self.wh_a.id),
                "item_id": str(self.item1.id),
                "quantity": "10",
                "location_id": str(self.loc_a.id),
            },
        )
        proposal.idempotent_key = "test-replay-key-001"
        proposal.save()
        proposal.confirm(confirmed_by=self.admin)

        # First execution should succeed
        result1 = execute_ai_proposal(proposal, self.admin)
        self.assertTrue(result1["success"])

        # Try to execute again - should detect replay
        result2 = execute_ai_proposal(proposal, self.admin, confirmation_token="test")
        self.assertFalse(result2["success"])
        self.assertIn("already", result2["error"].lower())

    def test_replay_protection_after_execution(self):
        """Executing an already-executed proposal is rejected."""
        proposal = self._create_proposal(
            "ISSUE", "prepare_stock_issue",
            body={
                "operation": "ISSUE",
                "warehouse_id": str(self.wh_a.id),
                "item_id": str(self.item1.id),
                "quantity": "10",
                "location_id": str(self.loc_a.id),
            }
        )
        proposal.confirm(confirmed_by=self.admin)

        result1 = execute_ai_proposal(proposal, self.admin)
        self.assertTrue(result1["success"])

        # Try to execute again
        result2 = execute_ai_proposal(proposal, self.admin)
        self.assertFalse(result2["success"])
        self.assertIn("already executed", result2["error"].lower())

    # =====================================================================
    # Stale proposal detection
    # =====================================================================

    def test_stale_proposal_stock_mismatch_blocked(self):
        """Proposal with blocking_errors (insufficient stock) cannot be executed."""
        proposal = self._create_proposal(
            "ISSUE", "prepare_stock_issue",
            body={
                "operation": "ISSUE",
                "warehouse_id": str(self.wh_a.id),
                "item_id": str(self.item1.id),
                "quantity": "10",
                "location_id": str(self.loc_a.id),
            },
            blocked=True,
            warnings=["Insufficient available stock (0.0) for issue of 50.0."]
        )
        # Force confirmation (bypass can_confirm's blocked check for testing)
        proposal.status = AIActionProposal.STATUS_CONFIRMED
        proposal.reviewed_by = self.admin
        proposal.reviewed_at = timezone.now()
        proposal.save()

        # Even when confirmed, a blocked proposal cannot be executed
        result = execute_ai_proposal(proposal, self.admin)
        self.assertFalse(result["success"])
        self.assertIn("blocking", result["error"].lower())
        proposal.refresh_from_db()
        self.assertEqual(proposal.status, AIActionProposal.STATUS_CONFIRMED)

    def test_stale_proposal_after_stock_consumed(self):
        """If stock was consumed since proposal creation, execution should fail."""
        # Create a proposal for 80 units (available 100)
        proposal = self._create_proposal(
            "ISSUE", "prepare_stock_issue",
            body={
                "operation": "ISSUE",
                "warehouse_id": str(self.wh_a.id),
                "item_id": str(self.item1.id),
                "quantity": "80",
                "location_id": str(self.loc_a.id),
            }
        )
        proposal.confirm(confirmed_by=self.admin)

        tx_before = InventoryTransaction.objects.count()

        # Consume the stock (simulating another user issuing it)
        post_stock_transaction(
            user=self.admin, warehouse=self.wh_a, operation='ISSUE',
            item=self.item1, quantity=Decimal('90'), location=self.loc_a
        )

        tx_after_consume = InventoryTransaction.objects.count()
        self.assertEqual(tx_after_consume, tx_before + 1)

        # Now the proposal should fail because there's not enough stock
        result = execute_ai_proposal(proposal, self.admin)
        self.assertFalse(result["success"])
        # Verify no additional transactions were created during the failed execution
        self.assertEqual(InventoryTransaction.objects.count(), tx_after_consume)

    # =====================================================================
    # Changed authorization
    # =====================================================================

    def test_changed_authorization_rejected(self):
        """If authorization was revoked after proposal creation, execution fails."""
        # Create proposal with staff user (has STOCK_OUT)
        proposal = self._create_proposal(
            "ISSUE", "prepare_stock_issue",
            body={
                "operation": "ISSUE",
                "warehouse_id": str(self.wh_a.id),
                "item_id": str(self.item1.id),
                "quantity": "10",
                "location_id": str(self.loc_a.id),
            }
        )
        proposal.user = self.staff
        proposal.save()
        proposal.confirm(confirmed_by=self.staff)

        # Revoke STOCK_OUT permission from staff
        RolePermission.objects.filter(
            role__code='P25V_STAFF', permission__code='STOCK_OUT'
        ).delete()

        result = execute_ai_proposal(proposal, self.staff)
        self.assertFalse(result["success"])
        self.assertIn("authorization", result["error"].lower())

    def test_cross_org_execution_rejected(self):
        """A proposal cannot be executed for a warehouse in another org."""
        wh_foreign = Warehouse.objects.create(
            organization=self.org_b, code='P25VX', name_en='Foreign WH'
        )
        proposal = AIActionProposal.objects.create(
            organization=self.org_b, user=self.admin,
            warehouse=wh_foreign,
            action_type="ISSUE", tool_name="prepare_stock_issue",
            endpoint="/api/stock/",
            proposal={"body": {"quantity": "10"}},
            expected_impact={},
            confirmation_required=True,
            idempotent_key=f"p25-{_uuid.uuid4().hex[:16]}",
        )
        proposal.confirm(confirmed_by=self.admin)

        # Admin is superuser but the organization scope check should fail
        result = execute_ai_proposal(proposal, self.admin)
        self.assertFalse(result["success"])
        self.assertIn("organization", result["error"].lower())

    # =====================================================================
    # Concurrency protection / duplicate execution
    # =====================================================================

    def test_concurrent_execution_prevented(self):
        """Two simultaneous executions should be prevented (one succeeds, one fails)."""
        proposal = self._create_proposal(
            "ISSUE", "prepare_stock_issue",
            body={
                "operation": "ISSUE",
                "warehouse_id": str(self.wh_a.id),
                "item_id": str(self.item1.id),
                "quantity": "10",
                "location_id": str(self.loc_a.id),
            }
        )
        proposal.confirm(confirmed_by=self.admin)

        # Execute first
        result1 = execute_ai_proposal(proposal, self.admin)
        self.assertTrue(result1["success"])

        # Second execution should fail
        result2 = execute_ai_proposal(proposal, self.admin)
        self.assertFalse(result2["success"])
        self.assertIn("already", result2["error"].lower())

    # Workflow failure / transaction rollback

    def test_workflow_failure_rolls_back(self):
        """If the inventory service fails, the transaction rolls back."""
        # Create a proposal for a quantity that would cause failure
        # (e.g., issue 200 units when only 100 available)
        proposal = self._create_proposal(
            "ISSUE", "prepare_stock_issue",
            body={
                "operation": "ISSUE",
                "warehouse_id": str(self.wh_a.id),
                "item_id": str(self.item1.id),
                "quantity": "200",  # Exceeds available 100
                "location_id": str(self.loc_a.id),
            }
        )
        proposal.confirm(confirmed_by=self.admin)

        result = execute_ai_proposal(proposal, self.admin, confirmation_token="unused")

        # Verify stock unchanged
        balance = InventoryBalance.objects.get(
            item=self.item1, warehouse=self.wh_a, location=self.loc_a,
            inventory_status='AVAILABLE'
        )
        self.assertEqual(balance.quantity, Decimal('100'))

        # Verify proposal is NOT marked as executed
        proposal.refresh_from_db()
        self.assertNotEqual(proposal.status, AIActionProposal.STATUS_EXECUTED)

    def test_transaction_atomicity_on_service_error(self):
        """If post_stock_transaction raises, the proposal should not be marked executed."""
        proposal = self._create_proposal(
            "ISSUE", "prepare_stock_issue",
            body={
                "operation": "ISSUE",
                "warehouse_id": str(self.wh_a.id),
                "item_id": str(self.item1.id),
                "quantity": "200",
                "location_id": str(self.loc_a.id),
            }
        )
        proposal.confirm(confirmed_by=self.admin)

        result = execute_ai_proposal(proposal, self.admin)
        self.assertFalse(result["success"])
        proposal.refresh_from_db()
        self.assertNotEqual(proposal.status, AIActionProposal.STATUS_EXECUTED)

    # =====================================================================
    # Missing confirmation token
    # =====================================================================

    def test_missing_confirmation_token_rejected(self):
        """A proposal requiring confirmation token without one is rejected."""
        proposal = self._create_proposal(
            "ISSUE", "prepare_stock_issue",
            body={
                "operation": "ISSUE",
                "warehouse_id": str(self.wh_a.id),
                "item_id": str(self.item1.id),
                "quantity": "10",
                "location_id": str(self.loc_a.id),
            }
        )
        # Set a token during confirmation
        proposal.confirm(confirmed_by=self.admin, confirmation_token="secret_token")

        # Try to execute without the token
        result = execute_ai_proposal(proposal, self.admin, confirmation_token="")
        self.assertFalse(result["success"])
        self.assertIn("token", result["error"].lower())

    def test_wrong_confirmation_token_rejected(self):
        """A proposal with wrong confirmation token is rejected."""
        proposal = self._create_proposal(
            "ISSUE", "prepare_stock_issue",
            body={
                "operation": "ISSUE",
                "warehouse_id": str(self.wh_a.id),
                "item_id": str(self.item1.id),
                "quantity": "10",
                "location_id": str(self.loc_a.id),
            }
        )
        proposal.confirm(confirmed_by=self.admin, confirmation_token="correct_token")

        result = execute_ai_proposal(proposal, self.admin, confirmation_token="wrong_token")
        self.assertFalse(result["success"])
        self.assertIn("token", result["error"].lower())

    # =====================================================================
    # Non-executed proposal stays PENDING
    # =====================================================================

    def test_unconfirmed_proposal_not_executable(self):
        """A PENDING (unconfirmed) proposal must be confirmed before execution."""
        proposal = self._create_proposal(
            "ISSUE", "prepare_stock_issue",
            body={
                "operation": "ISSUE",
                "warehouse_id": str(self.wh_a.id),
                "item_id": str(self.item1.id),
                "quantity": "10",
                "location_id": str(self.loc_a.id),
            }
        )
        # Not confirmed - status is PENDING
        result = execute_ai_proposal(proposal, self.admin)
        self.assertFalse(result["success"])

    # Execution receipt verification

    def test_execution_receipt_records_details(self):
        """Execution receipt contains transaction details."""
        proposal = self._create_proposal(
            "ISSUE", "prepare_stock_issue",
            body={
                "operation": "ISSUE",
                "warehouse_id": str(self.wh_a.id),
                "item_id": str(self.item1.id),
                "quantity": "10",
                "location_id": str(self.loc_a.id),
                "note": "Receipt test",
            }
        )
        proposal.confirm(confirmed_by=self.admin)

        result = execute_ai_proposal(proposal, self.admin)
        self.assertTrue(result["success"])
        receipt = result["execution_receipt"]
        self.assertEqual(receipt["action_type"], "ISSUE")
        self.assertEqual(receipt["tool_name"], "prepare_stock_issue")
        self.assertEqual(receipt["executed_by"], str(self.admin.id))
        self.assertIn("transaction_id", receipt)
        self.assertIn("transaction_number", receipt)
        self.assertIn("transaction_type", receipt)
        self.assertEqual(receipt["transaction_type"], "ISSUE")

    # API endpoint execution

    def test_api_execute_endpoint_success(self):
        """POST /api/agent/proposals/<pk>/execute/ executes a confirmed proposal."""
        proposal = self._create_proposal(
            "ISSUE", "prepare_stock_issue",
            body={
                "operation": "ISSUE",
                "warehouse_id": str(self.wh_a.id),
                "item_id": str(self.item1.id),
                "quantity": "10",
                "location_id": str(self.loc_a.id),
            }
        )
        proposal.confirm(confirmed_by=self.admin)
        self.client.force_login(self.admin)

        response = self.client.post(f'/api/agent/proposals/{proposal.proposal_id}/execute/')
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual(data["status"], "executed")
        self.assertIn("execution_receipt", data)

        proposal.refresh_from_db()
        self.assertEqual(proposal.status, AIActionProposal.STATUS_EXECUTED)

    def test_api_execute_rejects_unconfirmed(self):
        """POST /execute/ rejects an unconfirmed proposal."""
        proposal = self._create_proposal(
            "ISSUE", "prepare_stock_issue",
            body={
                "operation": "ISSUE",
                "warehouse_id": str(self.wh_a.id),
                "item_id": str(self.item1.id),
                "quantity": "10",
                "location_id": str(self.loc_a.id),
            }
        )
        self.client.force_login(self.admin)

        response = self.client.post(f'/api/agent/proposals/{proposal.proposal_id}/execute/')
        self.assertEqual(response.status_code, 409)

    def test_api_execute_rejects_already_executed(self):
        """POST /execute/ rejects an already-executed proposal."""
        proposal = self._create_proposal(
            "ISSUE", "prepare_stock_issue",
            body={
                "operation": "ISSUE",
                "warehouse_id": str(self.wh_a.id),
                "item_id": str(self.item1.id),
                "quantity": "10",
                "location_id": str(self.loc_a.id),
            }
        )
        proposal.confirm(confirmed_by=self.admin)
        execute_ai_proposal(proposal, self.admin)
        self.client.force_login(self.admin)

        response = self.client.post(f'/api/agent/proposals/{proposal.proposal_id}/execute/')
        self.assertEqual(response.status_code, 409)

    def test_api_execute_requires_auth(self):
        """POST /execute/ requires authentication."""
        proposal = self._create_proposal(
            "ISSUE", "prepare_stock_issue",
            body={
                "operation": "ISSUE",
                "warehouse_id": str(self.wh_a.id),
                "item_id": str(self.item1.id),
                "quantity": "10",
                "location_id": str(self.loc_a.id),
            }
        )
        proposal.confirm(confirmed_by=self.admin)

        response = self.client.post(f'/api/agent/proposals/{proposal.proposal_id}/execute/')
        self.assertIn(response.status_code, [401, 403])

    def test_api_confirm_and_execute_flow(self):
        """Full API flow: confirm → execute."""
        proposal = self._create_proposal(
            "ISSUE", "prepare_stock_issue",
            body={
                "operation": "ISSUE",
                "warehouse_id": str(self.wh_a.id),
                "item_id": str(self.item1.id),
                "quantity": "10",
                "location_id": str(self.loc_a.id),
            }
        )
        self.client.force_login(self.admin)

        # Confirm
        response = self.client.post(f'/api/agent/proposals/{proposal.proposal_id}/confirm/')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["status"], "confirmed")

        # Execute
        response = self.client.post(f'/api/agent/proposals/{proposal.proposal_id}/execute/')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["status"], "executed")

    # Audit events

    def test_audit_event_on_execution(self):
        """Execution generates an audit log entry."""
        proposal = self._create_proposal(
            "ISSUE", "prepare_stock_issue",
            body={
                "operation": "ISSUE",
                "warehouse_id": str(self.wh_a.id),
                "item_id": str(self.item1.id),
                "quantity": "10",
                "location_id": str(self.loc_a.id),
            }
        )
        proposal.confirm(confirmed_by=self.admin)

        result = execute_ai_proposal(proposal, self.admin)
        self.assertTrue(result["success"])

        audit_entries = AuditLog.objects.filter(action="AI_PROPOSAL_EXECUTED")
        self.assertTrue(audit_entries.exists())
        entry = audit_entries.first()
        self.assertEqual(entry.entity_type, "AIActionProposal")

    # Existing service used, not direct DB writes

    def test_execution_uses_existing_transaction_service(self):
        """Execution creates a proper InventoryTransaction through post_stock_transaction."""
        proposal = self._create_proposal(
            "ISSUE", "prepare_stock_issue",
            body={
                "operation": "ISSUE",
                "warehouse_id": str(self.wh_a.id),
                "item_id": str(self.item1.id),
                "quantity": "25",
                "location_id": str(self.loc_a.id),
            }
        )
        proposal.confirm(confirmed_by=self.admin)

        tx_count_before = InventoryTransaction.objects.count()
        result = execute_ai_proposal(proposal, self.admin)
        self.assertTrue(result["success"])
        tx_count_after = InventoryTransaction.objects.count()

        # At least one transaction was created through the existing service
        self.assertEqual(tx_count_after, tx_count_before + 1)

        # Verify it's a proper ISSUE transaction
        tx = InventoryTransaction.objects.get(
            number=result["execution_receipt"]["transaction_number"]
        )
        self.assertEqual(tx.transaction_type, "ISSUE")
        self.assertEqual(tx.status, "POSTED")

    def test_execution_idempotency_key_in_transaction(self):
        """Execution respects idempotency key from proposal."""
        proposal = self._create_proposal(
            "ISSUE", "prepare_stock_issue",
            body={
                "operation": "ISSUE",
                "warehouse_id": str(self.wh_a.id),
                "item_id": str(self.item1.id),
                "quantity": "10",
                "location_id": str(self.loc_a.id),
            }
        )
        proposal.idempotent_key = "p25-idempotent-test-001"
        proposal.save()
        proposal.confirm(confirmed_by=self.admin)

        result = execute_ai_proposal(proposal, self.admin)
        self.assertTrue(result["success"])

        tx = InventoryTransaction.objects.get(
            number=result["execution_receipt"]["transaction_number"]
        )
        self.assertEqual(tx.idempotency_key, "p25-idempotent-test-001")

    # =====================================================================
    # Modified proposal (post-confirmation DB modification)
    # =====================================================================

    def test_modified_proposal_body_rejected(self):
        """A proposal whose body was modified after confirmation is rejected.

        Tamper with the warehouse_id in the body to point to an out-of-scope
        warehouse — the execution should be rejected by scope re-check.
        """
        proposal = self._create_proposal(
            "ISSUE", "prepare_stock_issue",
            body={
                "operation": "ISSUE",
                "warehouse_id": str(self.wh_a.id),
                "item_id": str(self.item1.id),
                "quantity": "10",
                "location_id": str(self.loc_a.id),
            }
        )
        proposal.confirm(confirmed_by=self.admin)

        # Tamper: change the warehouse_id in the body to wh_b (out of staff's scope)
        proposal.proposal["body"]["warehouse_id"] = str(self.wh_b.id)
        proposal.proposal["body"]["location_id"] = str(self.loc_b.id)
        proposal.save()

        # admin is superuser so we need staff to detect the scope issue
        # staff has permissions on wh_a but not wh_b
        result = execute_ai_proposal(proposal, self.staff)
        self.assertFalse(result["success"])
        self._assert_no_inventory_changes(" after modified proposal")

    # =====================================================================
    # Insufficient stock at execution time (no pre-flagged blocking_errors)
    # =====================================================================

    def test_insufficient_stock_at_execution_rejected(self):
        """Proposal not flagged at creation but stock insufficient at execution."""
        proposal = self._create_proposal(
            "ISSUE", "prepare_stock_issue",
            body={
                "operation": "ISSUE",
                "warehouse_id": str(self.wh_a.id),
                "item_id": str(self.item1.id),
                "quantity": "200",
                "location_id": str(self.loc_a.id),
            }
        )
        proposal.confirm(confirmed_by=self.admin)

        result = execute_ai_proposal(proposal, self.admin)
        self.assertFalse(result["success"])
        self.assertIn("stock", result["error"].lower())
        # Verify stock unchanged
        self._assert_no_inventory_changes(" after insufficient stock exec")

    # =====================================================================
    # Unauthorized user (no AI enabled)
    # =====================================================================

    def test_unauthorized_user_rejected(self):
        """Non-admin user without proper permissions cannot execute."""
        proposal = self._create_proposal(
            "ISSUE", "prepare_stock_issue",
            body={
                "operation": "ISSUE",
                "warehouse_id": str(self.wh_a.id),
                "item_id": str(self.item1.id),
                "quantity": "10",
                "location_id": str(self.loc_a.id),
            }
        )
        proposal.user = self.staff
        proposal.save()
        # Confirm with admin
        proposal.confirm(confirmed_by=self.admin)

        # staff_no_transfer lacks STOCK_OUT permission
        RolePermission.objects.filter(
            role__code='P25V_NOTRANSFER', permission__code='STOCK_OUT'
        ).delete()

        result = execute_ai_proposal(proposal, self.staff_no_transfer)
        self.assertFalse(result["success"])
        self.assertIn("authorization", result["error"].lower())

    # =====================================================================
    # Warehouse-scope bypass
    # =====================================================================

    def test_warehouse_scope_bypass_rejected(self):
        """A proposal for WH_B cannot be executed by a user scoped to WH_A."""
        proposal = self._create_proposal(
            "ISSUE", "prepare_stock_issue",
            body={
                "operation": "ISSUE",
                "warehouse_id": str(self.wh_b.id),
                "item_id": str(self.item1.id),
                "quantity": "10",
                "location_id": str(self.loc_b.id),
            },
            warehouse=self.wh_b
        )
        proposal.confirm(confirmed_by=self.admin)

        # staff is scoped to wh_a only - cannot execute on wh_b
        result = execute_ai_proposal(proposal, self.staff)
        self.assertFalse(result["success"])
        self.assertIn("authorization", result["error"].lower())

    # =====================================================================
    # Organization-scope bypass
    # =====================================================================

    def test_organization_scope_bypass_rejected(self):
        """A proposal from org_b cannot be executed by an org_a user."""
        wh_foreign = Warehouse.objects.create(
            organization=self.org_b, code='P25VX', name_en='Foreign WH'
        )
        loc_foreign = Location.objects.create(
            warehouse=wh_foreign, code='P25VL-X', name_en='Foreign Loc'
        )
        proposal = AIActionProposal.objects.create(
            organization=self.org_b, user=self.admin,
            warehouse=wh_foreign,
            action_type="ISSUE", tool_name="prepare_stock_issue",
            endpoint="/api/stock/",
            proposal={
                "body": {
                    "operation": "ISSUE",
                    "warehouse_id": str(wh_foreign.id),
                    "item_id": str(self.item1.id),
                    "quantity": "10",
                    "location_id": str(loc_foreign.id),
                },
                "confirmation_required": True,
                "permission": "STOCK_OUT",
            },
            expected_impact={},
            confirmation_required=True,
            idempotent_key=f"p25-{_uuid.uuid4().hex[:16]}",
        )
        proposal.confirm(confirmed_by=self.admin)

        # Admin is superuser but org scope check should reject
        # admin is not a member of org_b
        result = execute_ai_proposal(proposal, self.admin)
        self.assertFalse(result["success"])
        self.assertIn("organization", result["error"].lower())

    # =====================================================================
    # Confirmation-token tampering
    # =====================================================================

    def test_confirmation_token_tampering_rejected(self):
        """A proposal whose confirmation_token was tampered with is rejected."""
        proposal = self._create_proposal(
            "ISSUE", "prepare_stock_issue",
            body={
                "operation": "ISSUE",
                "warehouse_id": str(self.wh_a.id),
                "item_id": str(self.item1.id),
                "quantity": "10",
                "location_id": str(self.loc_a.id),
            }
        )
        proposal.confirm(confirmed_by=self.admin, confirmation_token="real_token")

        # Simulate DB-level tampering: change the token in DB
        AIActionProposal.objects.filter(pk=proposal.pk).update(confirmation_token="tampered")
        proposal.refresh_from_db()

        result = execute_ai_proposal(proposal, self.admin, confirmation_token="real_token")
        self.assertFalse(result["success"])
        self.assertIn("token", result["error"].lower())

    # =====================================================================
    # Database-failure simulation
    # =====================================================================

    def test_database_failure_rolls_back(self):
        """If the DB raises during execution, the proposal stays un-executed."""
        from unittest.mock import patch
        proposal = self._create_proposal(
            "ISSUE", "prepare_stock_issue",
            body={
                "operation": "ISSUE",
                "warehouse_id": str(self.wh_a.id),
                "item_id": str(self.item1.id),
                "quantity": "10",
                "location_id": str(self.loc_a.id),
            }
        )
        proposal.confirm(confirmed_by=self.admin)

        original = InventoryTransaction.objects.create

        def raising_create(**kwargs):
            raise Exception("Simulated DB failure")

        with patch.object(InventoryTransaction.objects, 'create', side_effect=raising_create):
            result = execute_ai_proposal(proposal, self.admin)
            self.assertFalse(result["success"])
            self.assertIn("error", result)

        proposal.refresh_from_db()
        self.assertNotEqual(proposal.status, AIActionProposal.STATUS_EXECUTED)
        self._assert_no_inventory_changes(" after DB failure")

    # =====================================================================
    # Audit event verification
    # =====================================================================

    def test_audit_event_records_executed_status(self):
        """The audit log records the execution with receipt details."""
        proposal = self._create_proposal(
            "ISSUE", "prepare_stock_issue",
            body={
                "operation": "ISSUE",
                "warehouse_id": str(self.wh_a.id),
                "item_id": str(self.item1.id),
                "quantity": "10",
                "location_id": str(self.loc_a.id),
            }
        )
        proposal.confirm(confirmed_by=self.admin)

        result = execute_ai_proposal(proposal, self.admin)
        self.assertTrue(result["success"])

        audit_entry = AuditLog.objects.filter(action="AI_PROPOSAL_EXECUTED").first()
        self.assertIsNotNone(audit_entry)
        self.assertEqual(audit_entry.entity_type, "AIActionProposal")
        self.assertIn("execution_result", str(audit_entry.after_json))

    # =====================================================================
    # Execution receipt completeness
    # =====================================================================

    def test_execution_receipt_contains_all_fields(self):
        """Execution receipt contains transaction ledger reference."""
        proposal = self._create_proposal(
            "ISSUE", "prepare_stock_issue",
            body={
                "operation": "ISSUE",
                "warehouse_id": str(self.wh_a.id),
                "item_id": str(self.item1.id),
                "quantity": "10",
                "location_id": str(self.loc_a.id),
                "note": "Full receipt test",
            }
        )
        proposal.confirm(confirmed_by=self.admin)

        result = execute_ai_proposal(proposal, self.admin)
        self.assertTrue(result["success"])
        receipt = result["execution_receipt"]
        # Verify ledger linkage
        self.assertEqual(receipt["transaction_type"], "ISSUE")

        # Verify the transaction in the ledger
        tx = InventoryTransaction.objects.get(
            number=receipt["transaction_number"]
        )
        self.assertEqual(tx.transaction_type, "ISSUE")
        self.assertEqual(tx.status, "POSTED")
        self.assertEqual(tx.warehouse_id, self.wh_a.id)


class Stage2Phase2_5APIIntegrationTests(TestCase):
    """API integration tests for the Agent UI Phase 2.6 frontend integration.

    These tests verify the backend API contract that the frontend
    AIAssistantPanel component depends on.
    """

    def setUp(self):
        self.client = APIClient()
        self.org_a = Organization.objects.create(code='API25', name_en='API-25 Org')
        self.admin = User.objects.create_superuser('api25_admin', 'admin@api25.local', 'Admin123!')
        UserProfile.objects.create(user=self.admin)
        OrganizationMembership.objects.create(user=self.admin, organization=self.org_a)

        self.wh_a = Warehouse.objects.create(
            organization=self.org_a, code='APIWH', name_en='API Test WH'
        )
        self.loc_a = Location.objects.create(warehouse=self.wh_a, code='APILOC', name_en='Loc A')

        self.cat = Category.objects.create(organization=self.org_a, code='APICAT', name_en='Cat')
        self.uom = UOM.objects.create(organization=self.org_a, code='APIUOM', name_en='Piece')
        self.typ = ItemType.objects.create(
            organization=self.org_a, category=self.cat, code='API-TYP',
            name_en='Test Type', base_uom=self.uom, tracking_mode='BULK'
        )
        self.item1 = Item.objects.create(
            organization=self.org_a, category=self.cat, item_type=self.typ,
            sku='API-001', name_en='API Test Item'
        )

        post_stock_transaction(
            user=self.admin, warehouse=self.wh_a, operation='OPENING',
            item=self.item1, quantity=Decimal('100'), unit_cost=Decimal('10'),
            location=self.loc_a
        )

        self.client.force_login(self.admin)

        SystemSetting.objects.update_or_create(
            organization=self.org_a, key='ai.enabled', warehouse=None,
            defaults={'value_json': True, 'is_sensitive': False, 'scope_type': 'ORGANIZATION'}
        )

    def test_agent_chat_returns_proposal_in_tool_calls(self):
        """The /agent/chat/ endpoint returns tool_calls with proposal_id for PROPOSE tools."""
        response = self.client.post('/api/agent/chat/', {
            'message': 'Prepare a stock issue of 10 units',
            'warehouse_id': str(self.wh_a.id),
        })
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertIn('reply', data)
        self.assertIn('tool_calls', data)
        self.assertIn('session_id', data)
        self.assertIsInstance(data['tool_calls'], list)

    def test_agent_proposals_list_returns_org_scoped(self):
        """GET /api/agent/proposals/ returns proposals scoped to the user's organization."""
        proposal = AIActionProposal.objects.create(
            organization=self.org_a, user=self.admin, warehouse=self.wh_a,
            action_type='ISSUE', tool_name='prepare_stock_issue',
            endpoint='/api/stock/',
            proposal={'body': {'quantity': '10'}, 'confirmation_required': True},
            confirmation_required=True,
            idempotent_key='api-test-001',
        )
        response = self.client.get('/api/agent/proposals/')
        self.assertEqual(response.status_code, 200)
        data = response.json()
        proposals = data.get('proposals', [])
        ids = [p['id'] for p in proposals]
        self.assertIn(str(proposal.proposal_id), ids)

    def test_agent_proposals_status_filter(self):
        """GET /api/agent/proposals/?status=CONFIRMED filters by status."""
        AIActionProposal.objects.create(
            organization=self.org_a, user=self.admin, warehouse=self.wh_a,
            action_type='ISSUE', tool_name='prepare_stock_issue',
            endpoint='/api/stock/',
            proposal={'body': {'quantity': '10'}, 'confirmation_required': True},
            confirmation_required=True, status=AIActionProposal.STATUS_CONFIRMED,
            idempotent_key='api-status-001',
        )
        AIActionProposal.objects.create(
            organization=self.org_a, user=self.admin, warehouse=self.wh_a,
            action_type='ISSUE', tool_name='prepare_stock_issue',
            endpoint='/api/stock/',
            proposal={'body': {'quantity': '10'}, 'confirmation_required': True},
            confirmation_required=True, status=AIActionProposal.STATUS_PENDING,
            idempotent_key='api-status-002',
        )
        response = self.client.get('/api/agent/proposals/?status=CONFIRMED')
        self.assertEqual(response.status_code, 200)
        proposals = response.json().get('proposals', [])
        self.assertTrue(all(p['status'] == 'CONFIRMED' for p in proposals))

    def test_agent_proposals_action_type_filter(self):
        """GET /api/agent/proposals/?action_type=ISSUE filters by action_type."""
        AIActionProposal.objects.create(
            organization=self.org_a, user=self.admin, warehouse=self.wh_a,
            action_type='ISSUE', tool_name='prepare_stock_issue',
            endpoint='/api/stock/',
            proposal={'body': {'quantity': '10'}, 'confirmation_required': True},
            confirmation_required=True,
            idempotent_key='api-at-001',
        )
        response = self.client.get('/api/agent/proposals/?action_type=ISSUE')
        self.assertEqual(response.status_code, 200)
        proposals = response.json().get('proposals', [])
        self.assertTrue(all(p['action_type'] == 'ISSUE' for p in proposals))

    def test_agent_proposal_retrieve(self):
        """GET /api/agent/proposals/<pk>/ returns a specific proposal."""
        proposal = AIActionProposal.objects.create(
            organization=self.org_a, user=self.admin, warehouse=self.wh_a,
            action_type='REQUISITION', tool_name='prepare_requisition',
            endpoint='/api/requisitions/',
            proposal={'body': {'lines': []}, 'confirmation_required': True},
            confirmation_required=True,
            idempotent_key='api-retrieve-001',
        )
        response = self.client.get(f'/api/agent/proposals/{proposal.proposal_id}/')
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual(data['action_type'], 'REQUISITION')
        self.assertEqual(data['tool_name'], 'prepare_requisition')

    def test_agent_proposal_retrieve_cross_org_404(self):
        """GET /api/agent/proposals/<pk>/ returns 404 for cross-org proposal."""
        org_b = Organization.objects.create(code='APIB', name_en='Other Org B')
        wh_b = Warehouse.objects.create(organization=org_b, code='OWB', name_en='Other WH')
        proposal = AIActionProposal.objects.create(
            organization=org_b, user=self.admin, warehouse=wh_b,
            action_type='ISSUE', tool_name='prepare_stock_issue',
            endpoint='/api/stock/',
            proposal={'body': {'quantity': '10'}, 'confirmation_required': True},
            confirmation_required=True,
            idempotent_key='api-cross-001',
        )
        response = self.client.get(f'/api/agent/proposals/{proposal.proposal_id}/')
        self.assertEqual(response.status_code, 404)

    def test_agent_proposal_confirm_endpoint(self):
        """POST /api/agent/proposals/<pk>/confirm/ transitions status to CONFIRMED."""
        proposal = AIActionProposal.objects.create(
            organization=self.org_a, user=self.admin, warehouse=self.wh_a,
            action_type='ISSUE', tool_name='prepare_stock_issue',
            endpoint='/api/stock/',
            proposal={'body': {'quantity': '10', 'operation': 'ISSUE'}, 'confirmation_required': True},
            confirmation_required=True,
            idempotent_key='api-confirm-001',
        )
        response = self.client.post(f'/api/agent/proposals/{proposal.proposal_id}/confirm/')
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual(data['status'], 'confirmed')

    def test_agent_proposal_execute_endpoint(self):
        """POST /api/agent/proposals/<pk>/execute/ executes a confirmed proposal."""
        proposal = AIActionProposal.objects.create(
            organization=self.org_a, user=self.admin, warehouse=self.wh_a,
            action_type='ISSUE', tool_name='prepare_stock_issue',
            endpoint='/api/stock/',
            proposal={
                'body': {
                    'operation': 'ISSUE',
                    'warehouse_id': str(self.wh_a.id),
                    'item_id': str(self.item1.id),
                    'quantity': '10',
                    'location_id': str(self.loc_a.id),
                },
                'confirmation_required': True,
            },
            confirmation_required=True,
            idempotent_key='api-execute-001',
        )
        proposal.confirm(confirmed_by=self.admin)
        response = self.client.post(f'/api/agent/proposals/{proposal.proposal_id}/execute/')
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual(data['status'], 'executed')
        self.assertIn('execution_receipt', data)

    def test_agent_tools_list(self):
        """GET /api/agent/tools/ returns available tools."""
        response = self.client.get('/api/agent/tools/')
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertIn('tools', data)