"""Build the project plugin from the same bridge shipped in the desktop application."""
import argparse
import json
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo


def package(output, monitor=False):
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
    if monitor:
        path = output / f"StreamXRBridge-{version}-Editor.zip"
    with ZipFile(path, "w") as archive:
        for name, data in files.items():
            info = ZipInfo("StreamXRBridge/" + name)
            archive.writestr(info, data.replace(b"\r\n", b"\n"), compress_type=ZIP_DEFLATED)
        if monitor:
            module = root / "Monitor/StreamXRMonitor"
            for source in sorted(module.rglob("*")):
                if source.is_file() and (source.suffix == ".uplugin" or
                        (source.relative_to(module).parts[0] == "Source" and source.suffix in {".cs", ".h", ".cpp"})):
                    archive.writestr(ZipInfo("StreamXRMonitor/" + source.relative_to(module).as_posix()),
                                     source.read_bytes(), compress_type=ZIP_DEFLATED)
    return path


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--monitor", action="store_true", help="Include optional UE editor module source")
    args = parser.parse_args()
    print(package(args.output, args.monitor))
