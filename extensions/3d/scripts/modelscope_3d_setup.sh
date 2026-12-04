#!/usr/bin/env bash
set -euo pipefail

WORKSPACE="${WORKSPACE:-/mnt/workspace}"
COMFY_DIR="${COMFY_DIR:-$WORKSPACE/ComfyUI}"
PROFILE="${PROFILE:-effect-to-3d}"
EXT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
PIP_INDEX="${PIP_INDEX:-https://mirrors.aliyun.com/pypi/simple/}"
PIP_EXTRA_INDEX="${PIP_EXTRA_INDEX:-https://pypi.tuna.tsinghua.edu.cn/simple}"
VENV_DIR="${VENV_DIR:-$WORKSPACE/venv-comfy3d}"
PRESET_MARKER="$WORKSPACE/.comfy3d_preset_ready_${PROFILE}"

mkdir -p "$WORKSPACE"
if [ ! -x "$VENV_DIR/bin/python" ]; then
  python -m venv --system-site-packages "$VENV_DIR"
fi
PY="$VENV_DIR/bin/python"
echo "Using persistent Python environment: $PY"

if [ -f "$PRESET_MARKER" ] && [ "${FORCE_SETUP:-0}" != "1" ]; then
  "$PY" "$EXT_DIR/scripts/preflight_3d.py" --comfy-dir "$COMFY_DIR" --profile "$PROFILE"
  echo "ModelScope 3D preset already ready for profile: $PROFILE"
  echo "Switch to the GPU environment and run scripts/modelscope_3d_start.sh."
  exit 0
fi
if [ ! -d "$COMFY_DIR/.git" ]; then
  git clone https://github.com/comfyanonymous/ComfyUI.git "$COMFY_DIR"
else
  echo "ComfyUI already exists: $COMFY_DIR"
  if [ -z "$(git -C "$COMFY_DIR" status --porcelain)" ]; then
    git -C "$COMFY_DIR" pull --ff-only
  else
    echo "ComfyUI worktree has local changes; skipping automatic update."
  fi
fi

cd "$COMFY_DIR"
"$PY" - <<'PY'
from pathlib import Path
lines = []
for line in Path("requirements.txt").read_text(encoding="utf-8").splitlines():
    stripped = line.strip().lower()
    if stripped.startswith(("torch==", "torch>=", "torch<=", "torch~=", "torchvision", "torchaudio")):
        continue
    lines.append(line)
Path("/tmp/comfyui_3d_requirements.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
PY
"$PY" -m pip install -r /tmp/comfyui_3d_requirements.txt -i "$PIP_INDEX" --extra-index-url "$PIP_EXTRA_INDEX"
"$PY" -m pip install huggingface_hub modelscope -i "$PIP_INDEX" --extra-index-url "$PIP_EXTRA_INDEX"

"$PY" "$EXT_DIR/scripts/install_3d_extension.py" --comfy-dir "$COMFY_DIR" --profile "$PROFILE"
"$PY" "$EXT_DIR/scripts/install_custom_nodes.py" --comfy-dir "$COMFY_DIR" --profile "$PROFILE" --pip-index "$PIP_INDEX" --extra-index "$PIP_EXTRA_INDEX"
"$PY" "$EXT_DIR/scripts/download_3d_models.py" --comfy-dir "$COMFY_DIR" --profile "$PROFILE" --source modelscope
"$PY" "$EXT_DIR/scripts/preflight_3d.py" --comfy-dir "$COMFY_DIR" --profile "$PROFILE"

date -u +"%Y-%m-%dT%H:%M:%SZ" > "$PRESET_MARKER"
echo "3D preset setup done for profile: $PROFILE"
echo "On a CPU preparation environment, CUDA WARN is expected. Switch to GPU and re-run preflight with --require-gpu."
