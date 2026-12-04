#!/usr/bin/env python3
"""Export a Kaggle cache folder for the ComfyUI 3D extension.

Run this in a Kaggle session after the 3D launcher has passed preflight. The
output folder can be saved as a Kaggle Notebook output/Dataset and mounted as
/kaggle/input in later sessions. The launcher links models from /kaggle/input
and copies cached custom-node folders before falling back to git clone.
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import sys
from pathlib import Path

EXT_DIR = Path(__file__).resolve().parents[1]


def human(n: int) -> str:
    units = ["B", "KB", "MB", "GB", "TB"]
    value = float(n)
    for unit in units:
        if value < 1000 or unit == units[-1]:
            return f"{value:.1f} {unit}"
        value /= 1000
    return f"{n} B"


def dir_size(path: Path) -> int:
    return sum(p.stat().st_size for p in path.rglob("*") if p.is_file())


def copy_file(src: Path, dst: Path) -> None:
    dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(src, dst)


def copy_dir(src: Path, dst: Path) -> None:
    if dst.exists():
        shutil.rmtree(dst)
    shutil.copytree(src, dst, ignore=shutil.ignore_patterns(".git", "__pycache__", ".muse_filtered_requirements.txt"))


def main() -> int:
    parser = argparse.ArgumentParser(description="Export Kaggle cache for ComfyUI 3D")
    parser.add_argument("--comfy-dir", default=os.environ.get("COMFY_DIR", "/tmp/ComfyUI"))
    parser.add_argument("--profile", default=os.environ.get("PROFILE", "effect-to-3d"))
    parser.add_argument("--manifest", default=str(EXT_DIR / "models_3d_manifest.json"))
    parser.add_argument("--out", default=os.environ.get("KAGGLE_CACHE_OUT", "/kaggle/working/comfy3d-cache"))
    args = parser.parse_args()

    comfy_dir = Path(args.comfy_dir)
    out = Path(args.out)
    manifest = json.loads(Path(args.manifest).read_text(encoding="utf-8"))
    profile = manifest["profiles"].get(args.profile)
    if profile is None:
        print(f"Unknown profile {args.profile!r}", file=sys.stderr)
        return 2

    out.mkdir(parents=True, exist_ok=True)
    exported: dict[str, list[str]] = {"models": [], "custom_nodes": []}
    missing: list[str] = []

    for model_id in profile["models"]:
        spec = manifest["models"][model_id]
        src = comfy_dir / spec["target_dir"] / spec["filename"]
        dst = out / spec["target_dir"] / spec["filename"]
        if src.is_file():
            copy_file(src, dst)
            exported["models"].append(str(dst.relative_to(out)))
            print(f"[OK] model {model_id}: {human(src.stat().st_size)}")
        else:
            missing.append(str(src))
            print(f"[MISS] model {model_id}: {src}", file=sys.stderr)

    definitions = manifest.get("custom_nodes") or {}
    for node_id in profile.get("custom_nodes") or []:
        spec = definitions[node_id]
        src = comfy_dir / "custom_nodes" / spec["dir"]
        dst = out / "custom_nodes" / spec["dir"]
        if src.is_dir():
            copy_dir(src, dst)
            exported["custom_nodes"].append(str(dst.relative_to(out)))
            print(f"[OK] custom node {node_id}: {human(dir_size(dst))}")
        else:
            missing.append(str(src))
            print(f"[MISS] custom node {node_id}: {src}", file=sys.stderr)

    cache_manifest = {
        "profile": args.profile,
        "source_comfy_dir": str(comfy_dir),
        "exported": exported,
        "missing": missing,
    }
    (out / "cache_manifest.json").write_text(json.dumps(cache_manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    (out / "README_CACHE.txt").write_text(
        "Mount this folder as a Kaggle Dataset/Notebook output input. The 3D launcher links models from /kaggle/input and copies custom_nodes from the cache before cloning.\n",
        encoding="utf-8",
    )
    print(f"Cache exported to {out} ({human(dir_size(out))})")
    print("Save this Notebook version, then add its output as data input in later Kaggle 3D notebooks.")
    return 1 if missing else 0


if __name__ == "__main__":
    raise SystemExit(main())
