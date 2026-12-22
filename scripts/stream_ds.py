"""Verify the native Stream DS archive and derive CSS from its Figma variable catalogue."""
import argparse
import hashlib
import json
import re
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DS = ROOT / "docs" / "design-system"
CSS = ROOT / "frontend" / "src" / "ds-tokens.css"


def load(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def variable_name(name):
    name = re.sub(r"([a-z])([A-Z])", r"\1-\2", name)
    return "--figma-" + name.replace("/", "-").lower()


def css_tokens(catalog):
    variables = [item for item in catalog["variables"] if item["type"] in ("COLOR", "FLOAT")]
    names = {item["id"]: variable_name(item["name"]) for item in variables}
    if len(set(names.values())) != len(names):
        raise ValueError("Повтор имени переменной CSS")
    collections = {item["id"]: item for item in catalog["collections"]}
    rules = {":root": [], '[data-theme="light"]': []}
    for item in variables:
        collection = collections[item["collection"]]
        for mode, value in item["values"].items():
            if mode == collection["defaultModeId"]:
                selector = ":root"
            elif any(m["modeId"] == mode and "Светл" in m["name"] for m in collection["modes"]):
                selector = '[data-theme="light"]'
            else:
                raise ValueError("Неизвестный режим " + mode)
            if isinstance(value, (int, float)):
                css = f"{value:g}px"
            elif value.get("type") == "VARIABLE_ALIAS":
                css = "var(" + names[value["id"]] + ")"
            else:
                rgb = " ".join(str(round(value[channel] * 255)) for channel in "rgb")
                css = f"rgb({rgb} / {value.get('a', 1):.4g})"
            rules[selector].append(f"  {names[item['id']]}: {css};")
    return "/* Generated from docs/design-system/stream-ds.json by scripts/stream_ds.py */\n" + "\n".join(
        selector + " {\n" + "\n".join(lines) + "\n}" for selector, lines in rules.items()
    ) + "\n"


def plugin_styles(catalog, html):
    """A Figma development plugin loads a single HTML file, so inline its used dark-mode roles."""
    begin, end = "/* stream-ds:begin */", "/* stream-ds:end */"
    left, rest = html.split(begin)
    _, right = rest.split(end)
    declarations = dict(re.findall(r"  (--figma-[\w-]+): ([^;]+);", css_tokens(catalog).split("}")[0]))
    needed = set(re.findall(r"var\((--figma-[\w-]+)\)", right))
    for name in tuple(needed):
        value = declarations[name]
        while value.startswith("var("):
            alias = value[4:-1]
            if alias in needed:
                break
            needed.add(alias)
            value = declarations[alias]
    fields = "\n".join(f"    {name}: {declarations[name]};" for name in sorted(needed))
    return left + begin + "\n  :root {\n" + fields + "\n  }\n  " + end + right


def verify_archive():
    record = load(DS / "archive.json")
    catalog = load(DS / "stream-ds.json")
    archive = DS / "Stream DS.fig"
    if catalog["source"] != record["fileKey"] or archive.stat().st_size != record["bytes"] or digest(archive) != record["sha256"]:
        raise ValueError("Архив и запись о ревизии расходятся. При checkout проверьте git lfs pull.")
    with zipfile.ZipFile(archive) as source:
        for name in ("canvas.fig", "thumbnail.png"):
            if not source.getinfo(name).file_size:
                raise ValueError(name)
        if json.loads(source.read("meta.json"))["file_name"] != "Stream DS":
            raise ValueError("Неожиданное имя документа")
        for checksum in record["auditImages"]:
            if hashlib.sha1(source.read("images/" + checksum)).hexdigest() != checksum:
                raise ValueError("Изменён снимок " + checksum)
    screens = catalog["screens"]
    keys = {screen["key"] for screen in screens}
    rows = load(DS / "revision.json")
    if len(keys) != len(screens) or len({row["id"] for row in rows}) != len(rows):
        raise ValueError("Повтор идентификатора экрана или наблюдения")
    if any(row.get("screen") not in keys or not row.get("link") for row in rows):
        raise ValueError("Наблюдение без свидетельства или целевого экрана")
    if any(not screen.get("flow") or not screen.get("destinations") for screen in screens):
        raise ValueError("Отсутствует описание маршрута из оригинала")
    for screen in screens:
        if not (DS / "previews" / (screen["key"] + ".png")).is_file():
            raise ValueError(screen["title"])
    print(f'{len(record["auditImages"])} снимков, {len(catalog["screens"])} экранов, SHA-256 {record["sha256"]}')


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["verify", "tokens", "check-tokens"])
    args = parser.parse_args()
    catalog = load(DS / "stream-ds.json")
    expected = css_tokens(catalog)
    plugin = ROOT / "figma-bridge" / "ui.html"
    html = plugin.read_text(encoding="utf-8")
    expected_html = plugin_styles(catalog, html)
    if args.action == "tokens":
        CSS.write_text(expected, encoding="utf-8", newline="\n")
        plugin.write_text(expected_html, encoding="utf-8", newline="\n")
    else:
        if args.action == "verify":
            verify_archive()
        if CSS.read_text(encoding="utf-8") != expected or html != expected_html:
            raise SystemExit("Токены устарели. Выполните python scripts/stream_ds.py tokens")
