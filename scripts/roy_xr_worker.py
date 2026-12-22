"""Isolated subprocesses of roy_xr_probe. Never attach to a user's open scene."""
import json
from hashlib import sha256
import os
from pathlib import Path
import runpy
import time

ROOT = Path(__file__).resolve().parents[1]


def write(folder, name, data):
    with (folder / name).open("x", encoding="utf-8") as file:
        json.dump(data, file, ensure_ascii=False)


def blender(folder, plan):
    import bpy
    if not bpy.app.background or bpy.data.filepath or not bpy.app.factory_startup:
        raise RuntimeError("Blender requires an empty factory session")
    api = runpy.run_path(str(ROOT / "blender-bridge/streamxr_blender.py"))
    rows = []
    for item in plan["assets"]:
        key = item["id"]
        # The probe defines a presentation panel at 1 mm per design pixel.
        size = [item["value"] / 2000, .005, item["height"] / 2000]
        created = api["t_create"]({"kind": "cube", "name": key, "scale": size})["created"][0]
        obj = bpy.data.objects[created["name"]]
        obj["sx_id"] = key
        obj["sx_rev"] = plan["revision"]
        if item["parent"]:
            parent, = [a for a in bpy.context.scene.objects if a.get("sx_id")==item["parent"]]
            bpy.context.view_layer.update()
            obj.parent = parent
            obj.matrix_parent_inverse = parent.matrix_world.inverted()
            obj.name = "RenamedMark"
    saved=str(folder / "panels.blend")
    bpy.ops.wm.save_as_mainfile(filepath=saved, check_existing=True)
    bpy.ops.wm.open_mainfile(filepath=saved,load_ui=False,use_scripts=False)
    for obj in bpy.context.scene.objects:
        if not obj.get("sx_id"):
            continue
        bpy.ops.object.select_all(action="DESELECT")
        obj.select_set(True)
        bpy.context.view_layer.objects.active = obj
        bpy.context.view_layer.update()
        data = api["t_object_info"]({"name": obj.name})
        target = folder / (obj["sx_id"] + ".fbx")
        if target.exists():
            raise ValueError("Unexpected export path")
        result = bpy.ops.export_scene.fbx(filepath=str(target), use_selection=True,
                                          object_types={"MESH"}, bake_anim=False,
                                          use_custom_props=True, add_leaf_bones=False)
        if "FINISHED" not in result:
            raise RuntimeError("FBX export failed")
        rows.append(dict(asset=obj["sx_id"], native=obj["sx_id"], name=data["name"],
                         parent=obj.parent["sx_id"] if obj.parent else None, visible=not obj.hide_render,
                         height=round(data["dimensions"][2] * 1000,3),
                         export=sha256(target.read_bytes()).hexdigest(),
                         revision=obj["sx_rev"], time=int(time.time()),
                         value=round(data["dimensions"][0] * 1000, 3)))
    write(folder, "blender.json", dict(session=api["t_session"]({}), rows=rows))


def unreal_editor(folder, plan):
    import unreal
    project = Path(unreal.Paths.convert_relative_path_to_full(unreal.Paths.get_project_file_path()))
    if (project.resolve() != folder / "RoyProbe.uproject"
            or "-run=pythonscript" not in unreal.SystemLibrary.get_command_line().lower()):
        raise RuntimeError("Only a dedicated commandlet project may run this probe")
    api = runpy.run_path(str(ROOT / "unreal-bridge/streamxr_unreal.py"))
    rows = []
    actors = {}
    exports = json.loads((folder/"blender.json").read_bytes())["rows"]
    for item in plan["assets"]:
        key = item["id"]
        exported, = [r for r in exports if r["asset"]==key]
        if (exported["revision"]!=plan["revision"] or exported["export"]!=sha256((folder/(key+".fbx")).read_bytes()).hexdigest()):
            raise ValueError("Changed export")
        result = api["t_asset_import"]({"file": str(folder / (key + ".fbx")), "destination": "/Game/Probe"})
        paths = result["imported"]
        meshes = [api["EAS"].load_asset(path) for path in paths]
        mesh, = [asset for asset in meshes if isinstance(asset, unreal.StaticMesh)]
        imported = mesh.get_name()
        if imported != key:
            raise ValueError("Unrecognised object " + imported)
        api["t_spawn"]({"mesh": mesh.get_path_name(), "label": imported})
        actor = api["actor_by_label"](imported)
        data = api["t_actor_info"]({"label": imported})
        if not data["meshes"] or actor.static_mesh_component.static_mesh != mesh:
            raise ValueError("Disconnected actor")
        actors[key]=actor
        if exported["parent"]:
            rule=unreal.AttachmentRule.KEEP_WORLD
            actor.attach_to_actor(actors[exported["parent"]],"",rule,rule,rule,False)
        parent=actor.get_attach_parent_actor()
        extents=actor.get_actor_bounds(False)[1]
        width = extents.x * 20
        rows.append(dict(asset=imported, native=mesh.get_path_name().rsplit(".", 1)[-1],
                         revision=exported["revision"], name=data["label"], time=int(time.time()),
                         height=round(extents.z * 20,3), parent=parent.get_actor_label() if parent else None,
                         visible=actor.static_mesh_component.is_visible(),
                         value=round(width, 3)))
    write(folder, "unreal.json", dict(session=api["t_session"]({}), rows=rows))


def run():
    folder = Path(os.environ["ROY_XR_PROBE_DIR"]).resolve(strict=True)
    if folder.parent != ROOT / "work" or not folder.name.startswith("roy-xr-"):
        raise ValueError("Unexpected probe directory")
    plan = json.loads((folder / "plan.json").read_bytes())
    if [p["id"] for p in plan["assets"]] != ["Panel", "Mark"]:
        raise ValueError("Unexpected inputs")
    if os.environ["ROY_XR_PROBE_EDITOR"] == "blender":
        blender(folder, plan)
    elif os.environ["ROY_XR_PROBE_EDITOR"] == "unreal":
        unreal_editor(folder, plan)


if __name__ == "__main__":
    run()
