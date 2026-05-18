#!/bin/bash
# Star Medical AI — Web Server Stopper
SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
PID_FILE="$SCRIPT_DIR/.star_web.pid"

if [ ! -f "$PID_FILE" ]; then
    echo "PID file not found. Trying to find uvicorn process..."
    PID=$(pgrep -f "uvicorn web_server:app" | head -1)
    if [ -z "$PID" ]; then
        echo "No running uvicorn web_server process found."
        exit 0
    fi
    echo "Found PID: $PID"
else
    PID=$(cat "$PID_FILE")
fi

if kill -0 "$PID" 2>/dev/null; then
    echo "Sending SIGTERM to PID $PID..."
    kill -TERM "$PID"

    # Wait up to 10 seconds for graceful shutdown
    for i in $(seq 1 10); do
        if ! kill -0 "$PID" 2>/dev/null; then
            echo "Server stopped gracefully."
            rm -f "$PID_FILE"
            exit 0
        fi
        sleep 1
    done

    echo "Server didn't stop in time, forcing shutdown..."
    kill -9 "$PID" 2>/dev/null
    rm -f "$PID_FILE"
    echo "Server force-stopped."
else
    echo "Process $PID is not running."
    rm -f "$PID_FILE"
fi
