"""Учётные данные Telegram для Роя и блокировка повторного запуска."""
from contextlib import contextmanager
import ctypes
from ctypes import wintypes
import os
from pathlib import Path
import re
from typing import Iterator


_TARGET = "StreamXR.Roy.Telegram.v1"
_GENERIC = 1
_LOCAL_MACHINE = 2
_SHAPE = re.compile(r"[0-9]{1,20}:[A-Za-z0-9_-]{20,128}")
_INVALID = "Неверный формат токена Telegram."


class _Credential(ctypes.Structure):
    _fields_ = [
        ("Flags", wintypes.DWORD), ("Type", wintypes.DWORD),
        ("TargetName", wintypes.LPWSTR), ("Comment", wintypes.LPWSTR),
        ("LastWritten", wintypes.FILETIME), ("CredentialBlobSize", wintypes.DWORD),
        ("CredentialBlob", ctypes.c_void_p), ("Persist", wintypes.DWORD),
        ("AttributeCount", wintypes.DWORD), ("Attributes", ctypes.c_void_p),
        ("TargetAlias", wintypes.LPWSTR), ("UserName", wintypes.LPWSTR),
    ]


def _api():
    if os.name != "nt":
        raise OSError("Требуется диспетчер учётных данных Windows.")
    api = ctypes.WinDLL("advapi32.dll", use_last_error=True)
    pointer = ctypes.POINTER(_Credential)
    api.CredReadW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, ctypes.POINTER(pointer)]
    api.CredReadW.restype = wintypes.BOOL
    api.CredWriteW.argtypes = [pointer, wintypes.DWORD]
    api.CredWriteW.restype = wintypes.BOOL
    api.CredFree.argtypes = [ctypes.c_void_p]
    api.CredFree.restype = None
    return api


def validate_token(token: str) -> str:
    """Проверить синтаксис без обращения к сети и хранилищу."""
    if isinstance(token, str):
        value = token.strip()
        if _SHAPE.fullmatch(value):
            return value
    raise ValueError(_INVALID)


def save_token(token: str) -> None:
    value = validate_token(token)
    buf = ctypes.create_string_buffer(value.encode("ascii"))
    try:
        row = _Credential(Type=_GENERIC, TargetName=_TARGET, UserName="Telegram",
                          CredentialBlob=ctypes.addressof(buf), CredentialBlobSize=len(value),
                          Persist=_LOCAL_MACHINE)
        if not _api().CredWriteW(ctypes.byref(row), 0):
            raise OSError("Ошибка записи.")
    except (OSError, ValueError, ctypes.ArgumentError):
        raise OSError("Не удалось сохранить токен Telegram в диспетчере учётных данных Windows.") from None
    finally:
        ctypes.memset(buf, 0, ctypes.sizeof(buf))


def load_token() -> str:
    ptr = ctypes.POINTER(_Credential)()
    try:
        api = _api()
        if not api.CredReadW(_TARGET, _GENERIC, 0, ctypes.byref(ptr)) or not ptr:
            raise OSError("Нет записи.")
        try:
            row = ptr.contents
            size = row.CredentialBlobSize
            if row.Type != _GENERIC or row.TargetName != _TARGET or not row.CredentialBlob or not 22 <= size <= 149:
                raise ValueError(_INVALID)
            try:
                raw = ctypes.string_at(row.CredentialBlob, size)
            finally:
                ctypes.memset(row.CredentialBlob, 0, size)
        finally:
            api.CredFree(ptr)
    except (OSError, ValueError, ctypes.ArgumentError):
        raise OSError("Не удалось прочитать токен Telegram из диспетчера учётных данных Windows.") from None
    if not raw.isascii():
        raise ValueError(_INVALID)
    return validate_token(raw.decode("ascii"))


def has_token() -> bool:
    try:
        load_token()
    except (OSError, ValueError):
        return False
    return True


@contextmanager
def exclusive_run(path: Path) -> Iterator[None]:
    """Блокировка живёт до закрытия дескриптора. Пустой файл остаётся для следующего запуска."""
    path = Path(path)
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        handle = path.open("a+b")
    except OSError:
        raise OSError("Не удалось открыть файл блокировки Роя.") from None
    with handle:
        try:
            handle.seek(0)
            if os.name == "nt":
                import msvcrt
                msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            raise OSError("Рой уже запущен или блокировка недоступна.") from None
        yield
