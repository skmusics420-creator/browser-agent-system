#!/usr/bin/env bash
# Start or stop the local AI brain (llama.cpp + an open-source model,
# served on this Mac at http://127.0.0.1:8090).
#   ./brain.sh         start it
#   ./brain.sh stop    stop it
# First start downloads the model (~2 GB) — one time only.
cd "$(dirname "$0")"
PORT=8090
PIDFILE=.brain.pid
LOG=brain.log
MODEL="${BRAIN_MODEL:-Qwen/Qwen2.5-3B-Instruct-GGUF:Q4_K_M}"

if [ "$1" = "stop" ]; then
  if [ -f "$PIDFILE" ]; then
    kill "$(cat "$PIDFILE")" 2>/dev/null || true
    rm -f "$PIDFILE"
    echo "Brain stopped."
  else
    echo "Brain is not running."
  fi
  exit 0
fi

if [ -f "$PIDFILE" ] && kill -0 "$(cat "$PIDFILE")" 2>/dev/null; then
  echo "Brain is already running at http://127.0.0.1:$PORT"
  exit 0
fi

echo "Starting the local brain at http://127.0.0.1:$PORT ..."
echo "(First start downloads the model, about 2 GB — give it time.)"
nohup conda run -n agent-brain llama-server -hf "$MODEL" --port "$PORT" --host 127.0.0.1 > "$LOG" 2>&1 &
echo $! > "$PIDFILE"

for i in $(seq 1 80); do
  if curl -s "http://127.0.0.1:$PORT/health" >/dev/null 2>&1; then
    echo "Brain is ON. Now start the panel with ./start.sh"
    exit 0
  fi
  sleep 3
done
echo "Brain is taking long or hit a problem — the details are in brain.log"
echo "Send the last lines of brain.log to Muse if it does not come on."
