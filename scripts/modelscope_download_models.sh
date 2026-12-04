#!/usr/bin/env bash
set -euo pipefail
WORKSPACE="${WORKSPACE:-/mnt/workspace}"
COMFY_DIR="$WORKSPACE/ComfyUI"
MODEL_ID="${MODEL_ID:-AI-ModelScope/stable-diffusion-xl-base-1.0}"
LOCAL_DIR="${LOCAL_DIR:-$COMFY_DIR/models/checkpoints/sdxl-base}"
EXPECTED="$COMFY_DIR/models/checkpoints/sd_xl_base_1.0.safetensors"
mkdir -p "$LOCAL_DIR" "$COMFY_DIR/models/checkpoints"
if [ -f "$EXPECTED" ]; then
  echo "Checkpoint already exists: $EXPECTED"
  exit 0
fi
# Prefer downloading only the single-file checkpoint (about 6.9 GB).
# The full repository also carries Diffusers component weights that ComfyUI does not need.
if ! python3 - "$MODEL_ID" "$LOCAL_DIR" <<'PY'
import sys
try:
    from modelscope.hub.snapshot_download import snapshot_download
except Exception:
    raise SystemExit(1)
snapshot_download(sys.argv[1], local_dir=sys.argv[2], allow_patterns=["sd_xl_base_1.0.safetensors"])
PY
then
  echo "Targeted download unavailable; falling back to a full repository download."
  if command -v modelscope >/dev/null 2>&1; then
    modelscope download --model "$MODEL_ID" --local_dir "$LOCAL_DIR"
  else
    python3 -m pip install modelscope -i https://mirrors.aliyun.com/pypi/simple/
    modelscope download --model "$MODEL_ID" --local_dir "$LOCAL_DIR"
  fi
fi
FOUND="$(find "$LOCAL_DIR" -type f -name "sd_xl_base_1.0.safetensors" | head -n 1)"
if [ -z "$FOUND" ]; then
  FOUND="$(find "$LOCAL_DIR" -type f -name "*.safetensors" -size +5G | head -n 1)"
fi
if [ -n "$FOUND" ]; then
  cp "$FOUND" "$EXPECTED"
  echo "Checkpoint ready: $EXPECTED"
else
  echo "No single-file SDXL checkpoint over 5G was found."
  echo "Download a single-file checkpoint and save it as: $EXPECTED"
  exit 1
fi
