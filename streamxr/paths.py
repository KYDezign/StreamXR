import os
import sys
from pathlib import Path


def root() -> Path:
    """Корень ресурсов: репозиторий в разработке, папка PyInstaller в сборке."""
    if getattr(sys, "frozen", False):
        return Path(getattr(sys, "_MEIPASS", Path(sys.executable).parent))
    return Path(__file__).resolve().parent.parent


def qml_dir() -> Path:
    return root() / "qml"


def user_dir() -> Path:
    base = os.environ.get("APPDATA") or str(Path.home())
    p = Path(base) / "StreamXR"
    p.mkdir(parents=True, exist_ok=True)
    return p


def log_dir() -> Path:
    p = user_dir() / "logs"
    p.mkdir(parents=True, exist_ok=True)
    return p
