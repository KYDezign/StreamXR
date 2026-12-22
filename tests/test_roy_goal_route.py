"""Synthetic SQLite only. No desktop, local profile, models or editor sessions."""
from hashlib import sha256
import json
import sqlite3
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from streamxr.roy import brain, brain_service, dispatch, goal_profile, goals, governance


OP = "1" * 32
KEY = "2" * 64
PIN = dict(provider="qwen", model="model-demo", effort="high", revision=3)
TASK = "Проверь открытую сцену."
CRITERION = "Название уровня."
# Node.js SHA-256(JSON.stringify([id, projectId, SHA-256(key), request])).
QUERY = dict(id=OP, projectId="p", request="Тест 🚀\nТолько локально, без облака.",
             submissionHash="829eb501138f8f3d0c8118ec9da3889501a5fea9d7a0b75e8f3e3f1e77d88770")


class GoalRouteTests(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch("streamxr.roy.goal_route.time.time", return_value=1000))
        self.enterContext(patch("streamxr.roy.executor._agent", return_value=("fixture", "method")))
        self.enterContext(patch("streamxr.roy.executor._profile", side_effect=FileNotFoundError))
        self.enterContext(patch.object(brain, "infer", side_effect=AssertionError))
        db = self.db = sqlite3.connect(":memory:")
        self.addCleanup(db.close)
        db.executescript("""
            CREATE TABLE meta(k TEXT PRIMARY KEY, v TEXT);
            CREATE TABLE outbox(id INTEGER PRIMARY KEY, owner INTEGER, body TEXT, buttons TEXT, due INTEGER);
            INSERT INTO meta VALUES('owner','101'),('rights','{"p":"submit"}');
            CREATE TABLE work(owner INTEGER, project TEXT, state TEXT, job TEXT,
                              operation_id TEXT, idempotency_key TEXT, receipt_until INTEGER);
        """)
        goals.install(db)
        brain.install(db)
        with db:
            db.execute("INSERT INTO roy_brain VALUES(101,'qwen','model-demo','high',3,0)")

    def prepare(self, *, group=False, body="Скрытая исходная цель", phase="publishing",
                role="unreal", work="unreal_scene", task=TASK):
        db = self.db
        job = OP if phase == "pending" else None
        with db:
            db.execute("""INSERT INTO goals(id,owner,project,title,body,phase,created)
                          VALUES(7,101,'p','hidden',?,'steps',999)""", (body,))
            if group:
                db.execute("INSERT INTO roy_group_goals VALUES(7)")
            row = dict(id=7, owner=101, project="p", body=body)
            with goal_profile.bound(db, row, private=not group):
                governance.save(db, row, [dict(seq=1, role=role, kind="action",
                    task=task, criterion=CRITERION, work_type=work, depends_on=[])])
            db.execute("""INSERT INTO steps(goal,seq,role,task,criterion,kind,state,attempts,job)
                          VALUES(7,1,?,?,?,'action',?,1,?)""",
                       (role, task, CRITERION, "pending" if job else "sending", job))
            db.execute("""INSERT INTO roy_operations(operation_id,idempotency_key,project,goal,
                        seq,attempt,phase,lease_until,remote,plan_revision,payload_hash,job)
                        VALUES(?,?,'p',7,1,1,?,1010,1,(SELECT revision FROM roy_plans WHERE goal=7),?,?)""",
                       (OP, KEY, phase, sha256(task.encode()).hexdigest(), job))

    def status(self, query=QUERY):
        return brain_service.request(self.db, {"action": "status", "operation": query})

    def denied(self, query=QUERY):
        with self.assertRaises(ValueError) as error:
            self.status(query)
        self.assertEqual(str(error.exception), "")

    def test_exact_published_projection_is_read_only(self):
        self.prepare()
        self.db.execute("PRAGMA query_only=ON")
        count = self.db.total_changes
        value = self.status()
        self.assertEqual(value, dict(state=PIN, operation={
            "id": OP, "projectId": "p", "workType": "unreal_scene", "executor": "roy-unreal",
            "reviewer": "roy-verifier", "skill": "ue-scene", "tools": ["ue_session", "ue_play_state", "ue_tree"],
            "task": TASK, "criterion": CRITERION}))
        self.assertEqual(self.db.total_changes, count)
        self.assertIsNone(self.db.row_factory)
        self.assertFalse(self.db.in_transaction)
        for secret in (KEY, sha256(KEY.encode()).hexdigest(), QUERY["request"], QUERY["submissionHash"], "Скрытая"):
            self.assertNotIn(secret, json.dumps(value, ensure_ascii=False))

    def test_pending_tracks_desktop_and_respects_caller_transaction(self):
        self.prepare(phase="pending", role="blender", work="blender_model")
        self.db.row_factory = sqlite3.Row
        self.assertEqual(self.status()["operation"]["executor"], "roy-blender")
        self.db.execute("UPDATE steps SET job=NULL")
        self.denied()
        self.assertIs(self.db.row_factory, sqlite3.Row)
        self.assertTrue(self.db.in_transaction)
        self.db.rollback()
        self.assertEqual(self.status()["state"], PIN)

    def test_real_dispatch_transitions_and_stop_fence(self):
        self.prepare()
        db = self.db
        db.row_factory = sqlite3.Row
        with db:
            db.execute("DELETE FROM roy_operations")
            db.execute("UPDATE steps SET state='ready',attempts=0")
        runner = Mock(db=db, instance="fixture", clock=lambda: 1000)
        runner.stop.is_set.return_value = False
        runner.executor.safe_retry.return_value = False
        row = runner.current.return_value = db.execute("SELECT * FROM goals").fetchone()
        step = governance.choose(governance.schedule(db, row))
        with patch.object(dispatch, "uuid4", return_value=SimpleNamespace(hex=OP)), \
                patch.object(dispatch.secrets, "token_hex", return_value=KEY):
            op = dispatch.claim(runner, row, step)
        self.denied()
        self.assertTrue(dispatch.publishing(runner, op))
        projection = self.status()
        dispatch.accepted(runner, op, OP)
        self.assertEqual(self.status(), projection)
        with db:
            dispatch.fence(db, row["id"], core=Mock())
        self.denied()

    def test_reject_unknown_forged_and_ambiguous_envelopes(self):
        self.denied()
        self.prepare()
        for query in (None, {}, {"id": OP}, dict(QUERY, projectId="other"), dict(QUERY, id="a"*32),
                      dict(QUERY, key=KEY), dict(QUERY, request=QUERY["request"]+" "),
                      dict(QUERY, submissionHash="0"*64), dict(QUERY, request=[])):
            self.denied(query)
        with self.assertRaises(ValueError):
            brain_service.request(self.db, dict(action="status", operation=QUERY, revision=3))
        with self.assertRaises(ValueError):
            brain_service.request(self.db, dict(action="select", operation=QUERY, confirm=True))
        with self.assertRaises(ValueError):
            json.loads('{"operation":{"id":"a","id":"b"}}', object_pairs_hook=brain_service._unique)
        self.assertEqual(brain_service.request(self.db, {"action":"status"})["state"], PIN)

    def test_stop_lease_epoch_rights_and_plan_invalidation(self):
        self.prepare()
        for sql in ("UPDATE goals SET state='stopping'", "UPDATE goals SET phase='check'",
                    "UPDATE goals SET body='changed'", "UPDATE goals SET project='other'",
                    "UPDATE meta SET v='{}' WHERE k='rights'", "UPDATE meta SET v='22' WHERE k='owner'",
                    "INSERT INTO roy_epochs VALUES(7,1)", "UPDATE roy_operations SET lease_until=1000",
                    "UPDATE roy_operations SET remote=0", "UPDATE roy_operations SET phase='cancelled'",
                    "UPDATE roy_operations SET phase='pending'", "UPDATE roy_operations SET attempt=2",
                    "UPDATE roy_operations SET plan_revision='new'", "UPDATE roy_operations SET payload_hash='other'",
                    "UPDATE roy_operations SET idempotency_key=lower(hex(zeroblob(32)))",
                    "UPDATE steps SET criterion='other'", "UPDATE steps SET state='ready'",
                    "UPDATE roy_brain SET revision=4", "DELETE FROM roy_goal_profiles",
                    "INSERT INTO roy_group_goals VALUES(7)", "DELETE FROM roy_plans"):
            with self.subTest(sql=sql):
                self.db.execute(sql)
                self.denied()
                self.db.rollback()
        with patch.object(governance, "require_profiles", side_effect=governance.InvalidBinding):
            self.denied()

    def test_group_job_forced_local(self):
        self.prepare(group=True, role="figma", work="figma_layout")
        self.assertEqual(self.status()["state"], dict(provider="local", model="auto", effort="auto", revision=3))

    def test_local_only_request_forced_local(self):
        self.prepare(body="Собери данные без облака")
        self.assertEqual(self.status()["state"]["provider"], "local")

    def test_secret_in_step_never_projected(self):
        self.prepare(task="Сверь x" + KEY + "x")
        self.denied()

    def test_single_work_limited_to_local(self):
        with self.db:
            self.db.execute("INSERT INTO work VALUES(101,'p','sending',NULL,?,?,1010)", (OP, KEY))
        self.assertEqual(self.status(), {"operation": None, "state": {"provider": "local"}})
        self.denied(dict(QUERY, request="other"))
        with self.db:
            self.db.execute("UPDATE work SET job=operation_id,state='pending'")
        self.assertIsNone(self.status()["operation"])
        for sql in ("UPDATE work SET receipt_until=999", "UPDATE work SET owner=22",
                    "UPDATE work SET state='stopped'", "UPDATE work SET job=NULL",
                    "UPDATE meta SET v='{}' WHERE k='rights'"):
            self.db.execute(sql)
            self.denied()
            self.db.rollback()
        self.prepare()
        self.denied()
