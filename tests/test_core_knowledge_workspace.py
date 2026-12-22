import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from core_knowledge import profile_root, snapshot


class ProjectExportTests(unittest.TestCase):
    def test_current_or_explicit_profile_wins_over_an_older_roaming_profile(self):
        with TemporaryDirectory() as tmp:
            home = Path(tmp)
            current = home / "AppData/Local/Programs/StreamXR/data/profile"
            old = home / "AppData/Roaming/com.streamxr.desktop"
            for profile in (old, current):
                (profile / "stream-core").mkdir(parents=True)
            with patch.dict(os.environ, {"USERPROFILE": str(home), "APPDATA": str(old.parent),
                                         "LOCALAPPDATA": str(home / "sandbox"), "STREAMXR_DATA_DIR": ""}):
                self.assertEqual(profile_root(), current)
                with patch.dict(os.environ, {"STREAMXR_DATA_DIR": str(old)}):
                    self.assertEqual(profile_root(), old)
            with self.assertRaisesRegex(ValueError, "Профиль"):
                snapshot(home / "absent")

    def test_workspace_only_project_and_chart_links_survive_redaction(self):
        with TemporaryDirectory() as tmp:
            profile = Path(tmp)
            project = profile / "stream-core/projects/layout-only"
            project.mkdir(parents=True)
            table_id = "sk-" + "a" * 30
            widgets = [
                {"id": table_id, "type": "table", "title": "Задачи", "source": "backlog",
                 "filter": {"status": "all"}, "groupBy": "area"},
                {"id": "redacted-widget-1", "type": "chart", "title": "Распределение",
                 "tableId": table_id, "groupBy": "area"},
            ]
            document = {"schemaVersion": 1, "layout": "columns", "widgets": widgets}
            path = project / "workspace.json"
            path.write_text(json.dumps(document), encoding="utf8")
            projects = snapshot(profile)["projects"]
            self.assertEqual(list(projects), ["layout-only"])
            self.assertEqual(list(projects["layout-only"]), ["workspace"])
            table, chart = projects["layout-only"]["workspace"]["widgets"]
            self.assertEqual(table["id"], "redacted-widget-2")
            self.assertEqual(chart["tableId"], table["id"])
            self.assertNotIn(table_id, json.dumps(projects))
            self.assertEqual(json.loads(path.read_bytes()), document)
            (project / "backlog.json").write_text('{"tasks":[]}', encoding="utf8")
            self.assertEqual(snapshot(profile)["projects"]["layout-only"]["backlog"], {"tasks": []})
