from django.contrib import admin
from .models import *

MODELS = [
    Organization, OrganizationBranding, OrganizationMembership, UserProfile,
    PermissionDef, Role, RolePermission, RoleWarehouseScope, UserRoleAssignment,
    Warehouse, Location, Category, Brand, Manufacturer, UOM, ItemType, Supplier, Item,
    UOMConversion, ItemCustomFieldDefinition, ItemCustomFieldValue, InventoryStatus,
    InventoryLot, InventoryUnit, InventoryIdentifier, InventoryTransaction, InventoryTransactionLine,
    InventoryMovement, InventoryBalance, Party, InventoryReservation, ItemWarehousePolicy,
    ReorderEvent, Requisition, RequisitionLine, ApprovalWorkflow, ApprovalWorkflowStep,
    ApprovalStepRole, ApprovalStepUser, ApprovalInstance, ApprovalAction, StockTransfer,
    StockTransferLine, InventoryInTransit, StockReturn, StockAudit, StockAuditAssignment,
    StockAuditLine, PutawayRule, PutawayDecision, Attachment, AuditLog, NotificationRule,
    NotificationRuleRole, NotificationRuleUser, NotificationRuleEmail, Notification,
    NotificationDelivery, EmailConfiguration, NotificationTemplate, LoginSession,
    PasswordResetToken, SystemSetting, ReportDefinition, ReportColumn, ReportRoleAccess,
    SavedReport, ReportExecution, InventoryMonthlySnapshot, InventoryMonthlySnapshotLine,
    HardwareDevice, HardwareEvent, DeviceHealth, IntegrationSystem, ExternalItemMapping, ImportJob,
    AIModelVersion, AIUsageLog, AIDocument, AIActionProposal, AIInsightJob,
]
for model in MODELS:
    try:
        admin.site.register(model)
    except admin.sites.AlreadyRegistered:
        pass
