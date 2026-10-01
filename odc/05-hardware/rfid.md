# RFID Architecture

Phase 3 uses UHF RFID where practical for the demo.

Initial goal: zone-level detection.

Entities:
- hardware device/reader
- RFID identifier
- normalized hardware event
- reader -> warehouse/location mapping

Update last-detected location from processed events. Do not treat RFID detection alone as a stock ledger movement.
