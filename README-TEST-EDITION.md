# Smart Inventory Complete Test/Development Edition

This package is intended for local Docker testing and iterative AI-assisted development.

It includes the functional baseline plus architecture/adapter foundations for later phases. Vendor-specific RFID/BLE hardware drivers are intentionally not fabricated because the exact devices have not been selected.

For production deployment, use controlled migrations, secrets, backups, monitoring and the Phase 9 hardening process.

Start:
```bash
cp .env.example .env
docker compose up -d --build
```
