"""Exercise the project builder in an extracted Windows package and disposable profile.

Usage: python scripts/check_workspace_package.py <trusted-installer> <version> <output-dir>
Needs Node.js with a global WebSocket, WebView2, and 7-Zip. Does not install the package.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import socket
import subprocess
import tempfile


def digest(path):
    with path.open("rb") as source:
        return hashlib.file_digest(source, "sha256").hexdigest()


def check(installer, version, output, csv):
    installer = installer.resolve(strict=True)
    output.mkdir(parents=True, exist_ok=True)
    output = output.resolve()
    zip_tool = shutil.which("7z") or shutil.which("7za")
    if not zip_tool:
        common = Path(os.environ.get("ProgramData", "C:/ProgramData")) / "chocolatey/tools/7z.exe"
        if not common.is_file():
            raise RuntimeError("7-Zip not found")
        zip_tool = str(common)
    node = shutil.which("node")
    if not node:
        raise RuntimeError("Node.js not found")
    report = {"version": version, "installerSha256": digest(installer), "bytes": installer.stat().st_size}
    with tempfile.TemporaryDirectory(prefix="streamxr-builder-", ignore_cleanup_errors=True) as directory:
        root = Path(directory)
        subprocess.run([zip_tool, "x", "-bd", "-y", "-o" + str(root), str(installer)],
                       check=True, stdout=subprocess.DEVNULL)
        program = root / "streamxr.exe"
        report["executableSha256"] = digest(program)
        with socket.socket() as listener:
            listener.bind(("127.0.0.1", 0))
            port = listener.getsockname()[1]
        env = dict(os.environ, STREAMXR_PROFILE=root.name, STREAMXR_DATA_DIR=str(root / "data"),
                   WEBVIEW2_USER_DATA_FOLDER=str(root / "webview"),
                   WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS=f"--remote-debugging-address=127.0.0.1 --remote-debugging-port={port}")
        with subprocess.Popen([program, "--background-update"], cwd=root, env=env,
                              creationflags=subprocess.CREATE_NO_WINDOW) as client:
            try:
                probe = [node, str(Path(__file__).with_name("check_workspace_webview.mjs")),
                         str(port), version, str(output)]
                if csv:
                    fixture = root / "Проверка поставки.csv"
                    fixture.write_text("Отдел;Статус\nUX;Готово\nДанные;В работе\nUX;Готово\n", encoding="utf8")
                    probe.extend([str(fixture), str(root / "downloads")])
                subprocess.run(probe, check=True, timeout=180)
            finally:
                client.terminate()
                client.wait(timeout=15)
    (output / "package.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("installer", type=Path)
    parser.add_argument("version")
    parser.add_argument("output", type=Path)
    parser.add_argument("--csv", action="store_true", help="Also require the CSV, chart and KPI workflow")
    arguments = parser.parse_args()
    check(arguments.installer, arguments.version, arguments.output, arguments.csv)
