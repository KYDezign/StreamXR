"""Политика выпусков и Git для StreamXR."""
import argparse
import json
import os
import re
import subprocess
from pathlib import Path


def version_tuple(value):
    if not re.fullmatch(r"(?:0|[1-9]\d*)(?:\.(?:0|[1-9]\d*)){2}", value):
        raise ValueError(f"Некорректная версия {value}")
    return tuple(map(int, value.split(".")))


def next_version(value, kind):
    a, b, c = version_tuple(value)
    return {"patch": f"{a}.{b}.{c+1}", "minor": f"{a}.{b+1}.0", "major": f"{a+1}.0.0"}[kind]


def installed_version():
    exe = Path(os.environ.get("ProgramFiles", "C:/Program Files")) / "StreamXR" / "streamxr.exe"
    if not exe.exists():
        return None
    return subprocess.check_output(["powershell", "-NoProfile", "-Command",
        "(Get-Item -LiteralPath $env:SX_INSTALLED_BINARY).VersionInfo.ProductVersion"],
        env=dict(os.environ, SX_INSTALLED_BINARY=str(exe)), text=True).strip()


def obsolete(directory, installed):
    published = version_tuple(json.loads((directory / "LATEST.json").read_text(encoding="utf-8-sig"))["version"])
    packages = {}
    for path in directory.iterdir():
        m = re.fullmatch(r"StreamXR_(\d+\.\d+\.\d+)_x64-setup\.exe", path.name, re.I)
        if m and path.is_file() and not path.is_symlink():
            packages[version_tuple(m[1])] = path
    if published not in packages:
        raise ValueError("Нет установщика из манифеста выпуска")
    keep = {published}
    if installed:
        keep.add(version_tuple(installed))
    versions = sorted(packages, reverse=True)
    for base in tuple(keep):
        older = next((v for v in versions if v < base), None)
        if older:
            keep.add(older)
    for v in versions:
        if len(keep.intersection(packages)) >= 5:
            break
        keep.add(v)
    return [packages[v] for v in versions if v not in keep]


def trim(directory, apply=False):
    paths = obsolete(directory, installed_version())
    if apply:
        for path in paths:
            path.unlink()
    return paths


def git(*args):
    return subprocess.check_output(["git", *args], text=True, encoding="utf-8").strip()


def publish():
    branch = git("symbolic-ref", "--short", "HEAD")
    git("push", "origin", f"HEAD:refs/heads/{branch}")
    actual = git("ls-remote", "--heads", "origin", f"refs/heads/{branch}").split()
    if not actual or actual[0] != git("rev-parse", "HEAD"):
        raise RuntimeError("Удалённый SHA не подтверждён")
    print(branch, actual[0])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    cmds = parser.add_subparsers(dest="command", required=True)
    cleanup = cmds.add_parser("trim")
    cleanup.add_argument("--apply", action="store_true")
    ver = cmds.add_parser("version")
    ver.add_argument("current")
    ver.add_argument("kind", choices=["patch", "minor", "major"])
    commit = cmds.add_parser("commit")
    commit.add_argument("-m", required=True)
    commit.add_argument("files", nargs="+")
    cmds.add_parser("push")
    args = parser.parse_args()
    if args.command == "trim":
        for path in trim(Path(__file__).resolve().parent / "release", args.apply):
            print(path.name)
    elif args.command == "version":
        print(next_version(args.current, args.kind))
    else:
        if args.command == "commit":
            if not re.search("[А-Яа-яЁё]", args.m):
                parser.error("Нужно русскоязычное сообщение")
            if git("diff", "--cached", "--name-only"):
                parser.error("В индексе есть другие изменения")
            if git("symbolic-ref", "--short", "HEAD") in ("main", "master"):
                parser.error("Сначала создайте ветку поручения")
            git("--literal-pathspecs", "add", "--", *args.files)
            git("commit", "-m", args.m)
        publish()


if __name__ == "__main__":
    main()

