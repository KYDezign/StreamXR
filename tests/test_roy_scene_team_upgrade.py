"""Synthetic owner queue only. No editor, model, network or installation is used."""
import json
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import Mock, patch

from streamxr.roy import brain, dispatch, goals, scene_atlas as atlas, scene_audit
from streamxr.roy import scene_order as order, scene_plan, scene_team_upgrade as upgrade


class TeamUpgrade(TestCase):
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
        root = Path(self.enterContext(TemporaryDirectory())).resolve() / "StreamXR_Projects" / "Training"
        root.mkdir(parents=True)
        self.base = root / "example.blend"
        self.base.write_bytes(b"fixture")
        self.image = root / "photo.png"
        self.image.write_bytes(b"a")
        (root / "old.png").write_bytes(b"b")
        pairs = scene_audit.images(root, ["photo.png", "old.png"])
        common = dict(project="sample", root=str(root), title=root.name, query="Demo plant",
                      public_cache=True, selected_mcp=True, model_profile=brain.snapshot(db))
        source = dict(common, base=str(self.base), sha256=order.sha(self.base))
        self.parent = dict(source, directory="Initial")
        self.inventory = order.output(self.parent) / "inventory.json"
        self.inventory.parent.mkdir()
        self.inventory.write_text("{}", encoding="utf8")
        previous = dict(zones=[], build=dict(hashes={"inventory.json": order.sha(self.inventory)}))
        parent = self.add(self.parent, previous)
        self.review = dict(source, directory="Survey", audit=True, pairs=pairs)
        self.audit = self.add(self.review, {})
        self.cfg = dict(common, atlas=parent, directory="Result", base_label="Sample plant", overhead=pairs)
        catalog = [dict(id=f"part_{i:03}", label=f"Object {i}", alias=f"Area {i}", family="unit")
                   for i in range(1, 59)]
        finished = [dict(id=z["id"], sha256=f"{i:064x}", decision="review")
                    for i, z in enumerate(catalog[:35], 1)]
        finished[2].update(rejected="shape", decision="return")
        self.data = dict(catalog=catalog, finished=finished, gaps=["one", "two", "three"], cursor=45,
                         held=[dict(id=z["id"], stage="angles") for z in catalog[35:45]],
                         rework={"part_004": "evidence"}, unresolved=[dict(id="part_003", issue="old")],
                         review_reasons={"part_003": ["geometry"]}, versions=[{"name": "old"}],
                         assembly={"token": "old"}, assembly_plan={}, rescan={}, attempt=1)
        self.n = self.add(self.cfg, self.data, "gather")
        self.binding = self.job()["binding"]

    def add(self, cfg, data, stage="done"):
        with self.db:
            n = self.db.execute("""INSERT INTO goals(owner,project,title,body,created,state)
                VALUES(7,'sample','Training','test',1,?)""",
                ("done" if stage == "done" else "active",)).lastrowid
            row = self.db.execute("SELECT * FROM goals WHERE id=?", (n,)).fetchone()
            raw = json.dumps(cfg)
            self.db.execute("""INSERT INTO roy_scene_jobs(goal,config,binding,stage,state_json,token,lease)
                VALUES(?,?,?,?,?,?,?)""", (n, raw, order.binding(row, raw), stage, json.dumps(data),
                                          None if stage == "done" else "worker", 120))
        return n

    def job(self):
        return dict(self.db.execute("SELECT * FROM roy_scene_jobs WHERE goal=?", (self.n,)).fetchone())

    def save(self):
        with self.db:
            self.db.execute("UPDATE roy_scene_jobs SET state_json=? WHERE goal=?", (json.dumps(self.data), self.n))

    def request(self):
        return upgrade.request(self.db, self.n, "sample", 0, self.audit)

    def activate(self, check=lambda: None):
        return upgrade.activate_if_requested(self.db, self.n, self.binding, 0, self.cfg, self.data, check)

    def history(self):
        return [r[0] for r in self.db.execute("SELECT state_json FROM roy_scene_team_history")]

    def walk(self):
        data = self.data
        seen = []
        stage = "gather"
        while stage == "gather":
            atlas.revisit(data)
            k = atlas.current(data)["id"]
            self.assertNotIn(k, seen)
            seen.append(k)
            if data.get("revision"):
                self.assertEqual(k, data["revision"]["id"])
                next(r for r in data["finished"] if r["id"] == k).pop("rejected")
            else:
                data["finished"].append(dict(id=k))
            stage = atlas.next_part(data)
        self.assertEqual(stage, "joint")
        self.assertCountEqual(seen, [z["id"] for z in data["catalog"]])

    def test_new_owner_visual_order_selects_team_once_at_first_gather(self):
        config=dict(self.cfg,directory="New",topic="Public study",required=["unit"])
        core=Mock()
        core.status.return_value=dict(ready=True,actions=True,project=config["title"])
        with patch("streamxr.roy.service.snapshot",return_value=dict(kind="linked")):
            self.n=order.assign(self.db,core,config)
            self.assertEqual(order.assign(self.db,core,config),self.n)
        self.cfg=json.loads(self.job()["config"])
        self.assertEqual(self.cfg["team_version"],upgrade.VERSION)
        self.binding=self.job()["binding"]
        self.data=dict(cursor=0,finished=[],held=[],catalog=[self.data["catalog"][0]])
        with self.db:
            self.db.execute("UPDATE goals SET state='active' WHERE id=?",(self.n,))
            self.db.execute("UPDATE roy_scene_jobs SET stage='gather',token='worker' WHERE goal=?",(self.n,))
        self.save()
        self.assertTrue(self.activate())
        self.assertEqual(self.data["team"]["base_id"],self.data["catalog"][0]["id"])
        self.assertFalse(self.activate())
        self.assertEqual(len(self.history()),1)

    def test_old_job_does_not_opt_in_without_owner_request(self):
        self.assertFalse(self.activate())
        self.assertNotIn("team",self.data)

    def test_running_worker_continues_and_replay_cannot_duplicate(self):
        with self.db:
            self.db.execute("UPDATE roy_scene_jobs SET stage='assess' WHERE goal=?", (self.n,))
        self.assertFalse(self.activate())
        before = self.job()
        self.assertTrue(self.request())
        self.assertFalse(self.request())
        self.assertEqual(self.job(), before)
        with self.assertRaises(PermissionError):
            self.activate()
        with self.db:
            self.db.execute("UPDATE roy_scene_jobs SET stage='gather' WHERE goal=?", (self.n,))
        self.data["revision"] = dict(id="part_004", issue="evidence", resume=45)
        self.data["cursor"] = 3
        self.save()
        before = self.job()
        self.assertTrue(self.activate())
        self.assertEqual(self.job(), before)
        self.assertFalse(self.activate())
        # A crash before the worker persists data must permit a replay of the exact old checkpoint.
        self.data = json.loads(before["state_json"])
        self.assertTrue(self.activate())
        self.assertEqual(self.history(), [before["state_json"]])
        team = self.data["team"]
        self.assertEqual(team["base_id"], "part_059")
        self.assertEqual(team["profile"], scene_plan.selection(self.cfg))
        self.assertEqual(team["pairs"], self.review["pairs"])
        self.assertEqual(len(team["baseline"]), 35)
        self.assertEqual(len(self.data["rework"]), 34)
        self.assertIn("part_003", self.data["rework"])
        self.assertNotIn("part_004", self.data["rework"])
        self.assertEqual(len(self.data["held"]), 10)
        self.assertTrue(all(r["rejected"] for r in self.data["finished"]))
        self.assertTrue(self.data["versions"][0]["superseded"])
        self.assertFalse({"assembly", "assembly_plan", "rescan", "review_reasons"} & self.data.keys())
        self.save()
        self.assertFalse(self.request())
        self.walk()

    def test_existing_base_alias_and_retry_cursor(self):
        self.data["synonyms"] = [dict(duplicate=dict(id="part_059", label="SAMPLE-PLANT"), target="part_002")]
        self.data.update(cursor=39, retry_positions=[40, 41], repeat_held=True)
        self.save()
        self.assertTrue(upgrade.request(self.db, self.n, "sample", 0))
        self.assertTrue(self.activate())
        self.assertEqual(self.data["team"]["base_id"], "part_002")
        self.assertEqual(len(self.data["catalog"]), 58)
        self.assertEqual(self.data["team"]["pairs"], [])
        self.walk()

    def test_no_source_model(self):
        parent = dict(self.parent, base="", sha256="")
        n = self.add(parent, dict(zones=[], build=dict(hashes={"inventory.json": order.sha(self.inventory)})))
        self.cfg["atlas"] = n
        self.n = self.add(self.cfg, self.data, "gather")
        self.binding = self.job()["binding"]
        with self.assertRaises(ValueError):
            self.request()
        self.assertTrue(upgrade.request(self.db, self.n, "sample", 0))
        self.assertTrue(self.activate())
        self.assertEqual(self.data["team"]["base_id"], "")
        self.walk()

    def test_mismatched_review_is_never_an_input(self):
        copy = self.base.with_name("copy.blend")
        copy.write_bytes(self.base.read_bytes())
        for change in (dict(base=str(copy)), dict(audit=False), dict(project="other"),
                       dict(model_profile=dict(self.cfg["model_profile"], effort="low"))):
            self.audit = self.add(dict(self.review, **change), {})
            with self.assertRaises((ValueError, PermissionError)):
                self.request()

    def test_evidence_rechecked_before_activation(self):
        self.assertTrue(self.request())
        original = self.job()
        for file in (self.base, self.inventory, self.image):
            value = file.read_bytes()
            file.write_bytes(value + b"changed")
            with self.assertRaises(ValueError):
                self.activate()
            file.write_bytes(value)
            self.assertEqual(self.job(), original)
            self.assertEqual(self.history(), [])
            self.assertNotIn("team", self.data)

    def test_authority_fences_and_stale_request(self):
        with self.assertRaises(PermissionError):
            upgrade.request(self.db, self.n, "elsewhere", 0)
        self.request()
        for statement in ("UPDATE roy_brain SET revision=revision+1",
                          "UPDATE meta SET v='{}' WHERE k='rights'",
                          "UPDATE goals SET state='paused' WHERE state='active'",
                          "UPDATE goals SET owner=9 WHERE state='done'",
                          "UPDATE roy_scene_jobs SET binding='different' WHERE stage='gather'",
                          "UPDATE roy_scene_jobs SET token=NULL WHERE stage='gather'"):
            self.db.execute(statement)
            with self.assertRaises(PermissionError):
                self.activate()
            self.db.rollback()
        with self.db:
            dispatch.fence(self.db, self.n)
        with self.assertRaises(PermissionError):
            self.activate()
        self.assertFalse(upgrade.activate_if_requested(self.db, self.n, self.binding, 1, self.cfg, self.data, lambda: None))
        self.assertEqual(self.history(), [])

    def test_cancellation_rolls_back_history(self):
        self.request()
        def cancel():
            if self.history():
                raise InterruptedError()
        with self.assertRaises(InterruptedError):
            self.activate(cancel)
        self.assertNotIn("team", self.data)
        self.assertEqual(self.history(), [])

    def test_conflicting_base_alias_never_duplicates_or_guesses(self):
        self.data["catalog"][0]["alias"] = "Sample plant"
        self.data["catalog"][1]["label"] = "Sample-Plant"
        self.save()
        self.request()
        before = self.job()
        with self.assertRaisesRegex(ValueError, "ambiguous base"):
            self.activate()
        self.assertEqual(self.history(), [])
        self.assertEqual(self.job(), before)
        self.assertEqual(self.data, json.loads(before["state_json"]))

    def test_claim_changed_during_verification(self):
        self.request()
        calls = 0
        def reassign():
            nonlocal calls
            calls += 1
            if calls == 2:
                self.db.execute("UPDATE roy_scene_jobs SET token='new' WHERE stage='gather'")
        with self.assertRaises(PermissionError):
            self.activate(reassign)
        self.assertNotIn("team", self.data)
        self.assertEqual(self.history(), [])
