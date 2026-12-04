#!/usr/bin/env python3
"""Preflight checks for the ComfyUI 3D extension.

Checks are split into FAIL (must fix before a GPU run) and WARN (expected on a
CPU preparation environment, or a quality risk to review).
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import sys
from pathlib import Path

EXT_DIR = Path(__file__).resolve().parents[1]

REQUIRED_NODES = {
    "pixal-multiview": [
        "Pixal3DMultiViewConditioning",
        "Trellis2ShapeStage",
        "Trellis2TextureStage",
        "LoadBackgroundRemovalModel",
        "Save3DAdvanced",
    ],
    "pixal-single": [
        "Pixal3DConditioning",
        "Trellis2Conditioning",
        "LoadMoGeModel",
        "LoadBackgroundRemovalModel",
        "Save3DAdvanced",
    ],
    "hunyuan-multiview": ["Hunyuan3Dv2ConditioningMultiView", "VAEDecodeHunyuan3D", "SaveGLB"],
    "hunyuan21-single": ["Hunyuan3Dv2Conditioning", "VAEDecodeHunyuan3D", "SaveGLB"],
    "effect-mv-draft": [
        "LdmPipelineLoader",
        "DiffusersMVModelMakeup",
        "DiffusersMVSampler",
        "ImagePreprocessor",
        "BiRefNet",
    ],
    # v1.2 light route: white-mesh texture projection runs in Blender
    # (scripts/blender_project_texture.py), so ComfyUI only needs the
    # MV-Adapter draft nodes here.
    "white-mesh-texture": [
        "LdmPipelineLoader",
        "DiffusersMVModelMakeup",
        "DiffusersMVSampler",
        "ImagePreprocessor",
        "BiRefNet",
    ],
}
REQUIRED_NODES["effect-to-3d"] = sorted(
    set(REQUIRED_NODES["pixal-multiview"] + REQUIRED_NODES["effect-mv-draft"])
)
REQUIRED_NODES["all"] = sorted({node for nodes in REQUIRED_NODES.values() for node in nodes})


class Report:
    def __init__(self) -> None:
        self.failed = False

    def ok(self, name: str, detail: str = "") -> None:
        print(f"[OK] {name} {detail}".rstrip())

    def warn(self, name: str, detail: str = "") -> None:
        print(f"[WARN] {name} {detail}".rstrip())

    def fail(self, name: str, detail: str = "") -> None:
        self.failed = True
        print(f"[FAIL] {name} {detail}".rstrip())


def comfy_version(comfy_dir: Path) -> str | None:
    candidates = [comfy_dir / "comfyui_version.py", comfy_dir / "comfy" / "comfyui_version.py"]
    for path in candidates:
        if path.is_file():
            match = re.search(r"__version__\s*=\s*['\"]([^'\"]+)['\"]", path.read_text(encoding="utf-8", errors="ignore"))
            if match:
                return match.group(1)
    return None


def version_tuple(version: str) -> tuple[int, ...]:
    parts = []
    for piece in re.split(r"[.\-+_]", version):
        if piece.isdigit():
            parts.append(int(piece))
        else:
            break
    return tuple(parts)


def source_contains(comfy_dir: Path, needle: str) -> bool:
    candidates = [needle]
    if needle.startswith("[Comfy3D] "):
        # ComfyUI-3D-Pack registers display names dynamically from class names,
        # e.g. Load_MVAdapter_IG2MV_Pipeline -> "[Comfy3D] Load MVAdapter IG2MV Pipeline".
        class_name = needle.removeprefix("[Comfy3D] ").replace(" ", "_")
        candidates.extend([class_name, f"class {class_name}"])
    roots = [comfy_dir / "comfy", comfy_dir / "nodes.py", comfy_dir / "comfy_extras", comfy_dir / "custom_nodes"]
    for root in roots:
        if root.is_file():
            text = root.read_text(encoding="utf-8", errors="ignore")
            if any(candidate in text for candidate in candidates):
                return True
        elif root.is_dir():
            for path in root.rglob("*.py"):
                try:
                    text = path.read_text(encoding="utf-8", errors="ignore")
                    if any(candidate in text for candidate in candidates):
                        return True
                except OSError:
                    continue
    return False


def model_file_ok(path: Path, spec: dict) -> tuple[bool, str]:
    if not path.is_file():
        return False, "missing"
    size = path.stat().st_size
    if spec.get("bytes") and size != int(spec["bytes"]):
        return False, f"size {size} != expected {spec['bytes']}"
    if spec.get("min_bytes") and size < int(spec["min_bytes"]):
        return False, f"size {size} below minimum {spec['min_bytes']}"
    return True, f"{size / 1e9:.2f} GB"


def workflow_model_refs(path: Path) -> set[str]:
    data = json.loads(path.read_text(encoding="utf-8"))
    refs: set[str] = set()
    for node in data.get("nodes", []):
        for value in node.get("widgets_values") or []:
            if isinstance(value, str) and value.lower().endswith(".safetensors"):
                refs.add(value)
    return refs


def main() -> int:
    parser = argparse.ArgumentParser(description="Check a ComfyUI 3D extension installation")
    parser.add_argument("--comfy-dir", default=os.environ.get("COMFY_DIR", "/mnt/workspace/ComfyUI"))
    parser.add_argument("--profile", default=os.environ.get("PROFILE", "pixal-multiview"))
    parser.add_argument("--manifest", default=str(EXT_DIR / "models_3d_manifest.json"))
    parser.add_argument("--require-gpu", action="store_true")
    parser.add_argument("--check-inputs", action="store_true")
    args = parser.parse_args()

    report = Report()
    comfy_dir = Path(args.comfy_dir)
    manifest = json.loads(Path(args.manifest).read_text(encoding="utf-8"))
    if args.profile not in manifest["profiles"]:
        report.fail("Profile", f"unknown profile {args.profile!r}")
        return 1
    profile = manifest["profiles"][args.profile]

    report.ok("ComfyUI directory", str(comfy_dir)) if (comfy_dir / "main.py").is_file() else report.fail(
        "ComfyUI directory", f"main.py not found under {comfy_dir}"
    )

    version = comfy_version(comfy_dir)
    if version:
        if version_tuple(version) >= (0, 34, 0):
            report.ok("ComfyUI version", version)
        else:
            report.fail("ComfyUI version", f"{version} is older than 0.34.0; update ComfyUI before using native TRELLIS.2/Pixal3D nodes")
    else:
        report.warn("ComfyUI version", "version file not found; node scan below is decisive")

    custom_node_defs = manifest.get("custom_nodes") or {}
    for node_id in profile.get("custom_nodes") or []:
        spec = custom_node_defs.get(node_id) or {}
        target = comfy_dir / "custom_nodes" / spec.get("dir", node_id)
        if target.is_dir():
            report.ok("Custom node pack", f"{node_id} ({target})")
        else:
            report.fail("Custom node pack", f"{node_id} not found at {target}; run scripts/install_custom_nodes.py")

    for node_name in REQUIRED_NODES.get(args.profile, []):
        if source_contains(comfy_dir, node_name):
            report.ok("Node class", node_name)
        else:
            report.fail("Node class", f"{node_name} not found in ComfyUI source; update ComfyUI/custom nodes and restart")

    manifest_filenames = {spec["filename"] for spec in manifest["models"].values()}
    for workflow_name in profile["workflows"]:
        installed = comfy_dir / "user/default/workflows" / workflow_name
        packaged = EXT_DIR / "workflows" / workflow_name
        path = installed if installed.is_file() else packaged
        if not path.is_file():
            report.fail("Workflow", f"{workflow_name} missing from package and ComfyUI")
            continue
        try:
            refs = workflow_model_refs(path)
        except Exception as exc:
            report.fail("Workflow JSON", f"{workflow_name}: {exc!r}")
            continue
        unknown = refs - manifest_filenames
        if unknown:
            report.fail("Workflow model refs", f"{workflow_name}: unknown {sorted(unknown)}")
        else:
            report.ok("Workflow", f"{workflow_name} ({'installed' if installed.is_file() else 'packaged only'})")

    for model_id in profile["models"]:
        spec = manifest["models"][model_id]
        path = comfy_dir / spec["target_dir"] / spec["filename"]
        ok, detail = model_file_ok(path, spec)
        if ok:
            report.ok("Model", f"{model_id} {detail}")
        else:
            report.fail("Model", f"{model_id} {path} ({detail})")

    if args.check_inputs:
        expected = ["input_3d_front.png"]
        if "multiview" in args.profile or args.profile == "effect-to-3d":
            expected += ["input_3d_left.png", "input_3d_back.png", "input_3d_right.png"]
        if args.profile in {"effect-mv-draft", "white-mesh-texture", "effect-to-3d"}:
            expected.append("input_effect.png")
        for name in expected:
            path = comfy_dir / "input" / name
            if path.is_file():
                report.ok("Input image", name)
            else:
                report.warn("Input image", f"{name} not in ComfyUI/input yet")
        if args.profile in {"white-mesh-texture", "effect-to-3d"}:
            mesh_candidates = [comfy_dir / "input" / f"white_mesh{suffix}" for suffix in [".glb", ".gltf", ".obj", ".fbx", ".stl", ".ply"]]
            mesh = next((path for path in mesh_candidates if path.is_file()), None)
            if mesh:
                report.ok("White mesh", mesh.name)
            else:
                report.warn("White mesh", "white_mesh.* not in ComfyUI/input yet")

    try:
        import torch

        if torch.cuda.is_available():
            props = torch.cuda.get_device_properties(0)
            report.ok("PyTorch CUDA", f"{props.name}, {props.total_memory / 1024**3:.1f} GiB")
        elif args.require_gpu:
            report.fail("PyTorch CUDA", "CUDA is not visible in this environment")
        else:
            report.warn("PyTorch CUDA", "not visible; expected on CPU preparation, re-check in the GPU environment")
    except Exception as exc:
        if args.require_gpu:
            report.fail("PyTorch import", repr(exc))
        else:
            report.warn("PyTorch import", f"{exc!r}; re-check in the GPU environment")

    free = shutil.disk_usage(comfy_dir if comfy_dir.exists() else Path.cwd()).free
    report.ok("Disk free", f"{free / 1e9:.1f} GB")

    print("Ready for 3D generation." if not report.failed else "Fix FAIL items before starting a 3D run.")
    return 1 if report.failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
