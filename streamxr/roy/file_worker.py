"""Один файл на изолированный процесс. Расширение и байты идут только через stdin."""
import base64
import json
import math
import os
from pathlib import Path
import signal
import subprocess
import sys
from tempfile import TemporaryDirectory
import threading


_SCRIPT = Path(__file__).resolve()
_ROOT = _SCRIPT.parents[2]
if __name__ == "__main__":
    sys.path.insert(0, str(_ROOT))

from streamxr.roy import documents, recordings, video_review

MEDIA = frozenset(recordings._FORMATS)
SUFFIXES = documents.SUFFIXES | MEDIA
MAX_BYTES = recordings.MAX_BYTES
_MIB = 1024 * 1024
_ERROR = "Не удалось безопасно разобрать вложение локально."
_WHEEL = _ROOT / "work" / "roy-media" / "pypdf.whl"


def _limits(media):
    # Время, суммарная память задания и максимальная длина ответа в байтах.
    return (195, 1536 * _MIB, 12 * _MIB) if media else (20, 512 * _MIB, 6 * _MIB)


def _windows_job(proc, media):
    import ctypes
    from ctypes import wintypes

    class Basic(ctypes.Structure):
        _fields_ = [("times", ctypes.c_int64 * 2), ("flags", wintypes.DWORD),
                    ("working_set", ctypes.c_size_t * 2), ("active", wintypes.DWORD),
                    ("affinity", ctypes.c_size_t), ("priorities", wintypes.DWORD * 2)]

    class Extended(ctypes.Structure):
        _fields_ = [("basic", Basic), ("io", ctypes.c_uint64 * 6),
                    ("process_memory", ctypes.c_size_t), ("job_memory", ctypes.c_size_t),
                    ("peaks", ctypes.c_size_t * 2)]

    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.CreateJobObjectW.restype = wintypes.HANDLE
    job = wintypes.HANDLE(kernel.CreateJobObjectW(None, None))
    if not job:
        raise OSError()
    limits = Extended()
    limits.basic.flags = 0x2000 | 0x200 | 0x8  # KILL_ON_JOB_CLOSE, JOB_MEMORY, ACTIVE_PROCESS
    # python.exe виртуального окружения Windows сам запускает интерпретатор.
    limits.basic.active = 1 + int(media) + int(sys.prefix != sys.base_prefix)
    limits.job_memory = _limits(media)[1]
    if not (kernel.SetInformationJobObject(job, 9, ctypes.byref(limits), ctypes.sizeof(limits))
            and kernel.AssignProcessToJobObject(job, wintypes.HANDLE(int(proc._handle)))):
        kernel.CloseHandle(job)
        raise OSError()
    return (lambda: kernel.TerminateJobObject(job, 1)), (lambda: kernel.CloseHandle(job))


def _isolate(media):
    if os.name != "nt":
        import resource
        memory = _limits(media)[1]
        resource.setrlimit(resource.RLIMIT_AS, (memory, memory))
        resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    children = {str(recordings._TOOLS / name) for name in
                ("ffmpeg.exe", "ffprobe.exe", "whisper-cli.exe")} if media else set()
    prefixes = tuple(subprocess.list2cmdline([path]) + " " for path in children)

    def guard(event, args):
        if (event.startswith(("socket.", "http.client.", "urllib.", "os.exec", "os.spawn", "os.startfile"))
                or event == "os.system"):
            raise PermissionError()
        if event == "subprocess.Popen":
            # В Windows для списка аргументов CPython передаёт (None, командная строка).
            exe, command = args[:2]
            if exe not in children and not (os.name == "nt" and exe is None
                    and isinstance(command, str) and command.startswith(prefixes)):
                raise PermissionError()
        if event == "open" and isinstance(args[0], (bytes, str)):
            path = os.fsdecode(args[0]).replace("\\", "/")
            if path.startswith("//") or "://" in path:
                raise PermissionError()
    sys.addaudithook(guard)


def _child():
    suffix = sys.stdin.buffer.readline(16).decode("ascii").removesuffix("\n")
    sheets = suffix.startswith('~')
    disk = sheets or suffix.startswith('@')
    large = suffix.startswith('+')
    if disk or large:
        suffix = suffix[1:]
        if suffix not in recordings.CLIP_FORMATS:
            raise ValueError()
    if suffix not in SUFFIXES:
        raise ValueError()
    media = suffix in MEDIA
    _isolate(media)
    if media:
        options = video_review.checked(json.loads(sys.stdin.buffer.readline(256).decode("ascii")))
    if disk:
        result = recordings.inspect_local_clip(sys.stdin.buffer, suffix, options, sheets=sheets)
    else:
        limit = recordings.LOCAL_CLIP_BYTES if large else MAX_BYTES
        data = sys.stdin.buffer.read(limit + 1)
        if not 0 < len(data) <= limit:
            raise ValueError()
    if media:
        if not disk:
            result = recordings.analyze(data, suffix, options=options, local_clip=large)
        result["frames"] = [[t, base64.b64encode(frame).decode("ascii")] for t, frame in result["frames"]]
    else:
        if suffix == ".pdf":
            if not _WHEEL.is_file() or _WHEEL.resolve() != _WHEEL:
                raise ValueError()
            sys.path.insert(0, str(_WHEEL))
        from streamxr.roy.document_visuals import Visuals
        visuals = Visuals()
        result = {"text": documents.extract(data, suffix, visuals=visuals)}
        if visuals.items or visuals.skipped:
            result.update(illustrations=visuals.items, incomplete=visuals.skipped)
    raw = json.dumps(result, ensure_ascii=False, allow_nan=False, separators=(",", ":")).encode("utf-8")
    if len(raw) > _limits(media)[2]:
        raise ValueError()
    sys.stdout.buffer.write(raw)


def _exchange(data, suffix, folder, options=None, local_clip=False, *, disk=False, sheets=False):
    media = suffix in MEDIA
    timeout, _, size = _limits(media)
    env = {k: os.environ[k] for k in ("SystemRoot", "WINDIR") if k in os.environ}
    env.update(TEMP=folder, TMP=folder, TMPDIR=folder)
    with subprocess.Popen([sys.executable, "-I", "-B", "-S", "-X", "utf8", str(_SCRIPT)],
                          cwd=folder, env=env, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                          stderr=subprocess.DEVNULL, start_new_session=os.name != "nt", close_fds=True,
                          creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)) as proc:
        close = None
        timer = None
        try:
            if os.name == "nt":
                terminate, close = _windows_job(proc, media)
            else:
                def terminate():
                    try:
                        os.killpg(proc.pid, signal.SIGKILL)
                    except ProcessLookupError:
                        return
            timer = threading.Timer(timeout, terminate)
            timer.daemon = True
            timer.start()
            # Не передаём содержимое до назначения ограничений. Работник до EOF не пишет.
            proc.stdin.write((b"~" if sheets else b"@" if disk else b"+" if local_clip else b"") + suffix.encode("ascii") + b"\n")
            if media:
                header = json.dumps(video_review.checked(options), allow_nan=False).encode("ascii")
                if len(header) >= 255:
                    raise ValueError()
                proc.stdin.write(header + b"\n")
            if disk:
                copied = 0
                while chunk := data.read(_MIB):
                    copied += len(chunk)
                    if copied > recordings.DISK_CLIP_BYTES:
                        raise ValueError()
                    proc.stdin.write(chunk)
            else:
                proc.stdin.write(data)
            proc.stdin.close()
            raw = proc.stdout.read(size + 1)
            if len(raw) > size or proc.wait() != 0:
                raise ValueError()
            return raw
        finally:
            if timer:
                timer.cancel()
                timer.join()
            if close:
                close()
            elif os.name != "nt" and proc.poll() is None:
                terminate()
            if proc.poll() is None:
                proc.kill()


def _unique(items):
    result = dict(items)
    if len(result) != len(items):
        raise ValueError()
    return result


def _decode(raw, media):
    if not raw or len(raw) > _limits(media)[2]:
        raise ValueError()
    result = json.loads(raw.decode("utf-8"), object_pairs_hook=_unique)
    if not isinstance(result, dict):
        raise ValueError()
    if not media:
        if (set(result) not in ({"text"}, {"text", "illustrations", "incomplete"})
                or not isinstance(result["text"], str) or len(result["text"]) > 50000):
            raise ValueError()
        if "illustrations" in result:
            from . import document_visuals as drawings, vision
            items = result["illustrations"]
            if (not isinstance(items,list) or len(items)>drawings.LIMIT
                    or type(result["incomplete"]) is not bool):
                raise ValueError()
            decoded, remaining = [], drawings.MAX_BYTES
            for pair in items:
                if (not isinstance(pair,list) or len(pair)!=2 or not isinstance(pair[0],str)
                        or not drawings.LABEL.fullmatch(pair[0]) or not isinstance(pair[1],str)):
                    raise ValueError()
                image = base64.b64decode(pair[1], validate=True)
                vision._check_image(image)
                remaining -= len(image)
                if remaining < 0:
                    raise ValueError()
                decoded.append((pair[0], image))
            result["illustrations"] = decoded
        if not result["text"].strip() and not result.get("illustrations"):
            raise ValueError()
        return result
    if set(result) != {"transcript", "frames", "duration", "truncated"}:
        raise ValueError()
    duration, frames = result["duration"], result["frames"]
    if (type(duration) not in (int, float) or not math.isfinite(duration) or not 0 < duration <= 86400
            or type(result["truncated"]) is not bool or not isinstance(result["transcript"], str)
            or len(result["transcript"]) > 24000 or not isinstance(frames, list) or len(frames) > video_review.MAX_FRAMES):
        raise ValueError()
    decoded = []
    for pair in frames:
        if not isinstance(pair, list) or len(pair) != 2:
            raise ValueError()
        stamp, image = pair
        if (type(stamp) not in (int, float) or not 0 <= stamp <= duration
                or decoded and stamp < decoded[-1][0] or not isinstance(image, str)):
            raise ValueError()
        jpeg = base64.b64decode(image, validate=True)
        if len(jpeg) > 2 * _MIB or not jpeg.startswith(b"\xff\xd8\xff") or not jpeg.endswith(b"\xff\xd9"):
            raise ValueError()
        decoded.append((stamp, jpeg))
    result["frames"] = decoded
    return result


def parse_local_video(path, *, options=None, sheets=False):
    """For an authorized local project file only. Not exposed as a chat path or a URL."""
    try:
        p = Path(path)
        suffix = p.suffix.lower()
        if (suffix not in recordings.CLIP_FORMATS or not p.is_absolute()
                or str(p).replace(chr(92), "/").startswith("//") or p.resolve(strict=True) != p
                or not p.is_file() or not 12 <= p.stat().st_size <= recordings.DISK_CLIP_BYTES):
            raise ValueError()
        with p.open("rb") as stream, TemporaryDirectory(prefix="roy-files-") as folder:
            raw = _exchange(stream, suffix, folder, video_review.checked(options), disk=True, sheets=sheets)
        decoded = _decode(raw, True)
        if sheets:
            at = video_review.checked(options)["at"]
            start, end = (at[0], min(at[-1], decoded["duration"])) if at else (0, decoded["duration"])
            decoded["sheets"] = decoded.pop("frames")
            if not decoded["sheets"] or start >= end:
                raise ValueError()
            decoded["cell_seconds"] = (end-start) / (16*len(decoded["sheets"]))
        return decoded
    except (TypeError, OSError, ValueError, OverflowError, RecursionError, subprocess.SubprocessError):
        raise ValueError(_ERROR) from None


def parse(data: bytes, suffix: str, *, options=None, local_clip=False) -> dict:
    limit = recordings.LOCAL_CLIP_BYTES if local_clip else MAX_BYTES
    if (not isinstance(suffix, str) or suffix.lower() not in SUFFIXES
            or local_clip and suffix not in recordings.CLIP_FORMATS
            or not isinstance(data, bytes) or not 0 < len(data) <= limit):
        raise ValueError(_ERROR)
    suffix = suffix.lower()
    try:
        with TemporaryDirectory(prefix="roy-files-") as folder:
            raw = _exchange(data, suffix, folder, video_review.checked(options), local_clip)
        return _decode(raw, suffix in MEDIA)
    except (OSError, ValueError, TypeError, RecursionError, OverflowError, subprocess.SubprocessError):
        raise ValueError(_ERROR) from None


if __name__ == "__main__":
    try:
        _child()
    except Exception:
        # Не выдаём трассировку с содержимым документа, служебными путями или метаданными.
        raise SystemExit(1) from None
