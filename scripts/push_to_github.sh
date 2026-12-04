#!/usr/bin/env bash
set -euo pipefail
KIT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$KIT_DIR"
if [ -z "${REPO_URL:-}" ]; then
  echo "Set REPO_URL first, for example:"
  echo "REPO_URL=https://github.com/<user>/<repo>.git bash scripts/push_to_github.sh"
  exit 1
fi
if [ ! -d .git ]; then
  git init
fi
git add .
git commit -m "Add ComfyUI GPU combo kit" || echo "Nothing new to commit."
if git remote get-url origin >/dev/null 2>&1; then
  git remote set-url origin "$REPO_URL"
else
  git remote add origin "$REPO_URL"
fi
git branch -M main
git push -u origin main
