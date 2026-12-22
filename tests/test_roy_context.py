"""Progressive disclosure is ranking only. No models, files from user profiles, or network."""
import hashlib
import sqlite3
import unittest
from unittest.mock import patch

from streamxr.roy import ontology, operations, planning, rooms, roster, semantics, techniques


class ContextTests(unittest.TestCase):
    def test_goal_expands_selected_evidence_but_retains_all_restrictions(self):
        methods = operations.options(roster.ROSTER.keys())
        guide = operations.guide(methods, goal="Сопоставить слои и переменные Figma")
        self.assertLess(len(guide), len(operations.guide(methods)) * 0.6)
        for key, method in methods.items():
            self.assertIn("\n" + key + " ", guide)
            self.assertIn(method["restriction"], guide)
            self.assertIn(method["deliverable"], guide)
            self.assertNotIn(method["skill_hash"], guide)
        for key in ("figma_layout", "figma_tokens"):
            self.assertIn(methods[key]["evidence"], guide)
        self.assertNotIn(methods["release"]["evidence"], guide)
        self.assertNotIn(methods["unreal_scene"]["evidence"], guide)

    def test_continuation_does_not_repeat_task_as_advice_or_drop_other_domains(self):
        methods = operations.options(roster.ROSTER.keys())
        guide = operations.guide(methods, goal="Сопоставь слои Figma", remaining="Private_fixture. Карта UE5")
        self.assertIn(methods["unreal_map"]["evidence"], guide)
        self.assertIn(methods["figma_layout"]["evidence"], guide)
        self.assertNotIn("Private_fixture", guide)
        self.assertLessEqual(guide.count("Операции — "), 4)
        self.assertNotIn("Операции — ", operations.guide(methods, goal="12345"))

    def test_disabled_skills_never_loaded_or_offered_and_preferences_stay_local(self):
        blocked = roster.WORK_TYPES["figma_tokens"].skill
        step = dict(work_type="calculation", task="Вычислить сумму",
                    criterion="Результат включает формулу", depends_on=[])
        with self.assertRaises(ValueError):
            operations.options(set(roster.ROSTER), disabled_skills=blocked)
        with patch.object(semantics, "_skill", wraps=semantics._skill) as lookup, \
             patch.object(planning, "_dialog", return_value={"steps": [step]}) as dialog:
            planning.semantic_plan("Текст_цели Figma", "mock", set(roster.ROSTER),
                                   preferences={"calculation": "architect"}, disabled_skills=[blocked])
        self.assertNotIn(blocked, {call.args[0] for call in lookup.call_args_list})
        _, prompt, data, schema, _ = dialog.call_args.args
        choices = schema["properties"]["steps"]["items"]["properties"]["work_type"]["enum"]
        self.assertIn("calculation", choices)
        self.assertNotIn("figma_tokens", choices)
        self.assertNotIn("figma_tokens", prompt)
        self.assertNotIn("Текст_цели", prompt)
        self.assertNotIn("architect →", prompt)
        self.assertEqual(data, {"goal": "Текст_цели Figma"})

    def test_excerpt_uses_relevant_complete_lines_and_never_uses_code_or_metadata(self):
        intro = "Введение в подробную справку. " * 20
        selected = "Сначала проверь единицы измерения."
        source = "\n".join((intro, "триггер: измерения", "https://example.org/измерения", selected,
                            "~~~", "измерения единицы измерения"))
        self.assertEqual(semantics._excerpt(source, "Единицы измерения, личные данные"), selected)
        self.assertEqual(semantics._excerpt(source, "qwerty"), intro.strip())
        self.assertLessEqual(len(semantics._excerpt(source, "Единицы")), 620)

    def test_graph_binds_full_hash_without_building_optional_prompt(self):
        step = dict(seq=1, role="office", reviewer=roster.profile("office", "document").reviewer,
                    task="Составь текст", work_type="document", kind="answer", criterion="Готов текст")
        with patch.object(semantics, "_excerpt", side_effect=AssertionError):
            nodes = ontology.build_plan("project", 1, [step])["nodes"]
        skill, _, _ = semantics.binding("office", roster.WORK_TYPES["document"].skill,
                                         step["reviewer"], "document")
        self.assertEqual(nodes["skill:" + skill["id"]]["sha256"], skill["sha256"])

    def test_search_rank_only_reads_trials_for_current_hosts_across_batches(self):
        db = sqlite3.connect(":memory:")
        self.addCleanup(db.close)
        db.executescript("CREATE TABLE meta(k TEXT PRIMARY KEY, v TEXT); INSERT INTO meta VALUES('owner','101');")
        rooms.install(db)
        techniques.install(db)
        turn = techniques.Learning(db, dict(owner=101, chat=101, topic=0))
        for n in range(2):
            turn.proof("search", f"оптика серия{n}", f"https://z.example.org/page/{n}",
                       hashlib.sha256(str(n).encode()).hexdigest(), f"Верифицированный пример {n}")
        turn.commit()
        trace = []
        db.set_trace_callback(trace.append)
        rows = [dict(url=f"https://a{i}.example.org/") for i in range(70)] + [dict(url="https://z.example.org/")]
        self.assertEqual(turn.rank("search", "оптика", rows), rows[-1:] + rows[:-1])
        queries = [q for q in trace if "JOIN roy_trials" in q]
        self.assertEqual(len(queries), 2)
        self.assertTrue(all("m.host IN" in q for q in queries))
        self.assertNotIn("z.example.org", queries[0])
        self.assertIn("z.example.org", queries[1])
