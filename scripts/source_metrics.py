"""Measure local sources without loading the application. Git identifies the base of a new report."""
import argparse
import ast
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys

if __package__:
    from . import version_sync
else:
    # Also support python -I scripts/source_metrics.py.
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import version_sync


ROOT = Path(__file__).resolve().parents[1]
START = "<!-- source_metrics:begin -->"
END = "<!-- source_metrics:end -->"
BRIDGE_SUFFIXES = {".py", ".h", ".cpp", ".cs", ".uplugin", ".md", ".js", ".mjs", ".json", ".html"}
SKIP = {"__pycache__", "Binaries", "Intermediate", "Saved", "node_modules", ".git", "target", "dist"}


def read(path):
    return path.read_text(encoding="utf-8-sig")


def load(path):
    return json.loads(read(path))


def inventory_files(folder, suffixes):
    if not folder.is_dir():
        raise ValueError(f"Missing source directory: {folder}")
    return [p for p in folder.rglob("*") if p.is_file() and p.suffix.lower() in suffixes
             and not SKIP.intersection(p.relative_to(folder).parts)]


def inventory(folder, suffixes):
    files = inventory_files(folder, suffixes)
    # Same convention as wc -l. An unterminated last line is not a newline.
    return {"files": len(files), "lf": sum(p.read_bytes().count(b"\n") for p in files)}


def source_digest(root):
    """Fingerprint exactly the inspected groups, independent of OS, checkout path and file dates."""
    paths = {root / name for name in (*version_sync.FILES, "LICENSE", "agents/factory.json",
                                      "tools/streamxr_mcp_server.js", "frontend/src-tauri/src/knowledge_seed.tool.json")}
    paths.update((root / "agents").glob("*.md"))
    paths.update((root / "skills").glob("*/SKILL.md"))
    paths.update(inventory_files(root / "frontend/src-tauri/src", {".rs"}))
    for bridge in ("blender", "unreal", "figma"):
        paths.update(inventory_files(root / f"{bridge}-bridge", BRIDGE_SUFFIXES))
    digest = hashlib.sha256()
    for path in sorted(paths, key=lambda p: p.relative_to(root).as_posix()):
        content = path.read_bytes().replace(b"\r\n", b"\n")
        digest.update(path.relative_to(root).as_posix().encode("utf-8") + b"\0")
        digest.update(hashlib.sha256(content).digest())
    return {"sha256": digest.hexdigest(), "input_files": len(paths)}


def identifiers(names, prefix):
    result = list(names)
    if not result or any(not isinstance(n, str) or not re.fullmatch(prefix + r"\w+", n) for n in result):
        raise ValueError(f"Empty or unrecognised registration in {prefix} catalogue")
    if len(result) != len(set(result)):
        raise ValueError(f"Duplicate registration in {prefix} catalogue")
    return sorted(result)


def python_tools(path, prefix):
    # Do not import editor modules. Their top-level code connects to the relay.
    tree = ast.parse(read(path))
    assignments = {name.id: node.value for node in tree.body if isinstance(node, ast.Assign)
                   for name in node.targets if isinstance(name, ast.Name)}
    tools = assignments["TOOLS"]
    if not isinstance(tools, ast.Dict):
        raise ValueError(f"Unsupported TOOLS declaration: {path}")
    names = identifiers((ast.literal_eval(k) for k in tools.keys), prefix)
    if prefix == "ue_":
        version = ast.literal_eval(assignments["VERSION"])
    else:
        version = ".".join(map(str, ast.literal_eval(assignments["bl_info"])["version"]))
    return names, version


def mcp_tools(source):
    """Read only literal top-level tool names, excluding comments, strings and nested schemas."""
    # Match complete strings first, so URLs and examples in descriptions stay opaque.
    pattern = r"""//[^\n]*|/\*.*?\*/|'(?:\\.|[^'\\])*'|"(?:\\.|[^"\\])*"|""" + r"\x60(?:\\.|[^\x60\\])*\x60|\w+|[^\s]"
    parts = [t for t in re.findall(pattern, source, re.S) if not t.startswith(("//", "/*"))]
    start, = [i+4 for i, t in enumerate(parts) if t == "const" and parts[i:i+4] == ["const", "TOOLS", "=", "["]]
    stack = ["["]
    names = []
    entries = 0
    for i in range(start, len(parts)):
        item = parts[i]
        if item == "{" and len(stack) == 1:
            entries += 1
        if stack == ["[", "{"] and item.strip("'\"") == "name" and parts[i+1] == ":":
            value = parts[i+2]
            if value[0] not in "'\"" or parts[i+3] not in (",", "}"):
                raise ValueError("Expected a literal MCP tool name")
            names.append(value[1:-1])
        if item in ("[", "{"):
            stack.append(item)
        elif item in ("]", "}"):
            if stack.pop() != {"]": "[", "}": "{"}[item]:
                raise ValueError("Malformed MCP catalogue")
            if not stack:
                if len(names) != entries:
                    raise ValueError("Incomplete MCP name list")
                return identifiers(names, "sx_")
        elif len(stack) == 1 and item != ",":
            raise ValueError("Non-literal MCP catalogue")
    raise ValueError("Unterminated MCP catalogue")


def match(pattern, source):
    values = re.findall(pattern, source, re.S)
    if len(values) != 1:
        raise ValueError(f"Expected exactly one declaration matching {pattern}")
    return values[0]


def measure(root=ROOT):
    src = root / "frontend/src-tauri/src"
    ue = root / "unreal-bridge"
    blender = root / "blender-bridge"
    rust = inventory(src, {".rs"})
    rust["without_main"] = rust["files"] - int((src / "main.rs").is_file())
    rust["test_attributes"] = sum(len(re.findall(r"(?m)^[ \t]*#\[test\]", read(p)))
                                  for p in src.rglob("*.rs") if not SKIP.intersection(p.relative_to(src).parts))
    handlers = match(r"tauri::generate_handler!\s*\[(.*?)\]", read(src / "lib.rs"))
    handlers = re.sub(r"//[^\n]*|/\*.*?\*/", "", handlers, flags=re.S)
    tauri = identifiers((part.strip().split("::")[-1] for part in handlers.split(",") if part.strip()), "")
    figma = match(r"fn figma_tools\(\).*?json!\((\[.*?\])\)\)", read(src / "figma_bridge.rs"))
    release = match(r"""const BRIDGE_RELEASE\s*=\s*['"]([^'"]+)['"]""", read(root / "figma-bridge/code.js"))
    standalone = ue / "streamxr_unreal.py"
    embedded = ue / "Content/Python/streamxr_unreal.py"
    unreal_tools, unreal_version = python_tools(standalone, "ue_")
    blender_tools, blender_version = python_tools(blender / "streamxr_blender.py", "blender_")
    seed = load(src / "knowledge_seed.tool.json")
    snapshot = seed["snapshot"]
    factory = load(root / "agents/factory.json")
    reviewed = [Path(name) for name in factory["reviewed"]]
    factory_roles = {p.stem for p in reviewed if p.parent == Path("agents") and p.suffix == ".md" and p.stem != "PRINCIPLES"}
    factory_skills = {p.parent.name for p in reviewed if p.parent.parent == Path("skills") and p.name == "SKILL.md"}
    roles = {p.stem for p in (root / "agents").glob("*.md") if p.name != "PRINCIPLES.md"}
    skills = {p.parent.name for p in (root / "skills").glob("*/SKILL.md")}
    return {
        **source_digest(root),
        "versions": version_sync.check(root),
        "license": read(root / "LICENSE").splitlines()[0].strip(),
        "frontend_license": load(root / "frontend/package.json").get("license", "—"),
        "rust": rust,
        "commands": {"MCP": mcp_tools(read(root / "tools/streamxr_mcp_server.js")),
                     "Unreal": unreal_tools, "Blender": blender_tools, "Tauri": tauri,
                     "Figma": identifiers((obj["name"] for obj in json.loads(figma)), "figma_")},
        "bridges": {name: inventory(root / f"{name}-bridge", BRIDGE_SUFFIXES)
                    for name in ("unreal", "blender", "figma")},
        "bridge_versions": {"Unreal": unreal_version, "Blender": blender_version, "Figma": release,
                            "StreamXRBridge.uplugin": load(ue / "StreamXRBridge.uplugin")["VersionName"],
                            "StreamXRMonitor.uplugin": load(ue / "Monitor/StreamXRMonitor/StreamXRMonitor.uplugin")["VersionName"]},
        "unreal_copies_match": read(standalone).splitlines() == read(embedded).splitlines(),
        "unreal_script_lf": standalone.read_bytes().count(b"\n"),
        "catalog": {"roles": len(roles), "skills": len(skills), "seed_files": len(seed["files"]),
                    "factory_roles": len(factory_roles), "factory_skills": len(factory_skills),
                    "seed_roles": len(snapshot["agents"]), "seed_skills": len(snapshot["skills"])},
    }


def markdown(data):
    ver = data["versions"]
    rust = data["rust"]
    cat = data["catalog"]
    rows = [("Версии исходников", ver["VERSION"] if len(set(ver.values())) == 1 else "РАСХОЖДЕНИЕ")]
    rows.extend((f"Инструменты {name}", len(data["commands"][name])) for name in ("MCP", "Unreal", "Blender", "Figma"))
    rows.extend([
        ("Обработчики команд Tauri", len(data["commands"]["Tauri"])),
        ("Rust · файлы / без main.rs / переводы строк", f"{rust['files']} / {rust['without_main']} / {rust['lf']}"),
        ("Атрибуты #[test] в Rust", rust["test_attributes"]),
        ("Роли · в каталоге / по перечню поставки / в стартовых данных", f"{cat['roles']} / {cat['factory_roles']} / {cat['seed_roles']}"),
        ("Навыки · в каталоге / по перечню поставки / в стартовых данных", f"{cat['skills']} / {cat['factory_skills']} / {cat['seed_skills']}"),
        ("Документы в стартовых данных", cat["seed_files"]),
        ("LICENSE / frontend/package.json", f"{data['license']} / {data['frontend_license']}"),
        ("Одна копия streamxr_unreal.py · переводы строк", data["unreal_script_lf"]),
        ("Совпадают ли две копии моста Unreal", "да" if data["unreal_copies_match"] else "нет"),
    ])
    for name, counts in data["bridges"].items():
        rows.append((f"{name}-bridge · файлы / переводы строк", f"{counts['files']} / {counts['lf']}"))
    rows.extend((f"Версия {name}", version) for name, version in data["bridge_versions"].items())
    return "\n".join(["| Показатель | Значение |", "|---|---:|"] + [f"| {name} | {value} |" for name, value in rows])


def update(body, rendered):
    if body.count(START) != 1 or body.count(END) != 1 or body.index(START) >= body.index(END):
        raise ValueError("Expected one source_metrics block in the report")
    return body.split(START)[0] + START + "\n" + rendered + "\n" + END + body.split(END)[1]


REPORTS = ("docs/VERIFIED.md", "docs/STATE_MEASURED.md")
COMMIT = r"(?:[a-f0-9]{40}|[a-f0-9]{64})"


def provenance(commit, data):
    return (f"Базовый коммит замера — {commit}\n\n"
            f"SHA-256 исходных данных ({data['input_files']} файлов) — {data['sha256']}")


def base_commit(root, data, existing, args):
    if args.base_commit:
        if not args.write or not re.fullmatch(COMMIT, args.base_commit):
            raise ValueError("--base-commit requires --write and a full lowercase Git object ID")
        return args.base_commit
    # Keep the base recorded for this exact input set, even after committing the report itself.
    found = re.search(r"Базовый коммит замера — (" + COMMIT + r")\s", existing)
    if found and provenance(found[1], data) in existing:
        return found[1]
    if args.check:
        raise ValueError("Missing or stale measurement. Run python scripts/source_metrics.py --write")
    result = subprocess.run(["git", "rev-parse", "--verify", "HEAD"], cwd=root,
                            text=True, capture_output=True, timeout=10)
    if result.returncode or not re.fullmatch(COMMIT, result.stdout.strip()):
        raise ValueError("Cannot determine Git HEAD. For an export use --write --base-commit <full SHA>")
    return result.stdout.strip()


def refresh_reports(root, data, commit, write):
    stamp = provenance(commit, data)
    lines = [stamp + "\n\n" + markdown(data),
             stamp + "\n\n" + f"Версия приложения — {data['versions']['VERSION']}. "
             "Все семь полей версии и запись в CHANGELOG.md согласованы. "
             "Проверка относится к исходникам. Сведения о сборках и запуске приведены отдельно."]
    changes = {}
    for name, rendered in zip(REPORTS, lines, strict=True):
        path = root / name
        existing = read(path)
        expected = update(existing, rendered)
        if expected != existing:
            changes[path] = expected
    if changes and not write:
        print("Stale reports: " + ", ".join(p.name for p in changes) +
              ". Run python scripts/source_metrics.py --write", file=sys.stderr)
        return 1
    for path, body in changes.items():
        path.write_text(body, encoding="utf-8", newline="\n")
    print("Source metrics match both reports", commit, data["sha256"])
    return 0


def main(argv=None, root=ROOT):
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--json", action="store_true", help="include tool names and individual manifest versions")
    mode.add_argument("--write", action="store_true", help="refresh both generated report blocks")
    mode.add_argument("--check", action="store_true", help="fail on drift in either report without writing")
    parser.add_argument("--base-commit", help="full base commit ID for a source export without .git")
    args = parser.parse_args(argv)
    data = measure(root)
    if len(set(data["versions"].values())) != 1:
        print("Source versions disagree: " + str(data["versions"]), file=sys.stderr)
        return 1
    if not data["unreal_copies_match"] or data["bridge_versions"]["Unreal"] != data["bridge_versions"]["StreamXRBridge.uplugin"]:
        print("Unreal source, embedded copy or descriptor versions disagree", file=sys.stderr)
        return 1
    try:
        commit = base_commit(root, data, read(root / REPORTS[0]), args)
    except ValueError as error:
        print(str(error), file=sys.stderr)
        return 1
    if args.json:
        print(json.dumps({**data, "base_commit": commit}, indent=2, sort_keys=True))
    elif args.write or args.check:
        return refresh_reports(root, data, commit, args.write)
    else:
        print(provenance(commit, data), markdown(data), sep="\n\n")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (OSError, SyntaxError, ValueError, KeyError, IndexError, TypeError) as error:
        sys.exit(f"Cannot measure source tree: {error}")
