#!/usr/bin/env python3
import os, shutil, subprocess, sys, threading, time, urllib.request
from pathlib import Path

REPO_URL=os.environ.get("REPO_URL", "").strip()
KIT_DIR=Path(os.environ.get("KIT_DIR", "/kaggle/working/comfyui-gpu-kit"))
COMFY_DIR=Path(os.environ.get("COMFY_DIR", "/tmp/ComfyUI"))
OUTPUT_BACKUP_DIR=Path(os.environ.get("OUTPUT_BACKUP_DIR", "/kaggle/working/comfyui-output"))
PORT=os.environ.get("PORT", "8188")
HF_URL="https://huggingface.co/stabilityai/stable-diffusion-xl-base-1.0/resolve/main/sd_xl_base_1.0.safetensors"

def run(cmd, cwd=None):
    print("+", " ".join(map(str, cmd)), flush=True)
    subprocess.run(cmd, cwd=cwd, check=True)

def ensure_kit():
    if (KIT_DIR/"workflows").exists():
        return
    if not REPO_URL:
        raise SystemExit("Set REPO_URL to your GitHub repository first.")
    if KIT_DIR.exists():
        shutil.rmtree(KIT_DIR)
    run(["git", "clone", "--depth", "1", REPO_URL, str(KIT_DIR)])

def ensure_comfy():
    if not (COMFY_DIR/".git").exists():
        run(["git", "clone", "--depth", "1", "https://github.com/comfyanonymous/ComfyUI.git", str(COMFY_DIR)])
    for d in ["models/checkpoints", "models/loras", "models/controlnet", "models/vae", "input", "output", "user/default/workflows"]:
        (COMFY_DIR/d).mkdir(parents=True, exist_ok=True)
    marker=Path("/tmp/comfyui_deps_installed")
    if marker.exists():
        print("ComfyUI dependencies already installed; skipping pip install.", flush=True)
        return
    req=(COMFY_DIR/"requirements.txt").read_text().splitlines()
    filtered=[line for line in req if not line.lower().startswith(("torch==", "torch>=", "torch<=", "torch~=", "torchvision", "torchaudio"))]
    Path("/tmp/comfyui_requirements_filtered.txt").write_text("\n".join(filtered)+"\n")
    run([sys.executable, "-m", "pip", "install", "-q", "-r", "/tmp/comfyui_requirements_filtered.txt"])
    run([sys.executable, "-m", "pip", "install", "-q", "torchsde"])
    marker.write_text("ok")

def ensure_checkpoint():
    target=COMFY_DIR/"models/checkpoints/sd_xl_base_1.0.safetensors"
    if target.exists() and target.stat().st_size > 5_000_000_000:
        return
    candidates=[]
    input_dir=Path("/kaggle/input")
    if input_dir.exists():
        candidates += list(input_dir.rglob("sd_xl_base_1.0.safetensors"))
        candidates += [p for p in input_dir.rglob("*.safetensors") if p.stat().st_size > 5_000_000_000]
    if candidates:
        src=candidates[0]
        print(f"Linking checkpoint from Kaggle input: {src}")
        if target.exists() or target.is_symlink():
            target.unlink()
        target.symlink_to(src)
        return
    print("Downloading SDXL checkpoint from Hugging Face...")
    urllib.request.urlretrieve(HF_URL, target)

def copy_workflows():
    for wf in (KIT_DIR/"workflows").glob("*.json"):
        shutil.copy(wf, COMFY_DIR/"user/default/workflows"/wf.name)
        print(f"Workflow ready: {wf.name}")

def ensure_cloudflared():
    exe=Path("/tmp/cloudflared")
    if exe.exists():
        return exe
    run(["wget", "-q", "https://github.com/cloudflare/cloudflared/releases/latest/download/cloudflared-linux-amd64", "-O", str(exe)])
    exe.chmod(0o755)
    return exe

def backup_outputs():
    src=COMFY_DIR/"output"
    while True:
        try:
            OUTPUT_BACKUP_DIR.mkdir(parents=True, exist_ok=True)
            if src.exists():
                for p in src.rglob("*"):
                    if p.is_file():
                        dst=OUTPUT_BACKUP_DIR/p.relative_to(src)
                        dst.parent.mkdir(parents=True, exist_ok=True)
                        if not dst.exists() or dst.stat().st_size != p.stat().st_size:
                            shutil.copy2(p, dst)
        except Exception as e:
            print(f"Output backup warning: {e}", flush=True)
        time.sleep(30)

def run_tunnel(cloudflared):
    for attempt in range(1, 6):
        print(f"Starting temporary tunnel (attempt {attempt}/5). Copy the trycloudflare.com URL into your browser.", flush=True)
        result=subprocess.run([str(cloudflared), "tunnel", "--url", f"http://127.0.0.1:{PORT}"], check=False)
        print(f"cloudflared exited with code {result.returncode}.", flush=True)
        if attempt < 5:
            print("Waiting 60 seconds before retrying the tunnel...", flush=True)
            time.sleep(60)

def comfy_ok():
    try:
        urllib.request.urlopen(f"http://127.0.0.1:{PORT}", timeout=2)
        return True
    except Exception:
        return False

def main():
    ensure_kit()
    ensure_comfy()
    ensure_checkpoint()
    copy_workflows()
    if comfy_ok():
        print("ComfyUI already running; reusing it.", flush=True)
    else:
        subprocess.Popen([sys.executable, "main.py", "--listen", "0.0.0.0", "--port", PORT], cwd=COMFY_DIR)
        for _ in range(60):
            if comfy_ok():
                break
            time.sleep(2)
    print(f"ComfyUI local URL: http://127.0.0.1:{PORT}", flush=True)
    threading.Thread(target=backup_outputs, daemon=True).start()
    print(f"Outputs will also be copied to {OUTPUT_BACKUP_DIR}", flush=True)
    cloudflared=ensure_cloudflared()
    run_tunnel(cloudflared)

if __name__ == "__main__":
    main()
