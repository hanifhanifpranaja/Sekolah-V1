#!/usr/bin/env bash
# Watchdog: kalau supervisor loop mati (atau lock kosong), nyalakan lagi.
# Dipanggil cron tiap menit. Juga cek health HTTP, restart kalau server hang.
set -u

DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
LOG="$DIR/logs/watchdog.log"
mkdir -p "$DIR/logs"

log() { echo "$(date -u +%FT%TZ) $*" >> "$LOG"; }

# 1) Supervisor hidup? Lock-nya sedang dipegang?
if flock -n "$DIR/logs/.supervisor.lock" -c true 2>/dev/null; then
    log "supervisor tidak jalan -> start"
    setsid nohup "$DIR/run_server.sh" >> "$LOG" 2>&1 < /dev/null &
    sleep 2
fi

# 1b) Tunnel hidup? Kalau lock-nya bebas, start tunnel.sh (kalau binary ada).
if [ -x "$DIR/bin/cloudflared" ] && flock -n "$DIR/logs/.tunnel.lock" -c true 2>/dev/null; then
    log "tunnel tidak jalan -> start"
    setsid nohup "$DIR/tunnel.sh" >> "$LOG" 2>&1 < /dev/null &
fi

# 2) Health check; kalau gagal 2x, bunuh server.py biar supervisor restart.
code=$(curl -s -m 5 -o /dev/null -w "%{http_code}" "http://127.0.0.1:8080/" 2>/dev/null || echo 000)
if [ "$code" != "200" ]; then
    log "health=$code -> cek ulang"
    sleep 2
    code=$(curl -s -m 5 -o /dev/null -w "%{http_code}" "http://127.0.0.1:8080/" 2>/dev/null || echo 000)
    if [ "$code" != "200" ]; then
        log "health masih $code -> restart server.py"
        pkill -f "python3 $DIR/server.py" 2>/dev/null || true
    fi
fi
