"""Assemble the Windows-only, isolated Python runtime required by the Figma course."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import sysconfig
import tempfile
import zipfile


ROOT = Path(__file__).resolve().parents[1]
STAGE = ROOT / "frontend/src-tauri/target/figma-course"
MANIFEST = "course-files.json"


def sha(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def workers():
    package = ROOT / "streamxr"
    files = [package / name for name in (
        "__init__.py", "config.py", "paths.py", "providers/__init__.py", "providers/base.py",
        "runtime/__init__.py", "runtime/base.py", "runtime/learning_evidence.py",
        "runtime/course_mentor.py", "runtime/course_mentor_dispatch.py", "runtime/course_mentor_mcp.py",
        "runtime/figma_activity_model.json", "runtime/figma_course_rules.json", "runtime/figma_course_progress.html",
    )]
    files.extend(sorted((package / "runtime").glob("figma_*.py")))
    required = {"figma_community_course.py", "figma_course_progress.py", "figma_course_practice.py", "figma_course_model.py", "figma_course_grid.py", "figma_lesson_journal.py",
                "figma_course_variables.py", "figma_course_sources.py", "figma_course_reviewer.py", "figma_course_reflow.py"}
    if not required.issubset({path.name for path in files}):
        raise ValueError("Не собран комплект чтения, практики и отображения курса Figma")
    return {file.relative_to(ROOT).as_posix(): file for file in files}


def stage_runtime():
    if os.name != "nt" or sys.version_info < (3, 11):
        raise ValueError("Для упаковки курса нужен Windows CPython x64 версии 3.11 или новее")
    if sys.maxsize <= 2 ** 32:
        raise ValueError("Архитектура Python должна быть x64")
    base = Path(sys.base_prefix)
    tag = f"python{sys.version_info.major}{sys.version_info.minor}"
    inputs = workers()
    inputs.update({f"python/{name}": base / name for name in ("python.exe", tag + ".dll", "LICENSE.txt")})
    inputs.update({"python/" + f.name: f for f in base.glob("vcruntime*.dll")})
    dlls = base / "DLLs"
    for file in sorted(dlls.iterdir()):
        if file.suffix.lower() not in {".pyd", ".dll"} or file.name.startswith(("_test", "_ctypes_test", "_tkinter", "_remote_debug", "tcl", "tk")):
            continue
        inputs["python/" + file.name] = file
    stdlib = Path(sysconfig.get_path("stdlib"))
    skip = {"site-packages", "__pycache__", "test", "tests", "idlelib", "tkinter", "ensurepip", "turtledemo", "venv"}
    modules = {}
    for directory, subdirs, names in os.walk(stdlib):
        subdirs[:] = sorted(set(subdirs) - skip)
        for name in sorted(names):
            if name.endswith(".py"):
                file = Path(directory) / name
                modules[file.relative_to(stdlib).as_posix()] = file
    STAGE.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=STAGE.parent) as scratch:
        private = Path(scratch)
        archive = private / "stdlib.zip"
        with zipfile.ZipFile(archive, "w", compression=zipfile.ZIP_DEFLATED) as zf:
            for name, file in modules.items():
                zf.writestr(zipfile.ZipInfo(name), file.read_bytes(), compress_type=zipfile.ZIP_DEFLATED)
        inputs["python/stdlib.zip"] = archive
        pth = private / (tag + "._pth")
        pth.write_text("stdlib.zip\n.\n..\n", encoding="ascii")
        inputs["python/" + pth.name] = pth
        hashes = {key: sha(source) for key, source in sorted(inputs.items())}
        expected = set(hashes) | {MANIFEST}
        for file in STAGE.rglob("*"):
            if file.is_file() and file.relative_to(STAGE).as_posix() not in expected:
                raise ValueError(f"Лишний файл в промежуточном комплекте курса: {file}")
        for key, source in inputs.items():
            destination = STAGE / key
            destination.parent.mkdir(parents=True, exist_ok=True)
            if not destination.is_file() or sha(destination) != hashes[key]:
                shutil.copyfile(source, private / "next-file")
                os.replace(private / "next-file", destination)
        manifest = json.dumps(hashes, sort_keys=True, indent=2).encode("utf8")
        path = STAGE / MANIFEST
        if not path.exists() or path.read_bytes() != manifest:
            (private / MANIFEST).write_bytes(manifest)
            os.replace(private / MANIFEST, path)
    # Exercise imports with the shipped interpreter and its own isolated sys.path.
    subprocess.run([STAGE / "python/python.exe", "-B", "-c",
                    "import sqlite3, ssl; from streamxr.runtime import figma_community_course, "
                    "figma_course_practice, figma_course_grid, figma_course_progress, figma_lesson_journal, "
                    "figma_course_variables, figma_course_sources, figma_course_reviewer, figma_course_reflow, course_mentor_dispatch, course_mentor_mcp"],
                   cwd=STAGE, check=True)


def verify_runtime():
    manifest = json.loads((STAGE / MANIFEST).read_bytes())
    files = {path.relative_to(STAGE).as_posix(): path for path in STAGE.rglob("*") if path.is_file()}
    if set(files) != set(manifest) | {MANIFEST}:
        raise ValueError("Комплект учебной службы неполон или содержит лишние файлы")
    if any(sha(files[key]) != digest for key, digest in manifest.items()):
        raise ValueError("Изменились упаковываемые ресурсы учебной службы")
    sources = workers()
    if {key for key in manifest if key.startswith("streamxr/")} != sources.keys() or any(
            manifest.get(key) != sha(path) for key, path in sources.items()):
        raise ValueError("Упакованные учебные процессы устарели. Повторите сборку интерфейса.")
    return list(files.values()) + list(sources.values()) + [Path(__file__).resolve()]
