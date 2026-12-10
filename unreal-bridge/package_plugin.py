"""Build the project plugin from the same bridge shipped in the desktop application."""
import argparse
import json
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo


def package(output):
    root = Path(__file__).resolve().parent
    descriptor = root / "StreamXRBridge.uplugin"
    version = json.loads(descriptor.read_text(encoding="utf-8"))["VersionName"]
    bridge = (root / "streamxr_unreal.py").read_bytes()
    embedded = (root / "Content/Python/streamxr_unreal.py").read_bytes()
    if bridge.splitlines() != embedded.splitlines():
        raise ValueError("The standalone and bundled Unreal bridges differ")
    output.mkdir(parents=True, exist_ok=True)
    path = output / f"StreamXRBridge-{version}.zip"
    files = {descriptor.name: descriptor.read_bytes(),
             "Content/Python/init_unreal.py": (root / "Content/Python/init_unreal.py").read_bytes(),
             "Content/Python/streamxr_unreal.py": bridge}
    with ZipFile(path, "w") as archive:
        for name, data in files.items():
            info = ZipInfo("StreamXRBridge/" + name)
            archive.writestr(info, data.replace(b"\r\n", b"\n"), compress_type=ZIP_DEFLATED)
    return path


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    print(package(parser.parse_args().output))
