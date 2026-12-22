"""Independent, scoped measurements of a local editor session. No editor writes."""
import hashlib
import json
import math
from pathlib import PureWindowsPath
import re


TYPES = {"unreal_scene": ("unreal", ("ue_session",)),
         "blender_model": ("blender", ("blender_session", "blender_stats")),
         "figma_layout": ("figma", ("figma_session", "figma_tree")),
         "figma_tokens": ("figma", ("figma_session", "figma_token_snapshot"))}
_FIELDS = {
    "ue_session": ("project", "level", "actors", "engine", "playing"),
    "blender_session": ("file", "blender", "scene", "objects", "materials", "collections", "unit", "scale"),
    "blender_stats": ("objects", "meshes", "vertices", "polygons", "triangles", "modifiers", "materials"),
}
_CALL = re.compile(r"[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}")


def _file(root, name, suffix):
    base, path = PureWindowsPath(root), PureWindowsPath(name)
    if (not re.fullmatch(r"[a-zA-Z]:", base.drive) or not base.is_absolute() or not path.is_absolute()
            or ".." in base.parts + path.parts or path.suffix.lower() != suffix
            or any(":" in p or p.endswith((" ", ".")) or not p.isprintable() for p in path.parts[1:])
            or not path.is_relative_to(base) or path == base and suffix != ".uproject"):
        raise ValueError
    return path.name


def measure(root, tool, data):
    if not isinstance(data, dict) or data.get("tool") != tool or data.get("write") is not False:
        raise ValueError
    for field in _FIELDS[tool]:
        value = data[field]
        if field in ("project", "file", "engine", "level", "scene", "unit", "blender"):
            if not isinstance(value, str) or not value.strip() or len(value) > 1024 or not value.isprintable():
                raise ValueError
        elif field == "scale":
            if type(value) not in (int, float) or not 0 < value <= 1e6 or not math.isfinite(value):
                raise ValueError
        elif field == "playing":
            if type(value) is not bool:
                raise ValueError
        elif type(value) is not int or not 0 <= value < 2**53:
            raise ValueError
    if tool == "ue_session":
        name = _file(root, data["project"], ".uproject")
        if PureWindowsPath(root) not in (PureWindowsPath(data["project"]), PureWindowsPath(data["project"]).parent):
            raise ValueError
        if not re.fullmatch(r"/[\w./-]{1,300}", data["level"]):
            raise ValueError
        return f"ue_session · {name} · уровень {data['level']} · объектов {data['actors']}"
    if tool == "blender_session":
        name = _file(root, data["file"], ".blend")
        return (f"blender_session · {name} · сцена {data['scene']} · объектов {data['objects']}"
                f" · единицы {data['unit']} · масштаб {data['scale']}")
    if data["meshes"] > data["objects"] or data["triangles"] < data["polygons"]:
        raise ValueError
    return (f"blender_stats · объектов {data['objects']} · сеток {data['meshes']} · вершин {data['vertices']}"
            f" · полигонов {data['polygons']} · треугольников {data['triangles']}"
            f" · модификаторов {data['modifiers']} · материалов {data['materials']}")


def _readings(events, tools, root):
    rows = [r for r in events if r.get("connector") == "editors" and
            r.get("type") in ("work_call_start", "work_call_finish", "exec")]
    if len(rows) != len(tools) * 3 or any(r.get("changed") is True or r.get("risk") in
                                         ("write", "destructive", "exec") for r in events):
        raise ValueError
    session, policy = rows[0]["session"], rows[0]["policyRevision"]
    if not isinstance(session, str) or not session.strip() or not re.fullmatch("[a-f0-9]{64}", policy):
        raise ValueError
    from .executor import _clean
    signatures, facts, seen = [], [], set()
    for i, tool in enumerate(tools):
        start, finish, event = rows[i * 3:i * 3 + 3]
        ref = start["callId"]
        if (not _CALL.fullmatch(ref) or ref in seen or
                [row["type"] for row in (start, finish, event)] != ["work_call_start", "work_call_finish", "exec"]
                or any(row["tool"] != "editor_call" or row["callId"] != ref for row in (start, finish, event))
                or any(row["actor"] != "app-agent" or row["session"] != session or row["policyRevision"] != policy
                       for row in (start, finish))
                or start["status"] != "running" or start["target"]["tool"] != tool or finish["status"] != "ok"
                or event["status"] != "ok" or event.get("operation", tool) != tool
                or event["risk"] != "read" or event["changed"] is not False):
            raise ValueError
        seen.add(ref)
        data = json.loads(finish["result"])
        facts.append(_clean(f"{ref} · {measure(root, tool, data)}")[:800])
        if tool == "blender_session" and float(data["scale"]).is_integer():
            data["scale"] = int(data["scale"])
        signatures.append([tool, *(data[k] for k in _FIELDS[tool])])
    count = data["actors" if tools[0] == "ue_session" else "meshes"]
    return session, policy, signatures, "\n".join(facts), count


def figma_measure(start, finish, event):
    """Только подтверждённый инструментом срез. Содержимое слоёв в чат не копируется."""
    tool, ref = start["tool"], start["callId"]
    if (not _CALL.fullmatch(ref)
            or [r["type"] for r in (start, finish, event)] != ["work_call_start", "work_call_finish", "exec"]
            or any(r["connector"] != "figma_bridge" or r["tool"] != tool or r["callId"] != ref
                   for r in (start, finish, event))
            or start["status"] != "running" or finish["status"] != "ok"
            or event["status"] != "ok" or event["risk"] != "read" or event["changed"] is not False):
        raise ValueError
    proof = finish["figmaProof"]
    if (not all(re.fullmatch(r"[a-f0-9]{64}", proof[k]) for k in ("policyRevision", "digest"))
            or not re.fullmatch(r"[a-zA-Z0-9_-]{4,128}", proof["session"])
            or not re.fullmatch(r"[a-zA-Z0-9_-]{8,100}", proof["fileKey"])
            or not all(re.fullmatch(r"\d{1,15}:\d{1,15}", proof[k]) for k in ("page", "pageId"))
            or type(proof["count"]) is not int or proof["count"] < 0):
        raise ValueError
    query, target = proof["query"], proof["target"]
    if tool == "figma_tree":
        if (not re.fullmatch(r"\d{1,15}:\d{1,15}", target) or start["target"]["node_id"] != target
                or set(query) != {"node_id", "depth"} or query["node_id"] != target
                or type(query["depth"]) is not int or query["depth"] not in (0, 1)
                or proof["count"] < 1 or any(type(proof[k]) is not int or proof[k]<0 for k in ("width","height"))):
            raise ValueError
        return (f"{tool} · страница {proof['pageId']} · узел {target} · {proof['width']}×{proof['height']} px"
                f" · слоёв в срезе {proof['count']}")
    if (tool != "figma_token_snapshot" or not re.fullmatch(r"(?:all|VariableCollectionId:\d+:\d+)", target)
            or not isinstance(query, dict) or set(query) - {"collection_id", "offset", "limit"}
            or query.get("collection_id", "all") != target or query["offset"] != 0
            or type(query["limit"]) is not int or not 1 <= query["limit"] <= 100
            or proof["count"] > query["limit"]):
        raise ValueError
    return f"{tool} · коллекция {target} · переменных {proof['count']}"


def _figma(core, project_id, step, first, turn, chat, events, tools):
    if any(r.get("changed") is True or r.get("risk") in ("write","destructive","exec") for r in events):
        return None
    start, finish, event = [row for row in events if row.get("connector") == "figma_bridge" and
                            row.get("tool") in ("figma_tree", "figma_token_snapshot") and
                            row.get("type") in ("work_call_start", "work_call_finish", "exec")]
    tool = tools[-1]
    if start["tool"] != tool or first != f"{start['callId']} · {figma_measure(start, finish, event)}":
        return None
    proof = finish["figmaProof"]
    job = step["job"]
    signature = [job,turn,chat,start["callId"],tool,proof["session"],proof["fileKey"],proof["page"],
                 proof["pageId"],proof["target"],proof["policyRevision"],proof["digest"],proof["count"]]
    expected = hashlib.sha256(json.dumps(signature,ensure_ascii=False,separators=(",",":")).encode()).hexdigest()
    ref, measured, revision = core.editor_read(project_id, job, step["idempotency_key"], "figma", turn, chat,
                                                figma=(proof["fileKey"],tool))
    if expected != revision or measured != proof["count"] or ref == job:
        return None
    return {"id":ref,"source":"+".join(tools),"revision":revision,
            "metric":"visible_nodes" if tool=="figma_tree" else "variables","value":measured}


def observe(core, project_id, step, first):
    from .executor import _journal, _clean, _CHANGE
    editor, tools = TYPES[step["work_type"]]
    if step["role"] != editor or step["reviewer"] == editor or _CHANGE.search(step["task"]):
        return None
    job, key = step["job"], step["idempotency_key"]
    receipt = core.receipt(job, project_id=project_id, idempotency_key=key, require_editor=editor)
    turn = receipt["turnId"]
    if (not re.fullmatch("t[a-z0-9-]{1,80}", turn) or receipt["status"] != "answered"
            or receipt["projectId"] != project_id or _clean(receipt["summary"]) != step["answer"]):
        return None
    events = list(_journal(turn))
    request, = [r for r in events if r.get("type") == "request"]
    origin = request["origin"]
    chat = origin["session"]
    if (origin["reference"] != job or origin["channel"] != "mcp" or request["localExecution"] is not True
            or str(request["projectId"]) != project_id
            or any(str(r.get("projectId", project_id)) != project_id for r in events)):
        return None
    trail = events[events.index(request)+1:]
    if editor == "figma":
        return _figma(core, project_id, step, first, turn, chat, trail, tools)
    sid, policy, signatures, facts, count = _readings(trail, tools, request["projectPath"])
    if first != facts:
        return None
    # Same ordered projection as Desktop. No project paths or session tokens in the proof.
    signature = [job, turn, chat, sid, policy, *signatures]
    raw = json.dumps(signature, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
    expected = hashlib.sha256(raw.encode()).hexdigest()
    ref, measured, revision = core.editor_read(project_id, job, key, editor, turn, chat)
    if expected != revision or count != measured or ref == job:
        return None
    return {"id": ref, "source": "+".join(tools), "revision": revision,
            "metric": "actors" if editor == "unreal" else "meshes", "value": count}
