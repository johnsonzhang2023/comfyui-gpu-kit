#!/usr/bin/env bash
set -euo pipefail

WORKSPACE="${WORKSPACE:-/mnt/workspace}"
COMFY_DIR="${COMFY_DIR:-$WORKSPACE/ComfyUI}"
PROFILE="${PROFILE:-pixal-multiview}"
EXT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
PIP_INDEX="${PIP_INDEX:-https://mirrors.aliyun.com/pypi/simple/}"
PIP_EXTRA_INDEX="${PIP_EXTRA_INDEX:-https://pypi.tuna.tsinghua.edu.cn/simple}"

mkdir -p "$WORKSPACE"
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
python - <<'PY'
from pathlib import Path
lines = []
for line in Path("requirements.txt").read_text(encoding="utf-8").splitlines():
    stripped = line.strip().lower()
    if stripped.startswith(("torch==", "torch>=", "torch<=", "torch~=", "torchvision", "torchaudio")):
        continue
    lines.append(line)
Path("/tmp/comfyui_3d_requirements.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
PY
python -m pip install -r /tmp/comfyui_3d_requirements.txt -i "$PIP_INDEX" --extra-index-url "$PIP_EXTRA_INDEX"
python -m pip install huggingface_hub modelscope -i "$PIP_INDEX" --extra-index-url "$PIP_EXTRA_INDEX"

python "$EXT_DIR/scripts/install_3d_extension.py" --comfy-dir "$COMFY_DIR" --profile "$PROFILE"
python "$EXT_DIR/scripts/install_custom_nodes.py" --comfy-dir "$COMFY_DIR" --profile "$PROFILE" --pip-index "$PIP_INDEX" --extra-index "$PIP_EXTRA_INDEX"
python "$EXT_DIR/scripts/download_3d_models.py" --comfy-dir "$COMFY_DIR" --profile "$PROFILE" --source modelscope
python "$EXT_DIR/scripts/preflight_3d.py" --comfy-dir "$COMFY_DIR" --profile "$PROFILE"

echo "3D setup done for profile: $PROFILE"
echo "On a CPU preparation environment, CUDA WARN is expected. Switch to GPU and re-run preflight with --require-gpu."
