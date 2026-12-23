#!/bin/bash
set -e

if [ -z "$1" ]; then
    echo "Usage: ./scripts/restore.sh <path/ke/backup_catering_batam_YYYYMMDD_HHMMSS.sql>"
    exit 1
fi

BACKUP_FILE="$(realpath "$1")"
CONTAINER="mysql-db"
DB_HOST="192.168.20.11"
DB_PORT="3306"
DB_NAME="catering_batam"
DB_USER="catering_app"
DB_PASS="P@ssword123"

if [ ! -f "$BACKUP_FILE" ]; then
    echo "File tidak ditemukan: $BACKUP_FILE"
    exit 1
fi

echo "[$(date)] Mulai restore database '$DB_NAME' ($DB_HOST) dari: $BACKUP_FILE"
docker exec -i "$CONTAINER" mysql -h "$DB_HOST" -P "$DB_PORT" -u "$DB_USER" -p"$DB_PASS" "$DB_NAME" < "$BACKUP_FILE"
echo "[$(date)] Restore MySQL berhasil!"

UPLOAD_FILE="${BACKUP_FILE/backup_${DB_NAME}_/backup_uploads_}"
UPLOAD_FILE="${UPLOAD_FILE%.sql}.tar.gz"

if [ -f "$UPLOAD_FILE" ]; then
    echo "[$(date)] Ditemukan backup uploads: $UPLOAD_FILE"
    docker run --rm \
        -v infra_uploads_data:/data \
        -v "$(dirname "$UPLOAD_FILE")":/backup \
        alpine sh -c "cd /data && tar xzf /backup/$(basename "$UPLOAD_FILE")"
    echo "[$(date)] Restore uploads berhasil!"
else
    echo "[$(date)] Backup uploads tidak ditemukan, hanya restore MySQL."
fi
