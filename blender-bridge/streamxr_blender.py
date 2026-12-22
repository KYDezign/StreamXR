"""StreamXR Bridge for Blender. Локальный мост: опрос реле, исполнение, возврат результата."""
import os
import json
import time
import urllib.request

import bpy

bl_info = {
    "name": "StreamXR Bridge",
    "author": "StreamXR",
    "version": (0, 1, 1),
    "blender": (4, 0, 0),
    "location": "View3D > Sidebar > StreamXR",
    "description": "Локальный мост СТРИМ: сцена, объекты, материалы, анимация, рендер, экспорт",
    "category": "Interface",
}

RELAY = "http://127.0.0.1:8767"
EDITOR = "blender"
TOKEN = os.environ.get("STREAMXR_RELAY_TOKEN", "")
STATE = {"session": None, "busy": False, "last": "", "count": 0, "current": "", "last_ms": 0, "error": "", "queue": 0, "link_error": False}


ADDON_LOG = os.path.join(os.environ.get("TEMP", "."), "streamxr-blender-addon.log")


def addon_log(text):
    try:
        with open(ADDON_LOG, "a", encoding="utf-8") as handle:
            handle.write(str(text) + "\n")
    except Exception:
        pass


def read_token():
    value = os.environ.get("STREAMXR_RELAY_TOKEN", "")
    if value:
        return value
    base = os.environ.get("LOCALAPPDATA", "")
    path = os.path.join(base, "Programs", "StreamXR", "data", "relay-token")
    try:
        with open(path, encoding="utf-8") as handle:
            return handle.read().strip()
    except Exception:
        return ""

def post(path, payload):
    payload = dict(payload)
    payload["token"] = read_token()
    req = urllib.request.Request(RELAY + path, data=json.dumps(payload).encode("utf-8"),
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=8) as response:
        return json.loads(response.read().decode("utf-8"))


def get(path):
    sep = "&" if "?" in path else "?"
    path = path + sep + "token=" + read_token()
    with urllib.request.urlopen(RELAY + path, timeout=8) as response:
        return json.loads(response.read().decode("utf-8"))


def obj_by_name(name):
    obj = bpy.data.objects.get(name)
    if obj is None:
        raise ValueError("Объект не найден: " + str(name))
    return obj


def vec(value, size=3):
    if not isinstance(value, (list, tuple)) or len(value) != size:
        raise ValueError("Ожидается вектор из " + str(size) + " чисел")
    return tuple(float(v) for v in value)


def t_clear(a):
    keep = set(a.get("keep") or [])
    removed = []
    for obj in list(bpy.context.scene.objects):
        if obj.name in keep:
            continue
        removed.append(obj.name)
        bpy.data.objects.remove(obj, do_unlink=True)
    for block in (bpy.data.meshes, bpy.data.materials, bpy.data.cameras, bpy.data.lights):
        for item in list(block):
            if item.users == 0:
                block.remove(item)
    return {"removed": removed, "left": len(bpy.context.scene.objects)}


def clear_template_scene():
    """Убирает стартовый шаблон только у несохранённой сцены — работа не теряется."""
    if bpy.data.filepath:
        return None
    names = {o.name for o in bpy.context.scene.objects}
    template = {"Cube", "Camera", "Light"}
    if not names or not names.issubset(template):
        return None
    return t_clear({})

def t_tool_add(a):
    """Новый инструмент сцены появляется в работающем редакторе. Версия СТРИМа не меняется."""
    name = str(a.get("name") or "")
    code = str(a.get("code") or "")
    if not name.startswith("blender_"):
        raise ValueError("Имя должно начинаться с blender_")
    if not code.strip():
        raise ValueError("Нужен код тела функции, принимающей a")
    low = code.lower()
    for bad in ("import os", "subprocess", "open(", "socket", "requests", "__import__"):
        if bad in low:
            raise ValueError("Инструмент работает только со сценой: без файлов, сети и процессов")
    inner = chr(10).join("    " + line for line in code.splitlines())
    scope = {"bpy": bpy, "vec": vec, "PRIMITIVES": PRIMITIVES, "t_material": t_material, "t_assembly": t_assembly}
    exec("def " + name + "(a):" + chr(10) + inner, scope)
    fn = scope[name]
    if not callable(fn):
        raise ValueError("Не получилась функция")
    TOOLS[name] = fn
    if a.get("write"):
        WRITE_TOOLS.add(name)
    addon_log("TOOL ADDED " + name + " total=" + str(len(TOOLS)))
    return {"added": name, "tools": len(TOOLS), "rebuild": False}

def t_save_copy(a):
    """Save to a new project file and read its object directory from disk."""
    path = a["path"]
    if not path.endswith(".blend") or os.path.exists(path):
        raise ValueError("Нужен новый файл .blend")
    expected = {obj.name for obj in bpy.context.scene.objects}
    if not expected:
        raise ValueError("Сцена пуста")
    result = bpy.ops.wm.save_as_mainfile(filepath=path, copy=True, check_existing=True)
    if "FINISHED" not in result or not os.path.isfile(path):
        raise RuntimeError("Копия не сохранена")
    with bpy.data.libraries.load(path, link=False) as (source, target):
        saved = set(source.objects)
    if not expected.issubset(saved):
        raise RuntimeError("Состав копии не совпал со сценой")
    return {"file":path, "verified":True, "count":len(saved), "objects":sorted(saved)[:80]}


def t_assembly(a):
    """Любой объект из частей. Резервуар — частный случай."""
    name = a.get("name") or "Assembly"
    parts = a.get("parts") or []
    if not parts:
        raise ValueError("Нужен список parts")
    made = []
    for index, part in enumerate(parts):
        kind = part.get("kind", "cube")
        if kind not in PRIMITIVES:
            raise ValueError("Неизвестная форма: " + str(kind))
        hollow = bool(part.get("hollow"))
        if hollow and kind == "cylinder":
            bpy.ops.mesh.primitive_cylinder_add(vertices=int(part.get("segments", 64)), end_fill_type='NOTHING')
        else:
            PRIMITIVES[kind]()
        obj = bpy.context.active_object
        obj.name = part.get("name") or (name + "_" + str(index + 1))
        if "dimensions" in part:
            obj.dimensions = vec(part["dimensions"], 3)
        if "location" in part:
            obj.location = vec(part["location"], 3)
        if "rotation" in part:
            obj.rotation_euler = vec(part["rotation"], 3)
        if hollow:
            mod = obj.modifiers.new("Wall", 'SOLIDIFY')
            mod.thickness = float(part.get("thickness", 0.05))
            mod.offset = -1.0
        if "color" in part:
            t_material({"name": obj.name + "_Mat", "base_color": part["color"], "assign_to": obj.name})
        made.append(obj.name)
    bpy.ops.object.empty_add(type='PLAIN_AXES', location=(0, 0, 0))
    root = bpy.context.active_object
    root.name = name
    for item in made:
        obj = bpy.data.objects.get(item)
        if obj is not None:
            obj.parent = root
    return {"created": made, "root": name, "parts": len(made)}

def t_tank(a):
    """РВСПК: стенка-труба, днище, плавающая крыша, затвор по кромке, кольцо жёсткости."""
    name = a.get("name") or "Tank"
    d = float(a.get("diameter", 20.0))
    h = float(a.get("height", 12.0))
    wall = float(a.get("wall", 0.06))
    roof_z = float(a.get("roof_height", h * 0.55))
    r = d / 2.0
    gap = wall * 4.0 + 0.05
    rr = max(r - gap, r * 0.5)
    made = []

    bpy.ops.mesh.primitive_cylinder_add(vertices=96, radius=r, depth=h,
                                        end_fill_type='NOTHING', location=(0, 0, h / 2.0))
    shell = bpy.context.active_object
    shell.name = name + "_Shell"
    mod = shell.modifiers.new("Wall", 'SOLIDIFY')
    mod.thickness = wall
    mod.offset = -1.0
    made.append(shell.name)

    bpy.ops.mesh.primitive_cylinder_add(vertices=96, radius=r, depth=wall,
                                        location=(0, 0, wall / 2.0))
    bottom = bpy.context.active_object
    bottom.name = name + "_Bottom"
    made.append(bottom.name)

    bpy.ops.mesh.primitive_cylinder_add(vertices=96, radius=rr, depth=wall * 1.5,
                                        location=(0, 0, roof_z))
    roof = bpy.context.active_object
    roof.name = name + "_FloatingRoof"
    made.append(roof.name)

    bpy.ops.mesh.primitive_torus_add(major_radius=rr, minor_radius=gap / 2.0,
                                     major_segments=96, minor_segments=12,
                                     location=(0, 0, roof_z))
    seal = bpy.context.active_object
    seal.name = name + "_RimSeal"
    made.append(seal.name)

    bpy.ops.mesh.primitive_torus_add(major_radius=r, minor_radius=wall * 1.6,
                                     major_segments=96, minor_segments=12,
                                     location=(0, 0, h))
    girder = bpy.context.active_object
    girder.name = name + "_WindGirder"
    made.append(girder.name)

    bpy.ops.object.empty_add(type='PLAIN_AXES', location=(0, 0, 0))
    root = bpy.context.active_object
    root.name = name
    for item in made:
        obj = bpy.data.objects.get(item)
        if obj is not None:
            obj.parent = root

    if "color" in a:
        t_material({"name": name + "_Paint", "base_color": a["color"],
                    "metallic": float(a.get("metallic", 0.4)),
                    "roughness": float(a.get("roughness", 0.5)),
                    "assign_to": shell.name})
        t_material({"name": name + "_Paint", "assign_to": roof.name})

    return {"created": made, "root": name,
            "diameter": d, "height": h, "roof_height": roof_z,
            "kind": "РВСПК", "parts": len(made)}

def t_session(a):
    scene = bpy.context.scene
    return {
        "file": bpy.data.filepath or "несохранённый",
        "blender": bpy.app.version_string,
        "scene": scene.name,
        "engine": scene.render.engine,
        "unit": scene.unit_settings.system,
        "scale": scene.unit_settings.scale_length,
        "frame_start": scene.frame_start,
        "frame_end": scene.frame_end,
        "frame_current": scene.frame_current,
        "objects": len(bpy.data.objects),
        "materials": len(bpy.data.materials),
        "collections": len(bpy.data.collections),
    }


def t_tree(a):
    depth = int(a.get("depth", 3))

    def walk(obj, level):
        node = {"name": obj.name, "type": obj.type, "hidden": obj.hide_get(),
                "parent": obj.parent.name if obj.parent else None}
        if level < depth and obj.children:
            node["children"] = [walk(c, level + 1) for c in obj.children]
        return node

    roots = [o for o in bpy.context.scene.objects if o.parent is None]
    return {"roots": [walk(o, 0) for o in roots], "total": len(bpy.context.scene.objects)}


def t_object_info(a):
    obj = obj_by_name(a["name"])
    mesh = obj.data if obj.type == "MESH" else None
    return {
        "name": obj.name, "type": obj.type,
        "location": list(obj.location), "rotation": list(obj.rotation_euler),
        "scale": list(obj.scale), "dimensions": list(obj.dimensions),
        "vertices": len(mesh.vertices) if mesh else 0,
        "polygons": len(mesh.polygons) if mesh else 0,
        "triangles": sum(len(p.vertices) - 2 for p in mesh.polygons) if mesh else 0,
        "modifiers": [{"name": m.name, "type": m.type} for m in obj.modifiers],
        "materials": [s.material.name for s in obj.material_slots if s.material],
        "uv_layers": [u.name for u in mesh.uv_layers] if mesh else [],
        "parent": obj.parent.name if obj.parent else None,
    }


PRIMITIVES = {
    "cube": lambda: bpy.ops.mesh.primitive_cube_add(),
    "sphere": lambda: bpy.ops.mesh.primitive_uv_sphere_add(),
    "cylinder": lambda: bpy.ops.mesh.primitive_cylinder_add(),
    "cone": lambda: bpy.ops.mesh.primitive_cone_add(),
    "plane": lambda: bpy.ops.mesh.primitive_plane_add(),
    "torus": lambda: bpy.ops.mesh.primitive_torus_add(),
}


def t_create(a):
    kind = a.get("kind", "cube")
    if kind not in PRIMITIVES:
        raise ValueError("Неизвестная примитивная форма: " + str(kind))
    PRIMITIVES[kind]()
    obj = bpy.context.active_object
    obj.name = a.get("name") or obj.name
    if "location" in a:
        obj.location = vec(a["location"])
    if "scale" in a:
        obj.scale = vec(a["scale"])
    return {"created": [{"name": obj.name, "type": obj.type}]}


def t_update(a):
    obj = obj_by_name(a["name"])
    if "location" in a:
        obj.location = vec(a["location"])
    if "rotation" in a:
        obj.rotation_euler = vec(a["rotation"])
    if "scale" in a:
        obj.scale = vec(a["scale"])
    if "new_name" in a:
        obj.name = a["new_name"]
    if "hide" in a:
        obj.hide_set(bool(a["hide"]))
    return {"name": obj.name, "location": list(obj.location), "scale": list(obj.scale)}


def t_delete(a):
    obj = obj_by_name(a["name"])
    name = obj.name
    bpy.data.objects.remove(obj, do_unlink=True)
    return {"deleted": name}


def t_material(a):
    name = a.get("name") or "StreamXR Material"
    mat = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    mat.use_nodes = True
    bsdf = mat.node_tree.nodes.get("Principled BSDF")
    if bsdf is None:
        bsdf = mat.node_tree.nodes.new("ShaderNodeBsdfPrincipled")
    if "base_color" in a:
        c = vec(a["base_color"], 3)
        bsdf.inputs["Base Color"].default_value = (c[0], c[1], c[2], 1.0)
    for key, socket in (("metallic", "Metallic"), ("roughness", "Roughness"),
                        ("ior", "IOR"), ("alpha", "Alpha"), ("emission", "Emission Strength")):
        if key in a:
            bsdf.inputs[socket].default_value = float(a[key])
    if "assign_to" in a:
        obj = obj_by_name(a["assign_to"])
        if obj.data and hasattr(obj.data, "materials"):
            if obj.data.materials:
                obj.data.materials[0] = mat
            else:
                obj.data.materials.append(mat)
    return {"material": mat.name, "assigned": a.get("assign_to")}


MODIFIERS = {"SUBSURF", "ARRAY", "BEVEL", "MIRROR", "SOLIDIFY", "BOOLEAN", "DECIMATE", "TRIANGULATE"}


def t_modifier(a):
    obj = obj_by_name(a["name"])
    kind = a["type"]
    if kind not in MODIFIERS:
        raise ValueError("Модификатор не разрешён: " + str(kind))
    mod = obj.modifiers.new(a.get("modifier_name") or kind.title(), kind)
    for key, value in (a.get("properties") or {}).items():
        if hasattr(mod, key):
            setattr(mod, key, value)
    return {"modifier": mod.name, "type": mod.type,
            "all": [m.name for m in obj.modifiers]}


def t_animation(a):
    obj = obj_by_name(a["name"])
    frame = int(a.get("frame", bpy.context.scene.frame_current))
    paths = a.get("paths") or ["location", "rotation_euler", "scale"]
    for path in paths:
        obj.keyframe_insert(data_path=path, frame=frame)
    action = obj.animation_data.action if obj.animation_data else None
    return {"frame": frame, "keyed": paths,
            "fcurves": [f.data_path for f in action.fcurves] if action else []}


def t_render(a):
    scene = bpy.context.scene
    if "engine" in a:
        scene.render.engine = a["engine"]
    if "resolution" in a:
        scene.render.resolution_x = int(a["resolution"][0])
        scene.render.resolution_y = int(a["resolution"][1])
    if "samples" in a and hasattr(scene, "cycles"):
        scene.cycles.samples = int(a["samples"])
    scene.render.image_settings.file_format = a.get("format", "PNG")
    scene.render.filepath = a["path"]
    bpy.ops.render.render(write_still=True)
    return {"path": scene.render.filepath, "engine": scene.render.engine,
            "resolution": [scene.render.resolution_x, scene.render.resolution_y]}


EXPORTERS = {
    "gltf": lambda p, o: bpy.ops.export_scene.gltf(filepath=p, **o),
    "fbx": lambda p, o: bpy.ops.export_scene.fbx(filepath=p, **o),
    "obj": lambda p, o: bpy.ops.wm.obj_export(filepath=p, **o),
    "usd": lambda p, o: bpy.ops.wm.usd_export(filepath=p, **o),
}


def t_export(a):
    fmt = a.get("format", "gltf")
    if fmt not in EXPORTERS:
        raise ValueError("Формат не поддержан: " + str(fmt))
    EXPORTERS[fmt](a["path"], a.get("options") or {})
    return {"path": a["path"], "format": fmt}


def t_collection(a):
    name = a["name"]
    col = bpy.data.collections.get(name) or bpy.data.collections.new(name)
    if col.name not in [c.name for c in bpy.context.scene.collection.children]:
        bpy.context.scene.collection.children.link(col)
    for obj_name in a.get("link") or []:
        obj = obj_by_name(obj_name)
        if obj.name not in col.objects:
            col.objects.link(obj)
    return {"collection": col.name, "objects": [o.name for o in col.objects]}


def t_shade(a):
    obj = obj_by_name(a["name"])
    if obj.type != "MESH":
        raise ValueError("Сглаживание только для сетки")
    for poly in obj.data.polygons:
        poly.use_smooth = a.get("smooth", True)
    return {"name": obj.name, "smooth": a.get("smooth", True)}


def t_apply(a):
    obj = obj_by_name(a["name"])
    bpy.context.view_layer.objects.active = obj
    obj.select_set(True)
    what = a.get("what", "transform")
    if what == "transform":
        bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
    elif what == "modifier":
        for mod in list(obj.modifiers):
            bpy.ops.object.modifier_apply(modifier=mod.name)
    return {"name": obj.name, "applied": what}


def t_stats(a):
    meshes = [o for o in bpy.context.scene.objects if o.type == "MESH"]
    if a.get("topology") is True:
        import bmesh
        import math
        report = {}
        for obj in meshes:
            bm = bmesh.new()
            try:
                bm.from_mesh(obj.data)
                report[obj.name] = {
                    "vertices": len(bm.verts), "faces": len(bm.faces),
                    "nonManifold": sum(not e.is_manifold for e in bm.edges),
                    "boundary": sum(e.is_boundary for e in bm.edges),
                    "wire": sum(e.is_wire for e in bm.edges),
                    "junction": sum(len(e.link_faces) > 2 for e in bm.edges),
                    "looseVertices": sum(not v.link_edges for v in bm.verts),
                    "nonManifoldVertices": sum(not v.is_manifold for v in bm.verts),
                    "flippedEdges": sum(e.is_manifold and not e.is_contiguous for e in bm.edges),
                    "zeroArea": sum(f.calc_area() < 1e-9 for f in bm.faces),
                    "shortEdges": sum(e.calc_length() < 1e-6 for e in bm.edges),
                    "invalidCoordinates": sum(not all(map(math.isfinite, v.co)) for v in bm.verts),
                    "nonUniform": max(obj.scale) - min(obj.scale) > 1e-6,
                }
            finally:
                bm.free()
        return {"topology": report, "meshes": len(meshes)}
    return {
        "objects": len(bpy.context.scene.objects),
        "meshes": len(meshes),
        "vertices": sum(len(o.data.vertices) for o in meshes),
        "polygons": sum(len(o.data.polygons) for o in meshes),
        "triangles": sum(sum(len(p.vertices) - 2 for p in o.data.polygons) for o in meshes),
        "modifiers": sum(len(o.modifiers) for o in meshes),
        "materials": len(bpy.data.materials),
    }


def t_select(a):
    if "names" in a:
        for obj in bpy.context.scene.objects:
            obj.select_set(obj.name in a["names"])
        if a["names"]:
            bpy.context.view_layer.objects.active = obj_by_name(a["names"][0])
    return {"selected": [o.name for o in bpy.context.selected_objects],
            "active": bpy.context.active_object.name if bpy.context.active_object else None}


TOOLS = {
    "blender_tool_add": t_tool_add,
    "blender_save_copy": t_save_copy,
    "blender_assembly": t_assembly,
    "blender_tank": t_tank,
    "blender_clear": t_clear,
    "blender_session": t_session, "blender_tree": t_tree, "blender_object_info": t_object_info,
    "blender_create": t_create, "blender_update": t_update, "blender_delete": t_delete,
    "blender_material": t_material, "blender_modifier": t_modifier, "blender_animation": t_animation,
    "blender_render": t_render, "blender_export": t_export, "blender_collection": t_collection,
    "blender_shade": t_shade, "blender_apply": t_apply, "blender_stats": t_stats,
    "blender_select": t_select,
}
WRITE_TOOLS = {"blender_clear", "blender_save_copy", "blender_tool_add", "blender_assembly", "blender_tank", "blender_create", "blender_update", "blender_delete", "blender_material",
               "blender_modifier", "blender_animation", "blender_render", "blender_export",
               "blender_collection", "blender_shade", "blender_apply", "blender_select"}


def tick():
    if not STATE["session"]:
        return 2.0
    try:
        post("/heartbeat", {"session": STATE["session"], "editor": EDITOR, "busy": STATE["busy"]})
        batch = get("/poll?session=" + STATE["session"])
        if batch.get("error"):
            raise ConnectionError(batch["error"])
        STATE["link_error"] = False
        got = len(batch.get("commands") or [])
        if got:
            addon_log("POLL " + str(got) + " session=" + str(STATE["session"]))
        for command in batch.get("commands") or []:
            tool = command.get("tool")
            started = time.time()
            STATE["busy"] = True
            visible = not str(command.get("id", "")).startswith("harvest-")
            STATE["current"] = str(tool) if visible else ""
            try:
                if tool not in TOOLS:
                    raise ValueError("Инструмент не объявлен: " + str(tool))
                data = TOOLS[tool](command.get("arguments") or {})
                data["tool"] = tool
                data["write"] = tool in WRITE_TOOLS
                if data["write"]:
                    bpy.context.scene["streamxr_touched"] = time.time()
                    addon_log("DIRTY " + str(bpy.data.is_dirty) + " after " + str(tool))
                addon_log("RESULT send id=" + str(command.get("id")) + " session=" + str(STATE["session"]))
                post("/result", {"session": STATE["session"], "id": command["id"], "ok": True, "data": data,
                                 "ms": int((time.time() - started) * 1000)})
                if visible:
                    STATE.update(last=tool, last_ms=int((time.time() - started) * 1000),
                                 count=STATE["count"] + 1, error="")
            except Exception as exc:
                if visible:
                    STATE.update(last=tool, error=str(exc)[:160])
                addon_log("RESULT send id=" + str(command.get("id")) + " session=" + str(STATE["session"]))
                post("/result", {"session": STATE["session"], "id": command["id"], "ok": False, "error": str(exc)[:400],
                                 "ms": int((time.time() - started) * 1000)})
            finally:
                STATE.update(busy=False, current="")
    except Exception:
        STATE["link_error"] = True
    return 0.5


class STREAMXR_OT_connect(bpy.types.Operator):
    bl_idname = "streamxr.connect"
    bl_label = "Подключить мост"

    def execute(self, context):
        info = t_session({})
        reply = post("/hello", {"editor": EDITOR, "version": ".".join(map(str, bl_info["version"])),
                                "project": info["file"], "tools": sorted(TOOLS)})
        STATE.update(session=reply["session"], last="", error="", link_error=False)
        if not bpy.app.timers.is_registered(tick):
            bpy.app.timers.register(tick, first_interval=0.5)
        return {"FINISHED"}


class STREAMXR_OT_disconnect(bpy.types.Operator):
    bl_idname = "streamxr.disconnect"
    bl_label = "Отключить мост"

    def execute(self, context):
        if STATE["session"]:
            try:
                post("/disconnect", {"session": STATE["session"]})
            except OSError:
                pass
        STATE.update(session=None, current="", last="", error="", link_error=False)
        if bpy.app.timers.is_registered(tick):
            bpy.app.timers.unregister(tick)
        return {"FINISHED"}


class STREAMXR_OT_clear(bpy.types.Operator):
    bl_idname = "streamxr.clear"
    bl_label = "Очистить сцену"
    bl_description = "Убрать все объекты, кроме перечисленных в keep"

    def execute(self, context):
        result = t_clear({})
        self.report({"INFO"}, "Убрано: " + str(len(result["removed"])))
        return {"FINISHED"}


class STREAMXR_PT_panel(bpy.types.Panel):
    bl_label = "СТРИМ · мост"
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "СТРИМ"

    def draw(self, context):
        layout = self.layout
        layout.use_property_split = False
        layout.use_property_decorate = False

        online = bool(STATE["session"]) and not STATE["link_error"]
        layout.label(text="На связи" if online else "Нет связи", icon="LINKED" if online else "UNLINKED")
        if online:
            layout.label(text=STATE["current"] or "Ожидание поручения")
            if STATE["last"]:
                title = "Ошибка" if STATE["error"] else "Выполнено"
                layout.label(text=title + " · " + STATE["last"], icon="ERROR" if STATE["error"] else "CHECKMARK")
        if STATE["session"]:
            layout.operator("streamxr.disconnect", icon="UNLINKED")
        else:
            layout.operator("streamxr.connect", icon="LINKED")


class STREAMXR_PT_details(bpy.types.Panel):
    bl_label = "Подробнее о подключении"
    bl_parent_id = "STREAMXR_PT_panel"
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "СТРИМ"
    bl_options = {"DEFAULT_CLOSED"}

    def draw(self, context):
        layout = self.layout
        layout.label(text=f"Инструментов · {len(TOOLS)}    Выполнено · {STATE['count']}")
        if STATE["error"]:
            layout.label(text=STATE["error"], icon="ERROR")
        sc = layout.box()
        sc.label(text="СЦЕНА", icon="SCENE_DATA")
        row = sc.row(align=True)
        row.label(text="Объектов: " + str(len(context.scene.objects)))
        row.label(text="Материалов: " + str(len(bpy.data.materials)))
        row = sc.row()
        row.scale_y = 0.7
        row.label(text=("Файл: " + (bpy.data.filepath.split("\\")[-1] if bpy.data.filepath else "не сохранён")), icon="FILE_BLEND")
        if bpy.data.is_dirty:
            r = sc.row()
            r.alert = True
            r.scale_y = 0.7
            r.label(text="Есть несохранённые изменения", icon="INFO")

        layout.operator("streamxr.clear", icon="TRASH")


CLASSES = (STREAMXR_OT_connect, STREAMXR_OT_disconnect, STREAMXR_OT_clear, STREAMXR_PT_panel, STREAMXR_PT_details)


def _autoconnect():
    if STATE["session"]:
        return None
    if not read_token():
        addon_log("NO TOKEN")
        return 3.0
    try:
        info = t_session({})
        reply = post("/hello", {"editor": EDITOR, "version": ".".join(map(str, bl_info["version"])),
                                "project": info.get("file", ""), "tools": sorted(TOOLS)})
        addon_log("HELLO " + str(reply)[:220])
        if "session" in reply:
            STATE["session"] = reply["session"]
            STATE.update(last="", error="", link_error=False)
            if not bpy.app.timers.is_registered(tick):
                bpy.app.timers.register(tick, first_interval=0.5)
            addon_log("SESSION " + str(reply["session"]))
            try:
                for area in bpy.context.screen.areas:
                    if area.type == "VIEW_3D":
                        area.spaces.active.show_region_ui = True
                        for region in area.regions:
                            if region.type == "UI":
                                try:
                                    region.active_panel_category = "СТРИМ"
                                except Exception:
                                    pass
                                region.tag_redraw()
                        area.tag_redraw()
            except Exception:
                pass
            cleared = clear_template_scene()
            if cleared:
                addon_log("CLEARED " + str(cleared))
            return None
        STATE["link_error"] = True
    except Exception as exc:
        addon_log("FAIL " + str(exc)[:220])
        STATE["link_error"] = True
    return 3.0


def register():
    for cls in CLASSES:
        bpy.utils.register_class(cls)
    try:
        open(ADDON_LOG, "w", encoding="utf-8").close()
    except Exception:
        pass
    addon_log("REGISTER tools=" + str(len(TOOLS)))
    try:
        bpy.context.preferences.view.show_splash = False
    except Exception:
        pass
    if not bpy.app.timers.is_registered(_autoconnect):
        bpy.app.timers.register(_autoconnect, first_interval=1.0)


def unregister():
    if bpy.app.timers.is_registered(_autoconnect):
        bpy.app.timers.unregister(_autoconnect)
    if bpy.app.timers.is_registered(tick):
        bpy.app.timers.unregister(tick)
    for cls in reversed(CLASSES):
        bpy.utils.unregister_class(cls)