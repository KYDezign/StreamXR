"""StreamXR Bridge for Unreal Engine. Опрос локального реле, исполнение в редакторе, возврат результата."""
import os
import json
import time
import http.client
from urllib.parse import urlencode

import unreal

# importlib.reload must release the callbacks owned by the previous module instance.
if "disconnect" in globals():
    disconnect()

VERSION = "0.2.2"
EDITOR = "unreal"
STATE = {"session": None, "handle": None, "count": 0, "last": "", "next_poll": 0.0, "shutdown": None,
         "link_ok": False, "last_ok": None, "current": "", "menu": False, "menu_attempted": False}

EAL = unreal.EditorActorSubsystem()
EAS = unreal.get_editor_subsystem(unreal.EditorAssetSubsystem)
LES = unreal.get_editor_subsystem(unreal.LevelEditorSubsystem)
ARS = unreal.AssetRegistryHelpers.get_asset_registry()


def token_path():
    configured = os.environ.get("STREAMXR_RELAY_TOKEN_FILE")
    if configured:
        return configured
    base = os.environ.get("LOCALAPPDATA")
    if base:
        return os.path.join(base, "Programs", "StreamXR", "data", "relay-token")


def file_token():
    path = token_path()
    if path:
        try:
            with open(path, encoding="utf-8") as handle:
                return handle.read().strip()
        except OSError:
            pass
    return ""


# A launcher may use an isolated profile. Never switch that profile to the user's relay.
RELAY_PORT = int(os.environ.get("STREAMXR_UNREAL_RELAY_PORT", "8768"))
_launch_token = os.environ.get("STREAMXR_RELAY_TOKEN", "")
_use_token_file = RELAY_PORT == 8768 and (bool(os.environ.get("STREAMXR_RELAY_TOKEN_FILE")) or not _launch_token or _launch_token == file_token())


def read_token():
    return file_token() if _use_token_file else _launch_token


class RelayRejected(ConnectionError):
    """An authenticated session must be negotiated again."""


def request(method, path, payload=None):
    connection = http.client.HTTPConnection("127.0.0.1", RELAY_PORT, timeout=0.6)
    try:
        body = json.dumps(payload).encode("utf-8") if payload is not None else None
        connection.request(method, path, body, {"Content-Type": "application/json"})
        response = connection.getresponse()
        if response.status != 200:
            raise ConnectionError("HTTP " + str(response.status))
        reply = json.loads(response.read())
        if "error" in reply:
            raise RelayRejected(reply["error"])
        return reply
    finally:
        connection.close()


def post(path, payload):
    return request("POST", path, dict(payload, token=read_token()))


def get(path):
    return request("GET", path + "&" + urlencode({"token": read_token()}))


def actor_by_label(label):
    for actor in EAL.get_all_level_actors():
        if actor.get_actor_label() == label:
            return actor
    raise ValueError("Актор не найден: " + str(label))


def vec(value):
    if not isinstance(value, (list, tuple)) or len(value) != 3:
        raise ValueError("Ожидается вектор из трёх чисел")
    return unreal.Vector(float(value[0]), float(value[1]), float(value[2]))


def rot(value):
    return unreal.Rotator(float(value[0]), float(value[1]), float(value[2]))


def t_session(a):
    world = unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem).get_editor_world()
    return {
        "project": unreal.Paths.convert_relative_path_to_full(unreal.Paths.get_project_file_path()),
        "engine": unreal.SystemLibrary.get_engine_version(),
        "level": world.get_path_name().split(".")[0] if world else None,
        "actors": len(EAL.get_all_level_actors()),
        "selected": len(EAL.get_selected_level_actors()),
    }


def t_tree(a):
    rows = []
    for actor in EAL.get_all_level_actors():
        rows.append({"label": actor.get_actor_label(), "class": actor.get_class().get_name(),
                     "folder": str(actor.get_folder_path()),
                     "hidden": actor.is_temporarily_hidden_in_editor()})
    return {"actors": rows, "total": len(rows)}


def t_actor_info(a):
    actor = actor_by_label(a["label"])
    loc = actor.get_actor_location()
    rotation = actor.get_actor_rotation()
    scale = actor.get_actor_scale3d()
    comps = actor.get_components_by_class(unreal.ActorComponent)
    return {
        "label": actor.get_actor_label(), "class": actor.get_class().get_name(),
        "location": [loc.x, loc.y, loc.z],
        "rotation": [rotation.roll, rotation.pitch, rotation.yaw],
        "scale": [scale.x, scale.y, scale.z],
        "mobility": str(actor.root_component.mobility) if actor.root_component else None,
        "tags": [str(t) for t in actor.tags],
        "components": [{"name": c.get_name(), "class": c.get_class().get_name()} for c in comps],
    }


SPAWNERS = {
    "static_mesh": unreal.StaticMeshActor,
    "point_light": unreal.PointLight,
    "spot_light": unreal.SpotLight,
    "directional_light": unreal.DirectionalLight,
    "rect_light": unreal.RectLight,
    "camera": unreal.CameraActor,
    "empty": unreal.Actor,
    "post_process": unreal.PostProcessVolume,
    "sky_light": unreal.SkyLight,
    "sky_atmosphere": unreal.SkyAtmosphere,
    "exponential_fog": unreal.ExponentialHeightFog,
}


def t_spawn(a):
    kind = a.get("kind", "static_mesh")
    if kind not in SPAWNERS:
        raise ValueError("Тип актора не разрешён: " + str(kind))
    location = vec(a.get("location", [0, 0, 0]))
    rotation = rot(a.get("rotation", [0, 0, 0]))
    actor = EAL.spawn_actor_from_class(SPAWNERS[kind], location, rotation)
    if actor is None:
        raise ValueError("Редактор не создал актора")
    actor.set_actor_label(a.get("label") or kind)
    if "scale" in a:
        actor.set_actor_scale3d(vec(a["scale"]))
    if "mesh" in a and kind == "static_mesh":
        mesh = EAS.load_asset(a["mesh"])
        if mesh is None:
            raise ValueError("Mesh не найден: " + a["mesh"])
        actor.static_mesh_component.set_static_mesh(mesh)
    return {"created": [{"label": actor.get_actor_label(), "class": actor.get_class().get_name()}]}


def t_update(a):
    actor = actor_by_label(a["label"])
    if "location" in a:
        actor.set_actor_location(vec(a["location"]), False, False)
    if "rotation" in a:
        actor.set_actor_rotation(rot(a["rotation"]), False)
    if "scale" in a:
        actor.set_actor_scale3d(vec(a["scale"]))
    if "new_label" in a:
        actor.set_actor_label(a["new_label"])
    if "hidden" in a:
        actor.set_is_temporarily_hidden_in_editor(bool(a["hidden"]))
    return {"label": actor.get_actor_label()}


def t_delete(a):
    actor = actor_by_label(a["label"])
    label = actor.get_actor_label()
    EAL.destroy_actor(actor)
    return {"deleted": label}


def t_asset_list(a):
    filt = unreal.ARFilter(class_names=[a["class"]] if a.get("class") else [],
                           package_paths=[a["path"]] if a.get("path") else ["/Game"],
                           recursive_paths=True)
    assets = ARS.get_assets(filt)
    return {"assets": [{"name": str(x.asset_name), "path": str(x.package_name),
                        "class": str(x.asset_class_path.asset_name)} for x in assets[:400]],
            "total": len(assets)}


def t_asset_import(a):
    task = unreal.AssetImportTask()
    task.filename = a["file"]
    task.destination_path = a.get("destination", "/Game/StreamXR")
    task.automated = True
    task.replace_existing = bool(a.get("replace", False))
    task.save = True
    unreal.AssetToolsHelpers.get_asset_tools().import_asset_tasks([task])
    return {"imported": list(task.imported_object_paths), "destination": task.destination_path}


def t_material(a):
    tools = unreal.AssetToolsHelpers.get_asset_tools()
    path = a.get("path", "/Game/StreamXR")
    name = a["name"]
    full = path + "/" + name
    mat = EAS.load_asset(full)
    if mat is None:
        mat = tools.create_asset(name, path, unreal.Material, unreal.MaterialFactoryNew())
    mel = unreal.MaterialEditingLibrary
    if "base_color" in a:
        expr = mel.create_material_expression(mat, unreal.MaterialExpressionConstant3Vector, -400, 0)
        c = a["base_color"]
        expr.set_editor_property("constant", unreal.LinearColor(c[0], c[1], c[2], 1.0))
        mel.connect_material_property(expr, "", unreal.MaterialProperty.MP_BASE_COLOR)
    for key, prop in (("metallic", unreal.MaterialProperty.MP_METALLIC),
                      ("roughness", unreal.MaterialProperty.MP_ROUGHNESS),
                      ("specular", unreal.MaterialProperty.MP_SPECULAR)):
        if key in a:
            expr = mel.create_material_expression(mat, unreal.MaterialExpressionScalarParameter, -400, 120)
            expr.set_editor_property("parameter_name", key)
            expr.set_editor_property("default_value", float(a[key]))
            mel.connect_material_property(expr, "", prop)
    mel.recompile_material(mat)
    EAS.save_asset(full)
    if "apply_to" in a:
        actor = actor_by_label(a["apply_to"])
        for comp in actor.get_components_by_class(unreal.MeshComponent):
            comp.set_material(0, mat)
    return {"material": full, "applied": a.get("apply_to")}


def t_mesh_info(a):
    mesh = EAS.load_asset(a["asset"])
    if mesh is None:
        raise ValueError("Ассет не найден: " + a["asset"])
    return {
        "asset": a["asset"], "class": mesh.get_class().get_name(),
        "sections": unreal.StaticMeshEditorSubsystem().get_lod_count(mesh),
        "nanite": bool(mesh.get_editor_property("nanite_settings").enabled) if hasattr(mesh, "nanite_settings") else None,
        "lightmap_resolution": mesh.get_editor_property("light_map_resolution") if hasattr(mesh, "light_map_resolution") else None,
    }


def t_level(a):
    action = a.get("action", "info")
    if action == "save":
        LES.save_current_level()
        return {"saved": True}
    if action == "new":
        LES.new_level(a["path"])
        return {"created": a["path"]}
    if action == "load":
        LES.load_level(a["path"])
        return {"loaded": a["path"]}
    world = LES.get_current_level()
    return {"level": world.get_name() if world else None,
            "actors": len(EAL.get_all_level_actors())}


def t_sequence(a):
    tools = unreal.AssetToolsHelpers.get_asset_tools()
    path = a.get("path", "/Game/StreamXR")
    full = path + "/" + a["name"]
    seq = EAS.load_asset(full)
    if seq is None:
        seq = tools.create_asset(a["name"], path, unreal.LevelSequence, unreal.LevelSequenceFactoryNew())
    seq.set_display_rate(unreal.FrameRate(int(a.get("fps", 30)), 1))
    seq.set_playback_end(int(a.get("frames", 150)))
    bound = []
    for label in a.get("bind") or []:
        actor = actor_by_label(label)
        binding = seq.add_possessable(actor)
        bound.append(actor.get_actor_label())
        if a.get("keyframe_transform", True):
            track = binding.add_track(unreal.MovieScene3DTransformTrack)
            section = track.add_section()
            section.set_start_frame(0)
            section.set_end_frame(int(a.get("frames", 150)))
    EAS.save_asset(full)
    return {"sequence": full, "bound": bound, "frames": seq.get_playback_end()}


def t_render(a):
    if a.get("mode", "screenshot") == "screenshot":
        unreal.AutomationLibrary.take_high_res_screenshot(
            int(a.get("width", 1920)), int(a.get("height", 1080)), a["path"])
        return {"path": a["path"], "mode": "screenshot"}
    subsystem = unreal.get_editor_subsystem(unreal.MoviePipelineQueueSubsystem)
    queue = subsystem.get_queue()
    job = queue.allocate_new_job(unreal.MoviePipelineExecutorJob)
    job.map = unreal.SoftObjectPath(LES.get_current_level().get_path_name())
    job.set_configuration(unreal.MoviePipelineMasterConfig())
    return {"queued": True, "jobs": len(queue.get_jobs())}


def t_lighting(a):
    pp = None
    for actor in EAL.get_all_level_actors():
        if isinstance(actor, unreal.PostProcessVolume):
            pp = actor
            break
    if pp is None:
        pp = EAL.spawn_actor_from_class(unreal.PostProcessVolume, unreal.Vector(0, 0, 0))
        pp.set_actor_label("StreamXR Post")
    settings = pp.settings
    if "exposure" in a:
        settings.set_editor_property("auto_exposure_bias", float(a["exposure"]))
    if "bloom" in a:
        settings.set_editor_property("bloom_intensity", float(a["bloom"]))
    if "unbounded" in a:
        pp.set_editor_property("unbound", bool(a["unbounded"]))
    return {"volume": pp.get_actor_label(), "exposure": a.get("exposure")}


def t_telemetry(a):
    unreal.SystemLibrary.execute_console_command(None, "stat unit")
    return {
        "actors": len(EAL.get_all_level_actors()),
        "engine": unreal.SystemLibrary.get_engine_version(),
        "stat": "unit",
        "note": "Точные кадры снимаются через stat unit в окне редактора",
    }


def t_pie(a):
    if a.get("action", "start") == "start":
        LES.editor_play_simulate() if a.get("simulate") else LES.editor_play_in_viewport()
        return {"pie": "started"}
    LES.editor_end_play()
    return {"pie": "stopped"}


def t_select(a):
    if "labels" in a:
        EAL.set_selected_level_actors([actor_by_label(x) for x in a["labels"]])
    return {"selected": [x.get_actor_label() for x in EAL.get_selected_level_actors()]}


TOOLS = {
    "ue_session": t_session, "ue_tree": t_tree, "ue_actor_info": t_actor_info,
    "ue_spawn": t_spawn, "ue_update": t_update, "ue_delete": t_delete,
    "ue_asset_list": t_asset_list, "ue_asset_import": t_asset_import,
    "ue_material": t_material, "ue_mesh_info": t_mesh_info, "ue_level": t_level,
    "ue_sequence": t_sequence, "ue_render": t_render, "ue_lighting": t_lighting,
    "ue_telemetry": t_telemetry, "ue_pie": t_pie, "ue_select": t_select,
}
WRITE_TOOLS = {"ue_spawn", "ue_update", "ue_delete", "ue_asset_import", "ue_material",
               "ue_level", "ue_sequence", "ue_render", "ue_lighting", "ue_pie", "ue_select"}


MENU_PATH = "LevelEditor.MainMenu.Tools"
MENU_SECTION = "StreamXR"
MENU_ENTRY = "StreamXRBridgeStatus"


def status_text():
    online = STATE["session"] and STATE["link_ok"]
    lines = ["На связи" if online else "Нет связи"]
    if online:
        lines.append(STATE["current"] or "Ожидание поручения")
    if STATE["last_ok"] is not None:
        lines.append(("Выполнено" if STATE["last_ok"] else "Ошибка") + " · " + STATE["last"])
    return "\n".join(lines)


def show_status():
    unreal.EditorDialog.show_message("СТРИМ · Unreal Engine", status_text(), unreal.AppMsgType.OK)


def register_status_menu():
    menus = unreal.ToolMenus.get()
    menu = menus.extend_menu(MENU_PATH)
    entry = unreal.ToolMenuEntry(name=MENU_ENTRY, type=unreal.MultiBlockType.MENU_ENTRY)
    entry.set_label("СТРИМ · состояние")
    entry.set_tool_tip("Связь с ядром и последний ответ редактора")
    entry.set_string_command(unreal.ToolMenuStringCommandType.PYTHON, "",
                             "import streamxr_unreal; streamxr_unreal.show_status()")
    menu.add_menu_entry(MENU_SECTION, entry)
    STATE["menu"] = True
    menus.refresh_all_widgets()


def tick(delta):
    now = time.monotonic()
    if now < STATE["next_poll"]:
        return
    STATE["next_poll"] = now + (0.5 if STATE["session"] else 3.0)
    try:
        if not STATE["menu_attempted"]:
            STATE["menu_attempted"] = True
            try:
                register_status_menu()
            except Exception as exc:
                unreal.log_warning("StreamXR status menu: " + str(exc))
        if not STATE["session"]:
            if read_token():
                connect()
            return
        post("/heartbeat", {"session": STATE["session"], "editor": EDITOR, "busy": False})
        batch = get("/poll?session=" + STATE["session"])
        STATE["link_ok"] = True
        for command in batch.get("commands") or []:
            tool = command.get("tool")
            visible = not str(command.get("id", "")).startswith("harvest-")
            STATE["current"] = str(tool) if visible else ""
            started = time.time()
            try:
                if tool not in TOOLS:
                    raise ValueError("Инструмент не объявлен: " + str(tool))
                data = TOOLS[tool](command.get("arguments") or {})
                data["tool"] = tool
                data["write"] = tool in WRITE_TOOLS
                result = {"ok": True, "data": data}
            except Exception as exc:
                result = {"ok": False, "error": str(exc)[:400]}
            result.update(session=STATE["session"], id=command["id"], ms=int((time.time()-started)*1000))
            post("/result", result)
            STATE["count"] += 1
            if visible:
                STATE.update(last=tool, last_ok=result["ok"])
            STATE["current"] = ""
    except (OSError, ValueError, http.client.HTTPException) as exc:
        if isinstance(exc, RelayRejected):
            STATE["session"] = None
        STATE["next_poll"] = now + 3.0
        STATE.update(link_ok=False, current="")


def start_autoconnect():
    if STATE["handle"] is None:
        STATE["handle"] = unreal.register_slate_post_tick_callback(tick)
    if STATE["shutdown"] is None:
        STATE["shutdown"] = unreal.register_python_shutdown_callback(_on_shutdown)


def connect():
    start_autoconnect()
    if not STATE["session"]:
        info = t_session({})
        reply = post("/hello", {"editor": EDITOR, "version": VERSION,
                                "project": info["project"], "tools": sorted(TOOLS)})
        if not reply.get("session"):
            raise ConnectionError("СТРИМ не вернул идентификатор сессии")
        STATE.update(session=reply["session"], last="", last_ok=None, link_ok=True)
        unreal.log("StreamXR Bridge connected: " + info["project"])
    return STATE["session"]


def _on_shutdown():
    STATE["shutdown"] = None
    disconnect()


def disconnect():
    if STATE["menu"]:
        menus = unreal.ToolMenus.get()
        menus.remove_entry(MENU_PATH, MENU_SECTION, MENU_ENTRY)
        STATE["menu"] = False
    if STATE["shutdown"] is not None:
        unreal.unregister_python_shutdown_callback(STATE["shutdown"])
        STATE["shutdown"] = None
    if STATE["handle"] is not None:
        unreal.unregister_slate_post_tick_callback(STATE["handle"])
    session = STATE["session"]
    STATE.update(handle=None, session=None, next_poll=0.0, count=0, last="", last_ok=None, current="", link_ok=False, menu_attempted=False)
    if session:
        try:
            post("/disconnect", {"session": session})
        except (OSError, ValueError, http.client.HTTPException):
            pass


start_autoconnect()
