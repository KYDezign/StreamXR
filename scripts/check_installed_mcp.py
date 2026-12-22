"""Run the read-only installed MCP probe with an in-memory, per-process bearer."""
import os
from pathlib import Path
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from streamxr.runtime.figma_mcp_auth import local_key


def main():
    node = shutil.which("node")
    if not node:
        raise SystemExit("Node.js не найден.")
    env = os.environ.copy()
    env["STREAMXR_MCP_BEARER"] = local_key()
    return subprocess.run([node, str(ROOT / "scripts/check_installed_mcp.mjs")],
                          env=env, check=False).returncode


if __name__ == "__main__":
    raise SystemExit(main())
