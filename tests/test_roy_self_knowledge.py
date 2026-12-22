"""Источник имён общий у приложения и локальной справки Роя."""
import json
from pathlib import Path
import unittest
from unittest.mock import patch

from streamxr.roy import self_knowledge


ROOT = Path(__file__).resolve().parents[1]


def cards():
    return json.loads((ROOT / "standards/arsenal.json").read_bytes())


class SelfKnowledgeTests(unittest.TestCase):
    def test_team_and_media_capabilities_match_shipped_contract_without_project_data(self):
        from streamxr.roy import video_review, document_visuals
        roles = json.loads((ROOT / "ontology/roy_team.json").read_bytes())["roles"]
        context = self_knowledge.context()
        self.assertIn(f"{len(roles)-1} профильных компетенций",context)
        self.assertIn("Рой, Аналитик, Инженер, Эксперт",context)
        for editor in ("Blender", "Figma", "Unreal Engine"):
            self.assertIn(editor,context)
        with patch.object(self_knowledge, "_TEAM") as team:
            team.read_bytes.return_value = b'{"roles":{"roy":"PRIVATE"}}'
            self.assertNotIn("PRIVATE", self_knowledge.context())
            self.assertIn("не подтверждён",self_knowledge.context())
        local = self_knowledge.telegram(False,"qwen2.5-coder:14b",remote=None)
        self.assertIn("qwen2.5-coder:14b",local)
        self.assertIn(f"до {video_review.MAX_FRAMES} кадров",local)
        self.assertIn(f"до {document_visuals.LIMIT} иллюстраций",local)

    def test_current_model_is_shown_only_to_owner_and_remote_upload_is_not_promised(self):
        state = dict(provider="qwen", model="qwen4-max", effort="xhigh", path="PRIVATE")
        owner = self_knowledge.telegram(False,state["model"],remote=state)
        self.assertIn("qwen4-max",owner)
        self.assertIn("xhigh",owner)
        self.assertIn("не передаются",owner)
        self.assertNotIn("PRIVATE",owner)
        self.assertNotIn("PRIVATE",self_knowledge.telegram(False,"sk-PRIVATE",remote=None))
        group = self_knowledge.telegram(True,state["model"],remote=state)
        self.assertNotIn("qwen4-max",group)
        self.assertNotIn("xhigh",group)

    def test_all_standard_names_match_the_arsenal(self):
        names = {card["id"]: card["name"] for card in cards()}
        self.assertEqual(len(names), 12)
        answer = self_knowledge.standards_answer()
        self.assertTrue(answer.startswith(names["isa95"] + " и " + names["rami"]))
        for name in names.values():
            with self.subTest(name=name):
                self.assertIn(name, answer)
        self.assertLessEqual(len(answer), 3000)
        self.assertIn("порог устаревания", answer)
        self.assertIn("учебном паспорте", answer)
        self.assertIn("Проверено в проекте", answer)
        self.assertIn("сертификат", answer)

    def test_navigation_and_skills_use_shipped_labels(self):
        topology = json.loads((ROOT / "core/ui_topology.json").read_bytes())
        route = next(r["label"] for r in topology["routes"] if r["id"] == "stream-core")
        area = next(a["label"] for a in topology["coreAreas"] if "arsenal" in a["views"])
        tab = next(t["label"] for t in topology["coreTabs"] if t["id"] == "arsenal")
        context = self_knowledge.context()
        self.assertLessEqual(len(context), 2800)
        for text in (context, self_knowledge.standards_answer()):
            self.assertIn(" → ".join((route, area, tab, "Архитектура", "Стандарты и применимость")), text)
            self.assertIn("A5", text)
            self.assertNotRegex(text, r"https?://|[A-Za-z]:[\\/]|@|[a-f0-9]{32}")
        for key in ("data-model", "stream-queue", "figma-tokens", "ue-qa"):
            self.assertTrue((ROOT / "skills" / key / "SKILL.md").is_file())
            self.assertIn(key, context)

    def test_names_are_read_by_key_and_do_not_copy_other_fields(self):
        catalog = list(reversed(cards()))
        for row in catalog:
            row.update(detail="PRIVATE", url="PRIVATE", projectId="PRIVATE")
        with patch.object(self_knowledge, "_CATALOG") as source:
            source.read_bytes.return_value = json.dumps(catalog).encode()
            self.assertTrue(self_knowledge.standards_answer().startswith("ISA-95"))
            self.assertNotIn("PRIVATE", self_knowledge.standards_answer() + self_knowledge.context())

    def test_bad_catalog_never_produces_an_invented_standard(self):
        catalog = cards()
        mismatched = [{**catalog[0], "name": catalog[1]["name"]}, *catalog[1:]]
        with patch.object(self_knowledge, "_CATALOG") as source:
            for data in (b"{", b"null", json.dumps(catalog[:-1]).encode(), json.dumps(mismatched).encode(),
                         json.dumps([*catalog[:-1], catalog[0]]).encode()):
                source.read_bytes.return_value = data
                self.assertIn("Не удалось", self_knowledge.standards_answer())
            source.read_bytes.side_effect = FileNotFoundError("PRIVATE")
            self.assertNotIn("PRIVATE", self_knowledge.context())
            self.assertIn("Не удалось", self_knowledge.standards_answer())
