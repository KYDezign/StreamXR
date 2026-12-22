"""Одна очередь локальных вычислений Роя. Ни установки моделей, ни изменения настроек Ollama."""
from contextlib import contextmanager
import ctypes
from http.client import HTTPException
import os
from pathlib import Path
import re
import subprocess
import threading
import time

from . import analyst

CODER = "qwen2.5-coder:14b"
_BASE = "qwen3.5:9b"
_MIB = 1024 ** 2
_RESERVE = 2048
_lock = threading.RLock()
_state = threading.local()
_enabled = False
_owned = None
_last = None
_BUSY = "Локальная модель занята или недостаточно свободной памяти."
_CODE = re.compile(r"(?i)\b(?:напиш\w*|предлож\w*|реализ\w*|проверь|исправ\w*|отлад\w*|разбери|write|debug|implement|review)"
                   r"\b.{0,64}\b(?:код[ае]?|функци\w*|скрипт\w*|патч\w*|python|rust|typescript|javascript|sql|code|function)\b")


def enable():
    global _enabled
    _enabled = True


def disable():
    global _enabled, _owned, _last
    with _lock:
        _enabled, _owned, _last = False, None, None


def wants_code(role, task):
    return role in ("coder", "rust-tauri", "react-ui") or bool(_CODE.search(task[:2000]))


def _free():
    """Свободные MiB. При отсутствии счётчиков не повышаем класс модели."""
    try:
        # Windows MEMORYSTATUSEX. Третье поле содержит доступную физическую память.
        class Memory(ctypes.Structure):
            _fields_ = [("length", ctypes.c_uint32), ("load", ctypes.c_uint32),
                        ("total", ctypes.c_uint64), ("available", ctypes.c_uint64),
                        ("rest", ctypes.c_uint64 * 5)]
        state = Memory()
        state.length = ctypes.sizeof(state)
        if not ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(state)):
            return None, None
        ram = state.available // _MIB
    except (AttributeError, OSError):
        return None, None
    try:
        binary = Path(os.environ["SystemRoot"]) / "System32" / "nvidia-smi.exe"
        output = subprocess.check_output([str(binary), "--query-gpu=memory.free", "--format=csv,noheader,nounits"],
                                         timeout=3, creationflags=subprocess.CREATE_NO_WINDOW,
                                         stderr=subprocess.DEVNULL)
        return min(int(s) for s in output.splitlines()), ram
    except (KeyError, OSError, AttributeError, ValueError, subprocess.SubprocessError):
        return None, ram


def _inventory(path):
    rows = analyst._request(path, None, time.monotonic() + 4).get("models")
    if not isinstance(rows, list) or not all(isinstance(r, dict) and isinstance(r.get("name"), str) for r in rows):
        raise ValueError(_BUSY)
    result = {r["name"]: r for r in rows}
    if len(result) != len(rows):
        raise ValueError(_BUSY)
    return result


def _identity(item):
    if not item or not item.get("digest") or not item.get("expires_at"):
        return None
    return item.get("name"), item["digest"], item["expires_at"]


def _choose(preferred, code):
    global _owned
    if not isinstance(preferred, str) or preferred not in analyst._PINNED:
        raise ValueError(_BUSY)
    tags = _inventory("/api/tags")
    analyst._local(tags.get(preferred), preferred, inventory=True)
    target = preferred
    if preferred == _BASE and code and CODER in tags:
        try:
            analyst._local(tags[CODER], CODER, inventory=True)
            target = CODER
        except ValueError:
            # Непроверенная дополнительная сборка не заменяет проверенную основную.
            target = preferred
    running = _inventory("/api/ps")
    if len(running) > 1:
        raise ValueError(_BUSY)
    for name, row in running.items():
        analyst._local(row, name, inventory=True)
    # При истечении времени или использовании другим клиентом метка теряет силу.
    if _owned is not None and _identity(running.get(_owned[0])) != _owned:
        _owned = None
    if running and target not in running and _owned is None:
        # Чужая модель уже загружена. Не выгружаем её и не поднимаем рядом вторую.
        if preferred in running:
            target = preferred
        else:
            raise ValueError(_BUSY)
    if _owned and _owned[0] != target and _owned[0] in running:
        if _owned[0] == preferred and target != preferred:
            gpu, ram = _free()
            resident_size, next_size = running[preferred].get("size_vram"), tags[target].get("size")
            if (gpu is None or ram is None or ram < 3072 or type(resident_size) is not int
                    or type(next_size) is not int or next_size <= 0
                    or gpu + resident_size // _MIB < next_size // _MIB + _RESERVE):
                return preferred, True
        analyst._request("/api/generate", {"model": _owned[0], "keep_alive": 0, "stream": False},
                         time.monotonic() + 8)
        running = _inventory("/api/ps")
        if running:
            raise ValueError(_BUSY)
        _owned = None
    if target not in running:
        gpu, ram = _free()
        if ram is not None and ram < 3072:
            raise ValueError(_BUSY)
        def fits(name):
            size = tags[name].get("size")
            if type(size) is not int or size <= 0:
                return False
            if gpu is None:
                return name == preferred and ram is not None and ram >= size // _MIB + 4096
            return gpu >= size // _MIB + _RESERVE
        if not fits(target):
            if target == preferred or not fits(preferred):
                raise ValueError(_BUSY)
            target = preferred
    return target, target not in running or bool(_owned and _owned[0] == target)


@contextmanager
def _desktop_lock(wait):
    """Тот же именованный мьютекс, что и у чата Роя в СТРИМе."""
    global _owned
    if os.name != "nt":
        yield
        return
    from ctypes import wintypes as wt
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    create, acquire = kernel.CreateMutexW, kernel.WaitForSingleObject
    release, close = kernel.ReleaseMutex, kernel.CloseHandle
    create.argtypes, create.restype = [wt.LPVOID, wt.BOOL, wt.LPCWSTR], wt.HANDLE
    acquire.argtypes, acquire.restype = [wt.HANDLE, wt.DWORD], wt.DWORD
    release.argtypes, release.restype = [wt.HANDLE], wt.BOOL
    close.argtypes, close.restype = [wt.HANDLE], wt.BOOL
    handle = create(None, False, r"Local\StreamXR.Roy.Inference.v1")
    if not handle:
        raise ValueError(_BUSY)
    try:
        result = acquire(handle, max(0, min(int(wait * 1000), 0xFFFFFFFE)))
        if result not in (0, 0x80):  # WAIT_OBJECT_0, WAIT_ABANDONED
            raise ValueError(_BUSY)
        try:
            if result == 0x80:
                _owned = None
            yield
        finally:
            release(handle)
    finally:
        close(handle)


@contextmanager
def _exclusive(wait):
    deadline = time.monotonic() + wait
    if not _lock.acquire(timeout=wait):
        raise ValueError(_BUSY)
    try:
        with _desktop_lock(deadline - time.monotonic()):
            yield
    finally:
        _lock.release()


@contextmanager
def session(preferred, *, code=False, wait=50):
    """Вложенный вызов не меняет модель. Чаты, анализ и приёмка используют один замок."""
    global _last, _owned
    from . import brain
    active = brain.remote()
    if active:
        yield active["model"]
        return
    if not _enabled:
        yield preferred
        return
    if getattr(_state, "model", None):
        if preferred != _state.model:
            raise ValueError(_BUSY)
        yield preferred
        return
    with _exclusive(wait):
        try:
            selected, managed = _choose(preferred, code)
        except (HTTPException, OSError, KeyError, TypeError, RecursionError):
            raise ValueError(_BUSY) from None
        _state.model = selected
        _state.keep = {"keep_alive": 0 if selected != preferred else "30s"} if managed else {}
        try:
            yield selected
            _last = selected
            if managed:
                try:
                    live = _inventory("/api/ps")
                    if len(live) != 1:
                        _owned = None
                    else:
                        analyst._local(live.get(selected), selected, inventory=True)
                        _owned = _identity(live[selected])
                except (HTTPException, OSError, TypeError, RecursionError, ValueError):
                    _owned = None
        finally:
            _state.model = None
            _state.keep = {}


def lifetime():
    return getattr(_state, "keep", {})


def summary(preferred):
    if preferred not in analyst._PINNED:
        return f"Выберите в СТРИМе проверенную локальную модель Роя · {_BASE} или {CODER}."
    extra = (f"Для кода беру {CODER}, если она установлена и хватает памяти. "
             "Если она не помещается, работаю на основной модели." if preferred == _BASE else
             "Использую выбранную в СТРИМе локальную модель.")
    return (f"Основная модель · {preferred}\n{extra}\n"
            "План и проверка идут отдельными запросами. Вычисления Роя идут по очереди. "
            "Для действий в проекте модель и доступ проверяет СТРИМ."
            + (f"\nПоследний завершённый запрос · {_last}" if _last else ""))
