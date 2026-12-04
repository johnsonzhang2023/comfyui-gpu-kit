#!/usr/bin/env python3
"""Prepare v1.1 inputs: one effect image and one white mesh."""
from __future__ import annotations

import argparse
import shutil
from pathlib import Path

MESH_SUFFIXES = {".glb", ".gltf", ".obj", ".fbx", ".stl", ".ply"}


def prepare_effect(src: Path, dst: Path, size: int, background: str) -> str:
    dst.parent.mkdir(parents=True, exist_ok=True)
    try:
        from PIL import Image
    except Exception:
        shutil.copy2(src, dst)
        return "copied unchanged (Pillow unavailable)"
    image = Image.open(src).convert("RGBA")
    scale = min(size / image.width, size / image.height)
    resized = image.resize((round(image.width * scale), round(image.height * scale)))
    if background == "transparent":
        canvas = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    else:
        canvas = Image.new("RGBA", (size, size), (255, 255, 255, 255))
    canvas.alpha_composite(resized, ((size - resized.width) // 2, (size - resized.height) // 2))
    canvas.convert("RGB" if background == "white" else "RGBA").save(dst)
    return f"{image.width}x{image.height} -> {size}x{size} padded square"


def prepare_mesh(src: Path, input_dir: Path) -> Path:
    suffix = src.suffix.lower()
    if suffix not in MESH_SUFFIXES:
        raise ValueError(f"Unsupported mesh format: {suffix}")
    input_dir.mkdir(parents=True, exist_ok=True)
    dst = input_dir / f"white_mesh{suffix}"
    shutil.copy2(src, dst)
    return dst


def main() -> int:
    parser = argparse.ArgumentParser(description="Prepare ComfyUI 3D v1.1 inputs")
    parser.add_argument("--comfy-dir", required=True)
    parser.add_argument("--effect", help="effect/reference image path")
    parser.add_argument("--white-mesh", help="white/untextured mesh path")
    parser.add_argument("--size", type=int, default=1024)
    parser.add_argument("--background", choices=["white", "transparent"], default="white")
    args = parser.parse_args()

    input_dir = Path(args.comfy_dir) / "input"
    failed = False
    if args.effect:
        src = Path(args.effect).expanduser()
        if not src.is_file():
            print(f"[FAIL] effect image not found: {src}")
            failed = True
        else:
            dst = input_dir / "input_effect.png"
            try:
                detail = prepare_effect(src, dst, args.size, args.background)
                print(f"[OK] effect: {dst} ({detail})")
            except OSError as exc:
                print(f"[FAIL] effect: cannot write {dst}: {exc}")
                failed = True
    if args.white_mesh:
        src = Path(args.white_mesh).expanduser()
        if not src.is_file():
            print(f"[FAIL] white mesh not found: {src}")
            failed = True
        else:
            try:
                dst = prepare_mesh(src, input_dir)
                print(f"[OK] white mesh: {dst}")
                if dst.name != "white_mesh.glb":
                    print(f"Set the workflow mesh_path to input/{dst.name}")
            except (OSError, ValueError) as exc:
                print(f"[FAIL] white mesh: {exc}")
                failed = True
    if not args.effect and not args.white_mesh:
        print("Nothing to prepare: pass --effect and/or --white-mesh")
        return 2
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
