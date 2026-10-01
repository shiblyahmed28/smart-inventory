#!/bin/bash
set -e

ACTION="${1:-backup}"
BACKUP_DIR="${BACKUP_DIR:-/backups}"
TIMESTAMP=$(date +%Y%m%d_%H%M%S)

mkdir -p "$BACKUP_DIR"

case "$ACTION" in
    backup)
        echo "Creating backup..."
        pg_dump -h "${POSTGRES_HOST:-db}" -U "${POSTGRES_USER:-inventory}" "${POSTGRES_DB:-smart_inventory}" \
            | gzip > "$BACKUP_DIR/db_backup_${TIMESTAMP}.sql.gz"
        echo "Backup saved: $BACKUP_DIR/db_backup_${TIMESTAMP}.sql.gz"
        ;;
    restore)
        FILE="$2"
        if [ -z "$FILE" ]; then
            echo "Usage: backup.sh restore <backup-file>"
            exit 1
        fi
        echo "Restoring from $FILE..."
        gunzip -c "$FILE" | psql -h "${POSTGRES_HOST:-db}" -U "${POSTGRES_USER:-inventory}" "${POSTGRES_DB:-smart_inventory}"
        echo "Restore complete."
        ;;
    list)
        ls -lht "$BACKUP_DIR" 2>/dev/null || echo "No backups found."
        ;;
    *)
        echo "Usage: backup.sh {backup|restore <file>|list}"
        exit 1
        ;;
esac
