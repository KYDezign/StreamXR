"""Figma metadata → Blender FBX → Unreal asset → local measurement card. Windows QA."""
import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from streamxr.roy import editor_readback, representations as view


def read_figma(xml, ids):
    if len(xml) > 1024 * 1024 or b"<!" in xml or b"\0" in xml:
        raise ValueError("Expected bounded UTF-8 get_metadata response")
    frame = ET.fromstring(xml.decode("utf-8"))
    rows = []
    for key, node in zip(("Panel", "Mark"), ids, strict=True):
        el, = [e for e in frame.iter() if e.get("id") == node]
        if (key == "Panel") != (el is frame):
            raise ValueError("Expected an artboard and its child")
        width, height = float(el.attrib["width"]), float(el.attrib["height"])
        if not (1 <= width <= 8192 and 1 <= height <= 8192):
            raise ValueError("Invalid bounds")
        if el.get("visible","true")!="true":
            raise ValueError("Expected visible inputs")
        rows.append(dict(id=key, native=node, name=el.attrib["name"], value=width, height=height,
                         parent=None if el is frame else "Panel",visible=True))
    return rows


def facets(values):
    return dict(state="visible" if values["visible"] else "hidden", relations={},
                appearance=dict(height=dict(dimension="screenLength",unit="px",value=round(values["height"],3))))


def write(folder, name, obj):
    with (folder / name).open("x", encoding="utf-8") as file:
        json.dump(obj, file, ensure_ascii=False, indent=2)


def call(folder, kind, cmd):
    env = dict(os.environ, ROY_XR_PROBE_DIR=str(folder), ROY_XR_PROBE_EDITOR=kind)
    with (folder / (kind + ".log")).open("xb") as file:
        subprocess.run(cmd, check=True, env=env, cwd=folder, timeout=180, stdin=subprocess.DEVNULL,
                       stdout=file, stderr=subprocess.STDOUT, creationflags=subprocess.CREATE_NO_WINDOW)
    data = json.loads((folder / (kind + ".json")).read_bytes())
    tool = "ue_session" if kind == "unreal" else "blender_session"
    editor_readback.measure(str(folder), tool, {**data["session"], "tool": tool, "write": False})
    return data


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("metadata", type=Path)
    parser.add_argument("frame")
    parser.add_argument("child")
    parser.add_argument("--blender", default="C:/Program Files/Blender Foundation/Blender 5.2/blender.exe")
    parser.add_argument("--ue", default="C:/Program Files/Epic Games/UE_5.8/Engine/Binaries/Win64/UnrealEditor-Cmd.exe")
    args = parser.parse_args()
    start = int(time.time())
    with args.metadata.open("rb") as file:
        xml = file.read(1024 * 1024 + 1)
    items = read_figma(xml, [args.frame, args.child])
    source = dict(project="StreamXR", owner="qa", source=sha256(xml).hexdigest(), assets=[])
    for item in items:
        key = item["id"]
        links = dict(figma=item["native"], blender=key, unreal=key, card="width-" + key)
        source["assets"].append(dict(id=key, parent=None if key == "Panel" else "Panel",
                                      links=links, value=item["value"], dimension="screenLength",
                                      metric="layoutWidth", unit="px"))
    source["facets"]={i["id"]:facets(i) for i in items}
    folder = Path(tempfile.mkdtemp(prefix="roy-xr-", dir=ROOT / "work"))
    print(folder, flush=True)
    revision = view.digest(source)
    write(folder, "plan.json", dict(assets=items, revision=revision))
    write(folder, "source.json", source)
    write(folder, "RoyProbe.uproject", dict(FileVersion=3, Plugins=[
        dict(Name=n, Enabled=True) for n in ("PythonScriptPlugin", "EditorScriptingUtilities")]))
    (folder / "Content").mkdir()
    worker = str(ROOT / "scripts/roy_xr_worker.py")
    outputs = {}
    outputs["blender"] = call(folder, "blender", [
        args.blender, "--background", "--factory-startup", "--disable-autoexec",
        "--python-exit-code", "1", "--python", worker])
    outputs["unreal"] = call(folder, "unreal", [
        args.ue, str(folder / "RoyProbe.uproject"), "-run=pythonscript", "-script=" + worker,
        "-StreamXRNoRelay", "-unattended", "-nullrhi", "-nosound", "-nosplash", "-nop4", "-stdout",
        "-NoLiveCoding", "-NoShaderCompile", "-NoAssetRegistryCache", "-NoAnalytics"])
    card = [dict(asset=r["asset"], native="width-" + r["asset"], revision=r["revision"],
                 name=r["name"], value=r["value"], height=r["height"], visible=r["visible"],
                 parent="width-"+r["parent"] if r["parent"] else None,
                 time=int(time.time())) for r in outputs["unreal"]["rows"]]
    write(folder, "card.json", dict(title="Ширина макета", unit="px", mmPerPx=1, rows=card))
    outputs["card"] = json.loads((folder / "card.json").read_bytes())
    outputs["figma"] = dict(rows=[dict(asset=r["id"], native=r["native"], name=r["name"],
                                       value=r["value"], revision=revision, time=start,
                                       parent=items[0]["native"] if r["parent"] else None,
                                       visible=r["visible"],height=r["height"]) for r in items])
    sessions = {"figma": source["source"], "card": folder.name}
    for kind in ("blender", "unreal"):
        sessions[kind] = view.digest(outputs[kind]["session"])
    readings = []
    for kind, output in outputs.items():
        for row in output["rows"]:
            base={k:row[k] for k in ("asset","native","name","value","revision","time")}
            readings.append(dict(**base, facets=dict(**facets(row),parent=row["parent"]),
                                 kind=kind, id=kind + "-" + row["asset"], project=source["project"],
                                 session=sessions[kind], quality="verified", source=source["source"],
                                 metric="layoutWidth", unit="px", dimension="screenLength"))
    write(folder, "readings.json", readings)
    result = view.compare(source, readings, project=source["project"], owner=source["owner"],
                          revision=revision, sessions=sessions, since=start, now=int(time.time()))
    if not result["complete"] or not result["facets"]:
        raise ValueError("Missing representation")
    for damaged in ({"revision":"stale"},{"session":"disconnected"},{"unit":"m"}):
        try:
            view.compare(source,[dict(readings[0],**damaged),*readings[1:]],project=source["project"],
                         owner=source["owner"],revision=revision,sessions=sessions,since=start,now=int(time.time()))
        except ValueError:
            continue
        raise ValueError("Invalid snapshot accepted")
    after=view.compare(source,readings,project=source["project"],owner=source["owner"],
                       revision=revision,sessions=sessions,since=start,now=int(time.time()))
    if after!=result:
        raise ValueError("Failed to re-verify")
    result["rejected_changes"]=["revision","session","unit"]
    write(folder, "result.json", result)
    print(json.dumps(result))


if __name__ == "__main__":
    main()
