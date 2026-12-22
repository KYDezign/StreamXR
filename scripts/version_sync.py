"""Check or refresh StreamXR release metadata from VERSION. Requires Python 3.11+."""
import argparse
import json
from pathlib import Path
import re
import sys
import tomllib

ROOT = Path(__file__).resolve().parents[1]
PACKAGE = "frontend/package.json"
LOCK = "frontend/package-lock.json"
TAURI = "frontend/src-tauri/tauri.conf.json"
CARGO = "frontend/src-tauri/Cargo.toml"
CARGO_LOCK = "frontend/src-tauri/Cargo.lock"
FILES = ("VERSION", PACKAGE, LOCK, TAURI, CARGO, CARGO_LOCK, "CHANGELOG.md")
SEMVER = r"(?:0|[1-9][0-9]*)(?:\.(?:0|[1-9][0-9]*)){2}"


def _unique(items):
    result = dict(items)
    if len(result) != len(items):
        raise ValueError("Duplicate JSON key")
    return result


def _json_version(text, keys, version):
    """Locate a string by its object path without rewriting npm dependencies or whitespace."""
    decoder = json.JSONDecoder(object_pairs_hook=_unique)
    obj = decoder.decode(text)
    whitespace = re.compile(r"\s*")
    pos = 0
    for target in keys:
        obj = obj[target]
        pos = text.index("{", pos) + 1
        while True:
            key, pos = decoder.raw_decode(text, whitespace.match(text, pos).end())
            pos = whitespace.match(text, text.index(":", pos) + 1).end()
            if key == target:
                break
            _, end = decoder.raw_decode(text, pos)
            pos = text.index(",", end) + 1
    if not isinstance(obj, str):
        raise ValueError("Expected a JSON version string")
    _, end = decoder.raw_decode(text, pos)
    return obj, text if obj == version else text[:pos] + json.dumps(version) + text[end:]


def _cargo_version(text, version, name=None):
    """Edit only [package] or the single local [[package]] matching the application."""
    parsed = tomllib.loads(text)
    if name is None:
        own = parsed["package"]
        header = r"\[package\]"
    else:
        own, = [p for p in parsed["package"] if p["name"] == name and "source" not in p]
        header = r"\[\[package\]\]"
    old = own["version"]
    if not isinstance(old, str):
        raise ValueError("Expected a Cargo version string")
    if old == version:
        return old, text
    for section in re.finditer(r"(?ms)^[ \t]*" + header + r"[ \t]*(?:#[^\n]*)?\r?\n.*?(?=^[ \t]*\[|\Z)", text):
        part = section.group()
        if name is not None and tomllib.loads(part)["package"][0] != own:
            continue
        updated, count = re.subn(
            r"""(?m)^([ \t]*version[ \t]*=[ \t]*)(["'])([^"'\r\n]*)\2""",
            lambda m: m[1] + m[2] + version + m[2], part)
        result = text[:section.start()] + updated + text[section.end():]
        own["version"] = version
        if count == 1 and tomllib.loads(result) == parsed:
            return old, result
        break
    raise ValueError("Cannot safely locate Cargo application version")


def _changelog(text, version):
    releases = list(re.finditer(r"(?m)^## \[(" + SEMVER + r")\](?=\s|$)", text))
    found = [i for i, match in enumerate(releases) if match[1] == version]
    if found == [0]:
        return text
    if found:
        raise ValueError("VERSION already occurs in CHANGELOG history. Check the release order.")
    newline = "\r\n" if "\r\n" in text else "\n"
    pos = releases[0].start() if releases else len(text)
    gap = "" if not pos or text[:pos].endswith(newline * 2) else newline * 2
    return text[:pos] + gap + f"## [{version}]" + newline * 2 + text[pos:]


def plan(root=ROOT):
    """Validate every input before writing. Retain the original encoding and line endings."""
    raw = {name: (root / name).read_bytes() for name in FILES}
    files = {name: body.decode("utf-8-sig") for name, body in raw.items()}
    version = files["VERSION"].strip()
    if not re.fullmatch(SEMVER, version):
        raise ValueError("VERSION must contain exactly a numeric major.minor.patch release")
    values = {"VERSION": version}
    for path in (PACKAGE, LOCK, TAURI):
        values[Path(path).name], files[path] = _json_version(files[path], ("version",), version)
    values['package-lock.json / packages[""]'], files[LOCK] = _json_version(
        files[LOCK], ("packages", "", "version"), version)
    name = tomllib.loads(files[CARGO])["package"]["name"]
    values["Cargo.toml"], files[CARGO] = _cargo_version(files[CARGO], version)
    values["Cargo.lock"], files[CARGO_LOCK] = _cargo_version(files[CARGO_LOCK], version, name)
    files["CHANGELOG.md"] = _changelog(files["CHANGELOG.md"], version)
    changes = {}
    for path, text in files.items():
        updated = text.encode("utf-8-sig" if raw[path].startswith(b"\xef\xbb\xbf") else "utf-8")
        if updated != raw[path]:
            changes[path] = updated
    return values, changes


def check(root=ROOT):
    values, changes = plan(root)
    if changes:
        raise ValueError("Out of sync with VERSION: " + ", ".join(changes)
                         + ". Run python scripts/version_sync.py --write")
    return values


def main(argv=None, root=ROOT):
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--check", action="store_true", help="fail on drift without writing")
    mode.add_argument("--write", action="store_true", help="sync metadata, preserving release history")
    args = parser.parse_args(argv)
    try:
        if args.write:
            _, changes = plan(root)
            for path, data in changes.items():
                (root / path).write_bytes(data)
                print("Updated", path)
        print("Release metadata matches VERSION", check(root)["VERSION"])
    except (OSError, ValueError, TypeError, KeyError) as error:
        print("Version sync failed:", error, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
