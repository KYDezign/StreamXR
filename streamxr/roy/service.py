"""Фоновый приёмник Роя. Настройки передаются однократно через stdin."""
from contextlib import contextmanager, closing
import ctypes
from ctypes import wintypes
import hashlib
import json
import mmap
import os
from pathlib import Path
import re
import secrets
import struct
import subprocess
import sys
import time
import zlib

from . import control


_SIZE = 8192
_LIMIT = 128 * 1024
_ROOT = Path(__file__).resolve().parents[2]
_ID = re.compile(r"[0-9a-f]{32}")
_FAILURE = "Не удалось запустить фоновый процесс Роя."


def _name():
    # Пространство текущего сеанса Windows, отдельное для каждого профиля.
    identity = os.path.normcase(str(control.home().resolve())).encode("utf-8")
    return "Local\\StreamXR.Roy.v1." + hashlib.sha256(identity).hexdigest()[:32]


def _kernel():
    if os.name != "nt":
        raise OSError("Фоновый приёмник поддерживается в Windows.")
    api = ctypes.WinDLL("kernel32", use_last_error=True)
    for name, result, arguments in (
        ("CreateEventW", wintypes.HANDLE, [ctypes.c_void_p, wintypes.BOOL, wintypes.BOOL, wintypes.LPCWSTR]),
        ("OpenEventW", wintypes.HANDLE, [wintypes.DWORD, wintypes.BOOL, wintypes.LPCWSTR]),
        ("SetEvent", wintypes.BOOL, [wintypes.HANDLE]),
        ("WaitForSingleObject", wintypes.DWORD, [wintypes.HANDLE, wintypes.DWORD]),
        ("CloseHandle", wintypes.BOOL, [wintypes.HANDLE]),
    ):
        func = getattr(api, name)
        func.argtypes, func.restype = arguments, result
    return api


class _Signal:
    def __init__(self, api, handle):
        self.api = api
        self.handle = handle

    def wait(self, timeout=None):
        delay = 0xffffffff if timeout is None else min(0xfffffffe, max(0, int(timeout * 1000)))
        result = self.api.WaitForSingleObject(self.handle, delay)
        if result not in (0, 258):
            raise OSError("Сигнал недоступен.")
        return result == 0

    def is_set(self):
        return self.wait(0)


@contextmanager
def _event(name):
    api = _kernel()
    ctypes.set_last_error(0)
    handle = api.CreateEventW(None, True, False, name)
    existing = ctypes.get_last_error() == 183
    if not handle:
        raise OSError(_FAILURE)
    try:
        if existing:
            raise OSError("Рой уже работает.")
        yield _Signal(api, handle)
    finally:
        api.CloseHandle(handle)


def _signal(instance, *, stop=False):
    if not isinstance(instance, str) or not _ID.fullmatch(instance):
        return False
    api = _kernel()
    name = _name() + ".Stop." + instance
    # Требуем только право выставить событие или проверить его наличие.
    handle = api.OpenEventW(0x0002 if stop else 0x00100000, False, name)
    if not handle:
        return False
    try:
        return bool(api.SetEvent(handle)) if stop else True
    finally:
        api.CloseHandle(handle)


def _mapping():
    # Именованная память без файла. Последний закрытый дескриптор уничтожает снимок.
    return mmap.mmap(-1, _SIZE, tagname=_name() + ".State")


def _publish(buf, state):
    raw = json.dumps(state, ensure_ascii=False).encode("utf-8")
    data = struct.pack("<II", len(raw), zlib.crc32(raw)) + raw
    if len(data) > _SIZE:
        raise ValueError("Слишком большой ответ приёмника.")
    buf[:] = data.ljust(_SIZE, b"\0")


def _read(buf):
    data = buf[:]
    size, check = struct.unpack_from("<II", data)
    body = data[8:8+size]
    if not size or len(body) != size or zlib.crc32(body) != check:
        return None
    state = json.loads(body)
    if isinstance(state, dict) and _signal(state.get("instance")):
        return state
    return None


def snapshot():
    """Текущее состояние в памяти. Ссылку привязки нельзя журналировать."""
    if os.name != "nt":
        return None
    try:
        with closing(_mapping()) as buf:
            return _read(buf)
    except (OSError, ValueError, RecursionError):
        return None


def request_stop(instance):
    """Сигнал предназначен единственному запуску. PID и завершение процессов не используются."""
    return _signal(instance, stop=True)


def _serve(config):
    instance = config["instance"]
    if not _ID.fullmatch(instance):
        raise ValueError(_FAILURE)
    name = control.checked_name(config["username"])
    root = _name()
    with _event(root + ".Receiver"), _event(root + ".Stop." + instance) as stop, closing(_mapping()) as buf:
        state = {"instance": instance, "username": name, "kind": "status",
                 "value": "Проверяю подключение…", "link": ""}

        def emit(kind, value):
            if kind == "link":
                state["link"] = value
            elif kind in ("linked", "online", "status", "error"):
                state.update(kind=kind, value=value)
                if kind in ("error", "linked"):
                    state["link"] = ""
            _publish(buf, state)

        _publish(buf, state)
        try:
            control.supervise(config.pop("token", ""), name, config["rights"], stop, emit)
            if state["kind"] == "error":
                stop.wait(2)
        finally:
            buf[:] = bytes(_SIZE)


def _spawn(payload):
    pythonw = Path(sys.executable).with_name("pythonw.exe")
    if os.name != "nt" or not pythonw.is_file():
        raise OSError(_FAILURE)
    process = subprocess.Popen(
        [str(pythonw), "-B", "-m", "streamxr.roy.service"],
        cwd=_ROOT, creationflags=subprocess.CREATE_NO_WINDOW,
        stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, close_fds=True,
    )
    with process.stdin as stream:
        stream.write(payload)
    return process


def start(token, username, rights):
    """Запустить отдельный приёмник и вернуть идентификатор именно этого запуска."""
    if snapshot():
        raise OSError("Рой уже работает.")
    instance = secrets.token_hex(16)
    config = {"instance": instance, "username": control.checked_name(username), "rights": rights}
    if token:
        config["token"] = token
    payload = json.dumps(config, ensure_ascii=False).encode("utf-8")
    if len(payload) > _LIMIT:
        raise ValueError(_FAILURE)
    proc = _spawn(payload)
    deadline = time.monotonic() + 12
    while time.monotonic() < deadline:
        status = snapshot()
        if status and status["instance"] == instance:
            return instance
        if proc.poll() is not None:
            break
        time.sleep(0.08)
    raise OSError(_FAILURE)


def start_saved():
    """Запуск без интерфейса с уже сохранённой записью Windows и правами текущего профиля."""
    _, rights, saved, name = control.read_setup()
    if not saved:
        raise OSError("Сохранённый токен Роя отсутствует.")
    return start("", name, rights)


def on_login(*,wait=time.sleep, attempts=60):
    """Wait for the local Stream MCP to become ready without duplicating a receiver."""
    from .core import CoreError
    if snapshot():
        return True
    for _ in range(attempts):
        if snapshot():
            return True
        try:
            start_saved()
            return True
        except CoreError:
            # The desktop and the relay can start in either order on Windows.
            wait(3)
        except (OSError,ValueError,control.SetupError):
            return bool(snapshot())
    return False


def monitor(instance, stop, emit):
    previous = None
    requested = False
    misses = 0
    while True:
        state = snapshot()
        if not state:
            misses += 1
            if misses >= 3:
                return
        elif state["instance"] != instance:
            return
        else:
            misses = 0
            if stop.is_set():
                if not requested:
                    requested = request_stop(instance)
            elif previous != state:
                emit(state["kind"], state["value"])
                if state["link"] or previous and previous.get("link"):
                    emit("link", state["link"])
                previous = state
        time.sleep(0.25)


def main():
    try:
        payload = sys.stdin.buffer.read(_LIMIT + 1)
        if not payload or len(payload) > _LIMIT:
            return 2
        config = json.loads(payload)
        del payload
        _serve(config)
        return 0
    except Exception:
        # Процесс не пишет диагностические данные в консоль и на диск.
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
