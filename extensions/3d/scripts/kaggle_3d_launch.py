#!/usr/bin/env python3
"""Kaggle launcher for the ComfyUI 3D extension.

Run this from a Kaggle Notebook with GPU and Internet enabled. It prepares a
fresh ComfyUI checkout in /tmp, links or downloads the selected 3D profile,
copies the packaged workflows, starts ComfyUI, backs up 3D outputs to
/kaggle/working, and opens a temporary tunnel.
"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
import threading
import time
import urllib.request
from pathlib import Path

EXT_DIR = Path(__file__).resolve().parents[1]
COMFY_DIR = Path(os.environ.get("COMFY_DIR", "/tmp/ComfyUI"))
PROFILE = os.environ.get("PROFILE", "pixal-multiview")
PORT = os.environ.get("PORT", "8188")
OUTPUT_BACKUP_DIR = Path(os.environ.get("OUTPUT_BACKUP_DIR", "/kaggle/working/comfyui-3d-output"))
COMFY_REPO = "https://github.com/comfyanonymous/ComfyUI.git"


def run(cmd: list[str], cwd: Path | None = None) -> None:
    print("+", " ".join(cmd), flush=True)
    subprocess.run(cmd, cwd=cwd, check=True)


def ensure_comfy() -> None:
    if not (COMFY_DIR / ".git").exists():
        run(["git", "clone", "--depth", "1", COMFY_REPO, str(COMFY_DIR)])
    marker = Path("/tmp/comfyui_3d_deps_installed")
    if marker.exists():
        print("ComfyUI dependencies already installed; skipping pip install.", flush=True)
        return
    requirements = []
    for line in (COMFY_DIR / "requirements.txt").read_text(encoding="utf-8").splitlines():
        lowered = line.strip().lower()
        if lowered.startswith(("torch==", "torch>=", "torch<=", "torch~=", "torchvision", "torchaudio")):
            continue
        requirements.append(line)
    req_path = Path("/tmp/comfyui_3d_requirements.txt")
    req_path.write_text("\n".join(requirements) + "\n", encoding="utf-8")
    run([sys.executable, "-m", "pip", "install", "-q", "-r", str(req_path)])
    run([sys.executable, "-m", "pip", "install", "-q", "huggingface_hub"])
    marker.write_text("ok", encoding="utf-8")


def install_extension_and_models() -> None:
    run([sys.executable, str(EXT_DIR / "scripts/install_3d_extension.py"), "--comfy-dir", str(COMFY_DIR), "--profile", PROFILE])
    run([sys.executable, str(EXT_DIR / "scripts/install_custom_nodes.py"), "--comfy-dir", str(COMFY_DIR), "--profile", PROFILE])
    run(
        [
            sys.executable,
            str(EXT_DIR / "scripts/download_3d_models.py"),
            "--comfy-dir",
            str(COMFY_DIR),
            "--profile",
            PROFILE,
            "--source",
            "hf",
        ]
    )
    run(
        [
            sys.executable,
            str(EXT_DIR / "scripts/preflight_3d.py"),
            "--comfy-dir",
            str(COMFY_DIR),
            "--profile",
            PROFILE,
            "--require-gpu",
        ]
    )


def comfy_ok() -> bool:
    try:
        urllib.request.urlopen(f"http://127.0.0.1:{PORT}", timeout=2)
        return True
    except Exception:
        return False


def backup_once() -> None:
    targets = [
        (COMFY_DIR / "output", OUTPUT_BACKUP_DIR),
        (COMFY_DIR / "input", OUTPUT_BACKUP_DIR / "input_backup"),
    ]
    suffixes = {".glb", ".obj", ".stl", ".ply", ".png", ".jpg", ".jpeg", ".webp", ".json"}
    now = time.time()
    for src, dst_root in targets:
        if not src.exists():
            continue
        for path in src.rglob("*"):
            if not path.is_file() or path.suffix.lower() not in suffixes:
                continue
            stat = path.stat()
            if now - stat.st_mtime < 2:
                continue
            dst = dst_root / path.relative_to(src)
            dst.parent.mkdir(parents=True, exist_ok=True)
            if not dst.exists() or dst.stat().st_size != stat.st_size or abs(dst.stat().st_mtime - stat.st_mtime) > 1:
                shutil.copy2(path, dst)


def backup_outputs() -> None:
    while True:
        try:
            backup_once()
        except Exception as exc:
            print(f"Output backup warning: {exc}", flush=True)
        time.sleep(10)


def ensure_cloudflared() -> Path:
    exe = Path("/tmp/cloudflared")
    if exe.exists():
        return exe
    run(["wget", "-q", "https://github.com/cloudflare/cloudflared/releases/latest/download/cloudflared-linux-amd64", "-O", str(exe)])
    exe.chmod(0o755)
    return exe


def run_tunnel(cloudflared: Path) -> None:
    for attempt in range(1, 6):
        print(f"Starting temporary tunnel (attempt {attempt}/5). Copy the trycloudflare.com URL into your browser.", flush=True)
        result = subprocess.run([str(cloudflared), "tunnel", "--url", f"http://127.0.0.1:{PORT}"], check=False)
        print(f"cloudflared exited with code {result.returncode}.", flush=True)
        if attempt < 5:
            print("Waiting 60 seconds before retrying the tunnel...", flush=True)
            time.sleep(60)


def main() -> int:
    ensure_comfy()
    install_extension_and_models()
    if os.environ.get("EXPORT_CACHE") == "1":
        run(
            [
                sys.executable,
                str(EXT_DIR / "scripts/export_kaggle_cache.py"),
                "--comfy-dir",
                str(COMFY_DIR),
                "--profile",
                PROFILE,
            ]
        )
        print("Cache export finished. Save this Notebook version, then add its output as data input in later 3D notebooks.", flush=True)
        return 0
    if comfy_ok():
        print("ComfyUI already running; reusing it.", flush=True)
    else:
        proc = subprocess.Popen([sys.executable, "main.py", "--listen", "0.0.0.0", "--port", PORT], cwd=COMFY_DIR)
        # ComfyUI-3D-Pack imports many modules; first startup can take several minutes.
        for attempt in range(450):
            if comfy_ok():
                break
            if proc.poll() is not None:
                print(f"ComfyUI exited during startup with code {proc.returncode}; check the Notebook output above.", file=sys.stderr)
                return 1
            if attempt and attempt % 30 == 0:
                print(f"Waiting for ComfyUI startup ({attempt * 2}s elapsed)...", flush=True)
            time.sleep(2)
    if not comfy_ok():
        print("ComfyUI did not become ready within 15 minutes; check the Notebook output above.", file=sys.stderr)
        return 1
    print(f"ComfyUI local URL: http://127.0.0.1:{PORT}", flush=True)
    print(f"3D outputs will also be copied to {OUTPUT_BACKUP_DIR}", flush=True)
    threading.Thread(target=backup_outputs, daemon=True).start()
    run_tunnel(ensure_cloudflared())
    try:
        backup_once()
        print(f"Final backup copied to {OUTPUT_BACKUP_DIR}. Save this Notebook version to keep it.", flush=True)
    except Exception as exc:
        print(f"Final backup warning: {exc}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
