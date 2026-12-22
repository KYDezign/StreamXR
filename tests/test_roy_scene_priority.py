"""Owner return ordering on synthetic, in-memory scene checkpoints."""
import json
import sqlite3
from threading import Event
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import patch

from streamxr.roy import brain, goals, scene_acceptance, scene_atlas as atlas
from streamxr.roy import scene_order as order, scene_visual, scene_worker


class ScenePriority(TestCase):
    def setUp(self):
        db = self.db = sqlite3.connect(":memory:")
        self.addCleanup(db.close)
        db.row_factory = sqlite3.Row
        db.executescript("""
            CREATE TABLE meta(k TEXT PRIMARY KEY, v TEXT);
            CREATE TABLE outbox(id INTEGER PRIMARY KEY, owner INTEGER, body TEXT, buttons TEXT, due INTEGER);
            INSERT INTO meta VALUES('owner','7'),('rights','{"sample":"submit"}');
        """)
        goals.install(db)
        brain.install(db)
        order.install(db)
        with db:
            db.execute("INSERT INTO roy_brain VALUES(7,'qwen','qwen4-max','xhigh',1,0)")
            db.execute("""INSERT INTO goals(id,owner,project,title,body,created)
                          VALUES(9,7,'sample','Training','Public example',1)""")
            profile = brain.snapshot(db)
            raw = json.dumps(dict(project="sample", atlas=1, selected_mcp=True,
                                  public_cache=True, overhead=True, model_profile=profile))
            catalog = [dict(id=f"part_{i:03}", label=f"Образец {i}") for i in range(1, 6)]
            finished = [dict(id=z["id"], folder=z["id"]+"_v2", sha256=f"{i:064x}",
                             rejected="shape", decision="return")
                        for i, z in enumerate(catalog[:4], 1)]
            finished[1]["rejected"] = "evidence"
            self.target, self.sha = finished[1]["id"], finished[1]["sha256"]
            state = dict(catalog=catalog, finished=finished, cursor=3,
                         revision=dict(id="part_004", issue="shape", resume=4),
                         part=dict(studio=dict(object="part_004", modules={"form": {"count": 3}})),
                         team=dict(base_id="", profile=profile), superseded=[dict(id=self.target, folder=self.target)],
                         rework={"part_001": "shape", "part_003": "shape", self.target: "evidence"})
            db.execute("""INSERT INTO roy_scene_jobs(goal,config,binding,stage,state_json)
                          VALUES(9,?,?,'fabricate',?)""",
                       (raw, order.binding(self.goal(), raw), json.dumps(state)))

    def goal(self):
        return self.db.execute("SELECT * FROM goals WHERE id=9").fetchone()

    def job(self):
        return dict(scene_worker.entry(self.db, 9))

    def events(self):
        return [tuple(r) for r in self.db.execute("SELECT goal,event,detail FROM goal_log")]

    def prioritize(self):
        return atlas.prioritize_return(self.db, 9, "sample", self.target, self.sha)

    def test_in_flight_or_leased_job_waits_for_checkpoint(self):
        for token, lease in (("worker", 500), ("worker", 0), (None, 500)):
            with self.subTest(token=token, lease=lease):
                with self.db:
                    self.db.execute("UPDATE roy_scene_jobs SET token=?, lease=?", (token, lease))
                before = self.job()
                self.assertEqual(self.prioritize(), "busy")
                self.assertEqual(self.job(), before)
        self.assertEqual(self.events(), [])
        with self.db:
            self.db.execute("UPDATE roy_scene_jobs SET lease=0")
        self.assertEqual(self.prioritize(), "prioritized")

    def test_current_revision_and_first_item_are_idempotent(self):
        before = self.job()
        current = json.loads(before["state_json"])["finished"][3]
        self.assertEqual(atlas.prioritize_return(self.db, 9, "sample", current["id"], current["sha256"]),
                         "current")
        self.assertEqual(self.job(), before)
        self.assertEqual(self.events(), [])
        self.assertEqual(self.prioritize(), "prioritized")
        saved = self.job()
        self.assertEqual(self.prioritize(), "first")
        self.assertEqual(self.job(), saved)
        self.assertEqual(self.events(), [(9, "scene.priority.owner", self.target)])

    def test_owner_feedback_can_be_prioritized_only_after_checkpoint_applies_it(self):
        state = json.loads(self.job()["state_json"])
        state["rework"].pop(self.target)
        state["team"]["version"] = "modules-v1"
        rec = state["finished"][1]
        rec.update(method=state["team"]["version"], visual_method=scene_visual.VERSION,
                   receipt_sha256="a"*64, issues=["sources"])
        state["unresolved"] = [dict(id=self.target, issue="sources")]
        state["review_reasons"] = {self.target: ["sources", "angles"]}
        with self.db:
            self.db.execute("UPDATE roy_scene_jobs SET state_json=?", (json.dumps(state),))
        job = self.job()
        self.assertTrue(scene_acceptance.request(self.db, 9, "sample", 0, rec["folder"], self.sha, "support"))
        with self.assertRaisesRegex(ValueError, "not queued"):
            self.prioritize()
        self.assertEqual(self.job(), job)
        state.pop("part")
        self.assertEqual(atlas.next_part(state), "gather")
        with (patch.object(atlas, "work") as work,
              patch.object(order, "safe", side_effect=lambda p: p),
              patch.object(order, "sha", return_value=rec["receipt_sha256"]),
              patch.object(scene_acceptance, "_file"),
              patch.object(scene_acceptance, "inspect", return_value=["sources"])):
            self.assertTrue(scene_acceptance.apply(self.db, 9, job["binding"], 0,
                                                   json.loads(job["config"]), state))
            work.assert_called_once()
        self.assertEqual(state["unresolved"], [])
        self.assertEqual(rec["feedback"], ["support"])
        with self.db:
            self.db.execute("UPDATE roy_scene_jobs SET stage='gather', state_json=?", (json.dumps(state),))
        self.assertEqual(self.prioritize(), "prioritized")
        saved = json.loads(self.job()["state_json"])
        atlas.revisit(saved)
        self.assertEqual(saved["revision"], dict(id=self.target, issue="evidence", resume=4))
        self.assertEqual(list(saved["rework"]), ["part_001", "part_003"])

    def test_checkpoint_retains_current_work_and_drains_returns_before_resuming(self):
        before = self.job()
        self.assertEqual(self.prioritize(), "prioritized")
        after = self.job()
        state = json.loads(after.pop("state_json"))
        original = json.loads(before.pop("state_json"))
        self.assertEqual(after, before)
        self.assertEqual(state, original)  # dict equality also checks every issue and saved field
        expected = [(self.target, "evidence"), ("part_001", "shape"), ("part_003", "shape")]
        self.assertEqual(list(state["rework"].items()), expected)
        atlas.revisit(state)
        self.assertEqual(state, original)
        self.assertEqual(atlas.current(state)["id"], "part_004")
        state.pop("part")  # simulate completion of the already started revision
        for ident, issue in expected:
            self.assertEqual(atlas.next_part(state), "gather")
            self.assertEqual(state["cursor"], 4)
            atlas.revisit(state)
            self.assertEqual(atlas.current(state)["id"], ident)
            self.assertEqual(state["revision"], dict(id=ident, issue=issue, resume=4))
        self.assertEqual(atlas.next_part(state), "gather")
        atlas.revisit(state)
        self.assertEqual(atlas.current(state)["id"], "part_005")
        self.assertNotIn("revision", state)
        self.assertFalse(state["rework"])

    def test_worker_with_stale_snapshot_cannot_overwrite_priority(self):
        stale = self.job()
        self.assertEqual(self.prioritize(), "prioritized")
        saved = self.job()
        worker = SimpleNamespace(db=self.db, current=lambda n: self.goal(), stop=Event(), clock=lambda: 1)
        with patch.object(atlas, "advance") as advance:
            scene_worker.advance(worker, self.goal(), stale)
            advance.assert_not_called()
        self.assertEqual(self.job(), saved)
        self.assertEqual(self.events(), [(9, "scene.priority.owner", self.target)])

    def test_owner_permission_project_and_binding_are_required(self):
        for query in ("UPDATE meta SET v='8' WHERE k='owner'",
                      "UPDATE meta SET v='{}' WHERE k='rights'",
                      "UPDATE goals SET state='paused'",
                      "UPDATE goals SET project='other'",
                      "UPDATE goals SET body='changed'",
                      "UPDATE roy_scene_jobs SET config='{}'"):
            with self.subTest(query=query):
                self.db.execute(query)
                before = self.job()
                with self.assertRaises(PermissionError):
                    self.prioritize()
                self.assertEqual(self.job(), before)
                self.assertEqual(self.events(), [])
                self.db.rollback()

    def test_stale_ambiguous_or_unqueued_return_is_never_created(self):
        for change in ("hash", "review", "not_rejected", "duplicate", "absent", "unqueued"):
            with self.subTest(change=change):
                state = json.loads(self.job()["state_json"])
                rec = state["finished"][1]
                if change == "hash":
                    rec["sha256"] = "f"*64
                elif change == "review":
                    rec["decision"] = "review"
                elif change == "not_rejected":
                    rec.pop("rejected")
                elif change == "duplicate":
                    state["finished"].append(rec)
                elif change == "absent":
                    state["finished"].remove(rec)
                else:
                    state["rework"].pop(self.target)
                self.db.execute("UPDATE roy_scene_jobs SET state_json=?", (json.dumps(state),))
                before = self.job()
                with self.assertRaises(ValueError):
                    self.prioritize()
                self.assertEqual(self.job(), before)
                self.assertEqual(self.events(), [])
                self.db.rollback()
