"""Check data compatibility across an upgrade, rollback and re-upgrade on one Windows PC."""
import argparse
import json
import os
import shutil
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory

from check_core_chat_package import sha
from check_skill_transfer import launched


def extract(setup, destination):
    seven = shutil.which("7z") or shutil.which("7za") or str(Path(os.environ["ProgramData"]) / "chocolatey/tools/7z.exe")
    subprocess.run([seven, "x", "-bd", "-y", "-o" + str(destination), str(setup)],
                   check=True, stdout=subprocess.DEVNULL)
    return (destination / "streamxr.exe").resolve(strict=True)


def check(older, newer, folder):
    old = extract(older, folder / "older")
    new = extract(newer, folder / "newer")
    profile = folder / "fixture"
    project = folder / "project"
    project.mkdir()
    backlog = {"tasks": [{"id": "B01", "title": "Проверка сохранности проекта", "deps": [], "status": "todo"}]}
    expected = {}
    old_version = new_version = None
    for index, program in enumerate([old, new, old, new]):
        with launched(program, profile) as ui:
            version = ui.native("app_version")
            ui.js("localStorage.setItem('streamxr.autoUpdate','false')")
            ui.native("fs_root_add", path=str(project), write=True)
            if index == 0:
                old_version = version
                ui.native("sx_project_write", projectRoot=str(project), name="backlog.json",
                          content=json.dumps(backlog, ensure_ascii=False), expectedContent=None)
            elif index == 1:
                new_version = version
                assert tuple(map(int, new_version.split("."))) > tuple(map(int, old_version.split(".")))
            else:
                assert version == [old_version, new_version][index - 2]
            assert json.loads(ui.native("sx_project_read", projectRoot=str(project), name="backlog.json")) == backlog
            for skill_id, body in expected.items():
                assert ui.native("sx_skill_get", id=skill_id) == body
            if index < 3:
                name = f"Проверка смены версии {index}"
                body = f"Создан в версии {version}. Шаг {index}.\n"
                rows = ui.native("sx_skill_save", skill={"id": "", "name": name, "triggers": [], "source": "manual",
                                                        "enabled": True, "updated": 0}, body=body, createOnly=True)
                expected[next(s["id"] for s in rows if s["name"] == name)] = body
            print(index + 1, version, "project verified; skills", len(expected), flush=True)
    print("Package SHA-256:", sha(older), sha(newer), flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("older", type=Path)
    parser.add_argument("newer", type=Path)
    args = parser.parse_args()
    with TemporaryDirectory(prefix="streamxr-rollback-", ignore_cleanup_errors=True) as run:
        check(args.older.resolve(strict=True), args.newer.resolve(strict=True), Path(run))
