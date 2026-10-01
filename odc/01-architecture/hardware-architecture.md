# Hardware Architecture

Hardware integration is adapter-based.

```text
Physical device
    -> adapter
    -> normalized hardware event
    -> domain resolution
    -> inventory/location update
```

Barcode keyboard-wedge scanners and camera scanners both result in a common scan input path.

RFID Phase 3 initially supports zone-level detection. BLE is optional and uses gateway/adapter patterns.

Hardware event data is retained for diagnostics/audit, but the inventory ledger remains authoritative for stock quantity.
