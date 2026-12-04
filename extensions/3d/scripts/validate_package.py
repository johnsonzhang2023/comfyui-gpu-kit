#!/usr/bin/env python3
"""Validate the packaged workflows, manifest, and scripts without a GPU."""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

EXT_DIR = Path(__file__).resolve().parents[1]


def check_workflow(path: Path, manifest_filenames: set[str]) -> list[str]:
    errors: list[str] = []
    data = json.loads(path.read_text(encoding="utf-8"))
    nodes = {node.get("id"): node for node in data.get("nodes", [])}
    if len(nodes) != len(data.get("nodes", [])):
        errors.append(f"{path.name}: duplicate node ids")
    link_ids = set()
    for link in data.get("links", []):
        if len(link) < 6:
            errors.append(f"{path.name}: malformed link {link!r}")
            continue
        link_id, origin_id, origin_slot, target_id, target_slot, _ = link[:6]
        link_ids.add(link_id)
        if origin_id not in nodes:
            errors.append(f"{path.name}: link {link_id} origin node {origin_id} missing")
            continue
        if target_id not in nodes:
            errors.append(f"{path.name}: link {link_id} target node {target_id} missing")
            continue
        outputs = nodes[origin_id].get("outputs") or []
        if origin_slot >= len(outputs):
            errors.append(f"{path.name}: link {link_id} origin slot {origin_slot} out of range")
        elif link_id not in (outputs[origin_slot].get("links") or []):
            errors.append(f"{path.name}: link {link_id} not listed on origin output")
        inputs = nodes[target_id].get("inputs") or []
        if target_slot >= len(inputs):
            errors.append(f"{path.name}: link {link_id} target slot {target_slot} out of range")
        elif inputs[target_slot].get("link") != link_id:
            errors.append(f"{path.name}: link {link_id} not listed on target input")
    refs = set()
    for node in data.get("nodes", []):
        for value in node.get("widgets_values") or []:
            if isinstance(value, str) and value.lower().endswith(".safetensors"):
                refs.add(value)
    unknown = refs - manifest_filenames
    if unknown:
        errors.append(f"{path.name}: model refs missing from manifest {sorted(unknown)}")
    return errors


def main() -> int:
    errors: list[str] = []
    manifest = json.loads((EXT_DIR / "models_3d_manifest.json").read_text(encoding="utf-8"))
    manifest_filenames = {spec["filename"] for spec in manifest["models"].values()}
    for profile_name, profile in manifest["profiles"].items():
        for model_id in profile["models"]:
            if model_id not in manifest["models"]:
                errors.append(f"profile {profile_name}: unknown model {model_id}")
        for workflow_name in profile["workflows"]:
            if not (EXT_DIR / "workflows" / workflow_name).is_file():
                errors.append(f"profile {profile_name}: workflow missing {workflow_name}")
        for node_id in profile.get("custom_nodes") or []:
            if node_id not in (manifest.get("custom_nodes") or {}):
                errors.append(f"profile {profile_name}: unknown custom node {node_id}")

    for path in sorted((EXT_DIR / "workflows").glob("*.json")):
        try:
            errors.extend(check_workflow(path, manifest_filenames))
        except Exception as exc:
            errors.append(f"{path.name}: {exc!r}")

    for path in sorted((EXT_DIR / "scripts").glob("*.py")):
        try:
            compile(path.read_text(encoding="utf-8"), str(path), "exec")
        except Exception as exc:
            errors.append(f"{path.name}: Python compile failed {exc!r}")

    for path in sorted((EXT_DIR / "scripts").glob("*.sh")):
        result = subprocess.run(["bash", "-n", str(path)], capture_output=True, text=True)
        if result.returncode != 0:
            errors.append(f"{path.name}: bash -n failed {result.stderr.strip()}")

    notebook = EXT_DIR / "notebooks/kaggle_comfyui_3d_launcher.ipynb"
    if notebook.is_file():
        try:
            json.loads(notebook.read_text(encoding="utf-8"))
        except Exception as exc:
            errors.append(f"notebook JSON invalid: {exc!r}")

    if errors:
        print("Package validation FAILED")
        for error in errors:
            print(f"- {error}")
        return 1
    print("Package validation passed: workflows, manifest, Python scripts, shell scripts, notebook JSON.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
