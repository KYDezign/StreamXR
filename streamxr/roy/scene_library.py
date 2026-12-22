"""Локальный подбор фрагментов из ранее сохранённых открытых публикаций."""
from hashlib import sha256
import json
import os
from pathlib import Path
import stat
from urllib.parse import urlsplit

from . import attention, public_search, research, scene_research, web_reader


def _read(path, allowed):
    try:
        info = path.lstat()
    except OSError:
        return None
    if (scene_research._linked(info) or not stat.S_ISREG(info.st_mode) or info.st_nlink != 1
            or not 0 < info.st_size <= scene_research._FILE_BYTES):
        return None
    research._permitted(allowed)
    try:
        with path.open("rb") as stream:
            if not os.path.samestat(info, os.fstat(stream.fileno())):
                return None
            raw = stream.read(scene_research._FILE_BYTES + 1)
        if len(raw) != info.st_size:
            return None
        return json.loads(raw.decode("utf-8-sig"))
    except (OSError, ValueError, RecursionError):
        return None


def _body(paragraphs):
    # Очищаем до выделения фрагментов, чтобы граница окна не разрезала адрес или инструкцию.
    lines = []
    for paragraph in paragraphs:
        if not isinstance(paragraph, str):
            continue
        for line in web_reader._visible(paragraph).splitlines():
            if (attention._safe(line, scene_research._FILE_BYTES) and not public_search._SPAM.search(line)
                    and not web_reader._WALL.search(line)):
                lines.append(line)
    return " ".join(lines)


def _candidate(row, query, terms):
    if not isinstance(row, dict) or not isinstance(row.get("paragraphs"), list):
        return None
    url = scene_research._url(row.get("url"))
    title = scene_research._clean(row.get("title"), 180)
    if not url or not title or urlsplit(url).hostname == "news.google.com":
        return None
    text = _body(row["paragraphs"])
    if not text or scene_research._key(text) == scene_research._key(title):
        return None
    # Окна перекрываются, поэтому совпадения на стыках абзацев и далеко от начала не теряются.
    title_hits = terms & public_search._terms(title)
    best = None
    for start in range(0, len(text), 1000):
        piece = text[start:start + 1600].strip()
        hits = terms & public_search._terms(piece)
        if not hits or not research._related(query, title, piece):
            continue
        score = (len(hits), query.casefold() in piece.casefold(), len(title_hits), len(piece))
        if best is None or score > best[0]:
            best = score, piece
    if not best:
        return None
    excerpt = scene_research._clean(best[1], 1600)
    if not excerpt or not research._related(query, title, excerpt):
        return None
    return best[0], dict(url=url, title=title, kind="reference", excerpt=excerpt,
                         sha256=sha256(text.encode("utf-8")).hexdigest())


def related(root, query, allowed, *, limit=8):
    """Поиск в 00.json…99.json разрешённого каталога «Референсы». Не обращается к сети."""
    research._permitted(allowed)
    query = research.projection({"question": query}, "search", query)
    terms = public_search._terms(query)
    if not terms or scene_research._PRIVATE_TOPIC.search(query) or type(limit) is not int or limit <= 0:
        return []
    try:
        root = Path(root)
        if (not root.is_absolute() or root.name.casefold() != "референсы" or ".." in root.parts
                or root.anchor.startswith(("\\\\", "//"))
                or any(scene_research._linked(p.lstat()) for p in (*reversed(root.parents), root))
                or not root.is_dir()):
            return []
    except (OSError, ValueError, TypeError):
        return []
    candidates = []
    for index in range(100):
        row = _read(root / f"{index:02d}.json", allowed)
        if row is not None:
            research._permitted(allowed)
            candidate = _candidate(row, query, terms)
            if candidate:
                candidates.append(candidate)
    result, urls, hashes = [], set(), set()
    for _, item in sorted(candidates, key=lambda pair: pair[0], reverse=True):
        url = scene_research._identity(item["url"])
        if url in urls or item["sha256"] in hashes:
            continue
        urls.add(url)
        hashes.add(item["sha256"])
        result.append(dict(id=f"S{len(result)+1}", **item))
        if len(result) >= min(limit, scene_research._LIMIT):
            break
    research._permitted(allowed)
    return result
