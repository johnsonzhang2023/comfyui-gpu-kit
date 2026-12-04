#!/usr/bin/env bash
set -euo pipefail

WORKSPACE="${WORKSPACE:-/mnt/workspace}"
COMFY_DIR="${COMFY_DIR:-$WORKSPACE/ComfyUI}"
PROFILE="${PROFILE:-pixal-multiview}"
PORT="${PORT:-8188}"
EXT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

python "$EXT_DIR/scripts/preflight_3d.py" --comfy-dir "$COMFY_DIR" --profile "$PROFILE" --require-gpu

cd "$COMFY_DIR"
python main.py --listen 0.0.0.0 --port "$PORT" > "$WORKSPACE/comfyui-3d.log" 2>&1 &
COMFY_PID=$!
echo "ComfyUI PID: $COMFY_PID"
echo "Log: $WORKSPACE/comfyui-3d.log"

for _ in $(seq 1 90); do
  if python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:$PORT', timeout=2)" >/dev/null 2>&1; then
    echo "ComfyUI is responding at http://127.0.0.1:$PORT"
    break
  fi
  sleep 2
done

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
