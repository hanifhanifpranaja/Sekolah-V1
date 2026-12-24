#!/usr/bin/env bash
# Supervisor loop: restart server.py kalau crash. flock mencegah instance dobel.
set -u

DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$DIR" || exit 1

exec 9>"$DIR/logs/.supervisor.lock"
if ! flock -n 9; then
    echo "[supervisor] sudah ada instance lain, keluar." >&2
    exit 1
fi

mkdir -p "$DIR/logs"
while true; do
    echo "[supervisor] $(date -u +%FT%TZ) start server.py" >> "$DIR/logs/server.log"
    python3 "$DIR/server.py" >> "$DIR/logs/server.log" 2>&1
    code=$?
    echo "[supervisor] $(date -u +%FT%TZ) server.py exit $code, restart 3s" >> "$DIR/logs/server.log"
    sleep 3
done
