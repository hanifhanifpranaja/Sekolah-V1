#!/usr/bin/env bash
# Supervisor Cloudflare quick tunnel -> backend lokal 127.0.0.1:8080.
# Restart otomatis kalau cloudflared mati; URL publik ditulis ke logs/tunnel_url.txt.
set -u

DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
BIN="${CLOUDFLARED_BIN:-$DIR/bin/cloudflared}"
LOG="$DIR/logs/tunnel.log"
URLFILE="$DIR/logs/tunnel_url.txt"
LOCK="$DIR/logs/.tunnel.lock"

mkdir -p "$DIR/logs"
exec 9>"$LOCK"
if ! flock -n 9; then
    echo "[tunnel] instance lain sudah jalan, keluar." >&2
    exit 1
fi

if [ ! -x "$BIN" ]; then
    echo "[tunnel] cloudflared tidak ada di $BIN" >&2
    exit 1
fi

while true; do
    # Log di-truncate tiap run supaya watcher tidak pernah membaca URL lama
    # dari sesi cloudflared sebelumnya.
    : > "$LOG"
    echo "[tunnel] $(date -u +%FT%TZ) start cloudflared -> http://127.0.0.1:8080" >> "$LOG"
    "$BIN" tunnel --no-autoupdate --url http://127.0.0.1:8080 >> "$LOG" 2>&1 &
    cfd=$!

    # Tangkap URL trycloudflare dari log run ini, tulis ke URLFILE.
    (
        for _ in $(seq 1 60); do
            url=$(grep -oE 'https://[a-z0-9-]+\.trycloudflare\.com' "$LOG" | tail -1)
            if [ -n "$url" ]; then
                printf '%s\n' "$url" > "$URLFILE"
                break
            fi
            sleep 1
        done
    ) &
    watcher=$!

    wait "$cfd"
    code=$?
    kill "$watcher" 2>/dev/null || true
    echo "[tunnel] $(date -u +%FT%TZ) cloudflared exit $code, restart 5s" >> "$LOG"
    sleep 5
done
