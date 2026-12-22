"""Проверяющий получает только заглушку методов чтения Core."""
import json
import unittest
from unittest.mock import Mock, call

from streamxr.roy.core import CoreError
from streamxr.roy.readback import observe


STATUS = "sx_desktop · проект Учебный · готов · версия 1.0 · Локальная · модель fixture"
LIST = "list_tasks · открытые задачи, до восьми\n"
ROWS = "B2 · открыта · Проверить ссылку B8\nB4 · в работе · Подготовить обзор"


class ReadbackTests(unittest.TestCase):
    def setUp(self):
        self.core = Mock(spec_set=["status", "backlog"])
        self.core.status.return_value = dict(project="Учебный", ready=True, actions=True,
                                             provider="Локальная", version="1.0", model="fixture")
        self.core.backlog.return_value = ROWS
        self.step = dict(job="a"*32, kind="action", work_type="backlog", task="Проверь бэклог",
                         evidence=LIST+ROWS, answer="Открыты B2 и B4.")
        self.status = dict(self.step, work_type="project_status", task="Проверь статус проекта",
                           evidence=STATUS, answer="Проект готов.")

    def test_observation_is_separate_and_has_no_raw_content(self):
        a = observe(self.core, "demo", self.step)
        b = observe(self.core, "demo", self.step)
        self.assertEqual(self.core.method_calls, [call.backlog("demo"),call.backlog("demo")])
        self.assertEqual((a["value"],a["unit"],a["source"],a["quality"]), (2,"1","list_tasks","verified"))
        self.assertIsInstance(a["time"], int)
        self.assertRegex(a["hash"], "^[a-f0-9]{64}$")
        self.assertEqual(a["revision"], b["revision"])
        self.assertNotEqual(a["id"], b["id"])
        self.assertNotEqual(a["hash"], b["hash"])
        for text in ("demo", "B2", "Проверить", "Открыты", self.step["job"]):
            self.assertNotIn(text, json.dumps(a, ensure_ascii=False))

    def test_same_receipt_different_state_is_not_verified(self):
        self.assertEqual(observe(self.core,"demo",self.status)["source"], "sx_desktop")
        for field, value in (("ready", False), ("actions", 1), ("version", "2.0"), ("model", "other"),
                             ("project", "Другой"), ("provider", ""), ("projectId", "other")):
            before = self.core.status.return_value
            self.core.status.return_value = dict(before, **{field:value})
            self.assertIsNone(observe(self.core,"demo",self.status),field)
            self.core.status.return_value = before
        self.core.backlog.return_value = ROWS.replace("открыта", "заблокирована")
        self.assertIsNone(observe(self.core,"demo",self.step))

    def test_spurious_id_including_one_from_title_does_not_pass(self):
        for answer in ("B8", "B2 и B8", "B4 и #123", "B2 и F-42", "B2 и В4", "Готово", "B2 и B40"):
            self.assertIsNone(observe(self.core, "demo", dict(self.step, answer=answer)),answer)

    def test_quoted_task_limit_is_not_a_count(self):
        from unittest.mock import patch
        from streamxr.roy import planning
        single = "B7 · открыта · Проверка карточки"
        step = dict(kind="action",task="Проверь бэклог",criterion="Есть ID и статус")
        def run(quote):
            with patch.object(planning, "_dialog",return_value={
                    "reason":"Ответ совпадает с источником.", "quote":quote, "source":"evidence","verdict":"pass"
                    }) as ask:
                result=planning.review("Покажи список",step,"Открыта B7",LIST+single,"fixture:1b")
                data, schema=ask.call_args.args[2:4]
                self.assertEqual(data["visible_tasks"],1)
                self.assertNotIn("до восьми",data["evidence"])
                self.assertEqual(schema["properties"]["quote"]["enum"],["",single])
                return result["verdict"]
        self.assertEqual(run(single),"pass")
        self.assertEqual(run("B9"),"blocked")
        self.assertEqual(run("в текущем срезе"),"blocked")

    def test_snapshot_is_not_interpreted_as_unbounded_total(self):
        for listing, answer in (("Открытых задач нет.", "Открытых задач нет."),
                                ("11 · открыта · Вопрос", "Задача №11")):
            self.core.backlog.return_value = listing
            step = dict(self.step, evidence=[LIST+listing], answer=answer)
            self.assertEqual(observe(self.core,"demo",step)["value"], int("11" in listing))
            self.assertIsNone(observe(self.core,"demo",dict(step,answer=answer+" №12")))
        for invalid in ("B2", ROWS+"\n"+ROWS, "\n".join(f"B{i} · открыта · Тест" for i in range(9))):
            self.core.backlog.return_value = invalid
            self.assertIsNone(observe(self.core,"demo",dict(self.step,evidence=LIST+invalid)))

    def test_dual_read_requires_both_observations(self):
        step = dict(self.step, task="Проверь статус проекта и бэклог", evidence=[STATUS, LIST+ROWS])
        self.assertEqual(observe(self.core,"demo",step)["source"], "sx_desktop+list_tasks")
        self.assertIsNone(observe(self.core,"demo",dict(step,evidence=LIST+ROWS)))
        self.core.status.side_effect = CoreError("Нет доступа")
        self.assertIsNone(observe(self.core,"demo",step))

    def test_no_disk_no_action_no_confirmation_from_report(self):
        for change in (dict(task="Обнови бэклог"),dict(task="Проверь файл"),dict(work_type="unreal_scene"),
                       dict(work_type="blender_model"),dict(work_type="figma_tokens"),dict(project="other"),
                       dict(job=""),dict(kind="answer"),dict(evidence="")):
            self.assertIsNone(observe(self.core,"demo",dict(self.step, **change)))
        self.assertIsNone(observe(self.core, "../other", self.step))
        self.assertFalse(self.core.method_calls)
