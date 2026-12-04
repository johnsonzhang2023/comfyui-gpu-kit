#!/usr/bin/env bash
set -euo pipefail
WORKSPACE="${WORKSPACE:-/mnt/workspace}"
COMFY_DIR="$WORKSPACE/ComfyUI"
KIT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
PIP_INDEX="${PIP_INDEX:-https://mirrors.aliyun.com/pypi/simple/}"
mkdir -p "$WORKSPACE"
if [ ! -d "$COMFY_DIR/.git" ]; then
  git clone https://github.com/comfyanonymous/ComfyUI.git "$COMFY_DIR"
else
  echo "ComfyUI already exists: $COMFY_DIR"
fi
cd "$COMFY_DIR"
mkdir -p models/checkpoints models/loras models/controlnet models/vae input output user/default/workflows
python -m pip install --upgrade pip -i "$PIP_INDEX"
grep -viE '^(torch|torchvision|torchaudio)([[:space:]]*(==|>=|<=|~=|>|<).*)?$' requirements.txt > /tmp/comfyui_requirements_filtered.txt
python -m pip install -r /tmp/comfyui_requirements_filtered.txt -i "$PIP_INDEX" --extra-index-url https://pypi.tuna.tsinghua.edu.cn/simple
python -m pip install torchsde modelscope -i "$PIP_INDEX"
cp "$KIT_DIR"/workflows/*.json "$COMFY_DIR/user/default/workflows/"
echo "Setup done: $COMFY_DIR"
echo "Workflow copied to: $COMFY_DIR/user/default/workflows/"
