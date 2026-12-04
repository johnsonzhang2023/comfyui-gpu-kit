#!/usr/bin/env python3
"""Download or link the 3D model files listed in models_3d_manifest.json.

The script is idempotent: a file that already passes size/SHA checks is kept.
On Kaggle it first looks for exact filenames under /kaggle/input so a private
Dataset can be reused without another large download.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import sys
import tempfile
import urllib.request
from pathlib import Path

EXT_DIR = Path(__file__).resolve().parents[1]
DEFAULT_MANIFEST = EXT_DIR / "models_3d_manifest.json"


def human(n: int) -> str:
    units = ["B", "KB", "MB", "GB", "TB"]
    value = float(n)
    for unit in units:
        if value < 1000 or unit == units[-1]:
            return f"{value:.1f} {unit}"
        value /= 1000
    return f"{n} B"


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(8 * 1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def file_ok(path: Path, spec: dict, verify_sha: bool = False) -> tuple[bool, str]:
    if not path.is_file():
        return False, "missing"
    size = path.stat().st_size
    expected = spec.get("bytes")
    if expected and size != int(expected):
        return False, f"size {size} != expected {expected}"
    minimum = spec.get("min_bytes")
    if minimum and size < int(minimum):
        return False, f"size {size} below minimum {minimum}"
    if verify_sha and spec.get("sha256"):
        actual = sha256_file(path)
        if actual.lower() != str(spec["sha256"]).lower():
            return False, f"sha256 mismatch {actual}"
    return True, human(size)


def find_kaggle_input(filename: str, roots: list[Path]) -> Path | None:
    for root in roots:
        if not root.exists():
            continue
        direct = root / filename
        if direct.is_file():
            return direct
        for candidate in root.rglob(filename):
            if candidate.is_file():
                return candidate
    return None


def link_or_copy(src: Path, dst: Path) -> None:
    dst.parent.mkdir(parents=True, exist_ok=True)
    if dst.exists() or dst.is_symlink():
        dst.unlink()
    try:
        dst.symlink_to(src.resolve())
    except OSError:
        shutil.copy2(src, dst)


def download_hf(spec: dict, dst: Path) -> None:
    dst.parent.mkdir(parents=True, exist_ok=True)
    try:
        from huggingface_hub import hf_hub_download

        downloaded = hf_hub_download(
            repo_id=spec["hf_repo"],
            filename=spec["hf_path"],
            local_dir=str(dst.parent / ".hf_download_tmp"),
        )
        downloaded_path = Path(downloaded)
        if downloaded_path.resolve() != dst.resolve():
            shutil.move(str(downloaded_path), dst)
        return
    except Exception as exc:  # fall back to a plain resumable HTTP download
        print(f"huggingface_hub path failed ({exc!r}); using direct URL fallback", flush=True)

    url = spec["hf_url"]
    part = dst.with_suffix(dst.suffix + ".part")
    existing = part.stat().st_size if part.exists() else 0
    request = urllib.request.Request(url)
    if existing:
        request.add_header("Range", f"bytes={existing}-")
    with urllib.request.urlopen(request) as response:
        mode = "ab" if existing and response.status == 206 else "wb"
        if mode == "wb":
            existing = 0
        total = response.headers.get("Content-Length")
        total = int(total) + existing if total and total.isdigit() else None
        done = existing
        with part.open(mode) as out:
            while True:
                chunk = response.read(8 * 1024 * 1024)
                if not chunk:
                    break
                out.write(chunk)
                done += len(chunk)
                if total:
                    print(f"\r{spec['filename']}: {human(done)} / {human(total)}", end="", flush=True)
        print(flush=True)
    part.replace(dst)


def download_modelscope(spec: dict, dst: Path) -> None:
    dst.parent.mkdir(parents=True, exist_ok=True)
    from modelscope.hub.snapshot_download import snapshot_download

    with tempfile.TemporaryDirectory(prefix="modelscope_3d_") as tmp:
        snapshot_download(spec["modelscope_repo"], local_dir=tmp, allow_patterns=[spec["modelscope_path"]])
        found = Path(tmp) / spec["modelscope_path"]
        if not found.is_file():
            matches = list(Path(tmp).rglob(spec["filename"]))
            if not matches:
                raise FileNotFoundError(f"{spec['filename']} not found after ModelScope download")
            found = matches[0]
        shutil.copy2(found, dst)


def ensure_model(model_id: str, spec: dict, comfy_dir: Path, source: str, kaggle_roots: list[Path], verify_sha: bool) -> bool:
    dst = comfy_dir / spec["target_dir"] / spec["filename"]
    ok, detail = file_ok(dst, spec, verify_sha=verify_sha)
    if ok:
        print(f"[OK] {model_id}: {dst} ({detail})")
        return True
    print(f"[GET] {model_id}: {dst} ({detail})")

    kaggle_src = find_kaggle_input(spec["filename"], kaggle_roots)
    if kaggle_src:
        ok, detail = file_ok(kaggle_src, spec, verify_sha=verify_sha)
        if ok:
            link_or_copy(kaggle_src, dst)
            print(f"[OK] {model_id}: linked from Kaggle input {kaggle_src}")
            return True
        print(f"Kaggle input candidate rejected: {kaggle_src} ({detail})")

    required = int(spec.get("bytes") or spec.get("min_bytes") or 0)
    if required:
        dst.parent.mkdir(parents=True, exist_ok=True)
        free = shutil.disk_usage(dst.parent).free
        if free < int(required * 1.05):
            print(
                f"[FAIL] {model_id}: insufficient disk space at {dst.parent} "
                f"(free {human(free)}, need about {human(required)})",
                file=sys.stderr,
            )
            return False

    errors: list[str] = []
    order = ["modelscope", "hf"] if source == "modelscope" else ["hf", "modelscope"] if source == "auto" else ["hf"]
    for item in order:
        try:
            if item == "modelscope":
                download_modelscope(spec, dst)
            else:
                download_hf(spec, dst)
            ok, detail = file_ok(dst, spec, verify_sha=verify_sha)
            if ok:
                print(f"[OK] {model_id}: downloaded via {item} ({detail})")
                return True
            errors.append(f"{item}: downloaded file failed check ({detail})")
        except Exception as exc:
            errors.append(f"{item}: {exc!r}")
    print(f"[FAIL] {model_id}: " + "; ".join(errors), file=sys.stderr)
    return False


def main() -> int:
    parser = argparse.ArgumentParser(description="Download ComfyUI 3D extension models")
    parser.add_argument("--comfy-dir", default=os.environ.get("COMFY_DIR", "/mnt/workspace/ComfyUI"))
    parser.add_argument("--manifest", default=str(DEFAULT_MANIFEST))
    parser.add_argument("--profile", default=os.environ.get("PROFILE", "pixal-multiview"))
    parser.add_argument("--source", choices=["auto", "hf", "modelscope"], default=os.environ.get("MODEL_SOURCE", "auto"))
    parser.add_argument("--kaggle-input", action="append", default=["/kaggle/input"])
    parser.add_argument("--verify-sha", action="store_true", help="verify SHA-256 where the manifest provides one")
    parser.add_argument("--list-only", action="store_true")
    args = parser.parse_args()

    manifest = json.loads(Path(args.manifest).read_text(encoding="utf-8"))
    profiles = manifest["profiles"]
    if args.profile not in profiles:
        print(f"Unknown profile {args.profile!r}. Choose one of: {', '.join(sorted(profiles))}", file=sys.stderr)
        return 2
    comfy_dir = Path(args.comfy_dir)
    model_ids = profiles[args.profile]["models"]
    if args.list_only:
        for model_id in model_ids:
            spec = manifest["models"][model_id]
            print(f"{model_id}\t{spec['target_dir']}/{spec['filename']}")
        return 0

    kaggle_roots = [Path(p) for p in args.kaggle_input]
    success = True
    for model_id in model_ids:
        success = ensure_model(model_id, manifest["models"][model_id], comfy_dir, args.source, kaggle_roots, args.verify_sha) and success
    print("All requested 3D models are ready." if success else "Some 3D models failed; fix the FAIL lines before starting ComfyUI.")
    return 0 if success else 1


if __name__ == "__main__":
    raise SystemExit(main())
