#!/bin/bash

# ================================
# Script Backup MySQL (VM DB) + Uploads - PBL SOC 310
# ================================

BACKUP_DIR="$HOME/pbl-soc-310/backups"
CONTAINER="mysql-db"
DB_HOST="192.168.20.11"
DB_PORT="3306"
DB_NAME="catering_batam"
DB_USER="catering_app"
DB_PASS="P@ssword123"
DATE=$(date +%Y%m%d_%H%M%S)
SQL_FILE="backup_${DB_NAME}_${DATE}.sql"
UPLOAD_FILE="backup_uploads_${DATE}.tar.gz"

mkdir -p "$BACKUP_DIR"

# === 1. Backup MySQL dari VM DB ===
echo "[$(date)] Mulai backup database '$DB_NAME' dari $DB_HOST..."
docker exec "$CONTAINER" mysqldump -h "$DB_HOST" -P "$DB_PORT" -u "$DB_USER" -p"$DB_PASS" \
    --single-transaction --routines --no-tablespaces "$DB_NAME" > "$BACKUP_DIR/$SQL_FILE"

if [ $? -eq 0 ] && [ -s "$BACKUP_DIR/$SQL_FILE" ]; then
    SIZE=$(du -h "$BACKUP_DIR/$SQL_FILE" | cut -f1)
    echo "[$(date)] Backup MySQL berhasil: $SQL_FILE ($SIZE)"
else
    echo "[$(date)] Backup MySQL GAGAL!"
    rm -f "$BACKUP_DIR/$SQL_FILE"
    exit 1
fi

# === 2. Backup Uploads (foto & video) ===
echo "[$(date)] Mulai backup uploads (foto & video)..."
docker run --rm \
    -v infra_uploads_data:/data:ro \
    -v "$BACKUP_DIR":/backup \
    alpine sh -c "tar czf /backup/$UPLOAD_FILE -C /data . && chown $(id -u):$(id -g) /backup/$UPLOAD_FILE" 2>/dev/null

if [ $? -eq 0 ]; then
    SIZE=$(du -h "$BACKUP_DIR/$UPLOAD_FILE" | cut -f1)
    echo "[$(date)] Backup uploads berhasil: $UPLOAD_FILE ($SIZE)"
else
    echo "[$(date)] Backup uploads dilewati (folder kosong / belum ada file)."
fi

# === 3. Hapus backup lebih dari 7 hari ===
find "$BACKUP_DIR" -name "backup_*.sql" -mtime +7 -delete
find "$BACKUP_DIR" -name "backup_uploads_*.tar.gz" -mtime +7 -delete
echo "[$(date)] Backup lama (>7 hari) dibersihkan."
