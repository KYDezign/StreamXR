"""Offline reference experiment with two pinned NVIDIA Auto Ontology modules.

Only this development command reads reference code. No network, app database,
user-supplied SQL, or model is involved. See docs/NVIDIA_PROBE.md for setup.
"""
import argparse
import hashlib
import json
from pathlib import Path
import sqlite3
import sys
import tempfile


REVISION = "9d6a8d69fea1348b1aa94a097aab592df64b3e49"
REPOSITORY = "https://github.com/NVIDIA/auto-ontology"
FILES = {
    "LICENSE": "f30c028cc160cd27972bf845c9e44c703201903d226cecaf827b39fbf8f61d5e",
    "auto_ontology/semantic/fk_values.py": "9d17c1d04bbb0905d0584bc0175672ffcdb6cbb8c0773f75ce71a68130aadd1b",
    "auto_ontology/utils/sample_values.py": "03d6875079fc375c89623055b2a694a6a50963efdee0306af6087b9c57cf0f16",
}


def verified_files(source):
    """Compare Git blob bytes, not autocrlf-converted working tree content."""
    result = {}
    for name, digest in FILES.items():
        path = source / name
        if not path.is_file() or path.is_symlink() or path.stat().st_size > 65536:
            raise ValueError(f"Missing or invalid upstream file: {name}")
        blob = path.read_bytes()
        if hashlib.sha256(blob).hexdigest() != digest:
            raise ValueError(f"SHA-256 mismatch: {name}")
        result[name] = blob
    return result


def examples():
    # The repeated id is intentional. Use a distinct-value sample, not the
    # row count, when checking whether a foreign key fits a candidate key.
    db = sqlite3.connect(":memory:")
    try:
        db.executescript("""
            CREATE TABLE asset(code TEXT PRIMARY KEY);
            CREATE TABLE component(code TEXT PRIMARY KEY);
            CREATE TABLE revision(asset_code TEXT);
        """)
        codes = [(f"A{i:02}",) for i in range(10)]
        db.executemany("INSERT INTO asset VALUES (?)", codes)
        db.executemany("INSERT INTO component VALUES (?)", codes)
        db.executemany("INSERT INTO revision VALUES (?)", codes[:-1] + [("Z99",), codes[0], (None,)])
        keys = [r[0] for r in db.execute("SELECT code FROM asset ORDER BY code")]
        other = [r[0] for r in db.execute("SELECT code FROM component ORDER BY code")]
        refs = [r[0] for r in db.execute(
            "SELECT DISTINCT asset_code FROM revision WHERE asset_code IS NOT NULL ORDER BY asset_code")]
    finally:
        db.close()
    # name, FK column, FK sample, target key sample, key limit,
    # expected containment, expected contains(), expected ambiguity.
    return [
        ("asset", "asset_code", refs[:-1], keys, 50, 1.0, True, False),
        ("other_identity", "asset_code", refs[:-1], other, 50, 1.0, True, False),
        ("orphan", "asset_code", refs, keys, 50, 0.9, True, False),
        ("outside_threshold", "asset_code", refs + ["ZZZ"], keys, 50, 9/11, False, False),
        ("truncated", "asset_code", refs, keys, len(keys), 1.0, True, False),
        ("missing", "asset_code", [], keys, 50, None, False, True),
        ("short", "status", [1, 2], [1, 2], 50, 1.0, True, True),
        ("display_name", "assetTitle", ["Alpha"], ["Alpha"], 50, 1.0, True, True),
        ("individual_codes", "asset_code", [" A01", "A02 "], keys, 50, 1.0, True, False),
        ("numeric_text", "asset_code", ["100", "102"], [100, 102], 50, 1.0, True, False),
    ]


def assess(module):
    results = []
    for key, name, fk, pk, limit, ratio, match, ambiguous in examples():
        actual = (module.containment(fk, pk, limit=limit), module.contains(fk, pk, limit=limit),
                  module.is_value_search_ambiguous(name, fk))
        if actual != (ratio, match, ambiguous):
            raise ValueError(f"Unexpected result for {key}: {actual!r}")
        results.append(dict(case=key, comparable_share=actual[0], contains=actual[1], ambiguous=actual[2]))
    return dict(repository=REPOSITORY, revision=REVISION, sha256=FILES,
                python=sys.version.split()[0], sqlite=sqlite3.sqlite_version,
                source="synthetic SQLite :memory:", module="auto_ontology.semantic.fk_values",
                threshold=module.MIN_CONTAINMENT, passed=len(results), cases=results)


def probe(source):
    if not (sys.flags.isolated and sys.flags.no_site and sys.dont_write_bytecode):
        raise ValueError("Use python -I -S -B tools/nvidia_probe.py --source DIR")
    if any(n == "auto_ontology" or n.startswith("auto_ontology.") for n in sys.modules):
        raise ValueError("Unexpected preloaded module")
    # Import the two hash-checked files in a clean namespace. Do not execute
    # arbitrary package initializers, plugins or other files from --source.
    files = verified_files(source)
    with tempfile.TemporaryDirectory(prefix="sx-reference-") as folder:
        for name, data in files.items():
            dest = Path(folder) / name
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(data)
        sys.path.append(folder)
        try:
            from auto_ontology.semantic import fk_values
            return assess(fk_values)
        finally:
            sys.path.remove(folder)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, required=True)
    args = parser.parse_args()
    result = probe(args.source)
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
