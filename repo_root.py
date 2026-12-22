"""Repository discovery for the standalone StreamXR maintenance commands."""
import os
from pathlib import Path


def repository_root():
    cwd = Path.cwd()
    config = cwd / "data" / "repo-root.txt"
    value = os.environ.get("STREAMXR_REPO", "").strip()
    if not value and config.is_file():
        value = config.read_text(encoding="utf-8-sig").strip()
    root = (cwd / value).resolve()
    if not (root / "frontend/src-tauri/tauri.conf.json").is_file():
        raise FileNotFoundError(f"Укажите корень СТРИМа через STREAMXR_REPO или {config}")
    return root
