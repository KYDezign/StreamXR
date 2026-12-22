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

VERSION = "0.3.2"
EDITOR = "unreal"
STATE = {"session": None, "handle": None, "count": 0, "last": "", "next_poll": 0.0, "shutdown": None,
         "link_ok": False, "last_ok": None, "current": "", "menu": False, "menu_attempted": False}

EAL = unreal.get_editor_subsystem(unreal.EditorActorSubsystem)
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


def dirty_packages():
    """Never silently discard pending edits on a project/map switch."""
    util = unreal.EditorLoadingAndSavingUtils
    return {"maps": [p.get_name() for p in util.get_dirty_map_packages()],
            "content": [p.get_name() for p in util.get_dirty_content_packages()]}


def background_status():
    """Only surface the current project's small progress record, never execute it."""
    root = unreal.Paths.convert_relative_path_to_full(unreal.Paths.project_dir())
    try:
        with open(os.path.join(root, "Saved", "StreamXR", "progress.json"), "rb") as stream:
            data = stream.read(16385)
        if len(data) > 16384:
            raise ValueError("size")
        doc = json.loads(data.decode("utf8"))
        project = os.path.splitext(os.path.basename(unreal.Paths.get_project_file_path()))[0]
        if (not isinstance(doc, dict) or doc.get("schema") != 1 or doc.get("project") != project or
                doc.get("state") not in ("running","done","failed","cancelled") or
                doc.get("scope") not in ("project","copy") or
                not all(type(doc[k]) is int for k in ("started_unix","updated_unix","completed","total")) or
                not 0 < doc["started_unix"] <= doc["updated_unix"] <= time.time()+10 or
                not 0 <= doc["completed"] <= doc["total"] <= 1000 or not doc["total"] or
                (doc["state"] == "done" and doc["completed"] != doc["total"]) or
                not all(isinstance(doc[k], str) for k in ("phase","detail"))):
            raise ValueError("schema")
        out = {k: doc[k] for k in ("scope","state","started_unix","updated_unix","completed","total")}
        out.update(phase=doc["phase"][:96], detail=doc["detail"][:180],
                   stale=doc["state"] == "running" and time.time()-doc["updated_unix"] > 30)
        return out
    except FileNotFoundError:
        return None
    except (OSError, KeyError, ValueError, TypeError, RecursionError):
        return {"state": "unavailable"}


def t_session(a):
    subsystem = unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem)
    play = subsystem.get_game_world()
    world = play or subsystem.get_editor_world()
    return {
        "playing": bool(play), "bridge": VERSION, "dirty": dirty_packages(),
        "background": background_status(),
        "diagnostics": getattr(getattr(unreal, "StreamXRActivity", None), "diagnostics", lambda: "")(),
        "project": unreal.Paths.convert_relative_path_to_full(unreal.Paths.get_project_file_path()),
        "engine": unreal.SystemLibrary.get_engine_version(),
        "level": world.get_path_name().split(".")[0] if world else None,
        "actors": len(unreal.GameplayStatics.get_all_actors_of_class(play, unreal.Actor)) if play else len(EAL.get_all_level_actors()),
        "selected": None if play else len(EAL.get_selected_level_actors()),
    }


def t_tree(a):
    rows = []
    for actor in EAL.get_all_level_actors():
        rows.append({"label": actor.get_actor_label(), "class": actor.get_class().get_name(),
                     "folder": str(actor.get_folder_path()),
                     "hidden": actor.is_temporarily_hidden_in_editor()})
        if a.get("geometry") is True:
            center, extent = actor.get_actor_bounds(False)
            component = actor.get_component_by_class(unreal.StaticMeshComponent)
            mesh = component.static_mesh if component else None
            def xyz(v):
                return [v.x, v.y, v.z]
            rows[-1].update(package=actor.get_level().get_outer().get_path_name().split(".")[0],
                            tags=[str(t) for t in actor.tags], center=xyz(center),
                            extent=xyz(extent), location=xyz(actor.get_actor_location()),
                            scale=xyz(actor.get_actor_scale3d()), mesh=mesh.get_name() if mesh else None)
    return {"actors": rows, "total": len(rows)}


def t_actor_info(a):
    actor = actor_by_label(a["label"])
    loc = actor.get_actor_location()
    rotation = actor.get_actor_rotation()
    scale = actor.get_actor_scale3d()
    comps = actor.get_components_by_class(unreal.ActorComponent)
    if a.get("required_tag") and a["required_tag"] not in map(str, actor.tags):
        raise ValueError("Unexpected actor tag")
    return {
        "meshes": [{"name": c.get_name(), "visible": bool(c.get_editor_property("visible"))}
                   for c in actor.get_components_by_class(unreal.MeshComponent)],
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
    if a.get("required_tag") and a["required_tag"] not in map(str, actor.tags):
        raise ValueError("Unexpected actor tag")
    if "mesh_visible" in a:
        components = actor.get_components_by_class(unreal.MeshComponent)
        if not components or type(a["mesh_visible"]) is not bool:
            raise ValueError("Expected mesh components and boolean visibility")
        with unreal.ScopedEditorTransaction("StreamXR mesh visibility"):
            actor.modify()
            for component in components:
                component.modify()
                component.set_editor_property("visible", a["mesh_visible"])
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
    if a.get("create_only") and EAS.does_asset_exist(full):
        raise ValueError("Material already exists: " + full)
    mat = EAS.load_asset(full) if EAS.does_asset_exist(full) else None
    if mat is None:
        mat = tools.create_asset(name, path, unreal.Material, unreal.MaterialFactoryNew())
    mel = unreal.MaterialEditingLibrary
    if "base_color" in a:
        c = a["base_color"]
        value = unreal.LinearColor(c[0], c[1], c[2], 1.0)
        if a.get("tint_parameter"):
            expr = mel.create_material_expression(mat, unreal.MaterialExpressionVectorParameter, -400, 0)
            expr.set_editor_property("parameter_name", str(a["tint_parameter"]))
            expr.set_editor_property("default_value", value)
            mat.set_editor_property("used_with_instanced_static_meshes", True)
        else:
            expr = mel.create_material_expression(mat, unreal.MaterialExpressionConstant3Vector, -400, 0)
            expr.set_editor_property("constant", value)
        mel.connect_material_property(expr, "", unreal.MaterialProperty.MP_BASE_COLOR)
        if a.get("ambient_tint"):
            glow = mel.create_material_expression(mat, unreal.MaterialExpressionVectorParameter, -400, 440)
            glow.set_editor_property("parameter_name", "AmbientTint")
            glow.set_editor_property("default_value", unreal.LinearColor(0, 0, 0, 1))
            mel.connect_material_property(glow, "", unreal.MaterialProperty.MP_EMISSIVE_COLOR)
    for key, prop in (("metallic", unreal.MaterialProperty.MP_METALLIC),
                      ("roughness", unreal.MaterialProperty.MP_ROUGHNESS),
                      ("specular", unreal.MaterialProperty.MP_SPECULAR)):
        if key in a:
            expr = mel.create_material_expression(mat, unreal.MaterialExpressionScalarParameter, -400, 120)
            expr.set_editor_property("parameter_name", key)
            expr.set_editor_property("default_value", float(a[key]))
            mel.connect_material_property(expr, "", prop)
    mel.recompile_material(mat)
    if not EAS.save_asset(full, only_if_is_dirty=False):
        raise RuntimeError("Material save failed: " + full)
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
        return {"saved": bool(LES.save_current_level())}
    if action in ("load","new"):
        if unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem).get_game_world():
            raise RuntimeError("Остановите Play перед сменой уровня")
        if any(dirty_packages().values()):
            raise RuntimeError("Есть несохранённые изменения. Сохраните их перед сменой уровня")
    if action == "new":
        if not LES.new_level(a["path"]):
            raise RuntimeError("Level creation failed: " + a["path"])
        return {"created": a["path"]}
    if action == "load":
        if not LES.load_level(a["path"]):
            raise RuntimeError("Level load failed: " + a["path"])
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
    if a.get("action") not in ("start", "stop"):
        raise ValueError("Нужен action start или stop")
    if a["action"] == "start":
        LES.editor_play_simulate() if a.get("simulate") else LES.editor_play_in_viewport()
        return {"pie": "start_requested"}
    LES.editor_end_play()
    return {"pie": "stop_requested"}


def t_select(a):
    if "labels" in a:
        EAL.set_selected_level_actors([actor_by_label(x) for x in a["labels"]])
    return {"selected": [x.get_actor_label() for x in EAL.get_selected_level_actors()]}


# Locations describe the stock editor layout. They are not screen coordinates.
GUIDE = {
    "scene": ("Level Editor > Outliner / Details", "ue_tree ue_actor_info ue_select ue_spawn ue_update ue_delete", "Сверить проект, уровень, компонент и трансформацию до и после действия."),
    "content": ("Content Drawer > Content Browser", "ue_asset_list ue_asset_import ue_dependencies", "Проверить пакет, класс и ссылки после повторного открытия."),
    "blueprint": ("Blueprint Editor > Components / My Blueprint / Event Graph", "ue_blueprint ue_dependencies", "Сверить родителя и сгенерированный класс. Для изменения графа нужен отдельный инструмент."),
    "umg": ("Content Browser > Add > User Interface > Widget Blueprint > Designer / Hierarchy / Graph", "ue_blueprint ue_create_widget ue_dependencies ue_play_state", "Проверить родителя, композицию и ввод в Play. Класс виджета не подтверждает его видимость."),
    "levels": ("Window > Levels / World Settings", "ue_session ue_level ue_tree", "Сравнить группы после холодного открытия карты. Для World Partition проверить загруженные ячейки."),
    "materials": ("Content Browser > Material Editor / Static Mesh Editor", "ue_material ue_mesh_info ue_dependencies", "Сверить слоты, зависимости и вид материала в сцене."),
    "lighting": ("Place Actors > Lights / Build", "ue_lighting ue_actor_info", "Проверить источник света и предупреждения сборки."),
    "cinematics": ("Cinematics > Sequencer / Movie Render Queue", "ue_sequence ue_render", "Проверить дорожки и полученные кадры отдельно."),
    "play": ("Level Editor > Play / Simulate / Stop", "ue_play_state ue_pie ue_telemetry", "После запроса запуска дождаться игрового мира. Останавливать только свой прогон."),
    "xr": ("Edit > Plugins > OpenXR / Blueprint > Components", "ue_api ue_play_state", "Проверить WidgetComponent, WidgetInteractionComponent и ввод на устройстве. Наличие класса не доказывает работу гарнитуры."),
    "bridge": ("Tools > СТРИМ · состояние", "ue_session ue_guide ue_api", "Сопоставить версию моста и активный проект с поручением."),
}


def t_guide(a):
    query = str(a.get("query", "")).strip().casefold()
    items = []
    for topic, (location, names, check) in GUIDE.items():
        if query and query not in " ".join((topic, location, names, check)).casefold():
            continue
        items.append({"topic": topic, "location": location, "check": check,
                      "tools": [{"id": name, "write": name in WRITE_TOOLS}
                                for name in names.split() if name in TOOLS]})
    return {"version": VERSION, "engine": unreal.SystemLibrary.get_engine_version(),
            "topics": items, "layout": "default", "authorization": "StreamXR"}


def t_api(a):
    # Only inspect exported classes. Never evaluate an expression or invoke a method.
    name = str(a.get("class", ""))
    query = str(a.get("query", "")).casefold()
    offset = max(0, int(a.get("offset", 0)))
    if not name:
        keys = sorted(k for k, v in vars(unreal).items()
                      if not k.startswith("_") and query in k.casefold() and isinstance(v, type))
        return {"classes": keys[offset:offset+40], "total": len(keys), "offset": offset}
    cls = vars(unreal).get(name)
    if name.startswith("_") or not isinstance(cls, type):
        raise ValueError("Класс не экспортирован в Python редактора")
    members = {}
    for base in cls.__mro__:
        for key, value in vars(base).items():
            if not key.startswith("_") and query in key.casefold() and key not in members:
                members[key] = {"name": key, "owner": base.__name__, "doc": (value.__doc__ or "")[:400]}
    return {"class": name, "total": len(members), "offset": offset,
            "members": [members[k] for k in sorted(members)[offset:offset+20]], "executable": False}


def project_asset(a):
    path = str(a.get("path", ""))
    if not path.startswith("/Game/") or not all(s and s.isidentifier() for s in path[1:].split("/")):
        raise ValueError("Нужен путь пакета /Game/... без расширения")
    data = ARS.get_assets_by_package_name(path)
    asset = next((obj for obj in data or [] if str(obj.asset_name) == path.rsplit("/", 1)[1]), None)
    if not asset:
        raise ValueError("Пакет отсутствует в реестре или ещё не проиндексирован")
    return path, asset


def t_dependencies(a):
    path, _ = project_asset(a)
    options = unreal.AssetRegistryDependencyOptions(include_hard_package_references=True,
                                                    include_soft_package_references=True)
    refs = sorted(str(v) for v in ARS.get_dependencies(path, options) or [])
    incoming = sorted(str(v) for v in ARS.get_referencers(path, options) or [])
    offset = max(0, int(a.get("offset", 0)))
    page = refs[offset:offset+100]
    return {"path": path, "dependencies": page, "referencers": incoming[offset:offset+100],
            "offset": offset, "direct": True, "counts": [len(refs), len(incoming)],
            "unresolvedOnPage": [v for v in page if v.startswith("/Game/") and not ARS.get_assets_by_package_name(v)]}


def t_blueprint(a):
    path, obj = project_asset(a)
    kind = str(obj.asset_class_path.asset_name)
    if not kind.endswith("Blueprint"):
        raise ValueError("Пакет не является Blueprint")
    return {"path": path, "type": kind, "widget": kind == "WidgetBlueprint",
            "parent": obj.get_tag_value("ParentClass"), "generated": obj.get_tag_value("GeneratedClass"),
            "nativeParent": obj.get_tag_value("NativeParentClass")}


def t_create_widget(a):
    path = str(a.get("path", ""))
    parts = path.split("/")
    if (not path.startswith("/Game/") or len(parts) < 4 or not parts[-1].startswith("WBP_")
            or not all(p.isascii() and p.isidentifier() for p in parts[1:])):
        raise ValueError("Укажите новый пакет /Game/Folder/WBP_Name")
    if EAS.does_asset_exist(path) or ARS.get_assets_by_package_name(path):
        raise ValueError("Пакет уже существует. Перезапись запрещена")
    parent = unreal.UserWidget.static_class()
    if a.get("parent"):
        base, data = project_asset({"path": a["parent"]})
        if str(data.asset_class_path.asset_name) != "WidgetBlueprint":
            raise ValueError("Родитель должен быть Widget Blueprint")
        parent = unreal.EditorAssetLibrary.load_blueprint_class(base)
        if not parent:
            raise ValueError("Не удалось загрузить класс родителя")
    factory = unreal.WidgetBlueprintFactory()
    factory.set_editor_property("parent_class", parent)
    folder, name = path.rsplit("/", 1)
    bp = unreal.AssetToolsHelpers.get_asset_tools().create_asset(name, folder, unreal.WidgetBlueprint, factory)
    if not bp:
        raise ValueError("UE не создал Widget Blueprint")
    unreal.BlueprintEditorLibrary.compile_blueprint(bp)
    if not EAS.save_loaded_asset(bp, only_if_is_dirty=False):
        raise ValueError("Виджет создан в памяти, сохранение не подтверждено")
    result = t_blueprint({"path": path})
    if parent.get_path_name() not in str(result["parent"]) or not result["generated"]:
        raise ValueError("Пакет записан. Требуется проверка родительского класса")
    return result


def t_play_state(a):
    worlds = unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem).get_game_world()
    return {"playing": bool(worlds), "world": worlds.get_path_name() if worlds else None}


TOOLS = {
    "ue_create_widget": t_create_widget, "ue_guide": t_guide, "ue_api": t_api, "ue_dependencies": t_dependencies,
    "ue_blueprint": t_blueprint, "ue_play_state": t_play_state,
    "ue_session": t_session, "ue_tree": t_tree, "ue_actor_info": t_actor_info,
    "ue_spawn": t_spawn, "ue_update": t_update, "ue_delete": t_delete,
    "ue_asset_list": t_asset_list, "ue_asset_import": t_asset_import,
    "ue_material": t_material, "ue_mesh_info": t_mesh_info, "ue_level": t_level,
    "ue_sequence": t_sequence, "ue_render": t_render, "ue_lighting": t_lighting,
    "ue_telemetry": t_telemetry, "ue_pie": t_pie, "ue_select": t_select,
}
WRITE_TOOLS = {"ue_create_widget", "ue_spawn", "ue_update", "ue_delete", "ue_asset_import", "ue_material",
               "ue_level", "ue_sequence", "ue_render", "ue_lighting", "ue_telemetry", "ue_pie", "ue_select"}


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


def monitor(state, tool="", milliseconds=0):
    # Never send arguments, asset paths, credentials or exception text to Slate.
    try:
        panel = getattr(unreal, "StreamXRActivity", None)
        if panel is not None:
            panel.publish(state, str(tool), int(milliseconds))
            if state in ("ok", "error"):
                unreal.log("StreamXR Monitor " + state + " " + str(tool))
    except Exception as exc:
        if not STATE.get("monitor_warned"):
            STATE["monitor_warned"] = True
            unreal.log_warning("StreamXR Monitor: " + type(exc).__name__)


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
        panel = getattr(unreal, "StreamXRActivity", None)
        request = getattr(panel, "take_request", lambda: "")()
        if request == "reconnect":
            previous = STATE["session"]
            STATE.update(session=None, link_ok=False, current="")
            monitor("offline")
            if previous:
                try:
                    post("/disconnect", {"session": previous})
                except (OSError, ValueError, http.client.HTTPException):
                    pass
        if request == "check":
            started = time.perf_counter()
            try:
                info = t_session({})
                monitor("ok", "ue_session · " + str(info["actors"]) + " объектов · выбрано " + str(info["selected"]), (time.perf_counter()-started)*1000)
            except Exception:
                monitor("error", "ue_session")
        if not STATE["session"]:
            if read_token():
                connect()
            return
        post("/heartbeat", {"session": STATE["session"], "editor": EDITOR, "busy": False})
        batch = get("/poll?session=" + STATE["session"])
        STATE["link_ok"] = True
        monitor("heartbeat")
        for command in batch.get("commands") or []:
            tool = command.get("tool")
            visible = not str(command.get("id", "")).startswith("harvest-")
            STATE["current"] = str(tool) if visible else ""
            if visible:
                monitor("start", tool)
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
            if visible:
                monitor("ok" if result["ok"] else "error", tool, result["ms"])
            STATE["count"] += 1
            if visible:
                STATE.update(last=tool, last_ok=result["ok"])
            STATE["current"] = ""
    except (OSError, ValueError, http.client.HTTPException) as exc:
        if isinstance(exc, RelayRejected):
            STATE["session"] = None
        STATE["next_poll"] = now + 3.0
        STATE.update(link_ok=False, current="")
        monitor("offline")


def start_autoconnect():
    if STATE["handle"] is None:
        STATE["handle"] = unreal.register_slate_post_tick_callback(tick)
    if STATE["shutdown"] is None:
        STATE["shutdown"] = unreal.register_python_shutdown_callback(_on_shutdown)


def connect():
    start_autoconnect()
    if not STATE["session"]:
        started = time.perf_counter()
        info = t_session({})
        reply = post("/hello", {"editor": EDITOR, "version": VERSION,
                                "project": info["project"], "tools": sorted(TOOLS)})
        if not reply.get("session"):
            raise ConnectionError("СТРИМ не вернул идентификатор сессии")
        STATE.update(session=reply["session"], last="", last_ok=None, link_ok=True)
        monitor("ok", "ue_session · " + str(info.get("actors", 0)) + " объектов", (time.perf_counter()-started)*1000)
        unreal.log("StreamXR Bridge connected: " + info["project"])
    return STATE["session"]


def _on_shutdown():
    STATE["shutdown"] = None
    disconnect()


def disconnect():
    monitor("offline")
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


# An audit commandlet must never pick up the interactive editor's commands.
def interactive_editor():
    flags = str(unreal.SystemLibrary.get_command_line()).lower().split()
    if any(x in ("-game","-streamxrnorelay","-server") or x.startswith("-run=") for x in flags):
        return False
    return unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem) is not None


if interactive_editor():
    start_autoconnect()
