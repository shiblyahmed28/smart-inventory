# RFID/BLE Intelligence

Treat device events as observations, not authoritative inventory. Use adapter interfaces for readers/gateways.

Track: device, reader/gateway, event timestamp, tag/identifier, warehouse/zone, signal metadata, deduplication key, processing status.

Compare official location to last detected location and raise a neutral mismatch event. Never infer theft/fraud from location anomalies alone.
