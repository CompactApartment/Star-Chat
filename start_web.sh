#!/bin/bash
# Star Medical AI — Web Server Launcher

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
cd "$SCRIPT_DIR"

# Activate conda environment
source ~/anaconda3/etc/profile.d/conda.sh
conda activate base

echo "╔══════════════════════════════════════════════╗"
echo "║       STAR MEDICAL AI — Web Interface        ║"
echo "║           http://localhost:7860               ║"
echo "╚══════════════════════════════════════════════╝"
echo ""

# Use host "::" to listen on both IPv4 and IPv6 (dual-stack).
# Falls back to "0.0.0.0" if IPv6 is unavailable.
UVICORN_HOST="::"
if ! ip -6 addr show 2>/dev/null | grep -q "inet6"; then
    UVICORN_HOST="0.0.0.0"
    echo "[warn] IPv6 not available, using IPv4 only"
fi
PID_FILE="$SCRIPT_DIR/.star_web.pid"
echo "Listening on http://127.0.0.1:7860 (also try http://$(hostname -I 2>/dev/null | awk '{print $1}'):7860)"

# Start server in background and save PID
python -m uvicorn web_server:app --host "$UVICORN_HOST" --port 7860 &
SERVER_PID=$!
echo "$SERVER_PID" > "$PID_FILE"
echo "Server PID: $SERVER_PID  (PID file: $PID_FILE)"

# Wait for server to exit, then clean up
wait "$SERVER_PID"
rm -f "$PID_FILE"
