"""Политика выпусков и Git для StreamXR."""
import argparse
import hashlib
import shutil
import tempfile
from datetime import datetime
import json
import os
import re
import subprocess
import sys
from pathlib import Path


def version_tuple(value):
    if not re.fullmatch(r"(?:0|[1-9]\d*)(?:\.(?:0|[1-9]\d*)){2}", value):
        raise ValueError(f"Некорректная версия {value}")
    return tuple(map(int, value.split(".")))


def next_version(value, kind):
    a, b, c = version_tuple(value)
    return {"patch": f"{a}.{b}.{c+1}", "minor": f"{a}.{b+1}.0", "major": f"{a+1}.0.0"}[kind]


def installed_version():
    machine = Path(os.environ.get("ProgramFiles", "C:/Program Files")) / "StreamXR" / "streamxr.exe"
    local = os.environ.get("LOCALAPPDATA")
    user = Path(local) / "Programs" / "StreamXR" / "streamxr.exe" if local else None
    exe = user if user and user.is_file() else machine
    if not exe.exists():
        return None
    return subprocess.check_output(["powershell", "-NoProfile", "-Command",
        "(Get-Item -LiteralPath $env:SX_INSTALLED_BINARY).VersionInfo.ProductVersion"],
        env=dict(os.environ, SX_INSTALLED_BINARY=str(exe)), text=True).strip()


class MissingPublishedPackage(ValueError):
    """Retention requires a complete archive of both installation channels."""


def obsolete(directory, installed):
    published = {
        version_tuple(json.loads(manifest.read_text(encoding="utf-8-sig"))["version"])
        for manifest in (directory / "LATEST.json", directory / "LATEST_USER.json")
        if manifest.is_file()
    }
    packages = {}
    for path in directory.iterdir():
        m = re.fullmatch(r"StreamXR_(\d+\.\d+\.\d+)_x64-setup\.exe", path.name, re.I)
        if m and path.is_file() and not path.is_symlink():
            packages[version_tuple(m[1])] = path
    if not published:
        raise ValueError("Нет установщика из манифеста выпуска")
    missing = published.difference(packages)
    if missing:
        versions = ", ".join(".".join(map(str, version)) for version in sorted(missing))
        raise MissingPublishedPackage(f"Нет установщика из манифеста выпуска: {versions} ({directory})")
    keep = set(published)
    if installed:
        keep.add(version_tuple(installed))
    versions = sorted(packages, reverse=True)
    for base in sorted(keep, reverse=True):
        if len(keep.intersection(packages)) >= 5:
            break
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


def publish_verified_release(directory, installer, version, scope="perMachine"):
    """Публикует пакет после испытания сборки и затем применяет срок хранения."""
    directory = Path(directory)
    installer = Path(installer)
    version_tuple(version)
    name = f"StreamXR_{version}_x64-setup.exe"
    if installer.name != name or not installer.is_file() or installer.stat().st_size == 0:
        raise ValueError("Установщик не соответствует проверенной версии")
    installed = installed_version()
    manifest_path = directory / {"perMachine": "LATEST.json", "currentUser": "LATEST_USER.json"}[scope]
    destination = directory / name
    if manifest_path.exists():
        previous = json.loads(manifest_path.read_text(encoding="utf-8-sig"))
        if version_tuple(previous["version"]) > version_tuple(version):
            raise ValueError("Публикация понижает текущую версию")

    with installer.open("rb") as source:
        digest = hashlib.file_digest(source, "sha256").hexdigest()
    if destination.exists():
        with destination.open("rb") as existing:
            if hashlib.file_digest(existing, "sha256").hexdigest() != digest:
                raise ValueError("Для этой версии уже опубликован пакет с другой контрольной суммой")
    else:
        directory.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(dir=directory, suffix=".tmp", delete=False) as pending:
            package = Path(pending.name)
        try:
            shutil.copyfile(installer, package)
            package.replace(destination)
        finally:
            package.unlink(missing_ok=True)

    timestamp = datetime.now().astimezone().isoformat(timespec="seconds")
    note = {"version": version, "tested": True, "sha256": digest,
            "ts": timestamp, "file": name, "size": destination.stat().st_size, "install_scope": scope}
    with tempfile.NamedTemporaryFile(dir=directory, suffix=".tmp", delete=False) as pending:
        manifest = Path(pending.name)
    try:
        manifest.write_text(json.dumps(note, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        manifest.replace(manifest_path)
    finally:
        manifest.unlink(missing_ok=True)
    try:
        expired = obsolete(directory, installed)
    except MissingPublishedPackage as error:
        print(f"Пакет {version} опубликован. Очистка архива пропущена. {error}", file=sys.stderr)
        return note
    for old in expired:
        old.unlink()
    return note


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
