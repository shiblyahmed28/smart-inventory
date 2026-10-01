# Index Strategy

Create indexes for:
- users(username), users(email)
- auth_sessions(user_id,status), auth_sessions(login_at)
- organization membership lookups
- role permission/scope joins
- warehouse code and organization
- location warehouse + parent
- item SKU, category and item_type
- inventory lot item + lot number
- inventory unit OID, item, current location
- inventory identifier type + value
- transaction number, warehouse/date, status
- movement item/warehouse/location/date and transaction id
- balance warehouse/item/location and lot
- requisition requester/status/warehouse
- transfer source/destination/status
- notifications recipient/read
- audit actor/time and entity reference
- snapshot organization/month and snapshot line warehouse/item

Review actual query plans after Phase 1E before adding premature indexes.
