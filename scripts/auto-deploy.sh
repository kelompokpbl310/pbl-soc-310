#!/bin/bash
set -e

REPO_DIR="/home/zaid/pbl-soc-310"
TMP_ARYS="/tmp/pbl310"

# 1. Cek update Repo Utama (Infrastruktur)
cd "$REPO_DIR"
OLD_COMMIT_MAIN=$(git rev-parse HEAD)
git pull origin main
NEW_COMMIT_MAIN=$(git rev-parse HEAD)

# 2. Tarik Update terbaru dari Repo Arys
rm -rf "$TMP_ARYS"
git clone --depth 1 https://github.com/kelompokpbl310/pbl310.git "$TMP_ARYS"

# 3. Hitung hash gabungan seluruh file di folder app/
OLD_HASH=$(find "$REPO_DIR/backend/app" -type f -exec md5sum {} + 2>/dev/null | sort | md5sum | awk '{print $1}')
NEW_HASH=$(find "$TMP_ARYS/app" -type f -exec md5sum {} + | sort | md5sum | awk '{print $1}')

# 4. Sinkronkan kode terbaru ke folder backend
rsync -a --delete "$TMP_ARYS/app/" "$REPO_DIR/backend/app/"
cp -f "$TMP_ARYS/run.py" "$TMP_ARYS/package.json" "$TMP_ARYS/input.css" "$REPO_DIR/backend/" 2>/dev/null || true

# 5. Rebuild & Deploy jika ada perubahan
if [ "$OLD_COMMIT_MAIN" == "$NEW_COMMIT_MAIN" ] && [ "$OLD_HASH" == "$NEW_HASH" ]; then
    echo "[$(date)] Tidak ada perubahan pada Repo Utama maupun Repo Arys."
else
    echo "[$(date)] Perubahan terdeteksi! Memulai rebuild Docker..."
    cd "$REPO_DIR/infra"
    docker compose build web web2
    docker compose up -d web web2
    sleep 5
    docker compose ps web web2
    echo "[$(date)] Deploy selesai!"
fi
