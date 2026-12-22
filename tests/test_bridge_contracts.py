"""Регрессии протокола с редакторами, файлами и очередью только в памяти."""
from copy import deepcopy
import importlib.util
import json
import os
import shutil
import subprocess
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import MagicMock, patch

from jsonschema import Draft202012Validator

from tools import bridge_contracts as audit


UUID = "12345678-1234-1234-1234-123456789abc"
JOB = "1" * 32
CLIENT = {"client": "test", "model": "fixture"}
MCP = {
    "sx_strategy": {}, "sx_watch": {"id": JOB}, "sx_brief": {}, "sx_atlas": {"filter": "abc"},
    "sx_read": {"path": "example.md"}, "sx_backlog": {"source": "repo"}, "sx_journal": {},
    "sx_grep": {"pattern": "abc"}, "sx_state": {}, "sx_desktop": {}, "sx_jobs": {},
    "sx_message": {"client": "test", "projectId": "p", "id": UUID, "text": "test"},
    "sx_editor": {**CLIENT, "projectId": "p", "editor": "unreal", "tool": "ue_tree"},
    "sx_chat": {**CLIENT, "id": UUID}, "sx_submit": {"request": "fixture"},
    "sx_action": {"action": "read_build"}, "sx_result": {"id": JOB},
}
UNREAL = {
    "ue_session": ({}, "playing"), "ue_tree": ({}, "actors"),
    "ue_actor_info": ({"label": "A"}, "components"), "ue_select": ({"labels": ["A"]}, "selected"),
    "ue_guide": ({"query": "scene"}, "topics"), "ue_api": ({"offset": 1}, "classes"),
    "ue_asset_list": ({}, "assets"), "ue_dependencies": ({"path": "/Game/A"}, "dependencies"),
    "ue_blueprint": ({"path": "/Game/A"}, "generated"), "ue_play_state": ({}, "playing"),
    "ue_mesh_info": ({"asset": "/Game/A"}, "sections"),
    "ue_spawn": ({"kind": "empty", "location": [1, 2, 3]}, "created"),
    "ue_update": ({"label": "A", "hidden": False}, "label"), "ue_delete": ({"label": "A"}, "deleted"),
    "ue_asset_import": ({"file": "A.fbx"}, "imported"), "ue_material": ({"name": "M"}, "material"),
    "ue_level": ({"action": "save"}, "saved"), "ue_sequence": ({"name": "Seq"}, "sequence"),
    "ue_render": ({"path": "preview.png"}, "mode"), "ue_lighting": ({"exposure": 2}, "volume"),
    "ue_telemetry": ({}, "stat"), "ue_pie": ({"action": "stop"}, "pie"),
    "ue_create_widget": ({"path": "/Game/UI/WBP_A"}, "widget"),
}
BLENDER = {
    "blender_session": ({}, "scene"), "blender_tree": ({"depth": 2}, "total"),
    "blender_stats": ({}, "objects"), "blender_object_info": ({"name": "A"}, "type"),
    "blender_select": ({"names": ["A"]}, "selected"), "blender_create": ({"kind": "cube"}, "created"),
    "blender_tank": ({"diameter": 12}, "diameter"), "blender_assembly": ({"parts": [{"kind": "cone"}]}, "parts"),
    "blender_update": ({"name": "A"}, "location"), "blender_delete": ({"name": "A"}, "deleted"),
    "blender_material": ({"base_color": [0, 0, 1]}, "material"),
    "blender_modifier": ({"name": "A", "type": "BEVEL"}, "modifier"),
    "blender_animation": ({"name": "A", "frame": 1}, "keyed"),
    "blender_render": ({"path": "preview.png"}, "resolution"),
    "blender_export": ({"format": "gltf", "path": "A.glb"}, "format"),
    "blender_collection": ({"name": "A"}, "collection"), "blender_shade": ({"name": "A"}, "smooth"),
    "blender_apply": ({"name": "A"}, "applied"), "blender_save_copy": ({"path": "A.blend"}, "verified"),
}


def editor_module(editor, dependency, fake):
    path = audit.ROOT / f"{editor}-bridge/streamxr_{editor}.py"
    spec = importlib.util.spec_from_file_location("fixture_" + editor, path)
    module = importlib.util.module_from_spec(spec)
    with patch.dict(sys.modules, {dependency: fake}), patch.dict(os.environ, {}, clear=True), \
            patch("socket.socket.connect", side_effect=AssertionError("network")), \
            patch("builtins.open", side_effect=AssertionError("file")):
        spec.loader.exec_module(module)
    module.STATE.update(session="fixture", menu_attempted=True)
    module.monitor = MagicMock()
    module.addon_log = MagicMock()
    return module


def unreal_fixture():
    ue = MagicMock()
    ue.SystemLibrary.get_command_line.return_value = "-StreamXRNoRelay"
    ue.PostProcessVolume = type("Volume", (), {})
    module = editor_module("unreal", "unreal", ue)
    module.background_status = lambda: None
    ue.get_editor_subsystem.return_value.get_game_world.return_value = None
    module.EAS.does_asset_exist.return_value = False
    actor = MagicMock()
    actor.get_actor_label.return_value = "A"
    module.EAL.get_all_level_actors.return_value = [actor]
    # Проверка WBP после создания повторно читает реестр пакетов.
    created = ue.AssetToolsHelpers.get_asset_tools.return_value.create_asset
    ue.UserWidget.static_class.return_value.get_path_name.return_value = "Parent"

    def packages(path):
        if path.endswith("WBP_A") and not any(c.args[0] == 'WBP_A' for c in created.call_args_list):
            return []
        asset = MagicMock()
        asset.asset_name = path.rsplit("/", 1)[1]
        asset.asset_class_path.asset_name = "WidgetBlueprint"
        asset.get_tag_value.return_value = "Parent"
        return [asset]

    module.ARS.get_assets_by_package_name.side_effect = packages
    return module


def blender_fixture():
    bpy = MagicMock()
    bpy.types.Operator = bpy.types.Panel = object
    module = editor_module("blender", "bpy", bpy)
    obj = bpy.data.objects.get.return_value
    obj.name, obj.type = "A", "MESH"
    bpy.context.scene.objects = [obj]
    bpy.ops.wm.save_as_mainfile.return_value = {"FINISHED"}
    bpy.data.libraries.load.return_value.__enter__.return_value = (SimpleNamespace(objects=["A"]), None)
    module.os = MagicMock()
    module.os.path.exists.return_value = False
    module.os.path.isfile.return_value = True
    return module


# Профиль, файлы, часы ожидания, процесс наблюдения и ответы приложения подменены.
MCP_TEST = r"""
const vm = require('node:vm'), path = require('node:path').posix, crypto = require('node:crypto');
const {source, cases} = JSON.parse(require('node:fs').readFileSync(0,'utf8'));
const jobs = [], replies = [], files = new Map();
const fs = {
  existsSync: () => true, realpathSync: x => x, readdirSync: () => [],
  mkdirSync() {}, appendFileSync() {}, writeFileSync(p,body) { files.set(p,body) },
  renameSync(p,d) { jobs.push(JSON.parse(files.get(p))) },
  readFileSync(p) {
    if(p.endsWith('agents.json')) return '[{"id":"stream","enabled":true,"instruction":"fixture"}]';
    if(p.endsWith('skills.json')) return '[]';
    if(p.endsWith('desktop.json')) return JSON.stringify({seen:Date.now()/1000, project:'fixture',
      actionsReady:true, interface:{projectId:'p', view:'workspace', chatSession:'s'}});
    if(p.includes('/results/')) {
      const id = path.basename(p,'.json');
      const job = jobs.find(j=>j.id===id);
      const data = job?.action==='read_project'? {id:'p'} :
              job?.action==='list_tasks' ? {project:'p',tasks:[]} : {ok:true};
      return JSON.stringify({id,status:'answered',data});
    }
    return 'abc';
  }
};
const modules = {fs,path,crypto,readline:{createInterface:()=>({on(){}})},
  child_process:{execFile:(exe,args,opts,done)=>done(null,'fixture','')}};
const context = {
  require(k) { if(!Object.hasOwn(modules,k)) throw Error(k); return modules[k] },
  __dirname:'/fixture/tools', setTimeout: fn=>fn(),
  process:{env:{STREAMXR_DATA_DIR:'/profile',STREAMXR_REPO:'/fixture'},stdout:{write:txt=>replies.push(JSON.parse(txt))}}
};
vm.runInNewContext(source,context,{timeout:3000});
(async()=>{
  async function send(method,params) {
    await context.handle({jsonrpc:'2.0', id:replies.length+1, method, params});
    const result = replies.at(-1).result;
    if(!result || result.isError || result.content?.[0].text.startsWith('Ошибка:')) throw Error(JSON.stringify(params));
    return result;
  }
  const {tools} = await send('tools/list',{});
  const calls = {};
  for (const [name,args] of Object.entries(cases)) {
    const before = jobs.length;
    const result = await send('tools/call',{name,arguments:args});
    calls[name] = {text:result.content[0].text, jobs:jobs.slice(before).map(j=>j.action||'submit')};
  }
  console.log(JSON.stringify({tools,calls}));
})().catch(err=>{console.error(err);process.exitCode=1});
"""


def report(name, phase):
    if os.environ.get("STREAMXR_CONTRACT_LOG") == "1":
        print(f"PASS {name} {phase}", flush=True)


class ContractTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.registry = audit.load_registry()

    def test_all_contracts_and_inputs(self):
        actual = audit.contracts()
        inputs = {**MCP, **{name: args for name, (args, _) in {**UNREAL, **BLENDER}.items()},
                  "blender_clear": {}, "blender_tool_add": {"name": "blender_test", "code": "fixture"}}
        self.assertEqual(inputs.keys(), actual.keys())
        for name, args in inputs.items():
            schema = self.registry[name]["inputSchema"]
            with self.subTest(name=name):
                validator = Draft202012Validator(schema)
                validator.validate(args)
                self.assertFalse(validator.is_valid([]))
                for key in schema["properties"]:
                    self.assertFalse(validator.is_valid({**args, key: None}), key)
                for key in schema.get("required", []):
                    self.assertFalse(validator.is_valid({k: v for k, v in args.items() if k != key}), key)
                if schema.get("additionalProperties") is False:
                    self.assertFalse(validator.is_valid({**args, "unknown": 1}))
                report(name, "schema+invalid-input")
        self.assertEqual(actual["ue_telemetry"], ("unreal", True, "unreal.write.scoped"))
        for key in audit.BLOCKED:
            self.assertEqual(actual[key], ("blender", True, "deny"))
            report(key, "denied-by-registry/no-dispatch")

    def test_reject_invalid_variants(self):
        for name, invalid in [
            ("ue_level", {"action": "load"}), ("ue_render", {}), ("ue_pie", {"action": "pause"}),
            ("ue_spawn", {"location": [1, 2]}), ("ue_create_widget", {"path": "/Game/../WBP_A"}),
            ("blender_assembly", {"parts": [{"kind": "unknown"}]}), ("blender_assembly", {"parts": []}),
            ("blender_modifier", {"name": "A", "type": "unknown"}), ("blender_save_copy", {"path": "x.txt"}),
            ("sx_watch", {"id": JOB, "idle_seconds": 0}), ("sx_editor", {**MCP["sx_editor"], "editor": "other"}),
            ("sx_message", {**MCP["sx_message"], "text": "x" * 4001}),
        ]:
            with self.subTest(name=name, args=list(invalid)):
                self.assertFalse(Draft202012Validator(self.registry[name]["inputSchema"]).is_valid(invalid))

    def test_registry_drift(self):
        for key, bad in [("owner", "blender"), ("write", 0), ("capability", "unreal.write.scoped"),
                         ("inputSchema", {"type": "object"}), ("handler", "t_delete")]:
            altered = deepcopy(self.registry)
            altered["ue_tree"][key] = bad
            with self.subTest(key=key), patch.object(audit, "load_registry", return_value=altered), \
                    self.assertRaisesRegex(ValueError, "ue_tree"):
                audit.contracts()
        with self.assertRaises(ValueError):
            json.loads('{"x": {}, "x": {}}', object_pairs_hook=audit.unique)

    def test_source_drift(self):
        original = audit.read
        for path, before, after in [
            ("editor_bridge.rs", '"write_tools":["ue_create_widget"', '"write_tools":["ue_tree"'),
            ("streamxr_unreal.py", 'a.get("geometry")', 'a.get("other")'),
            ("streamxr_blender.py", '"blender_update": t_update', '"blender_update": t_delete'),
            ("streamxr_mcp_server.js", "maxLength:4000", "maxLength:4001"),
            ("streamxr_mcp_server.js", "if (name === 'sx_brief')", "if (name === 'sx_other')"),
        ]:
            def changed(root, relative):
                body = original(root, relative)
                if relative.endswith(path):
                    self.assertIn(before, body)
                    return body.replace(before, after)
                return body

            with self.subTest(path=path, before=before), patch.object(audit, "read", changed), self.assertRaises(ValueError):
                audit.contracts()

    def test_mcp_dispatch(self):
        node = shutil.which("node")
        self.assertIsNotNone(node, "Нужен Node.js")
        payload = {"source": audit.read(audit.ROOT, "tools/streamxr_mcp_server.js"), "cases": MCP}
        result = subprocess.run([node, "-e", MCP_TEST], input=json.dumps(payload), encoding="utf-8",
                                errors="replace", timeout=15, capture_output=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        output = json.loads(result.stdout)
        self.assertEqual(len(output["tools"]), len(MCP))
        self.assertEqual({tool["name"]: tool["inputSchema"] for tool in output["tools"]},
                         {k: self.registry[k]["inputSchema"] for k in MCP})
        actions = {"sx_strategy": ["read_project", "list_tasks"], "sx_editor": ["editor_operation"],
                   "sx_chat": ["chat_exchange"], "sx_message": ["chat_notice"],
                   "sx_submit": ["submit"], "sx_action": ["read_build"]}
        for name in MCP:
            with self.subTest(name=name):
                self.assertTrue(output["calls"][name]["text"])
                self.assertEqual(output["calls"][name]["jobs"], actions.get(name, []))
                report(name, "tools/call+mock-profile")

    def check_editor(self, module, cases):
        commands = [{"tool": key, "id": key, "arguments": args} for key, (args, _) in cases.items()]
        commands.append({"tool": "unknown", "id": "bad"})
        module.get = lambda route: {"commands": commands}
        results = []
        module.post = lambda route, row: results.append(row) if route == "/result" else None
        with patch("builtins.open", side_effect=AssertionError("file")), \
                patch("socket.socket.connect", side_effect=AssertionError("network")):
            module.tick(0) if module.EDITOR == "unreal" else module.tick()
        self.assertEqual(len(results), len(commands))
        self.assertFalse(results[-1]["ok"])
        self.assertEqual(results[-1]["id"], "bad")
        for (name, (_, field)), receipt in zip(cases.items(), results[:-1], strict=True):
            with self.subTest(name=name):
                self.assertTrue(receipt["ok"], receipt.get("error"))
                self.assertEqual(receipt["id"], name)
                self.assertEqual(receipt["data"]["tool"], name)
                self.assertEqual(receipt["data"]["write"], self.registry[name]["write"])
                self.assertIn(field, receipt["data"])
                report(name, "tick+mock-editor")

    def test_unreal_dispatch(self):
        self.check_editor(unreal_fixture(), UNREAL)

    def test_blender_dispatch(self):
        self.check_editor(blender_fixture(), BLENDER)


if __name__ == "__main__":
    unittest.main()
