#!/usr/bin/env python3
"""Install the 3D extension workflows into an existing ComfyUI directory."""
from __future__ import annotations

import argparse
import json
import os
import shutil
from datetime import datetime, timezone
from pathlib import Path

EXT_DIR = Path(__file__).resolve().parents[1]


def main() -> int:
    parser = argparse.ArgumentParser(description="Copy 3D workflows into ComfyUI")
    parser.add_argument("--comfy-dir", default=os.environ.get("COMFY_DIR", "/mnt/workspace/ComfyUI"))
    parser.add_argument("--profile", default=os.environ.get("PROFILE", "pixal-multiview"))
    parser.add_argument("--manifest", default=str(EXT_DIR / "models_3d_manifest.json"))
    args = parser.parse_args()

    comfy_dir = Path(args.comfy_dir)
    if not (comfy_dir / "main.py").is_file():
        print(f"ComfyUI main.py not found under {comfy_dir}")
        return 1

    manifest = json.loads(Path(args.manifest).read_text(encoding="utf-8"))
    if args.profile not in manifest["profiles"]:
        print(f"Unknown profile {args.profile!r}")
        return 2

    for rel in [
        "models/checkpoints",
        "models/diffusion_models",
        "models/vae",
        "models/clip_vision",
        "models/geometry_estimation",
        "models/background_removal",
        "input",
        "output",
        "user/default/workflows",
    ]:
        (comfy_dir / rel).mkdir(parents=True, exist_ok=True)

    copied = []
    for name in manifest["profiles"][args.profile]["workflows"]:
        src = EXT_DIR / "workflows" / name
        dst = comfy_dir / "user/default/workflows" / name
        shutil.copy2(src, dst)
        copied.append(name)
        print(f"Workflow installed: {dst}")

    receipt = {
        "extension": "comfyui-3d-extension",
        "version": manifest.get("version"),
        "profile": args.profile,
        "installed_at": datetime.now(timezone.utc).isoformat(),
        "workflows": copied,
    }
    receipt_path = comfy_dir / "user/default/workflows/3d_extension_installed.json"
    receipt_path.write_text(json.dumps(receipt, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Receipt: {receipt_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
