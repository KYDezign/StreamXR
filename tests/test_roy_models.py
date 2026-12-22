"""Проверки локального маршрута и квитанций. Сеть и видеокарта не нужны."""
import os
import threading
import unittest
from unittest.mock import Mock, patch

from streamxr.roy import models, planning, roster, semantics

BASE, CODE = models._BASE, models.CODER
GIB = 1024**3


class ModelTests(unittest.TestCase):
    def setUp(self):
        models.enable()
        self.addCleanup(models.disable)
        self.tags = {k: {"name": k, "size": size * GIB, "digest": models.analyst._PINNED[k][0],
                         "details": {"quantization_level": "Q4_K_M"}} for k, size in [(BASE, 6), (CODE, 9)]}
        # Юнит-тесты не должны занимать реальный мьютекс открытого СТРИМа.
        self.desktop = self.enterContext(patch.object(models, "_desktop_lock"))
        self.running = {}
        self.free = self.enterContext(patch.object(models, "_free", return_value=(14000, 13000)))
        self.enterContext(patch.object(models, "_inventory",
            side_effect=lambda path: self.tags if path == "/api/tags" else self.running.copy()))
        self.api = self.enterContext(patch.object(models.analyst, "_request", side_effect=self.unload))

    def unload(self, path, body, deadline):
        self.assertEqual(path, "/api/generate")
        self.assertEqual(body["keep_alive"], 0)
        del self.running[body["model"]]
        return {}

    def resident(self, name=BASE):
        self.running[name] = dict(self.tags[name], size_vram=6*GIB, expires_at="later")

    def warm(self):
        with models.session(BASE) as name:
            self.assertEqual(name, BASE)
            self.resident()

    def test_select_release_then_return(self):
        self.warm()
        with models.session(BASE, code=True) as name:
            self.assertEqual(name, CODE)
            self.assertEqual(models.lifetime(), {"keep_alive": 0})
            self.assertFalse(self.running)
            with models.session(name) as nested:
                self.assertEqual(nested, name)
        self.api.assert_called_once()
        with models.session(BASE) as name:
            self.assertEqual(name, BASE)

    def test_cannot_evict_external_models_or_change_their_ttl(self):
        self.resident(CODE)
        with models.session(BASE, code=True) as name:
            self.assertEqual(name, CODE)
            self.assertEqual(models.lifetime(), {})
        with self.assertRaises(ValueError), models.session(BASE):
            self.fail()
        self.api.assert_not_called()

    def test_another_client_renewed_model(self):
        self.warm()
        self.running[BASE]["expires_at"] = "external"
        with models.session(BASE, code=True) as name:
            self.assertEqual(name, BASE)
            self.assertEqual(models.lifetime(), {})
        self.api.assert_not_called()

    def test_memory_pressure_keeps_warm_model(self):
        self.warm()
        for gpu in (None, 2300):
            self.free.return_value = (gpu, 15000)
            with models.session(BASE, code=True) as name:
                self.assertEqual(name, BASE)
        self.api.assert_not_called()

    def test_no_cloud_no_unverified_download_no_memory_no_request(self):
        self.tags[CODE]["remote_host"] = "remote"
        with models.session(BASE, code=True) as name:
            self.assertEqual(name, BASE)
        self.free.return_value = (1000, 1000)
        for tag in [BASE, "missing:7b", "some:cloud"]:
            with self.assertRaises(ValueError), models.session(tag):
                self.fail()
        self.api.assert_not_called()

    def test_serializes_chats_and_goals(self):
        results = []
        def another_client():
            try:
                with models.session(BASE, wait=0.02):
                    results.append("ran")
            except ValueError:
                results.append("busy")
        with models.session(BASE):
            thread = threading.Thread(target=another_client)
            thread.start()
            thread.join(2)
        self.assertEqual(results, ["busy"])

    def test_active_digest_and_single_resident_slot(self):
        self.resident()
        self.running[BASE]["digest"] = "0"*64
        with self.assertRaises(ValueError), models.session(BASE):
            self.fail()
        self.resident()
        self.resident(CODE)
        with self.assertRaises(ValueError), models.session(BASE, code=True):
            self.fail()
        self.api.assert_not_called()

    def test_service_requires_pinned_build_before_selection(self):
        self.tags["other"] = dict(self.tags[BASE], name="other")
        self.tags[CODE]["digest"] = "f"*64
        for tag in ("other", "qwen3.5:9b-cloud", CODE):
            with self.assertRaises(ValueError), models.session(tag):
                self.fail()
        self.desktop.reset_mock()
        with models.session(BASE, code=True) as selected:
            self.assertEqual(selected, BASE)
            with models.session(BASE):
                self.desktop.assert_called_once()
        self.api.assert_not_called()

    def test_code_vs_regular(self):
        self.assertTrue(models.wants_code("", "Напиши функцию на Python"))
        self.assertTrue(models.wants_code("rust-tauri",""))
        self.assertFalse(models.wants_code("", "Расскажи о полёте вокруг Земли"))
        self.assertEqual(planning.plan("Только текст. Напиши функцию delta",BASE,{"coder":"Разработка","office":"Документы"})[0]["role"], "coder")


@unittest.skipUnless(os.name == "nt", "Win32")
class DesktopMutexTests(unittest.TestCase):
    def setUp(self):
        self.kernel = Mock()
        self.enterContext(patch.object(models.ctypes, "WinDLL", return_value=self.kernel))
        self.kernel.CreateMutexW.return_value = 41

    def test_timeout_never_releases_someone_elses_lock(self):
        self.kernel.WaitForSingleObject.return_value = 258
        with self.assertRaises(ValueError), models._desktop_lock(0.25):
            self.fail()
        self.kernel.CreateMutexW.assert_called_once_with(None, False, r"Local\StreamXR.Roy.Inference.v1")
        self.kernel.WaitForSingleObject.assert_called_once_with(41, 250)
        self.kernel.ReleaseMutex.assert_not_called()
        self.kernel.CloseHandle.assert_called_once_with(41)

    def test_abandoned_lock_invalidates_ownership_and_releases_on_failure(self):
        self.kernel.WaitForSingleObject.return_value = 0x80
        with patch.object(models, "_owned", (BASE, "old", "old")):
            with self.assertRaises(RuntimeError), models._desktop_lock(1):
                self.assertIsNone(models._owned)
                raise RuntimeError("interrupted")
        self.kernel.ReleaseMutex.assert_called_once_with(41)
        self.kernel.CloseHandle.assert_called_once_with(41)


class ContractTests(unittest.TestCase):
    def test_tools_bound_to_roles_and_optional_skills(self):
        for role in roster.ROSTER:
            entry, brief = semantics.contract(role, "private_input")
            self.assertNotEqual(entry["reviewer"],entry["agent"])
            self.assertNotIn("private_input",str(entry)+brief)
            self.assertTrue(0 < len(brief) <= 620)
            self.assertTrue(entry["readTools"])
            self.assertEqual(len(entry["skill"]["sha256"]),64)
        plain, brief = semantics.contract("coder", "Только текст", include_skill=False)
        self.assertNotIn("skill", plain)
        self.assertFalse(brief)
        self.assertEqual(semantics.contract("unreal","Удалить карту")[0]["skill"]["id"],"ue-map-backup")

    def test_rejects_mutation_and_unknown_roles(self):
        commands, files = semantics._registries()
        with patch.object(semantics, "_registries", return_value=({**commands, "sx_read":{"write":True}},files)):
            with self.assertRaises(ValueError):
                semantics.contract("architect", "")
        with self.assertRaises(ValueError):
            semantics.contract("../guest","")

    def test_example_must_use_the_given_arguments_and_show_the_sign(self):
        goal = ("Напиши функцию gap на Python, которая принимает a и b и возвращает a минус b. "
                "Покажи результат для 2 и 3. Приведи пример вызова.")
        self.assertTrue(planning._example(goal,"gap(2, 0) # gap(2,3) = -1"))
        self.assertTrue(planning._example(goal,"gap(2, 3) # 1"))
        self.assertFalse(planning._example(goal,"print(gap(2, 3)) # −1"))
        self.assertFalse(planning._example(goal.replace("минус","плюс"),"gap(2, 3) # 5"))
        self.assertFalse(planning._example("Покажи пример вызова", "abc(2, 0)"))

    def test_plan_variable_is_not_a_request_for_an_action_plan(self):
        step = dict(kind="answer", task="Подготовь текст", criterion="Дан пример")
        reply = dict(source="answer", reason="Пример верен", quote="fact - plan", verdict="pass")
        with patch.object(planning, "_dialog", return_value=reply) as chat:
            goal = "Только текст. Напиши функцию delta(fact, plan) на Python"
            result = planning.review(goal, step, "return fact - plan", "", BASE)
            self.assertEqual(result["verdict"], "pass")
            self.assertNotIn("Редактируешь план",chat.call_args.args[1])
            reply["reason"] = "Решение неверно."
            self.assertEqual(planning.review(goal,step,"return fact - plan","",BASE)["verdict"],"retry")

    def test_text_outside_workspace_does_not_authorize_execution(self):
        from streamxr.roy import core
        st = dict(project="one", projectId="p", projects={"p":"one"}, actions=True, view="local-routing",
                  model=BASE, providerId="ollama", provider="local", version="1", ready=True)
        client = core.Core()
        with patch.object(core,"_snapshot",return_value=st), patch.object(core,"_call") as call:
            status = client.status("p")
            self.assertTrue(planning.goal_status(status,"Только текст. Дай план")["ready"])
            self.assertFalse(planning.goal_status(status,"Запусти проверку")["ready"])
            with self.assertRaises(core.CoreError):
                client.submit("p","Только текст. Запусти проверку")
            call.assert_not_called()
            for variant in ({"providerId":"cloud"}, {"ready":False}):
                with patch.object(core,"_snapshot",return_value={**st,**variant}):
                    self.assertFalse(planning.goal_status(client.status("p"),"Только текст")["ready"])
            with self.assertRaises(core.CoreError):
                client.status("other")

    def test_text_plan_and_real_work_have_distinct_acceptance(self):
        answer = "Проверить сборку"
        step = dict(kind="answer",task="Подготовь план",criterion="Даны шаги")
        with patch.object(planning,"_dialog",return_value=dict(source="answer",reason="Есть план",quote=answer,verdict="pass")) as chat:
            self.assertEqual(planning.review("Только текст. Нужен план",step,answer,"",BASE)["verdict"],"pass")
            self.assertEqual(set(chat.call_args.args[2]),{"goal","answer"})
            self.assertEqual(planning.review("Выполни план",dict(step,kind="action"),answer,"",BASE)["verdict"],"blocked")
            chat.assert_called_once()
