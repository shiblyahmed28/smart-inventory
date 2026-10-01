# Database Schema — Master Logical Specification

This is a logical schema. Exact Django field implementation may differ slightly where framework conventions improve safety, but the domain intent must remain intact.

## Platform Core

### organizations
- id UUID PK
- code unique
- name_en, name_bn
- legal_name_en/bn optional
- currency_code
- timezone
- logo_attachment_id optional
- is_active
- created_at, updated_at

### users
- id UUID PK
- username unique
- email unique
- password hash
- is_active
- is_staff
- is_super_admin
- last_login_at
- password_changed_at
- created_at, updated_at

### organization_memberships
- id UUID PK
- organization_id FK
- user_id FK
- membership_status
- employee_code optional
- designation/department optional
- joined_at/left_at optional
- created_at, updated_at
- unique organization_id + user_id

### user_profiles
- id UUID PK
- user_id FK unique
- identity/contact/profile fields
- preferred_language
- timezone optional
- photo attachment optional

### auth_sessions
- id UUID PK
- user_id FK
- session token hash
- login/last activity/logout/expires timestamps
- IP address, user-agent, browser, OS, device type
- approximate country/region/city and location source
- status
- forced logout metadata

### password_reset_tokens
- id UUID PK
- user_id FK
- token hash
- expires_at, used_at
- requested_ip
- created_at

### permissions
- id UUID PK
- code unique
- module/action
- bilingual descriptions
- is_system, is_active

### roles
- id UUID PK
- organization_id nullable for global/system roles
- code
- bilingual names/descriptions
- is_system_role
- is_super_admin_role
- is_active
- timestamps
- unique organization_id + code where appropriate

### role_permissions
- id UUID PK
- role_id FK
- permission_id FK
- unique pair

### user_role_assignments
- id UUID PK
- organization_id
- user_id
- role_id
- validity dates optional
- is_active
- created_by and timestamps

### role_warehouse_scopes
- id UUID PK
- role_id FK
- warehouse_id FK
- unique pair

### audit_logs
- id UUID PK
- organization_id optional
- actor_user_id optional
- action
- entity_type/entity_id
- before_data_json/after_data_json optional
- IP/user-agent/request_id
- occurred_at

### setting_definitions
- id UUID PK
- key unique
- group_name
- data_type
- default_value_json
- descriptions
- is_sensitive, is_editable

### setting_values
- id UUID PK
- setting_definition_id FK
- organization_id optional
- warehouse_id optional
- value_json
- updated_by, updated_at

### email_configurations
- id UUID PK
- organization_id FK
- SMTP/security/from/reply-to fields
- encrypted secret
- is_enabled

### user_preferences
- id UUID PK
- user_id FK unique
- language/theme
- custom color tokens
- dashboard layout/filter state

### attachments
- id UUID PK
- organization_id
- file_name/storage_key/mime_type/file_size/checksum
- uploaded_by/uploaded_at

## Warehouse and master data

### warehouses
- id UUID PK
- organization_id FK
- code
- bilingual name/description
- address/contact
- optional latitude/longitude
- is_active
- timestamps
- unique organization_id + code

### locations
- id UUID PK
- organization_id FK
- warehouse_id FK
- parent_location_id self-FK nullable
- location_type
- code
- bilingual name/description
- quantity/weight/volume capacity optional
- status
- timestamps

### categories
- id UUID PK
- organization_id
- parent_category_id nullable
- code
- bilingual name/description
- active flag

### brands
- id UUID PK
- organization_id
- code/name bilingual
- active

### manufacturers
- id UUID PK
- organization_id
- code/name bilingual
- active

### suppliers
- id UUID PK
- organization_id
- code/name/contact/tax details
- active

### units_of_measure
- id UUID PK
- organization_id
- code/name bilingual/symbol/type
- active

### uom_conversions
- id UUID PK
- organization_id
- item_id nullable for global conversion
- from_uom_id/to_uom_id
- conversion_factor
- active

### item_types
- id UUID PK
- organization_id
- category_id FK
- code
- bilingual name/description
- tracking_mode
- base_uom_id
- active

### items
- id UUID PK
- organization_id
- category_id FK
- item_type_id FK
- sku unique within organization
- bilingual name/description
- brand/manufacturer/supplier optional
- part/model number optional
- active

### item_custom_field_definitions
- id UUID PK
- organization_id
- item_type_id nullable
- field_key unique within organization
- bilingual label
- data_type
- required flag
- display_order

### item_custom_field_values
- id UUID PK
- item_id FK
- field_definition_id FK
- typed value columns or controlled JSON
- unique item + field definition

## Inventory

### inventory_lots
- id UUID PK
- organization_id
- item_id
- lot_number/batch_number
- supplier_id optional
- purchase/manufacturing/expiry dates optional
- unit_cost/currency
- source reference/notes
- created_at/created_by

### inventory_units
- id UUID PK
- organization_id
- item_id
- lot_id optional
- parent_inventory_unit_id self-FK optional
- oid unique within organization
- serial_number optional
- quantity
- status
- condition
- current_location_id optional
- last_detected_location_id optional
- last_detected_at
- last_detection_source
- detection_confidence
- note_1/2/3 optional
- timestamps

### inventory_identifiers
- id UUID PK
- organization_id
- inventory_unit_id optional
- item_id optional
- identifier_type
- identifier_value
- is_system_generated
- is_primary
- status
- unique identifier_type + identifier_value within organization

### inventory_statuses
- id UUID PK
- organization_id
- code
- bilingual name
- is_available_for_issue
- is_counted_as_stock
- active

### inventory_transactions
- id UUID PK
- organization_id
- transaction_number unique within organization
- transaction_type
- transaction_status
- warehouse_id
- transaction_date
- performed_by
- reference_type/reference_id optional
- notes
- created_at/posted_at

### inventory_transaction_lines
- id UUID PK
- transaction_id
- item_id
- lot_id optional
- uom_id
- quantity
- base_quantity
- unit_cost
- total_cost
- from_location_id/to_location_id optional
- inventory_unit_id optional
- condition status
- notes

### inventory_movements
- id UUID PK
- organization_id
- transaction_id
- transaction_line_id
- item_id
- lot_id optional
- inventory_unit_id optional
- warehouse_id
- location_id optional
- movement_type
- quantity/base_quantity
- unit_cost/total_value
- inventory_status
- movement_at

### inventory_balances
- id UUID PK
- organization_id
- warehouse_id
- location_id optional
- item_id
- lot_id optional
- inventory_status
- quantity
- reserved_quantity
- available_quantity
- last_movement_at
- updated_at
- unique natural balance key

### inventory_reservations
- id UUID PK
- organization_id
- requisition_line_id
- warehouse_id/location_id/lot_id/inventory_unit_id optional
- quantity
- status
- reserved/released timestamps

### item_warehouse_policies
- id UUID PK
- organization_id
- item_id
- warehouse_id
- reorder_point
- maximum_stock optional
- reorder_quantity optional
- safety_stock optional
- reorder_basis
- active

### reorder_events
- id UUID PK
- organization_id/item_id/warehouse_id
- triggered quantity and threshold
- triggered_at
- status
- notification flag

## Workflow

### parties
- id UUID PK
- organization_id
- party_type
- bilingual name
- optional linked user/organization/department/contact fields

### requisitions
- id UUID PK
- organization_id
- requisition_number
- warehouse_id
- requester_user_id
- request/required dates
- purpose
- status

### requisition_lines
- id UUID PK
- requisition_id
- item_id
- requested_uom_id
- requested_quantity
- approved_quantity
- issued_quantity
- remaining_quantity
- notes

### approval_workflows
- id UUID PK
- organization_id
- name bilingual
- operation_type
- warehouse optional
- self_approval_allowed
- active

### approval_workflow_steps
- id UUID PK
- workflow_id
- step_order
- approval_mode
- minimum_approvals
- timeout

### approval_step_roles / approval_step_users
- id PK
- step_id
- role_id OR user_id

### approval_instances
- id UUID PK
- organization_id
- workflow_id
- object_type/object_id
- current_step
- status
- start/completion timestamps

### approval_actions
- id UUID PK
- approval_instance_id
- workflow_step_id
- acted_by
- action/comment/time

### stock_transfers
- id UUID PK
- organization_id
- transfer_number
- source/destination warehouse
- requested_by
- status
- requested/dispatch/receive timestamps

### stock_transfer_lines
- id UUID PK
- transfer_id
- item_id/lot_id
- requested/approved/shipped/received quantities
- uom_id

### inventory_in_transit
- id UUID PK
- organization_id
- transfer_id/line
- item/lot/unit
- quantity
- dispatch/receive timestamps
- status

### stock_returns
- id UUID PK
- organization_id
- return_number
- warehouse
- original issue transaction
- returned_by/received_by
- reason/status

### stock_audits
- id UUID PK
- organization_id
- audit_number
- warehouse/location
- initiated_by
- status/timestamps

### stock_audit_assignments
- id UUID PK
- audit_id
- user_id
- assigned_by
- status/timestamps

### stock_audit_lines
- id UUID PK
- audit_id
- item/lot/location
- expected_quantity
- counted_quantity
- variance
- condition/remarks
- attachments via generic attachment relation

### putaway_rules
- id UUID PK
- organization_id
- warehouse_id
- name bilingual
- priority
- conditions_json
- target_location_id
- capacity_check_enabled
- active

### putaway_decisions
- id UUID PK
- organization_id
- item/inventory unit
- suggested_location
- actual_location
- rule
- override_reason
- decided_by/time

## Hardware

### hardware_devices
- id UUID PK
- organization_id
- warehouse/location optional
- device_type/manufacturer/model/serial/device identifier
- connection_type
- configuration_json
- status
- last_seen_at

### hardware_events
- id UUID PK
- organization_id
- device_id
- event_type
- identifier_value/type
- warehouse/location optional
- event_time/received_at
- signal/confidence
- payload_json
- processing status/time

## Notification/reporting

### notification_rules
- id UUID PK
- organization_id
- event_code
- warehouse optional
- enabled
- channels_json

### notification_rule_roles / notification_rule_users / notification_rule_emails
- id PK
- rule_id
- role/user/email

### notifications
- id UUID PK
- organization_id
- recipient_user_id
- event_code
- bilingual title/message
- entity reference
- read state
- created_at

### notification_deliveries
- id UUID PK
- notification_id
- channel/destination
- status/attempts/sent/error

### notification_templates
- id UUID PK
- organization_id
- event_code
- bilingual subject/body
- active

### report_definitions
- id UUID PK
- organization_id
- code
- bilingual name/description
- report_type
- whitelist/query_definition_json
- active

### report_columns
- id UUID PK
- report_definition_id
- column key/labels/type/default/order

### report_role_access
- id UUID PK
- report_definition_id
- role_id
- view/export permissions

### saved_reports
- id UUID PK
- organization_id
- user_id
- report_definition_id
- name
- filters_json
- columns_json
- shared flag

### report_executions
- id UUID PK
- organization_id
- report_definition_id
- requested_by
- filters/columns/scope snapshot
- format/status/timestamps
- file attachment

### inventory_monthly_snapshots
- id UUID PK
- organization_id
- snapshot_month unique per organization
- generated_at/by
- status/checksum

### inventory_monthly_snapshot_lines
- id UUID PK
- snapshot_id
- warehouse/location/item/lot/status
- quantity/reserved/available
- unit_cost/total_value

## Integration

### integration_systems
- id UUID PK
- organization_id
- name/code/base URL
- authentication type
- encrypted credentials
- active

### external_item_mappings
- id UUID PK
- integration_system_id
- external item id/code
- internal item id
- last synced

### import_jobs
- id UUID PK
- organization_id
- integration_system_id optional
- import type/status
- start/end
- totals and error summary
