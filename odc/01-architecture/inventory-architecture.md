# Inventory Architecture

Inventory is built around three layers:

1. **Transaction layer** — business transactions such as receipt, issue, transfer, return, opening and adjustment.
2. **Movement ledger** — immutable quantity/value effects created by posted transactions.
3. **Balance layer** — current on-hand/reserved/available quantities optimized for operational reads.

## Tracking
- BULK: quantity tracked, no per-piece identity required.
- LOT: quantity grouped by lot/batch and valuation.
- SERIALIZED: each physical unit has quantity 1.

## Identification
An inventory unit/item can have one or more identifiers: BARCODE, QR, RFID, BLUETOOTH or future methods.

## Location
Inventory records keep official location separately from last hardware-detected location.

## Reservation
Approved demand reserves stock. Physical issue consumes reservation. Rejected/cancelled/expired demand releases reservation.
