#!/usr/bin/env python3
import json, os, sys
from pathlib import Path
workspace=Path(os.environ.get("WORKSPACE", "/mnt/workspace"))
comfy=workspace/"ComfyUI"
workflow=comfy/"user/default/workflows/comfyui_dexterous_hand_product_demo_sdxl.json"
checkpoint=comfy/"models/checkpoints/sd_xl_base_1.0.safetensors"
ok=True
def check(name, passed, detail=""):
    global ok
    print(f"[{'OK' if passed else 'FAIL'}] {name} {detail}".strip())
    ok = ok and passed
check("ComfyUI directory", comfy.exists(), str(comfy))
check("Workflow JSON", workflow.exists(), str(workflow))
if workflow.exists():
    data=json.loads(workflow.read_text())
    names=[n.get("widgets_values",[None])[0] for n in data.get("nodes",[]) if n.get("type")=="CheckpointLoaderSimple"]
    check("Workflow checkpoint name", names==["sd_xl_base_1.0.safetensors"], str(names))
check("Checkpoint file", checkpoint.exists(), str(checkpoint))
if checkpoint.exists():
    check("Checkpoint size over 5G", checkpoint.stat().st_size > 5_000_000_000, f"{checkpoint.stat().st_size/1e9:.2f} GB")
try:
    import torch
    if torch.cuda.is_available():
        check("PyTorch CUDA", True, torch.cuda.get_device_name(0))
    else:
        print("[WARN] PyTorch CUDA not visible (expected in the CPU preparation environment; re-run this check after switching to the GPU environment)")
except Exception as e:
    print(f"[WARN] PyTorch import failed: {e!r} (re-check in the GPU environment)")
print("Ready for GPU start." if ok else "Fix FAIL items before starting GPU ComfyUI.")
sys.exit(0 if ok else 1)
