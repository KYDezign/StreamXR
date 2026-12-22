"""Сверка контрактов встроенных мостов без запуска редакторов и чтения профиля."""
import ast
from collections import Counter
import json
from pathlib import Path
import re
import sys

from jsonschema import Draft202012Validator

ROOT = Path(__file__).resolve().parents[1]
EDITORS = {"unreal": "ue_", "blender": "blender_"}
BLOCKED = {"blender_tool_add", "blender_clear"}
COUNTS = {"unreal": 23, "blender": 21, "mcp": 17}


def unique(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"Повтор ключа {key}")
        result[key] = value
    return result


def read(root, rel):
    return (root / rel).read_text(encoding="utf-8-sig")


def load_registry(root=ROOT):
    return json.loads(read(root, "ontology/commands.json"), object_pairs_hook=unique)


def js_literal(node, spreads):
    """Только литералы каталога, включая общие поля watchOptions."""
    if isinstance(node, ast.List):
        return [js_literal(v, spreads) for v in node.elts]
    if isinstance(node, ast.Dict):
        pairs = []
        for key, value in zip(node.keys, node.values):
            if key is None:
                if not isinstance(value, ast.Name) or value.id not in spreads:
                    raise ValueError("Неизвестный фрагмент схемы MCP")
                pairs.extend(spreads[value.id].items())
            else:
                name = key.id if isinstance(key, ast.Name) else ast.literal_eval(key)
                pairs.append((name, js_literal(value, spreads)))
        return unique(pairs)
    if isinstance(node, ast.Name) and node.id in ("false", "true"):
        return node.id == "true"
    if isinstance(node, ast.Constant) and type(node.value) in (str, int, float):
        return node.value
    raise ValueError("Нелитеральная схема MCP")


def mcp_descriptors(source):
    def literal(name, spreads):
        raw, = re.findall(r"^const\s+" + name + r"\s*=\s*(.+?);[ \t]*$", source, re.M | re.S)
        expr = ast.parse(raw.replace("...watchOptions", "**watchOptions"), mode="eval")
        return js_literal(expr.body, spreads)

    items = literal("TOOLS", {"watchOptions": literal("watchOptions", {})})
    declared = unique((v["name"], v["inputSchema"]) for v in items)
    body = source.split("async function dispatch(name, args) {", 1)[1].split("\n}", 1)[0]
    branches = re.split(r"^ if\s*\(name\s*===\s*'(sx_\w+)'\)", body, flags=re.M)
    handlers = unique(zip(branches[1::2], branches[2::2]))
    if set(declared) != set(handlers):
        raise ValueError("Расхождение TOOLS и dispatch в MCP")
    for name, schema in declared.items():
        write = bool(re.search(r"\bwriteJob\s*\(", handlers[name]))
        yield name, {"owner": "mcp", "handler": "dispatch", "write": write,
                     "capability": "mcp.authenticated." + ("dispatch" if write else "read"),
                     "inputSchema": schema}


def argument_keys(fn, var):
    """Прямые обращения к словарю и перебор свойств материала."""
    keys = set()
    for node in ast.walk(fn):
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
            if node.func.attr == "get" and isinstance(node.func.value, ast.Name) and node.func.value.id == var:
                keys.add(ast.literal_eval(node.args[0]))
        if isinstance(node, ast.Subscript) and isinstance(node.value, ast.Name) and node.value.id == var:
            if isinstance(node.slice, ast.Name) and node.slice.id == "key":
                loop, = [v for v in ast.walk(fn) if isinstance(v, ast.For) and isinstance(v.target, ast.Tuple)]
                keys.update(ast.literal_eval(item.elts[0]) for item in loop.iter.elts)
            else:
                keys.add(ast.literal_eval(node.slice))
        if isinstance(node, ast.Compare) and isinstance(node.left, ast.Constant):
            if any(isinstance(v, ast.Name) and v.id == var for v in node.comparators):
                keys.add(node.left.value)
    return keys


FIELD_TYPES = {
    "string": "action apply_to asset assign_to class code destination engine file format kind label mesh mode "
              "modifier_name name new_label new_name parent path query required_tag tint_parameter type what",
    "number": "alpha bloom diameter emission exposure height ior metallic roof_height roughness specular thickness wall",
    "integer": "depth fps frame frames offset samples segments width",
    "boolean": "ambient_tint create_only geometry hidden hide hollow keyframe_transform mesh_visible replace "
               "simulate smooth topology unbounded write",
    "object": "options properties",
}
TYPES = unique((key, kind) for kind, names in FIELD_TYPES.items() for key in names.split())
REQUIRED = {
    "ue_actor_info": ["label"], "ue_update": ["label"], "ue_delete": ["label"],
    "ue_asset_import": ["file"], "ue_material": ["name"], "ue_mesh_info": ["asset"],
    "ue_sequence": ["name"], "ue_pie": ["action"], "ue_create_widget": ["path"],
    "ue_blueprint": ["path"], "ue_dependencies": ["path"],
    "blender_tool_add": ["code", "name"], "blender_assembly": ["parts"], "blender_save_copy": ["path"],
    "blender_object_info": ["name"], "blender_update": ["name"], "blender_delete": ["name"],
    "blender_modifier": ["name", "type"], "blender_animation": ["name"], "blender_render": ["path"],
    "blender_export": ["path"], "blender_collection": ["name"], "blender_shade": ["name"],
    "blender_apply": ["name"],
}


def object_schema(properties, required=()):
    schema = {"type": "object", "additionalProperties": False, "properties": properties}
    if required:
        schema["required"] = list(required)
    return schema


def editor_schema(name, fn, functions, constants):
    keys = argument_keys(fn, "a")
    if name in ("ue_blueprint", "ue_dependencies"):
        keys.update(argument_keys(functions["project_asset"], "a"))

    def field(key):
        if key in ("location", "rotation", "scale", "color", "base_color", "dimensions"):
            return {"type": "array", "items": {"type": "number"}, "minItems": 3, "maxItems": 3}
        if key in ("names", "labels", "link", "keep", "bind", "paths"):
            return {"type": "array", "items": {"type": "string"}}
        if key == "resolution":
            return {"type": "array", "items": {"type": "integer", "minimum": 1}, "minItems": 2, "maxItems": 2}
        if key == "parts":
            part = object_schema({k: field(k) for k in sorted(argument_keys(fn, "part"))})
            return {"type": "array", "items": part, "minItems": 1}
        if key == "kind" or key == "type" or (name, key) == ("blender_export", "format"):
            table = {"kind": "SPAWNERS" if name == "ue_spawn" else "PRIMITIVES",
                     "type": "MODIFIERS", "format": "EXPORTERS"}[key]
            values = constants[table]
            choices = values.keys if isinstance(values, ast.Dict) else values.elts
            return {"type": "string", "enum": sorted(ast.literal_eval(v) for v in choices)}
        if key == "action":
            return {"type": "string", "enum": ["start", "stop"] if name == "ue_pie" else ["info", "save", "load", "new"]}
        if key == "what":
            return {"type": "string", "enum": ["transform", "modifier"]}
        if key == "path" and name == "ue_create_widget":
            return {"type": "string", "pattern": "^/Game/([a-zA-Z_][a-zA-Z_0-9]*/)+WBP_[a-zA-Z_0-9]*$"}
        if key == "path" and name == "blender_save_copy":
            return {"type": "string", "pattern": r"\.blend$"}
        if (key == "path" and name in ("ue_blueprint", "ue_dependencies")) or key == "parent":
            return {"type": "string", "pattern": r"^/Game/[^./\s]+(/[^./\s]+)*$"}
        if key not in TYPES:
            raise ValueError(f"{name} — неизвестный аргумент {key}")
        kind = "integer" if (name, key) == ("ue_render", "height") else TYPES[key]
        return {"type": kind, "minLength": 1} if kind == "string" and key in REQUIRED.get(name, ()) else {"type": kind}

    schema = object_schema({key: field(key) for key in sorted(keys)}, REQUIRED.get(name))
    if name == "ue_level":
        schema.update({"if": {"required": ["action"], "properties": {"action": {"enum": ["new", "load"]}}},
                       "then": {"required": ["path"]}})
    if name == "ue_render":
        schema.update({"if": {"properties": {"mode": {"const": "screenshot"}}}, "then": {"required": ["path"]}})
    return schema


def editor_descriptors(root):
    rust = read(root, "frontend/src-tauri/src/editor_bridge.rs")
    raw, = re.findall(r'serde_json::from_str\(r#"\s*(\[.*?\])\s*"#\)', rust, re.S)
    editors = unique((e["id"], e) for e in json.loads(raw, object_pairs_hook=unique))
    for owner, prefix in EDITORS.items():
        source = read(root, f"{owner}-bridge/streamxr_{owner}.py")
        if owner == "unreal" and source != read(root, "unreal-bridge/Content/Python/streamxr_unreal.py"):
            raise ValueError("Копии моста Unreal расходятся")
        tree = ast.parse(source)
        constants = unique((target.id, node.value) for node in tree.body if isinstance(node, ast.Assign)
                           for target in node.targets if isinstance(target, ast.Name))
        functions = unique((fn.name, fn) for fn in tree.body if isinstance(fn, ast.FunctionDef))
        tools = constants["TOOLS"]
        handlers = unique((ast.literal_eval(k), v.id) for k, v in zip(tools.keys, tools.values))
        writes = ast.literal_eval(constants["WRITE_TOOLS"])
        editor = editors[owner]
        exposed = set(editor["tools"])
        denied = BLOCKED if owner == "blender" else set()
        if (len(exposed) != len(editor["tools"]) or exposed != set(handlers) - denied
                or not denied <= set(handlers) or not writes <= set(handlers) or not denied <= writes
                or sorted(writes - denied) != sorted(editor["write_tools"])):
            raise ValueError(f"{owner} — расходятся TOOLS / WRITE_TOOLS и доступы Rust")
        for name, handler in handlers.items():
            if not name.startswith(prefix) or handler != "t_" + name[len(prefix):]:
                raise ValueError(f"{owner} — неверный обработчик {name}")
            write = name in writes
            cap = "deny" if name in denied else owner + (".write.scoped" if write else ".read")
            yield name, {"owner": owner, "handler": handler, "write": write, "capability": cap,
                         "inputSchema": editor_schema(name, functions[handler], functions, constants)}


def from_sources(root=ROOT):
    entries = [*editor_descriptors(root), *mcp_descriptors(read(root, "tools/streamxr_mcp_server.js"))]
    if Counter(row["owner"] for _, row in entries) != COUNTS:
        raise ValueError("Изменился состав команд мостов")
    return unique(entries)


def contracts(root=ROOT):
    registry = load_registry(root)
    expected = from_sources(root)
    if registry.keys() != expected.keys():
        raise ValueError(f"Изменились команды: {sorted(registry.keys() ^ expected.keys())}")
    result = {}
    for name, row in registry.items():
        if json.dumps(row, sort_keys=True) != json.dumps(expected[name], sort_keys=True):
            raise ValueError(f"Расхождение контракта {name}")
        schema = row["inputSchema"]
        Draft202012Validator.check_schema(schema)
        if schema["type"] != "object" or not set(schema.get("required", [])) <= schema["properties"].keys():
            raise ValueError(f"Неполная схема {name}")
        result[name] = (row["owner"], row["write"], row["capability"])
    return result


if __name__ == "__main__":
    if sys.argv[1:] == ["--dump"]:
        print(json.dumps(from_sources(), sort_keys=True, indent=2, ensure_ascii=False))
    elif not sys.argv[1:]:
        rows = contracts()
        print(json.dumps({"commands": Counter(v[0] for v in rows.values()),
                          "denied": sorted(name for name, v in rows.items() if v[2] == "deny")}))
    else:
        sys.exit("python tools/bridge_contracts.py [--dump]")
