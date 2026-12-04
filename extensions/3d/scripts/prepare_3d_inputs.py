#!/usr/bin/env python3
"""Prepare canonical 3D input images for ComfyUI.

Images are padded to a square canvas instead of cropped, so the subject is
not cut off. The padded subject keeps its original aspect ratio and baseline.
"""
from __future__ import annotations

import argparse
import os
import shutil
from pathlib import Path


def prepare_one(src: Path, dst: Path, size: int, background: str) -> str:
    try:
        from PIL import Image
    except Exception:
        shutil.copy2(src, dst)
        return "copied unchanged (Pillow unavailable)"

    image = Image.open(src).convert("RGBA")
    width, height = image.size
    side = max(width, height)
    if background == "transparent":
        canvas = Image.new("RGBA", (side, side), (0, 0, 0, 0))
    else:
        canvas = Image.new("RGBA", (side, side), (255, 255, 255, 255))
    canvas.alpha_composite(image, ((side - width) // 2, (side - height) // 2))
    canvas = canvas.resize((size, size), Image.LANCZOS)
    if background == "transparent":
        canvas.save(dst)
    else:
        canvas.convert("RGB").save(dst)
    return f"{width}x{height} -> {size}x{size} padded square"


def main() -> int:
    parser = argparse.ArgumentParser(description="Prepare canonical ComfyUI 3D input images")
    parser.add_argument("--comfy-dir", default=os.environ.get("COMFY_DIR", "/mnt/workspace/ComfyUI"))
    parser.add_argument("--front", required=True)
    parser.add_argument("--left")
    parser.add_argument("--back")
    parser.add_argument("--right")
    parser.add_argument("--size", type=int, default=1024)
    parser.add_argument("--background", choices=["white", "transparent"], default="white")
    args = parser.parse_args()

    input_dir = Path(args.comfy_dir) / "input"
    input_dir.mkdir(parents=True, exist_ok=True)
    views = {"front": args.front, "left": args.left, "back": args.back, "right": args.right}
    failed = False
    for view, value in views.items():
        if not value:
            continue
        src = Path(value)
        if not src.is_file():
            print(f"[FAIL] {view}: {src} not found")
            failed = True
            continue
        dst = input_dir / f"input_3d_{view}.png"
        try:
            detail = prepare_one(src, dst, args.size, args.background)
        except OSError as exc:
            print(f"[FAIL] {view}: cannot write {dst}: {exc}")
            failed = True
            continue
        print(f"[OK] {view}: {dst} ({detail})")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
