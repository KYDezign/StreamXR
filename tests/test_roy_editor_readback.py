"""Real isolated MCP queue, desktop verifier and synthetic editor replies. No live project."""
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import shutil
import subprocess
import time
import unittest
from unittest.mock import patch
from uuid import uuid4

from streamxr.roy import core, executor, governance, readback
from tests import test_roy_submission as queue


JOB, KEY = queue.OP, queue.KEY
STATE = dict(queue.STATE, session="p:work")
ROOT = Path(__file__).resolve().parents[1]
REPLAY = """
import {repeatEditorRead} from './frontend/src/royReadback.js';
import {readBoundFigma,repeatFigmaRead} from './frontend/src/royFigmaReadback.js';
import fs from 'node:fs';
const {args,events,data}=JSON.parse(fs.readFileSync(0,'utf-8'));
const invoke=async (name,params)=>{
  if(name==='core_policy_revision')return 'c'.repeat(64);
  if(name==='figma_bridge_status')return {plugin:true,fileRouting:true};
  if(name==='figma_call' && params.targetFile==='session:sid123')return JSON.stringify(data[params.tool]);
  if(name==='ontology_check_plan')return {conforms:true};
  if(name==='editor_plan_sessions')return {sessions:{[args.editor]:'sid'},policyRevision:'c'.repeat(64)};
  if(name!=='editor_call_planned'||Object.keys(params.arguments).length)throw Error('unexpected command');
  return data[params.tool];
};
const check=args?.arguments?.royReadback?repeatFigmaRead:repeatEditorRead;
const result=events?await check({args,events,invoke,project:{id:'p',path:'D:/Fixture'},
  chatKey:'p:work',current:()=>true}):await readBoundFigma({invoke,initial:data.figma_session,
  tool:args.tool,args:args.query,current:()=>true});
console.log(JSON.stringify(result));
"""


def scene(blender):
    req = {"taskId": "t1", "type": "request", "origin": {"reference": JOB, "channel": "mcp",
           "session": STATE["session"]}, "projectId": "p", "projectPath": "D:/Fixture", "localExecution": True}
    data = {"ue_session": {"project": "D:/Fixture/Demo.uproject", "engine": "5.8", "level": "/Game/Demo",
                           "actors": 4, "playing": False}}
    if blender:
        data = {"blender_session": {"file": "D:/Fixture/Scene.blend", "blender": "4", "scene": "Основная",
                "objects": 4, "materials": 1, "collections": 1, "scale": 1, "unit": "METRIC"},
                "blender_stats": {"meshes": 2, "vertices": 8, "polygons": 6, "triangles": 12,
                "modifiers": 1, "materials": 1, "objects": 4}}
    rows = [req]
    for tool, result in data.items():
        result.update(tool=tool, write=False)
        row = dict(taskId="t1", connector="editors", tool="editor_call", callId=str(uuid4()))
        call = dict(row, session="sid", policyRevision="c"*64, actor="app-agent")
        rows.extend([dict(call, type="work_call_start", status="running", target={"tool": tool}),
                     dict(call, type="work_call_finish", status="ok", result=json.dumps(result)),
                     dict(row, type="exec", status="ok", risk="read", changed=False)])
    return rows, data


class EditorValidation(unittest.TestCase):
    def test_old_server_cannot_receive_key_in_editor_args(self):
        import hashlib
        legacy = json.dumps({"id": JOB, "keyHash": hashlib.sha256(KEY.encode()).hexdigest(),
                             "status": "answered", "projectId": "p", "summary": "Есть", "turnId": "t1"})
        with patch.object(core, "_call", return_value=legacy) as call, self.assertRaises(core.CoreError):
            core.Core().receipt(JOB, project_id="p", idempotency_key=KEY, require_editor=True)
        self.assertEqual(call.call_args.args[0], "sx_result")
        self.assertEqual(call.call_count, 1)

    def test_reject_other_or_unsaved_file_and_non_measurements(self):
        from streamxr.roy.editor_readback import measure
        data = scene(True)[1]
        for name in ("несохранённый", "D:/Other/A.blend", "D:/Fixture/../Other/A.blend",
                     "D:/Fixture/A.fbx", "D:/Fixture/file:stream.blend", "Fixture/scene.blend"):
            with self.assertRaises(ValueError):
                measure("D:/Fixture","blender_session",dict(data["blender_session"],file=name))
        for bad in (dict(write=True),dict(meshes=True),dict(meshes=10),dict(polygons=-1),dict(vertices="8")):
            with self.assertRaises(ValueError):
                measure("D:/Fixture","blender_stats",dict(data["blender_stats"],**bad))

    def test_project_or_model_changed_during_read_and_wrong_challenge(self):
        def read(name,args):
            self.assertEqual(name, "sx_editor")
            report = dict(operationId=JOB, projectId="p", operation="ue_session", turnId="t1", count=4,
                          challenge=args["arguments"]["challenge"], revision="c"*64)
            if not changed:
                report["challenge"] = "old"
            return json.dumps(dict(id="c"*32,status="answered",data=report))
        for changed in (dict(projectId="q"), dict(session="p:next"), dict(model="other"), {}):
            with patch.object(core,"_snapshot",side_effect=[STATE,dict(STATE,**changed)]), \
                    patch.object(core,"_call",side_effect=read), self.assertRaises(core.CoreError):
                core.Core().editor_read("p",JOB,KEY,"unreal","t1",STATE["session"])


@unittest.skipUnless(shutil.which("node"), "Нужен Node.js")
class EditorReadback(unittest.TestCase):
    def setUp(self):
        target = self.receiver = queue.ReceiverTests()
        self.addCleanup(target.doCleanups)
        target.setUp()
        self.state = self.enterContext(patch.object(core, "_snapshot", return_value=STATE))
        heartbeat = target.bridge/"desktop.json"
        value = json.loads(heartbeat.read_bytes())
        value["interface"]["chatSession"] = STATE["session"]
        heartbeat.write_text(json.dumps(value), encoding="utf-8")
        target.send()
        job, = target.jobs()
        proof = dict(id=JOB, projectId="p", turnId="t1", status="answered", summary="Сцена, объектов 4",
                     submissionHash=json.loads(job.read_bytes())["submissionHash"])
        (target.bridge/"results"/job.name).write_text(json.dumps(proof), encoding="utf-8")
        job.unlink()
        self.prepare(False)

    def prepare(self, blender):
        rows, self.data = scene(blender)
        self.rows = rows
        self.journal = self.receiver.profile/"journal.jsonl"
        self.persist()
        facts = executor._evidence("p", JOB, "t1")
        self.assertEqual(len(facts), 2 if blender else 1)
        self.step = dict(kind="action", work_type="blender_model" if blender else "unreal_scene",
                         job=JOB, task="Проверь открытую сцену", answer="Сцена, объектов 4",
                         role="blender" if blender else "unreal", reviewer="verifier",
                         evidence="\n".join(facts), idempotency_key=KEY)

    def persist(self):
        self.journal.write_text("\n".join(map(json.dumps, self.rows)) + "\n", encoding="utf-8")

    def desktop(self):
        for _ in range(80):
            if self.receiver.jobs():
                break
            time.sleep(.05)
        job, = self.receiver.jobs()
        text = job.read_text(encoding="utf-8")
        self.assertNotIn(KEY, text)
        action = json.loads(text)
        expected = "figma_read" if self.step["role"] == "figma" else "editor_operation"
        self.assertEqual(action["action"], expected)
        value = {"args": action["arguments"], "events": self.rows, "data": self.data}
        response = subprocess.run([shutil.which("node"), "--input-type=module", "-e", REPLAY],
            input=json.dumps(value), cwd=ROOT, capture_output=True, encoding="utf-8", timeout=5)
        self.assertEqual(response.returncode, 0, response.stderr)
        result = dict(id=action["id"], status="answered", action=action["action"], data=json.loads(response.stdout))
        (self.receiver.bridge/"results"/job.name).write_text(json.dumps(result), encoding="utf-8")

    def verify(self):
        return readback.observe(self.receiver.core, "p", self.step)

    def run_positive(self, count):
        with ThreadPoolExecutor(max_workers=1) as pool:
            future = pool.submit(self.desktop)
            result = self.verify()
            future.result()
        self.assertIsNotNone(result)
        self.assertEqual(result["value"], count)
        self.assertNotIn("D:", str(result))
        self.assertNotIn(KEY, str(result))
        self.assertNotIn("sid", str(result))
        self.assertTrue(governance.valid_observation({"project":"p"}, self.step, result, 0, int(time.time())))
        self.assertFalse(governance.valid_observation({"project":"q"}, self.step, result, 0, int(time.time())))

    def prepare_figma(self, tokens):
        tool = "figma_token_snapshot" if tokens else "figma_tree"
        query = {"limit": 100} if tokens else {"node_id": "1:3", "depth": 1}
        base = dict(file="Макет", fileKey="Fixture099", page="1:2", session="sid123")
        page = dict(id="1:2", name="Страница")
        node = dict(id="1:3", type="FRAME", w=1920, h=1080, children=[dict(id="1:4", type="TEXT")])
        tree = dict(file=base["file"], fileKey=base["fileKey"], rootPage=page, pages=[page], node=node)
        collection = dict(id="VariableCollectionId:1:5", modes=[dict(id="1:6")])
        variable = dict(id="Var:1:7", collectionId=collection["id"], valuesByMode={"1:6": 3})
        snapshot = dict(file=base["file"], offset=0, total=1, collections=[collection], variables=[variable])
        self.data = {"figma_session": base, tool: snapshot if tokens else tree}
        value = {"args": {"tool": tool, "query": query}, "events": None, "data": self.data}
        response = subprocess.run([shutil.which("node"), "--input-type=module", "-e", REPLAY],
            input=json.dumps(value), cwd=ROOT, capture_output=True, encoding="utf-8", timeout=5)
        self.assertEqual(response.returncode, 0, response.stderr)
        first = json.loads(response.stdout)
        call = dict(taskId="t1", connector="figma_bridge", tool=tool, callId=str(uuid4()))
        self.rows = [self.rows[0],dict(call, type="work_call_start", status="running", target=query),
                     dict(call, type="work_call_finish", status="ok", result=first["raw"], figmaProof=first["proof"]),
                     dict(call, type="exec", status="ok", risk="read", changed=False)]
        self.persist()
        facts = executor._evidence("p", JOB, "t1")
        self.assertEqual(len(facts), 1)
        self.step.update(work_type="figma_tokens" if tokens else "figma_layout", role="figma", evidence=facts[0])

    def test_figma_node_and_session(self):
        self.prepare_figma(False)
        self.assertIn("1920×1080", self.step["evidence"])
        self.run_positive(2)

    def test_figma_collection(self):
        self.prepare_figma(True)
        self.run_positive(1)

    def test_no_readback_on_unbound_figma_file_or_edited_measurement(self):
        self.prepare_figma(False)
        for mutation in [dict(session=""), dict(fileKey=""), dict(target="2:9"), dict(width=32)]:
            with patch.dict(self.rows[2]["figmaProof"], mutation):
                self.persist()
                self.assertIsNone(self.verify())
        self.assertEqual(self.receiver.jobs(), [])

    def test_blender(self):
        self.prepare(True)
        self.run_positive(2)

    def test_unreal(self):
        self.run_positive(4)

    def test_edited_receipt_project_session_or_write_does_not_dispatch(self):
        for mutation in [dict(evidence="Подтверждаю"), dict(role="blender"), dict(reviewer="unreal"),
                         dict(answer="Другая сцена"), dict(task="Сохрани сцену"), dict(idempotency_key="d"*64)]:
            with patch.dict(self.step, mutation):
                self.assertIsNone(self.verify())
        for row, mutation in [(0, dict(projectId="q")), (2, dict(session="stale")), (3, dict(changed=True)),
                              (1, dict(policyRevision="f"*64)), (3, dict(risk="write"))]:
            with patch.dict(self.rows[row],mutation):
                self.persist()
                self.assertIsNone(self.verify())
        self.persist()
        self.state.return_value = dict(STATE, session="p:next")
        self.assertIsNone(self.verify())
        self.assertEqual(self.receiver.jobs(), [])

    def test_no_bypass_by_client_name_or_action(self):
        args = dict(client="roy-readback", editor="unreal", projectId="p", tool="ue_session",
                    model=STATE["model"], arguments=dict(operationId=JOB, idempotencyKey=KEY, challenge="f"*32))
        for route, payload in [("sx_editor", dict(args, tool="ue_spawn")),
                               ("sx_editor", dict(args, arguments=dict(args["arguments"], idempotencyKey="e"*64))),
                               ("sx_action", dict(action="editor_operation",arguments=args)),
                               ("sx_action", dict(action="figma_read",arguments=dict(file="FileKey123",
                                tool="figma_create",arguments={"royReadback":dict(args["arguments"],projectId="p",
                                model=STATE["model"])})))]:
            with self.assertRaises(core.CoreError):
                self.receiver.rpc(route,payload)
        self.assertEqual(self.receiver.jobs(), [])
