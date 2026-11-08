"""Сборка StreamXR: PyInstaller (папка dist/StreamXR) и установщик Inno Setup.

    python release/build.py            # приложение и установщик
    python release/build.py --no-installer
"""
import argparse
import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def sh(cmd):
    print(">", " ".join(str(c) for c in cmd))
    subprocess.run([str(c) for c in cmd], cwd=ROOT, check=True)


def find_iscc():
    found = shutil.which("ISCC")
    if found:
        return found
    for base in (os.environ.get("ProgramFiles(x86)"), os.environ.get("ProgramFiles"),
                 os.path.join(os.environ.get("LOCALAPPDATA", ""), "Programs")):
        if base:
            p = Path(base) / "Inno Setup 6" / "ISCC.exe"
            if p.exists():
                return str(p)
    return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--no-installer", action="store_true")
    args = ap.parse_args()

    version = (ROOT / "VERSION").read_text(encoding="utf-8").strip()
    sh([sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean", "--windowed",
        "--name", "StreamXR",
        "--add-data", "qml;qml", "--add-data", "assets;assets", "--add-data", "VERSION;.",
        "--hidden-import", "keyring.backends.Windows",
        "run_streamxr.py"])

    if args.no_installer:
        return
    iscc = find_iscc()
    if not iscc:
        print("Inno Setup 6 не найден (ISCC.exe). Установите его и повторите. "
              "Приложение собрано в dist/StreamXR.")
        return
    sh([iscc, "/DAppVersion=" + version, ROOT / "release" / "installer.iss"])
    print("Готово: release/out/StreamXR-Setup-%s.exe" % version)


if __name__ == "__main__":
    main()
