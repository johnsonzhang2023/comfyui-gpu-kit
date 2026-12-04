#!/usr/bin/env python3
"""Install custom node packs required by v1.1 profiles.

This clones public ComfyUI custom-node repositories into ComfyUI/custom_nodes
and installs their Python requirements. It is intentionally explicit: native
v1.0 profiles do not need these packs.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

EXT_DIR = Path(__file__).resolve().parents[1]
# Optional upscaler dependencies in ComfyUI-3D-Pack. basicsr 1.4.2 fails to
# build on Kaggle's Python 3.13 image, and the MV-Adapter texturing route does
# not import it at node-load time.
SKIP_REQUIREMENT_PACKAGES = {"basicsr", "realesrgan"}


def run(cmd: list[str], cwd: Path | None = None) -> None:
    print("+", " ".join(cmd), flush=True)
    subprocess.run(cmd, cwd=cwd, check=True)


def run_check(cmd: list[str], cwd: Path | None = None) -> bool:
    print("+", " ".join(cmd), flush=True)
    return subprocess.run(cmd, cwd=cwd, check=False).returncode == 0


def requirement_package_name(line: str) -> str:
    stripped = line.strip()
    if not stripped or stripped.startswith("#") or stripped.startswith("-"):
        return ""
    name = re.split(r"[\s\[<>=!~;]", stripped, maxsplit=1)[0]
    return name.lower().replace("_", "-")


def filtered_requirements(requirements: Path) -> Path:
    kept: list[str] = []
    skipped: list[str] = []
    for line in requirements.read_text(encoding="utf-8", errors="ignore").splitlines():
        if requirement_package_name(line) in SKIP_REQUIREMENT_PACKAGES:
            skipped.append(line.strip())
        else:
            kept.append(line)
    if not skipped:
        return requirements
    filtered = requirements.with_name(".muse_filtered_requirements.txt")
    filtered.write_text("\n".join(kept) + "\n", encoding="utf-8")
    print(f"[WARN] Skipping optional requirements that fail on this Python image: {', '.join(skipped)}")
    return filtered


def find_cached_custom_node(dir_name: str) -> Path | None:
    roots = [Path(p) for p in os.environ.get("CUSTOM_NODE_CACHE_ROOTS", "/kaggle/input").split(os.pathsep) if p]
    for root in roots:
        if not root.exists():
            continue
        candidates = [root / dir_name, root / "custom_nodes" / dir_name]
        candidates.extend(root.rglob(dir_name))
        for candidate in candidates:
            if candidate.is_dir() and ((candidate / "__init__.py").is_file() or (candidate / "requirements.txt").is_file()):
                return candidate
    return None


def install_requirements(requirements: Path, pip_index: str, extra_index: str) -> None:
    filtered = filtered_requirements(requirements)
    cmd = [sys.executable, "-m", "pip", "install", "-r", str(filtered)]
    if pip_index:
        cmd += ["-i", pip_index]
    if extra_index:
        cmd += ["--extra-index-url", extra_index]
    if run_check(cmd):
        return
    print("[WARN] Bulk requirements install failed; retrying line by line so one optional package does not block the 3D nodes.")
    failures: list[str] = []
    for raw_line in filtered.read_text(encoding="utf-8", errors="ignore").splitlines():
        line = raw_line.split(" #", 1)[0].strip()
        if not line or line.startswith("#"):
            continue
        line_cmd = [sys.executable, "-m", "pip", "install", line]
        if pip_index:
            line_cmd += ["-i", pip_index]
        if extra_index:
            line_cmd += ["--extra-index-url", extra_index]
        if not run_check(line_cmd):
            failures.append(line)
    if failures:
        print("[WARN] Some custom-node requirements failed; continuing so ComfyUI can report any missing node imports precisely:")
        for failure in failures:
            print(f"  - {failure}")


def main() -> int:
    parser = argparse.ArgumentParser(description="Install ComfyUI 3D v1.1 custom nodes")
    parser.add_argument("--comfy-dir", default=os.environ.get("COMFY_DIR", "/mnt/workspace/ComfyUI"))
    parser.add_argument("--profile", default=os.environ.get("PROFILE", "pixal-multiview"))
    parser.add_argument("--manifest", default=str(EXT_DIR / "models_3d_manifest.json"))
    parser.add_argument("--pip-index", default=os.environ.get("PIP_INDEX", ""))
    parser.add_argument("--extra-index", default=os.environ.get("PIP_EXTRA_INDEX", ""))
    parser.add_argument("--skip-requirements", action="store_true")
    args = parser.parse_args()

    manifest = json.loads(Path(args.manifest).read_text(encoding="utf-8"))
    profile = manifest["profiles"].get(args.profile)
    if profile is None:
        print(f"Unknown profile {args.profile!r}", file=sys.stderr)
        return 2
    custom_node_ids = profile.get("custom_nodes") or []
    if not custom_node_ids:
        print(f"Profile {args.profile} needs no v1.1 custom nodes.")
        return 0

    custom_nodes_dir = Path(args.comfy_dir) / "custom_nodes"
    custom_nodes_dir.mkdir(parents=True, exist_ok=True)
    definitions = manifest.get("custom_nodes") or {}
    for node_id in custom_node_ids:
        spec = definitions[node_id]
        target = custom_nodes_dir / spec["dir"]
        if target.exists():
            print(f"[OK] custom node already present: {target}")
        else:
            cached = find_cached_custom_node(spec["dir"])
            if cached:
                print(f"[OK] custom node copied from cache: {cached}")
                shutil.copytree(cached, target, ignore=shutil.ignore_patterns(".git", "__pycache__", ".muse_filtered_requirements.txt"))
            else:
                run(["git", "clone", "--depth", "1", spec["repo"], str(target)])
        requirements = target / "requirements.txt"
        if requirements.is_file() and not args.skip_requirements:
            install_requirements(requirements, args.pip_index, args.extra_index)
        if node_id == "comfyui-3d-pack" and not args.skip_requirements:
            # ComfyUI-3D-Pack imports nvdiffrast at node-load time, but it is not
            # in requirements.txt; upstream builds it in install.py prebuilds.
            probe = subprocess.run([sys.executable, "-c", "import nvdiffrast"], capture_output=True, text=True)
            if probe.returncode != 0:
                print("Installing nvdiffrast for ComfyUI-3D-Pack (builds a CUDA extension; may take minutes)...", flush=True)
                code = subprocess.run(
                    [sys.executable, "-m", "pip", "install", "--no-build-isolation", "git+https://github.com/NVlabs/nvdiffrast.git"],
                ).returncode
                if code != 0:
                    print("[WARN] nvdiffrast install failed; ComfyUI-3D-Pack nodes may not load.", file=sys.stderr)
            probe = subprocess.run([sys.executable, "-c", "import torch_scatter"], capture_output=True, text=True)
            if probe.returncode != 0:
                print("Installing torch_scatter for ComfyUI-3D-Pack...", flush=True)
                code = subprocess.run(
                    [sys.executable, "-m", "pip", "install", "torch_scatter", "-f", "https://data.pyg.org/whl/torch-2.11.0+cu130.html"],
                ).returncode
                if code != 0:
                    code = subprocess.run(
                        [sys.executable, "-m", "pip", "install", "--no-build-isolation", "git+https://github.com/rusty1s/pytorch_scatter.git"],
                    ).returncode
                if code != 0:
                    print("[WARN] torch_scatter install failed; ComfyUI-3D-Pack nodes may not load.", file=sys.stderr)
            probe = subprocess.run([sys.executable, "-c", "import pytorch3d"], capture_output=True, text=True)
            if probe.returncode != 0:
                print("Installing pytorch3d for ComfyUI-3D-Pack (builds CUDA extensions; may take minutes)...", flush=True)
                code = subprocess.run(
                    [sys.executable, "-m", "pip", "install", "--no-build-isolation", "git+https://github.com/facebookresearch/pytorch3d.git"],
                ).returncode
                if code != 0:
                    print("[WARN] pytorch3d install failed; ComfyUI-3D-Pack nodes may not load.", file=sys.stderr)
    print("v1.1 custom nodes are ready. Restart ComfyUI before running the workflows.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
