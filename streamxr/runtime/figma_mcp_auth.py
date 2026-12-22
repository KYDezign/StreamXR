"""Read only StreamXR's per-user loopback credential for the local course worker."""
import ctypes
from ctypes import wintypes
from http.client import HTTPConnection
import json
import os
import re


class _Credential(ctypes.Structure):
    _fields_ = [
        ("Flags", wintypes.DWORD), ("Type", wintypes.DWORD),
        ("TargetName", ctypes.c_void_p), ("Comment", ctypes.c_void_p),
        ("LastWritten", wintypes.FILETIME), ("CredentialBlobSize", wintypes.DWORD),
        ("CredentialBlob", ctypes.c_void_p), ("Persist", wintypes.DWORD),
        ("AttributeCount", wintypes.DWORD), ("Attributes", ctypes.c_void_p),
        ("TargetAlias", ctypes.c_void_p), ("UserName", ctypes.c_void_p),
    ]


def local_key():
    """Only the desktop provisions this credential. Empty or unavailable means no HTTP."""
    if os.name != "nt":
        raise OSError("Для локального MCP требуется профиль СТРИМа в Windows.")
    api = ctypes.WinDLL("advapi32.dll", use_last_error=True)
    ptr = ctypes.POINTER(_Credential)()
    api.CredReadW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, ctypes.POINTER(type(ptr))]
    api.CredReadW.restype = wintypes.BOOL
    api.CredFree.argtypes = [ctypes.c_void_p]
    api.CredFree.restype = None
    if not api.CredReadW("StreamXR.MCP.loopback.v1", 1, 0, ctypes.byref(ptr)):
        raise OSError("Нет доступа к локальному MCP. Запустите установленный СТРИМ.")
    try:
        row = ptr.contents
        if row.CredentialBlobSize == 64 and row.CredentialBlob:
            raw = ctypes.string_at(row.CredentialBlob, 64)
            if re.fullmatch(b"[a-fA-F0-9]{64}", raw):
                return raw.decode("ascii")
        raise OSError("Неверный формат ключа локального MCP.")
    finally:
        api.CredFree(ptr)


def local_request(payload=None, timeout=9):
    # Fixed loopback host. HTTPConnection never follows redirects or proxy settings.
    client = HTTPConnection("127.0.0.1", 8766, timeout=timeout)
    try:
        headers = {"Authorization": "Bearer " + local_key(), "Accept": "application/json"}
        if payload is None:
            client.request("GET", "/health", headers=headers)
        else:
            headers["Content-Type"] = "application/json"
            client.request("POST", "/mcp", json.dumps(payload, ensure_ascii=False).encode("utf8"), headers)
        reply = client.getresponse()
        if reply.status != 200:
            raise OSError(f"Локальный MCP вернул HTTP {reply.status}")
        return json.load(reply)
    finally:
        client.close()
