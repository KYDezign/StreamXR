"""Public clips. One explicit direct HTTPS link, no cookies, credentials or playlists."""
from contextlib import closing
from http.client import HTTPException
from pathlib import PurePosixPath
import re
import time
from urllib.parse import urlsplit

from . import web_reader, recordings

_TYPES = {".mp4":"video/mp4", ".mov":"video/quicktime", ".webm":"video/webm", ".mkv":"video/x-matroska"}
_REQUEST = re.compile(r"(?i)\b(?:посмотри|разбер[иём]+|разбор|изучи|сравни|проверь|что видно|проанализируй|"
                      r"ракурс\w*|сборк\w*|анализ|расшифруй|кадр\w*|расскажи|найди|опиши|посмотришь)\b")


def source(text):
    from .research import _direct
    address = _direct(text)
    if not address or not _REQUEST.search(text.replace(address, "")):
        return ""
    return address if PurePosixPath(urlsplit(address).path).suffix.lower() in _TYPES else ""


def fetch(text, allowed):
    """The authenticated caller binds the request to its owner and chat."""
    from . import brain
    def guard():
        if brain.remote() or not allowed() or time.monotonic() >= end:
            raise ValueError()
    end = time.monotonic() + 40
    url = source(text)
    guard()
    if not url:
        raise ValueError()
    parts = urlsplit(web_reader._url(url))
    suffix = PurePosixPath(parts.path).suffix.lower()
    ip = web_reader._address(parts.hostname)
    guard()
    cap = recordings.LOCAL_CLIP_BYTES
    try:
        with closing(web_reader._Pinned(parts.hostname, ip, 6)) as conn:
            conn.request("GET", parts.path, headers={"Accept":_TYPES[suffix], "Accept-Encoding":"identity"})
            with closing(conn.getresponse()) as response:
                size = int(response.getheader("Content-Length", "0"))
                if (response.status != 200 or not 12 <= size <= cap
                        or response.getheader("Content-Encoding","identity") != "identity"
                        or response.getheader("Content-Type","").split(";")[0].strip().lower() != _TYPES[suffix]):
                    raise ValueError()
                data = bytearray()
                while len(data) < size:
                    guard()
                    chunk = response.read(min(131072, size-len(data)))
                    if not chunk:
                        raise ValueError()
                    data.extend(chunk)
                guard()
                raw = bytes(data)
                recordings._format(raw, suffix, local_clip=True)
                return raw, suffix
    except HTTPException:
        raise ValueError() from None
