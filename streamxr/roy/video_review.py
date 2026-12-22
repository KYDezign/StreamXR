"""Local video sampling. Only numeric options cross the isolated worker boundary."""
import math
import re
import time

MAX_FRAMES = 8
_TIMESTAMP = re.compile(r"(?<![\d:])(?:(\d{1,2}):)?(\d{1,3}):([0-5]\d)(?:[.,](\d{1,3}))?(?![\d:])")
_DETAIL = re.compile(r"(?i)\b(?:ракурс\w*|монтаж\w*|сборк\w*|контур\w*|раскадров\w*|визуальн\w*|"
                     r"покадров\w*|детально|подробно|сверху|сбоку|blender|3d|3д|таймкод\w*)\b")
_VISUAL = re.compile(r"(?i)\b(?:без (?:звука|речи|аудио|расшифровки)|только (?:визуально|кадры|изображение|картинку))\b")


def options(question):
    stamps = []
    for h, m, s, frac in _TIMESTAMP.findall(question[:1800]):
        t = int(h or 0) * 3600 + int(m) * 60 + int(s) + int((frac + "000")[:3])/1000
        if t < 86400 and t not in stamps and (not h or int(m) < 60):
            stamps.append(t)
        if len(stamps) == 4:
            break
    return {"at": stamps, "deep": bool(_DETAIL.search(question)), "visual": bool(_VISUAL.search(question))}


def checked(value):
    if value is None:
        return {"at": [], "deep": False, "visual": False}
    if (type(value) is not dict or set(value) != {"at", "deep", "visual"}
            or type(value["visual"]) is not bool or type(value["deep"]) is not bool
            or type(value["at"]) is not list or len(value["at"]) > 4
            or any(type(t) not in (int, float) or not math.isfinite(t) or not 0 <= t < 86400
                   for t in value["at"])):
        raise ValueError("Недопустимый диапазон видео")
    return value


def stamp(t):
    m, s = divmod(round(t * 1000), 60000)
    value = f"{m:02}:{s//1000:02}"
    return value if s % 1000 == 0 else (value + f".{s%1000:03}").rstrip("0")


def targets(length, opts, thumbnail, deadline):
    """Cover both ends, then prefer unseen views. No full decode of a long movie."""
    count = MAX_FRAMES if opts["deep"] else 4
    chosen = []
    def add(t):
        t = round(t, 3)
        if 0 <= t < length and len(chosen) < count and t not in chosen:
            chosen.append(t)
    for t in opts["at"]:
        add(t)
    if len(chosen) >= count:
        return sorted(chosen)
    probes = min(24 if opts["deep"] else 12, max(4, int(length * 3)))
    samples = {}
    # Spread early probes across the entire clip even if the decoder is slow.
    positions = [0, probes-1, probes//2, *range(1,probes-1)]
    times = [*chosen, *(round(length * (i + .4) / probes, 3) for i in dict.fromkeys(positions))]
    for t in dict.fromkeys(times):
        if time.monotonic() >= deadline:
            break
        try:
            gray = thumbnail(t)
        except (ValueError, OSError):
            continue
        if t < length and len(gray) == 32 * 18 and 6 < sum(gray) / len(gray) < 248:
            samples[t] = gray
    if len(samples) >= 3:
        def distinct(t, seen):
            return all(sum(abs(a-b) for a,b in zip(samples[t], old)) >= 3 * len(old) for old in seen)
        for t in (min(samples), max(samples)):
            if not opts["deep"] or distinct(t, [samples[t0] for t0 in chosen if t0 in samples]):
                add(t)
        while len(chosen) < count:
            seen = [samples[t] for t in chosen if t in samples]
            def score(t):
                change = min((sum(abs(a-b) for a,b in zip(samples[t], old)) / len(old)
                              for old in seen), default=0)
                spread = min(abs(t-c) for c in chosen) / length
                return min(change, 64) + 32 * spread
            left = [t for t in samples if all(abs(t-c) > length/(probes*2) for c in chosen)]
            if opts["deep"]:
                left = [t for t in left if distinct(t, seen)]
                if not left:
                    return sorted(chosen)
            if not left:
                break
            candidate = max(left, key=score)
            add(candidate)
    for part in (0, .91, .32, .64, .16, .48, .8, .97):
        add(length * part)
    return sorted(chosen)


def timed_notes(frames, question, describe, check, secret):
    notes, failed, seen = [], [], {}
    prompt = ("Опиши только видимое. Сначала опиши, куда уходят длинные ряды. Вдоль линии в глубину — вероятный торец, поперёк кадра — бок. Если ось не видна, напиши «ракурс неясен». "
              "Кратко опиши силуэт, положение частей относительно друг друга, видимые действия и надписи. "
              "Не угадывай скрытые части, размеры и направление движения по одному кадру. " + question[:800])
    for seconds, image in frames:
        check()
        if image not in seen:
            try:
                obs = describe(image, prompt)
            except (ValueError, OSError):
                obs = ""
            seen[image] = " ".join(obs.split()) if obs and not secret.search(obs) else ""
        check()
        if seen[image]:
            notes.append(f"{stamp(seconds)} · {seen[image][:390]}")
        else:
            failed.append(stamp(seconds))
    return notes, failed
