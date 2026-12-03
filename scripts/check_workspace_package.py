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


def run_webview(program, node, root, version, output, csv_args, phase, access):
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        port = listener.getsockname()[1]
    env = dict(os.environ, STREAMXR_PROFILE=root.name, STREAMXR_DATA_DIR=str(root / "data"),
               WEBVIEW2_USER_DATA_FOLDER=str(root / "webview"),
               WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS=f"--remote-debugging-address=127.0.0.1 --remote-debugging-port={port}")
    probe = [node, str(Path(__file__).with_name("check_workspace_webview.mjs")),
             str(port), version, str(output), *csv_args, *([phase] if phase else []), *(["--access"] if access else [])]
    with subprocess.Popen([program, "--background-update"], cwd=root, env=env,
                          creationflags=subprocess.CREATE_NO_WINDOW) as client:
        try:
            subprocess.run(probe, check=True, timeout=180)
            # The probe clicks the packaged application's close button. A timed-out
            # process is a failed cold start, even if the cleanup below succeeds.
            if client.wait(timeout=18) != 0:
                raise RuntimeError("The isolated StreamXR exited with an error")
            return client.pid
        finally:
            if client.poll() is None:
                client.terminate()
                client.wait(timeout=15)


def check(installer, version, output, csv, history, interactions, access, figma_sessions=False):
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
        csv_args = []
        if csv or history or interactions or access:
            fixture = root / "Проверка поставки.csv"
            fixture.write_text("Отдел;Статус\nUX;Готово\nДанные;В работе\nUX;Готово\n", encoding="utf8")
            csv_args = [str(fixture), str(root / "downloads")]
        if figma_sessions:
            csv_args = ["", str(root / "data" / "stream-core" / "mcp")]
            phases = ["figma-sessions"]
        elif access:
            phases = ["prepare-history", "prepare-interactions", "prepare-access", "verify-access"]
        elif interactions:
            phases = ["prepare-history", "prepare-interactions", "verify-interactions"]
        else:
            phases = ["prepare-history", "verify-history"] if history else [None]
        report["isolatedProcesses"] = [
            run_webview(program, node, root, version, output, csv_args, phase, access)
            for phase in phases
        ]
    (output / "package.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("installer", type=Path)
    parser.add_argument("version")
    parser.add_argument("output", type=Path)
    parser.add_argument("--csv", action="store_true", help="Also require the CSV, chart and KPI workflow")
    parser.add_argument("--history", action="store_true", help="Verify CSV and two-way history restore across complete app restarts")
    parser.add_argument("--interactions", action="store_true", help="Also check chart-driven filters and portable thresholds across three app launches")
    parser.add_argument("--access", action="store_true", help="Also verify owner, editor and viewer using distinct disposable projects")
    parser.add_argument("--figma-sessions", action="store_true", help="Check packaged Figma read routing with simulated editor responses in an isolated WebView")
    arguments = parser.parse_args()
    if arguments.figma_sessions and any((arguments.csv, arguments.history, arguments.interactions, arguments.access)):
        parser.error("--figma-sessions runs a separate editor scenario")
    check(arguments.installer, arguments.version, arguments.output, arguments.csv, arguments.history,
          arguments.interactions, arguments.access, arguments.figma_sessions)
