"""Check the Figma catalogue, native resources and Vite output used by a desktop release."""
import argparse
import json
import os
import re
import subprocess
import sys
import tempfile
import tomllib
from pathlib import Path

from course_runtime import STAGE as COURSE_STAGE, MANIFEST as COURSE_MANIFEST, stage_runtime, verify_runtime, workers as course_workers
from stream_ds import CSS, DS, ROOT, css_tokens, digest, load, plugin_styles

FRONT = ROOT / "frontend"
NATIVE = FRONT / "src-tauri"
DIST = FRONT / "dist"
STAMP = DIST / ".streamxr-release.json"
PENDING = FRONT / "node_modules" / ".cache" / "streamxr" / "release-inputs.json"
WATCH = ROOT / "tools" / "streamxr-watch"
RESOURCES = {
    "STREAMXR_FIGMA_STARTUP_SHA256": ("../../tools/streamxr-watch/target/release/streamxr-figma-startup.exe", "resources/bridge/streamxr-figma-startup.exe"),
    "STREAMXR_BRIDGE_CODE_SHA256": ("../../figma-bridge/code.js", "resources/plugins/figma/code.js"),
    "STREAMXR_BRIDGE_UI_SHA256": ("../../figma-bridge/ui.html", "resources/plugins/figma/ui.html"),
    "STREAMXR_BRIDGE_MANIFEST_SHA256": ("../../figma-bridge/manifest.json", "resources/plugins/figma/manifest.json"),
    "STREAMXR_BLENDER_BRIDGE_SHA256": ("../../blender-bridge/streamxr_blender.py", "resources/editors/blender-bridge/streamxr_blender.py"),
    "STREAMXR_BLENDER_INIT_SHA256": ("../../blender-bridge/init_blender.py", "resources/editors/blender-bridge/init_blender.py"),
    "STREAMXR_UNREAL_BRIDGE_SHA256": ("../../unreal-bridge/streamxr_unreal.py", "resources/editors/unreal-bridge/streamxr_unreal.py"),
    "STREAMXR_UNREAL_INIT_SHA256": ("../../unreal-bridge/init_unreal.py", "resources/editors/unreal-bridge/init_unreal.py"),
    "STREAMXR_UNREAL_UPLUGIN_SHA256": ("../../unreal-bridge/StreamXRBridge.uplugin", "resources/editors/unreal-bridge/StreamXRBridge.uplugin"),
    "STREAMXR_ICON_SHA256": ("icons/icon.ico", "resources/brand/stream-mark.ico"),
}


def check(condition, detail):
    if not condition:
        raise ValueError(detail)


def bridge_contract(project=None, register=False):
    project = project or ROOT / "figma-bridge"
    manifest = load(project / "manifest.json")
    expected = {"id": "streamxr-bridge", "api": "1.0.0", "main": "code.js", "ui": "ui.html", "editorType": ["figma"], "documentAccess": "dynamic-page"}
    for name, value in expected.items():
        check(manifest.get(name) == value, "Нарушен контракт manifest Figma Bridge: " + name)
    access = manifest["networkAccess"]
    check(access.get("allowedDomains") == ["none"] and access.get("devAllowedDomains") == ["http://localhost:8765"],
          "Изменились разрешения подключения Figma Bridge")
    releases = re.findall(r"""^const BRIDGE_RELEASE = ['"]([^'"]+)['"];""", (project / "code.js").read_text(encoding="utf-8"), re.MULTILINE)
    check(len(releases) == 1 and re.fullmatch(r"\d+\.\d+\.\d+", releases[0]), "Отсутствует версия Figma Bridge")
    version = releases[0]
    panel_versions = re.findall(r"""^const UI_RELEASE = ['"]([^'"]+)['"];""", (project / "ui.html").read_text(encoding="utf-8"), re.MULTILINE)
    check(panel_versions == [version], "Версия интерфейса панели Figma Bridge расходится с кодом плагина")
    registry = project / "versions.json"
    entries = load(registry)
    actual = {name: digest(project / name) for name in ("code.js", "ui.html", "manifest.json")}
    if register and version not in entries:
        parts = tuple(map(int, version.split(".")))
        check(all(parts > tuple(map(int, old.split("."))) for old in entries), "Версия Bridge должна быть новее опубликованных")
        save(registry, {**entries, version: actual}, indent=2)
        return version
    check(entries.get(version) == actual,
          "Изменились файлы Figma Bridge. Обновите BRIDGE_RELEASE и выполните python scripts/stream_release.py register-bridge.")
    return version


def prepare_watchers():
    subprocess.run(["cargo", "build", "--locked", "--offline", "--release", "--bins", "--target-dir", str(WATCH / "target")], cwd=WATCH, check=True)


def inputs():
    subprocess.run([sys.executable, str(ROOT / "core_knowledge.py"), "verify"], check=True)
    config = load(NATIVE / "tauri.conf.json")
    package = load(FRONT / "package.json")
    lock = load(FRONT / "package-lock.json")
    with (NATIVE / "Cargo.toml").open("rb") as file:
        crate = tomllib.load(file)["package"]
    with (NATIVE / "Cargo.lock").open("rb") as file:
        native_lock = tomllib.load(file)
    native_versions = [p["version"] for p in native_lock["package"] if p["name"] == crate["name"] and "source" not in p]
    version = config["version"]
    bridge_contract()
    check(native_versions == [version], "Cargo.lock расходится с версией приложения")
    check(all(v == version for v in (package["version"], lock["version"], lock["packages"][""]["version"], crate["version"])),
          "Версии Tauri, Cargo, npm и package-lock расходятся")
    check((NATIVE / config["build"]["frontendDist"]).resolve() == DIST, "Tauri указывает на другой каталог интерфейса")
    check(config["build"]["beforeBuildCommand"] == "npm run build", "Tauri пропускает проверенную сборку интерфейса")
    catalog = load(DS / "stream-ds.json")
    check(CSS.read_text(encoding="utf-8") == css_tokens(catalog), "Устарели стили. Выполните python scripts/stream_ds.py tokens")
    bridge = (ROOT / "figma-bridge" / "ui.html").read_text(encoding="utf-8")
    check(bridge == plugin_styles(catalog, bridge), "Тема Figma Bridge устарела. Обновите токены.")
    variables = {item["name"]: item for item in catalog["variables"]}
    colors = {item["id"]: item for item in catalog["variables"] if item["type"] == "COLOR"}
    collections = {item["id"]: item for item in catalog["collections"]}
    canvas = variables["color/canvas"]
    def default(item):
        return item["values"][collections[item["collection"]]["defaultModeId"]]
    color = default(canvas)
    if color.get("type") == "VARIABLE_ALIAS":
        color = default(colors[color["id"]])
    hex_color = "#" + "".join(f"{round(color[c] * 255):02x}" for c in "rgb")
    shell = next(window for window in config["app"]["windows"] if window["label"] == "main")
    check(shell.get("backgroundColor", "").lower() == hex_color and shell["decorations"] is False,
          "Цвет или рамка нативного окна расходятся с Stream DS")
    resources = config["bundle"]["resources"]
    for key, target in RESOURCES.values():
        check(resources.get(key) == target, "Другая привязка ресурса " + key)
    files = {FRONT / path for path in ("package.json", "package-lock.json", "vite.config.js", "index.html", "buildUiCatalog.mjs")}
    for directory in (FRONT / "src", NATIVE / "src", NATIVE / "capabilities", NATIVE / "windows"):
        files.update(p for p in directory.rglob("*") if p.is_file())
    files.update((DS / "stream-ds.json", DS / "revision.json", NATIVE / "tauri.conf.json", NATIVE / "Cargo.toml", NATIVE / "Cargo.lock", NATIVE / "build.rs"))
    files.update((DS / "previews").glob("*.png"))
    check(resources.get("target/figma-course/") == "resources/figma-course/", "Учебная служба отсутствует в составе установщика")
    files.add(ROOT / "core/ui_topology.json")
    files.add(ROOT / "figma-bridge/versions.json")
    files.add(ROOT / "blender-bridge/drawing_job.py")
    files.update(verify_runtime())
    files.update([WATCH / "Cargo.toml", WATCH / "Cargo.lock", *(WATCH / "src").glob("*.rs")])
    files.update((Path(__file__).resolve(), ROOT / "scripts/stream_ds.py", ROOT / "core_knowledge.py"))
    files.update((NATIVE / path).resolve() for path in [*resources, *config["bundle"]["icon"]] if path != "target/figma-course/")
    return {"version": version, "fileKey": catalog["source"], "inputs": {
        p.relative_to(ROOT).as_posix(): digest(p) for p in sorted(files)}}


def records():
    check((DIST / "index.html").is_file() and any((DIST / "assets").glob("*.css")), "Vite не собрал HTML и CSS")
    return {p.relative_to(DIST).as_posix(): digest(p) for p in sorted(DIST.rglob("*")) if p.is_file() and p != STAMP}


def compare(before, after, label):
    changed = sorted(k for k in set(before) | set(after) if before.get(k) != after.get(k))
    check(not changed, label + ": " + ", ".join(changed[:8]) + ". Пересоберите frontend командой npm run build.")


def save(path, obj, indent=None):
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, mode="w", encoding="utf-8", delete=False) as file:
        json.dump(obj, file, ensure_ascii=False, sort_keys=True, indent=indent)
        if indent:
            file.write("\n")
    os.replace(file.name, path)


def main(action, release):
    if action == "register-bridge":
        print("Figma Bridge " + bridge_contract(register=True))
        return
    if action == "prepare" or (action == "native" and not release):
        prepare_watchers()
    if action == "prepare" or action == "native" and not release and not (COURSE_STAGE / COURSE_MANIFEST).exists():
        stage_runtime()
    if action == "native":
        print("cargo:rustc-env=STREAMXR_BRIDGE_VERSION=" + bridge_contract())
        print("cargo:rerun-if-changed=" + str(ROOT / "figma-bridge/versions.json"))
        print("cargo:rustc-env=STREAMXR_COURSE_SHA256=" + digest(COURSE_STAGE / COURSE_MANIFEST))
        for path in (*course_workers().values(), COURSE_STAGE / COURSE_MANIFEST, ROOT / "scripts/course_runtime.py"):
            print("cargo:rerun-if-changed=" + str(path))
        for variable, (source, _) in RESOURCES.items():
            print(f"cargo:rustc-env={variable}={digest(NATIVE / source)}")
            print("cargo:rerun-if-changed=" + source)
        if not release:
            return
        for key in load(NATIVE / "src/knowledge_seed.factory.json")["files"]:
            print("cargo:rerun-if-changed=" + str(ROOT / key))
        for path in (ROOT / "core_knowledge.py", ROOT / "agents", ROOT / "skills", ROOT / "knowledge/figma_ref", FRONT / "src", NATIVE / "src", NATIVE / "capabilities", NATIVE / "windows", DIST, DS / "previews"):
            print("cargo:rerun-if-changed=" + str(path))
    current = inputs()
    if action == "prepare":
        save(PENDING, current)
    elif action == "seal":
        compare(load(PENDING)["inputs"], current["inputs"], "Исходники изменились во время сборки")
        save(STAMP, {**current, "assets": records()})
    else:
        check(STAMP.is_file(), "Отсутствует проверенная сборка. Выполните npm run build в frontend.")
        saved = load(STAMP)
        compare(saved["inputs"], current["inputs"], "Устаревшие входные данные")
        compare(saved["assets"], records(), "Изменены упаковываемые файлы Vite")
        if action == "native":
            for source in current["inputs"]:
                print("cargo:rerun-if-changed=" + str(ROOT / source))
        else:
            print(f"StreamXR {current['version']}: {len(current['inputs'])} входных файлов, {len(saved['assets'])} файлов интерфейса")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["prepare", "seal", "verify", "native", "register-bridge"])
    parser.add_argument("--release", action="store_true")
    args = parser.parse_args()
    try:
        main(args.action, args.release)
    except (ValueError, OSError, KeyError, subprocess.CalledProcessError) as error:
        sys.exit(str(error))
