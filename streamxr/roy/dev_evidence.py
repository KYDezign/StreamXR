"""Local verification receipt. Never run shell commands supplied by reviewers."""
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[2]


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def fingerprint(root):
    paths = subprocess.check_output(
        ["git", "ls-files", "-co", "--exclude-standard", "-z", "--",
         "*.py", "*.pyw", "*.rs", "*.js", "*.jsx", "*.mjs", "*.toml", "*.lock",
         "*.json", "scripts/dev.sh", "README.md", "Makefile", "requirements/*.txt"],
        cwd=root, timeout=15, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    sha = hashlib.sha256()
    for name in sorted(set(paths.split(b"\0")) - {b""}):
        p = root / name.decode()
        sha.update(name + b"\0" + (digest(p) if p.is_file() else "-").encode())
    return sha.hexdigest()


def measure(folder):
    logs = {}
    counts = {}
    for tool, pattern in (
        ("node", r"\bpass (\d+)\s+\S+ fail 0\b"),
        ("python", r"Ran (\d+) tests? in [\d.]+s\s+OK\b"),
        ("rust", r"test result: ok\. (\d+) passed; 0 failed;"),
    ):
        path = folder / (tool + ".log")
        if not path.is_file() or path.resolve() != path or path.stat().st_size > 32*1024*1024:
            raise ValueError(tool)
        data = path.read_bytes()
        match = re.search(pattern, data.decode("utf8", "replace"))
        if not match or not int(match[1]):
            raise ValueError(tool)
        logs[tool] = hashlib.sha256(data).hexdigest()
        counts[tool] = int(match[1])
    return dict(logs=logs, counts=counts)


def verify(root):
    try:
        if not (root/"scripts/dev.sh").is_file() or "## Проверка" not in (root/"README.md").read_text(encoding="utf8"):
            raise ValueError()
        info = json.loads((root/"work/dev-last.json").read_text(encoding="utf8"))
        if not re.fullmatch(r"dev-test\.[a-zA-Z0-9]+", info["folder"]):
            raise ValueError()
        folder = root/"work"/info["folder"]
        evidence = measure(folder)
        if info["inputs"] != fingerprint(root) or info["results"] != evidence:
            raise ValueError()
        return True, "scripts/dev.sh · " + ", ".join(f"{k} {v}" for k,v in evidence["counts"].items()) + " · work/"+folder.name
    except (OSError, KeyError, TypeError, ValueError, subprocess.SubprocessError):
        return False, "Нет подтверждённого прогона для текущих исходников. Запустите bash scripts/dev.sh test."


if __name__ == "__main__":
    action, name = sys.argv[1:]
    folder = Path(name).resolve(strict=True)
    inputs = fingerprint(ROOT)
    if action == "start":
        (folder/"inputs").write_text(inputs)
    elif action == "finish" and (folder/"inputs").read_text() == inputs:
        receipt = dict(folder=folder.name, inputs=inputs, results=measure(folder), finished=int(time.time()))
        tmp = folder/"receipt.tmp"
        tmp.write_text(json.dumps(receipt, indent=2), encoding="utf8")
        tmp.replace(ROOT/"work/dev-last.json")
    else:
        sys.exit("Source files changed during verification")
