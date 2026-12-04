#!/usr/bin/env bash
set -euo pipefail

WORKSPACE="${WORKSPACE:-/mnt/workspace}"
COMFY_DIR="${COMFY_DIR:-$WORKSPACE/ComfyUI}"
PROFILE="${PROFILE:-effect-to-3d}"
PORT="${PORT:-8188}"
EXT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
VENV_DIR="${VENV_DIR:-$WORKSPACE/venv-comfy3d}"
PY="$VENV_DIR/bin/python"
if [ ! -x "$PY" ]; then
  PY="python"
fi

"$PY" "$EXT_DIR/scripts/preflight_3d.py" --comfy-dir "$COMFY_DIR" --profile "$PROFILE" --require-gpu

comfy_responding() {
  "$PY" -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:$PORT', timeout=2)" >/dev/null 2>&1
}

if comfy_responding; then
  echo "ComfyUI already responding at http://127.0.0.1:$PORT"
else
  cd "$COMFY_DIR"
  "$PY" main.py --listen 0.0.0.0 --port "$PORT" > "$WORKSPACE/comfyui-3d.log" 2>&1 &
  COMFY_PID=$!
  echo "ComfyUI PID: $COMFY_PID"
  echo "Log: $WORKSPACE/comfyui-3d.log"

  READY=0
  for attempt in $(seq 1 450); do
    if comfy_responding; then
      echo "ComfyUI is responding at http://127.0.0.1:$PORT"
      READY=1
      break
    fi
    if ! kill -0 "$COMFY_PID" >/dev/null 2>&1; then
      echo "ComfyUI exited during startup. Last log lines:" >&2
      tail -n 80 "$WORKSPACE/comfyui-3d.log" >&2 || true
      exit 1
    fi
    if [ $((attempt % 30)) -eq 0 ]; then
      echo "Waiting for ComfyUI startup ($((attempt * 2))s elapsed)..."
    fi
    sleep 2
  done
  if [ "$READY" != "1" ]; then
    echo "ComfyUI did not become ready within 15 minutes. Last log lines:" >&2
    tail -n 80 "$WORKSPACE/comfyui-3d.log" >&2 || true
    exit 1
  fi
fi

CLOUDFLARED_BIN="$(command -v cloudflared || true)"
if [ -z "$CLOUDFLARED_BIN" ]; then
  CLOUDFLARED_BIN="$WORKSPACE/bin/cloudflared"
  if [ ! -x "$CLOUDFLARED_BIN" ]; then
    mkdir -p "$WORKSPACE/bin"
    wget -q "https://github.com/cloudflare/cloudflared/releases/latest/download/cloudflared-linux-amd64" -O "$CLOUDFLARED_BIN"
    chmod +x "$CLOUDFLARED_BIN"
  fi
fi

echo "Starting temporary tunnel. Do not share the link publicly."
"$CLOUDFLARED_BIN" tunnel --url "http://127.0.0.1:$PORT"
