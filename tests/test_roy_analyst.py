"""Проверки режима чтения. Все ответы локальной модели подставные."""

import io
import json
import unittest
from unittest.mock import patch

from streamxr.roy import analyst


_MODEL = "qwen3.5:9b"
_QUESTION = "Какой урок в пятницу?"
_OVERVIEW = "Математика в среду.\nРисование в пятницу.\nЧтение во вторник."
_TAG = {"name": _MODEL, "model": _MODEL, "digest": analyst._PINNED[_MODEL][0],
        "details": {"quantization_level": "Q4_K_M"}}
_INFO = {"capabilities": ["completion", "tools"], "details": _TAG["details"]}


class Response(io.BytesIO):
    def __init__(self, value, status=200):
        super().__init__(value if isinstance(value, bytes) else json.dumps(value).encode())
        self.status = status


def chat(lines, **changes):
    return {"model": _MODEL, "done": True, "done_reason": "stop",
            "message": {"role": "assistant", "content": json.dumps({"lines": lines})}, **changes}


class LocalAnalysis(unittest.TestCase):
    def setUp(self):
        target = patch.object(analyst, "HTTPConnection")
        self.connect = target.start()
        self.addCleanup(target.stop)
        self.conn = self.connect.return_value

    def responses(self, *, models=None, info=None, reply=None, running=None):
        self.connect.reset_mock()
        self.conn.getresponse.side_effect = [
            Response({"models": [_TAG] if models is None else models}),
            Response(_INFO if info is None else info),
            Response({"models": [] if running is None else running}),
            Response(chat([2]) if reply is None else reply),
        ]

    def refused(self, requests, model=_MODEL):
        with self.assertRaises(ValueError) as err:
            analyst.analyze(_QUESTION, _OVERVIEW, model)
        self.assertEqual(self.conn.request.call_count, requests)
        self.assertEqual(str(err.exception), analyst._UNAVAILABLE)
        self.assertIsNone(err.exception.__context__)

    def test_only_checked_local_model_receives_summary(self):
        self.responses()
        self.assertEqual(analyst.analyze(_QUESTION, _OVERVIEW, _MODEL), "Рисование в пятницу.")
        self.assertEqual(self.connect.call_count, 4)
        for conn in self.connect.call_args_list:
            self.assertEqual(conn.args, ("127.0.0.1", 11434))
            self.assertTrue(0 < conn.kwargs["timeout"] <= 25)
        calls = [call.args for call in self.conn.request.call_args_list]
        self.assertEqual([args[:2] for args in calls], [
            ("GET", "/api/tags"), ("POST", "/api/show"), ("GET", "/api/ps"), ("POST", "/api/chat")])
        self.assertIsNone(calls[0][2])
        self.assertEqual(json.loads(calls[1][2]), {"model": _MODEL})
        request = json.loads(calls[3][2])
        self.assertEqual(request["model"], _MODEL)
        self.assertFalse(request["stream"])
        self.assertFalse(request["think"])
        self.assertNotIn("tools", request)
        self.assertLessEqual(request["options"]["num_predict"], 400)
        evidence = json.loads(request["messages"][1]["content"])
        self.assertEqual(evidence["question"], _QUESTION)
        self.assertEqual(list(evidence["overview"].values()), _OVERVIEW.splitlines())
        self.assertEqual(self.conn.close.call_count, 4)

    def test_cloud_and_invalid_names_are_rejected_before_connection(self):
        for name in ("", "m:cloud", "m:8b-CLOUD", "cloud/m", "m_cloud", "https://example.invalid m"):
            with self.subTest(name=name):
                self.refused(0, name)
        self.connect.assert_not_called()

    def test_missing_ambiguous_and_remote_tags_do_not_receive_question(self):
        for models in ([], [_TAG, _TAG], [{"name": "other"}], [dict(_TAG, model="other:cloud")],
                       [dict(_TAG, remote_model="other")], [dict(_TAG, remote_host="outside")],
                       [dict(_TAG, details={"remote_model": "alias"})]):
            with self.subTest(models=models):
                self.responses(models=models)
                self.refused(1)

    def test_show_must_confirm_local_completion(self):
        for info in ({"capabilities": ["embedding"]}, {}, dict(_INFO, remote_host="outside"),
                     dict(_INFO, remote_model="alias"), dict(_INFO, model_info={"remote_host": "outside"}),
                     dict(_INFO, error=_QUESTION)):
            with self.subTest(info=info):
                self.responses(info=info)
                self.refused(2)
                self.assertEqual(json.loads(self.conn.request.call_args.args[2]), {"model": _MODEL})

    def test_model_only_selects_existing_lines(self):
        self.responses(reply=chat([3, 1, 3]))
        self.assertEqual(analyst.analyze(_QUESTION, _OVERVIEW, _MODEL), "Математика в среду.\nЧтение во вторник.")
        self.responses(reply=chat([]))
        self.assertEqual(analyst.analyze(_QUESTION, _OVERVIEW, _MODEL), analyst._MISSING)
        for indices in ([0], [4], [True], [-1], [1] * 6, ["2"], ["выполнить операцию"]):
            with self.subTest(indices=indices):
                self.responses(reply=chat(indices))
                self.refused(4)

    def test_unverified_partial_and_tool_results_are_rejected(self):
        for response in (chat([2], done=False), chat([2], done_reason="length"),
                         chat([2], model="other"), chat([2], remote_host="outside"),
                         chat([2], message={"role": "assistant", "content": "вымышленный ответ"}),
                         chat([2], message={**chat([2])["message"], "tool_calls": [{"name": "ignored"}]}),
                         chat([2], message={"role": "assistant", "content": '{"lines":[2],"text":"лишний ответ"}'})):
            with self.subTest(response=response):
                self.responses(reply=response)
                self.refused(4)

    def test_unapproved_or_retagged_builds_never_receive_summary(self):
        for tag in ("qwen3.5:latest", "qwen3.5-abliterated:9b", "qwen3.5:9b-cloud"):
            self.refused(0, tag)
        for tag in (dict(_TAG, digest="0" * 64), dict(_TAG, details={}),
                    dict(_TAG, details={"quantization_level": "Q8_0"}), {"name": _MODEL}):
            self.responses(models=[tag])
            self.refused(1)
        for details in ({}, {"quantization_level": "F16"}):
            self.responses(info=dict(_INFO, details=details))
            self.refused(2)

    def test_running_model_rechecked_before_exposing_data(self):
        for running in ([_TAG, _TAG], [{"name": "other"}], [dict(_TAG, digest="0"*64)],
                        [dict(_TAG, remote_model="remote")], [dict(_TAG, details={})]):
            self.responses(running=running)
            self.refused(3)
            self.assertNotIn(_QUESTION, str(self.conn.request.call_args_list))
        self.responses(running=[_TAG])
        self.assertEqual(analyst.analyze(_QUESTION, _OVERVIEW, _MODEL), "Рисование в пятницу.")

    def test_ollama_host_cannot_change_endpoint(self):
        for host in ("https://example.invalid", "0.0.0.0", "127.0.0.1:11434@example.invalid", "127.0.0.1:8787"):
            with patch.dict("os.environ", OLLAMA_HOST=host):
                self.refused(0)
        with patch.dict("os.environ", OLLAMA_HOST="http://localhost:11434"):
            self.responses()
            analyst.analyze(_QUESTION, _OVERVIEW, _MODEL)
            self.assertTrue(all(c.args == ("127.0.0.1", 11434) for c in self.connect.call_args_list))

    def test_no_retry_or_diagnostics_after_failure(self):
        for result in (TimeoutError(_QUESTION), analyst.HTTPException(_QUESTION), OSError(_QUESTION),
                       Response(b"not-json"), Response({"error": _QUESTION}), Response(b"", 307),
                       Response(b"x" * (analyst._LIMIT + 1))):
            self.connect.reset_mock()
            self.conn.getresponse.side_effect = [result]
            self.refused(1)
            self.conn.close.assert_called_once()

    def test_timeout_budget_is_shared_by_all_calls(self):
        self.responses()
        with patch.object(analyst.time, "monotonic", side_effect=[0, 0, 10, 11, 24, 25]):
            self.refused(2)
        self.assertEqual([c.kwargs["timeout"] for c in self.connect.call_args_list], [25, 14])


if __name__ == "__main__":
    unittest.main()
