#!/usr/bin/env bash
set -euo pipefail
WORKSPACE="${WORKSPACE:-/mnt/workspace}"
COMFY_DIR="$WORKSPACE/ComfyUI"
PORT="${PORT:-8188}"
cd "$COMFY_DIR"
if command -v nvidia-smi >/dev/null 2>&1; then
  nvidia-smi --query-gpu=name,memory.total --format=csv,noheader || true
elif command -v rocm-smi >/dev/null 2>&1; then
  rocm-smi --showmeminfo vram || true
else
  echo "No GPU command found. ComfyUI may fall back to CPU."
fi
python3 -c "import torch; print('torch:', torch.__version__); print('cuda_available:', torch.cuda.is_available()); print('device:', torch.cuda.get_device_name(0) if torch.cuda.is_available() else 'none')"
python3 main.py --listen 0.0.0.0 --port "$PORT" > "$WORKSPACE/comfyui.log" 2>&1 &
COMFY_PID=$!
echo "ComfyUI PID: $COMFY_PID"
echo "Log: $WORKSPACE/comfyui.log"
for _ in $(seq 1 60); do
  if python3 -c "import urllib.request,sys; urllib.request.urlopen('http://127.0.0.1:$PORT', timeout=2)" >/dev/null 2>&1; then
    echo "ComfyUI is responding at http://127.0.0.1:$PORT"
    break
  fi
  sleep 2
done
CLOUDFLARED_BIN="$(command -v cloudflared || true)"
if [ -z "$CLOUDFLARED_BIN" ]; then
  CLOUDFLARED_BIN="$WORKSPACE/bin/cloudflared"
  if [ ! -x "$CLOUDFLARED_BIN" ]; then
    echo "cloudflared not found. Downloading it to $CLOUDFLARED_BIN ..."
    mkdir -p "$WORKSPACE/bin"
    if wget -q "https://github.com/cloudflare/cloudflared/releases/latest/download/cloudflared-linux-amd64" -O "$CLOUDFLARED_BIN"; then
      chmod +x "$CLOUDFLARED_BIN"
    else
      echo "cloudflared download failed. Use Notebook port preview if available."
      echo "Local URL inside the instance: http://127.0.0.1:$PORT"
      wait "$COMFY_PID"
    fi
  fi
fi
echo "Starting temporary tunnel. Do not share the link publicly."
"$CLOUDFLARED_BIN" tunnel --url "http://127.0.0.1:$PORT"
