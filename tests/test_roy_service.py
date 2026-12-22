"""Изолированные проверки фонового приёмника. Реальные Telegram и хранилище не используются."""
import io
import json
import os
from pathlib import Path
import secrets
import subprocess
import sys
import threading
import time
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from streamxr.roy import service, window


NAME = "ExampleRoyBot"
RIGHTS = {"demo": "read"}
INSTANCE = "c" * 32


class ServiceTests(unittest.TestCase):
    def test_worker_stops_before_receiver_finishes_poll_or_on_local_error(self):
        from streamxr.roy.control import _WorkerStop
        for native in (False, True):
            signal=threading.Event()
            end=_WorkerStop(signal)
            self.assertFalse(end.is_set())
            self.assertFalse(end.wait(0))
            started=threading.Event()
            result=[]
            def run():
                started.set()
                result.append(end.wait(15))
            thread=threading.Thread(target=run, daemon=True)
            thread.start()
            self.assertTrue(started.wait(1))
            (signal if native else end).set()
            self.assertTrue(end.is_set())
            self.assertTrue(end.wait(0))
            thread.join(2)
            self.assertEqual(result,[True])
            self.assertEqual(signal.is_set(),native)

    def test_config_uses_only_stdin(self):
        value = "fixture-" + "x" * 29
        sent = []
        proc = Mock()
        proc.stdin = Mock()
        proc.stdin.__enter__ = Mock(return_value=proc.stdin)
        proc.stdin.__exit__ = Mock(return_value=False)
        proc.stdin.write.side_effect = sent.append
        with patch.object(service, "snapshot", side_effect=[None, {"instance": INSTANCE}]), \
                patch.object(service.secrets, "token_hex", return_value=INSTANCE), \
                patch.object(service.subprocess, "Popen", return_value=proc) as spawn, \
                patch.object(service.subprocess, "CREATE_NO_WINDOW", 0x08000000, create=True), \
                patch.object(Path, "is_file", return_value=True), \
                patch.object(service, "os", SimpleNamespace(name="nt")):
            self.assertEqual(service.start(value, NAME, RIGHTS), INSTANCE)
        self.assertEqual(len(sent), 1)
        self.assertTrue(json.loads(sent[0])["token"] == value)
        self.assertNotIn(value, str(spawn.call_args))
        args, kwargs = spawn.call_args
        self.assertEqual(args[0][1:], ["-B", "-m", "streamxr.roy.service"])
        self.assertEqual(kwargs["creationflags"], 0x08000000)
        self.assertEqual(kwargs["stdout"], subprocess.DEVNULL)
        self.assertEqual(kwargs["stderr"], subprocess.DEVNULL)

    def test_saved_setup_omits_token_and_rejects_second_launch(self):
        with patch.object(service.control, "read_setup", return_value=([], RIGHTS, True, NAME)), \
                patch.object(service, "snapshot", side_effect=[None, {"instance": INSTANCE}, {"instance": INSTANCE}]), \
                patch.object(service.secrets, "token_hex", return_value=INSTANCE), \
                patch.object(service, "_spawn") as spawn:
            self.assertEqual(service.start_saved(), INSTANCE)
            with self.assertRaises(OSError):
                service.start_saved()
        spawn.assert_called_once()
        data = json.loads(spawn.call_args.args[0])
        self.assertNotIn("token", data)
        self.assertEqual(data["rights"], RIGHTS)
        self.assertEqual(data["username"], NAME)

    def test_closing_the_window_does_not_signal_the_receiver(self):
        gui = Mock()
        window._Window.close(gui)
        gui.stop.set.assert_not_called()
        gui.root.destroy.assert_called_once()

    def test_stop_immediately_signals_only_its_instance_even_during_startup(self):
        for early in (True, False):
            with patch.object(service, "request_stop") as request:
                stop = window._Stop()
                if early:
                    stop.set()
                request.assert_not_called()
                stop.bind(INSTANCE)
                if not early:
                    stop.set()
                request.assert_called_once_with(INSTANCE)

    def test_stop_targets_only_monitored_instance(self):
        stop = threading.Event()
        stop.set()
        states = [{"instance": INSTANCE}, {"instance": "f" * 32}]
        with patch.object(service, "snapshot", side_effect=states), \
                patch.object(service, "request_stop", return_value=True) as request, \
                patch.object(service.time, "sleep"):
            service.monitor(INSTANCE, stop, Mock())
        request.assert_called_once_with(INSTANCE)

    def test_stale_or_incomplete_state_is_rejected(self):
        buf = bytearray(service._SIZE)
        service._publish(buf, {"instance": INSTANCE, "kind": "linked"})
        with patch.object(service, "_signal", return_value=False):
            self.assertIsNone(service._read(buf))
        buf[10] ^= 1
        with patch.object(service, "_signal", return_value=True):
            self.assertIsNone(service._read(buf))

    def test_reopening_window_recognizes_receiver_even_without_projects(self):
        gui = Mock()
        gui.stop = None
        gui.discovery = 0
        gui.events = window.queue.Queue()
        with patch.object(service, "snapshot", return_value={"instance": INSTANCE, "username": NAME}), \
                patch.object(window, "_observe") as observe:
            window._Window.poll(gui)
        self.assertEqual(gui.name, NAME)
        observe.assert_called_once_with(gui.events, gui.stop, INSTANCE)

    @unittest.skipUnless(os.name == "nt", "Именованные события Windows")
    def test_hidden_worker_receives_stdin_exposes_binding_and_stops_in_isolation(self):
        # Свой случайный набор объектов Windows и подмена supervise до старта дочернего процесса.
        namespace = "Local\\StreamXR.Roy.Test." + secrets.token_hex(16)
        fixture = """
from streamxr.roy import service
import sys
service._name = lambda: sys.argv[1]
def fake(token, name, rights, stop, emit):
    assert not token and name == 'ExampleRoyBot' and rights == {'demo': 'read'}
    emit('online', '@'+name)
    emit('link', 'tg://resolve?domain='+name+'&start=fixture')
    if not stop.wait(10):
        raise RuntimeError()
service.control.supervise = fake
sys.exit(service.main())
"""
        payload = json.dumps({"instance": INSTANCE, "username": NAME, "rights": RIGHTS}).encode()
        with patch.object(service, "_name", return_value=namespace):
            pythonw = Path(sys.executable).with_name("pythonw.exe")
            with subprocess.Popen([str(pythonw), "-B", "-c", fixture, namespace], cwd=service._ROOT,
                                  stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                  creationflags=subprocess.CREATE_NO_WINDOW) as child:
                try:
                    with child.stdin as stream:
                        stream.write(payload)
                    deadline = time.monotonic() + 6
                    while time.monotonic() < deadline and child.poll() is None:
                        state = service.snapshot()
                        if state and state.get("link"):
                            break
                        time.sleep(0.05)
                    self.assertIsNone(child.poll())
                    self.assertTrue(window._safe_link(service.snapshot()["link"], NAME))
                    self.assertFalse(service.request_stop("f" * 32))
                    with self.assertRaises(OSError):
                        with service._event(namespace + ".Receiver"):
                            self.fail("Получена повторная блокировка")
                finally:
                    service.request_stop(INSTANCE)
                self.assertEqual(child.wait(timeout=4), 0)
            self.assertIsNone(service.snapshot())

    def test_bad_input_and_unexpected_failure_do_not_print_diagnostics(self):
        for raw in [b"{}", b"?" * (service._LIMIT + 1), b"malformed"]:
            with patch.object(service.sys, "stdin", Mock(buffer=io.BytesIO(raw))), \
                    patch.object(service.sys, "stdout", io.StringIO()) as stdout, \
                    patch.object(service.sys, "stderr", io.StringIO()) as stderr:
                self.assertNotEqual(service.main(), 0)
                self.assertFalse(stdout.getvalue() or stderr.getvalue())


if __name__ == "__main__":
    unittest.main()
