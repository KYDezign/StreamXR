"""Локальная обработка записи. Внешние имена и пути из контейнера не используются."""
import json
import math
import os
import re
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
import threading
import time
import unicodedata
import wave

from . import video_review


_TOOLS = Path(__file__).resolve().parents[2] / "work" / "roy-media"
_FORMATS = {".ogg": "ogg", ".oga": "ogg", ".mp3": "mp3", ".wav": "wav",
            ".webm": "matroska", ".mkv": "matroska", ".mp4": "mov", ".mov": "mov",
            ".m4a": "mov", ".aac": "aac", ".flac": "flac"}
MAX_BYTES = 18 * 1024 * 1024
LOCAL_CLIP_BYTES = 128 * 1024 * 1024
DISK_CLIP_BYTES = 4 * 1024**3
CLIP_FORMATS = frozenset(('.mp4', '.webm', '.mov', '.mkv'))
_SECONDS = 300
_RATE = 16000
_LIMIT = 24000
_ERROR = "Не удалось безопасно прочитать запись локально."
_TIMEOUT = "Истекло время локального анализа записи."


def _format(data, suffix, *, local_clip=False):
    if not isinstance(suffix, str) or (local_clip and suffix not in CLIP_FORMATS):
        raise ValueError(_ERROR)
    limit = LOCAL_CLIP_BYTES if local_clip else MAX_BYTES
    if not isinstance(data, bytes) or not 12 <= len(data) <= limit:
        raise ValueError(_ERROR)
    fmt = _FORMATS.get(suffix.lower())
    valid = (fmt == "ogg" and data.startswith(b"OggS\x00")
             or fmt == "wav" and data[:4] in (b"RIFF", b"RF64") and data[8:12] == b"WAVE"
             or fmt == "matroska" and data.startswith(b"\x1a\x45\xdf\xa3")
             or fmt == "mov" and data[4:8] in (b"ftyp", b"moov", b"free", b"wide", b"mdat", b"skip")
             or fmt == "flac" and data.startswith(b"fLaC")
             or fmt in ("mp3", "aac") and (data.startswith(b"ID3") or data[0] == 255 and data[1] & 224 == 224))
    if not valid:
        raise ValueError(_ERROR)
    return fmt


def _tool(name):
    path = _TOOLS / name
    if not path.is_file() or path.resolve() != path:
        raise ValueError("Недоступен локальный компонент обработки записи.")
    return str(path)


def _run(folder, exe, args, deadline, timeout, limit):
    # Убираем FFREPORT, настройки прокси, внешние плагины и пользовательский PATH.
    env = {k: os.environ[k] for k in ("SystemRoot", "WINDIR") if k in os.environ}
    env.update(TEMP=str(folder), TMP=str(folder), TMPDIR=str(folder), PATH=str(_TOOLS))
    remaining = min(timeout, deadline - time.monotonic())
    if remaining <= 0:
        raise ValueError(_TIMEOUT)
    # Дескриптор 0 реального файла позволяет искать индекс в конце MP4/MOV.
    # Имя файла и протокол file демультиплексору не предоставляются.
    source = folder / ("speech.wav" if exe == "whisper-cli.exe" else "input.bin")
    with source.open("rb") as stream, subprocess.Popen(
            [_tool(exe), *args], cwd=folder, env=env, stdin=stream, stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL, close_fds=True,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)) as proc:
        timer = threading.Timer(remaining, proc.kill)
        timer.daemon = True
        timer.start()
        try:
            output = proc.stdout.read(limit + 1)
            if len(output) > limit or proc.wait() != 0:
                raise ValueError(_ERROR)
            return output
        finally:
            timer.cancel()
            if proc.poll() is None:
                proc.kill()


def _input(fmt):
    # Запрещены автоопределение плейлистов, внешние дорожки и любые URL, кроме fd:.
    args = ["-v", "error", "-max_alloc", "67108864", "-max_pixels", "16777216", "-threads", "2",
            "-probesize", "4194304", "-analyzeduration", "5000000", "-max_streams", "16",
            "-protocol_whitelist", "fd", "-f", fmt]
    if fmt == "mov":
        args += ["-enable_drefs", "0", "-use_absolute_path", "0"]
    return args + ["-i", "fd:"]


def _seconds(value):
    if value in (None, "N/A"):
        return 0.0
    seconds = float(value)
    if not math.isfinite(seconds) or not 0 <= seconds <= 86400:
        raise ValueError(_ERROR)
    return seconds


def _probe(folder, fmt, deadline):
    fields = ("format=duration:stream=index,codec_type,width,height,duration,channels,sample_rate"
              ":stream_disposition=attached_pic")
    args = ["-show_entries", fields, "-of", "json", *_input(fmt)]
    raw = _run(folder, "ffprobe.exe", args, deadline, 10, 65536)
    meta = json.loads(raw)
    streams = meta["streams"]
    if not isinstance(streams, list) or not 1 <= len(streams) <= 16:
        raise ValueError(_ERROR)
    duration = _seconds(meta.get("format", {}).get("duration"))
    tracks = {}
    for row in streams:
        kind = row.get("codec_type")
        if kind not in ("video", "audio") or row.get("disposition", {}).get("attached_pic"):
            continue
        index = row["index"]
        if type(index) is not int or not 0 <= index < 16:
            raise ValueError(_ERROR)
        if kind == "video":
            width, height = row["width"], row["height"]
            if not (0 < width <= 8192 and 0 < height <= 8192 and width * height <= 16777216):
                raise ValueError(_ERROR)
        elif not (1 <= int(row["channels"]) <= 16 and 1 <= int(row["sample_rate"]) <= 384000):
            raise ValueError(_ERROR)
        length = _seconds(row.get("duration"))
        tracks.setdefault(kind, (index, length))
        duration = max(duration, length)
    if not tracks:
        raise ValueError(_ERROR)
    if not duration:
        # У записей WebM из браузера длительность часто не записана в заголовок.
        args = ["-show_entries", "packet=pts_time,duration_time", "-of", "csv=p=0", *_input(fmt)]
        raw = _run(folder, "ffprobe.exe", args, deadline, 12, 4 * 1024 * 1024)
        for line in raw.splitlines():
            fields = line.split(b",", 2)
            if len(fields) >= 2 and fields[0] not in (b"", b"N/A") and not fields[0].startswith(b"-"):
                end = float(fields[0]) + (float(fields[1]) if fields[1] not in (b"", b"N/A") else 0)
                duration = max(duration, _seconds(end))
    if duration <= 0:
        raise ValueError(_ERROR)
    return tracks, duration


def _frames(folder, fmt, deadline, index, length, opts):
    def read(stamp, small):
        args = ["-nostdin", "-ss", str(stamp), *_input(fmt), "-map", f"0:{index}",
                "-an", "-sn", "-dn", "-frames:v", "1", "-threads", "1"]
        if small:
            args += ["-vf", "scale=32:18:flags=area,format=gray", "-f", "rawvideo", "pipe:1"]
            return _run(folder, "ffmpeg.exe", args, preview_end, 3, 32 * 18)
        args += ["-vf", "scale=w='min(iw,1024)':h='min(ih,1024)':force_original_aspect_ratio=decrease:force_divisible_by=2",
                 "-c:v", "mjpeg", "-q:v", "3", "-f", "image2pipe", "pipe:1"]
        return _run(folder, "ffmpeg.exe", args, deadline, 8, 1024 * 1024)
    preview_end = min(deadline, time.monotonic() + 14)
    stamps = video_review.targets(length, opts, lambda t: read(t, True), preview_end)
    frames = []
    for stamp in stamps:
        try:
            image = read(stamp, False)
        except (ValueError, OSError, subprocess.SubprocessError):
            continue
        if image.startswith(b"\xff\xd8\xff") and image.endswith(b"\xff\xd9"):
            frames.append((stamp, image))
    return frames


def _speech_text(text):
    text = re.sub(r"(?i)\[(?:blank_audio|silence|music|noise|тишина|музыка|шум)\]", " ", text)
    return " ".join("".join(c for c in text if c.isspace() or not unicodedata.category(c).startswith("C")).split())


def _timed_speech(srt, duration):
    # Timestamps come only from the recognizer. Never estimate speech times from frame samples.
    def seconds(stamp):
        h, m, sec, ms = map(int, re.split("[:,]", stamp))
        return 3600*h+60*m+sec+ms/1000
    fmt = r"(\d\d:[0-5]\d:[0-5]\d,\d{3})"
    previous, out = -1, []
    for group in re.split(r"\n\s*\n", srt.replace("\r\n","\n").strip()):
        lines = group.splitlines()
        if len(lines)<3 or not lines[0].isdigit():
            return ""
        times = re.fullmatch(fmt + " --> " + fmt, lines[1].strip())
        if not times:
            return ""
        start, stop = map(seconds, times.groups())
        if start < previous or not start < stop <= duration+0.1:
            return ""
        previous = start
        phrase = _speech_text(" ".join(lines[2:]))
        if phrase:
            out.append(video_review.stamp(start)+" · "+phrase)
    return "\n".join(out)


def _speech(folder, fmt, deadline, index):
    args = ["-nostdin", *_input(fmt), "-map", f"0:{index}", "-vn", "-sn", "-dn",
            "-t", str(_SECONDS), "-ac", "1", "-ar", str(_RATE), "-c:a", "pcm_s16le", "-f", "s16le", "pipe:1"]
    pcm = _run(folder, "ffmpeg.exe", args, deadline, 25, _RATE * 2 * _SECONDS)
    if not pcm or len(pcm) % 2:
        raise ValueError(_ERROR)
    if not pcm.strip(b"\0"):
        return ""
    with wave.open(str(folder / "speech.wav"), "wb") as stream:
        stream.setparams((1, 2, _RATE, 0, "NONE", "not compressed"))
        stream.writeframes(pcm)
    args = ["-m", _tool("ggml-base.bin"), "-f", "speech.wav", "-l", "auto",
            "-ng", "-t", "4", "-np", "-osrt", "-of", "speech"]
    raw = _run(folder, "whisper-cli.exe", args, deadline, 135, 128 * 1024)
    path = folder / "speech.srt"
    if (path.is_file() and path.resolve()==path and path.stat().st_nlink==1
            and 0 < path.stat().st_size <= 256 * 1024):
        timed = _timed_speech(path.read_text(encoding="utf-8-sig"), len(pcm)/(2*_RATE))
        if timed:
            return timed
    fallback = re.sub(r"(?m)^\s*\[\d\d:\d\d:\d\d\.\d{3} --> \d\d:\d\d:\d\d\.\d{3}\]", "",
                      raw.decode("utf-8-sig"))
    return _speech_text(fallback)


def _inspect(folder, fmt, opts, deadline):
    tracks, duration = _probe(folder, fmt, deadline)
    frames, transcript, truncated = [], "", False
    if "video" in tracks:
        index, length = tracks["video"]
        frames = _frames(folder, fmt, deadline, index, length or duration, opts)
        if not frames and (opts['visual'] or 'audio' not in tracks):
            raise ValueError(_ERROR)
    if "audio" in tracks and not opts['visual']:
        index, length = tracks["audio"]
        try:
            transcript = _speech(folder, fmt, deadline, index)
            truncated = (length or duration) > _SECONDS or len(transcript) > _LIMIT
        except (ValueError, OSError, subprocess.SubprocessError, wave.Error):
            if not frames:
                raise
            truncated = True
    return {"transcript": transcript[:_LIMIT], "frames": frames,
            "duration": float(duration), "truncated": truncated}


def _overview(folder, fmt, options, deadline):
    """Contact sheets for a project reviewer. Timestamps refer to cells, not detected actions."""
    tracks, duration = _probe(folder, fmt, deadline)
    index, length = tracks["video"]
    length = length or duration
    times = options["at"]
    start, end = (0, length) if not times else (times[0], min(length, times[-1]))
    if (times and len(times) != 2) or not 0 <= start < end <= length:
        raise ValueError(_ERROR)
    count = min(6, max(1, math.ceil((end-start)/52)))
    window = (end-start)/count
    frames=[]
    for n in range(count):
        stamp = start + n * window
        args = ["-nostdin","-ss",f"{stamp:.6f}",*_input(fmt),"-map",f"0:{index}",
                "-an","-sn","-dn","-frames:v","1","-threads","1","-filter_threads","1",
                "-vf",f"setpts=PTS-STARTPTS,fps={16/window:.9f}:round=near,"
                      "scale=320:180:force_original_aspect_ratio=decrease:force_divisible_by=2,"
                      "pad=320:180:(ow-iw)/2:(oh-ih)/2,setsar=1,tile=4x4:nb_frames=16",
                "-c:v","mjpeg","-q:v","3","-f","image2pipe","pipe:1"]
        image = _run(folder,"ffmpeg.exe",args,deadline,45,1024 * 1024)
        if not image.startswith(b"\xff\xd8\xff") or not image.endswith(b"\xff\xd9"):
            raise ValueError(_ERROR)
        frames.append((stamp,image))
    return {"frames":frames,"duration":length,"transcript":"","truncated":False}


def inspect_local_clip(source, suffix, options, *, sheets=False):
    """Stream from the isolated worker's pipe, never a path from a chat or a decoder."""
    if suffix not in CLIP_FORMATS:
        raise ValueError(_ERROR)
    header = source.read(32)
    fmt = _format(header, suffix)
    with TemporaryDirectory(prefix="roy-disk-") as temp:
        folder = Path(temp)
        size = len(header)
        with (folder / "input.bin").open("xb") as target:
            target.write(header)
            while chunk := source.read(1024 * 1024):
                size += len(chunk)
                if size > DISK_CLIP_BYTES:
                    raise ValueError(_ERROR)
                target.write(chunk)
        inspect = _overview if sheets else _inspect
        return inspect(folder, fmt, video_review.checked(options), time.monotonic() + 150)


def analyze(data: bytes, suffix: str, *, options=None, local_clip=False) -> dict:
    """Вернуть речь и распределённые по всей записи JPEG. Никаких обращений в чат."""
    opts = video_review.checked(options)
    fmt = _format(data, suffix, local_clip=local_clip)
    deadline = time.monotonic() + 180
    try:
        with TemporaryDirectory(prefix="roy-media-") as temp:
            folder = Path(temp)
            (folder / "input.bin").write_bytes(data)
            return _inspect(folder, fmt, opts, deadline)
    except (OSError, ValueError, TypeError, KeyError, AttributeError, OverflowError,
            RecursionError, subprocess.SubprocessError, wave.Error):
        raise ValueError(_ERROR) from None
