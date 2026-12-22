"""Подбор открытых источников Роем. Результат — недоверенные данные для анализа без инструментов."""
from contextlib import closing
from hashlib import sha256
from http.client import HTTPException
from itertools import islice
import json
import os
from pathlib import Path
import re
import stat
import threading
from time import monotonic
import unicodedata
from urllib.parse import unquote, urlsplit

from . import attention, public_search, reconstruction, research, web_reader

_LIMIT = 15
_READS = 8
_SECONDS = 45
_SLOTS = threading.BoundedSemaphore(3)
_FILE_BYTES = 192 * 1024
_PERSONAL = re.compile(
    r"(?i)(?:^|[./_-])(?:users?|profile[s]?|members?|personal|private|people|contacts?|"
    r"mail|inbox|chat|messages?|signin|signup|password|панель|профиль|контакты)(?:$|[./_-])")
_SOCIAL = re.compile(r"(?i)(?:^|\.)(?:vk\.com|facebook\.com|instagram\.com|linkedin\.com|"
                     r"telegram\.me|wa\.me|x\.com|twitter\.com|ok\.ru|tiktok\.com)$")
_PRIVATE_TOPIC = re.compile(r"(?i)\b(?:private|confidential|email|address|phone|passport|"
                            r"profile|личн\w*|персональн\w*|профил\w*|почт\w*)\b|\w\.[a-zа-яё]")


def _url(value):
    # A news feed item may only contribute its headline, never an article or a fetch target.
    if isinstance(value,str) and re.fullmatch(r"https://news\.google\.com/rss/articles/[\w-]{12,500}(?:\?oc=\d+)?",value):
        return value.partition("?")[0]
    # Те же ограничения, что для прямого чтения по поручению владельца.
    if not isinstance(value, str) or not 1 <= len(value) <= 1536:
        return ""
    # Процентное кодирование кириллицы удлиняет исходную строку. Проверяем и
    # декодированный адрес (до 500 символов), и фактическую цель HTTPS.
    try:
        clean = unquote(value, errors="strict")
        if (not clean or research._direct(clean) != clean or re.search(r"(?i)%2f", value)
                or not value.startswith("https://")):
            return ""
        url = web_reader._url(value)
    except ValueError:
        return ""
    parts = urlsplit(value)
    path = unquote(parts.path)
    if (path.startswith("//") or "." in path.split("/") or _SOCIAL.search(parts.hostname)
            or _PERSONAL.search(parts.hostname + path)):
        return ""
    return url if len(url) <= 1536 else ""


def _key(text):
    return " ".join(re.findall(r"[^\W_]+", unicodedata.normalize("NFKC", text).casefold()))


def _identity(url):
    parts = urlsplit(url)
    return parts.hostname.removeprefix("www."), unquote(parts.path).rstrip("/").casefold()


def _clean(value, limit):
    if not isinstance(value, str):
        return ""
    text = web_reader._visible(value[:12000])
    lines = [line for line in text.splitlines() if attention._safe(line, 12000)]
    text = " ".join(lines)[:limit].strip()
    if (not text or public_search._SPAM.search(text) or web_reader._WALL.search(text)
            or web_reader._INJECTION.search(text) or not attention._safe(text, limit)):
        return ""
    return text


def _source(query, url, title, body, kind):
    if not url or not title or not research._related(query, title, body, urlsplit(url).hostname):
        return None
    if not body or _key(body) == _key(title):
        kind, body = "title", ""
    return dict(url=url, title=title, kind=kind, excerpt=body[:1600],
                sha256=sha256((body or title).encode("utf-8")).hexdigest())


def _call(operation, arg, allowed, deadline):
    """Проверка разрешения остаётся в потоке владельца. DNS может пережить тайм-аут сокета."""
    research._permitted(allowed)
    if monotonic() >= deadline or not _SLOTS.acquire(blocking=False):
        return None
    done = threading.Event()
    result = None

    def run():
        nonlocal result
        try:
            result = operation(arg)
        except (OSError, ValueError, TypeError, HTTPException, OverflowError):
            result = None
        finally:
            _SLOTS.release()
            done.set()

    try:
        threading.Thread(target=run, daemon=True, name="roy-scene-source").start()
    except RuntimeError:
        _SLOTS.release()
        return None
    while True:
        ready = done.wait(max(0, min(0.25, deadline - monotonic())))
        research._permitted(allowed)
        if monotonic() >= deadline:
            return None
        if ready:
            return result


def _online(query, allowed, deadline, terms=None, *, deferred=()):
    # Только утверждённые слова и фиксированные направления. Выдача не меняет запросы.
    search_end = min(deadline, monotonic() + 18)
    groups = []
    for facet in terms or ("", *reconstruction.FACETS):
        if monotonic() >= search_end:
            break
        term = facet if terms else (query + " " + facet).strip()
        rows = _call(public_search.lookup, term, allowed, search_end)
        group = []
        for row in rows[:4] if isinstance(rows, list) else ():
            if not isinstance(row, dict):
                continue
            item = _source(query, _url(row.get("url")), _clean(row.get("title"), 180),
                           _clean(row.get("snippet"), 480), "snippet")
            if item:
                group.append(item)
        groups.append(group)

    seen, titles, hosts = set(), set(), set()
    first, rest = [], []
    for pos in range(4):
        for group in groups:
            if pos >= len(group):
                continue
            item = group[pos]
            key, title = _identity(item["url"]), _key(item["title"])
            if key in seen or title in titles:
                continue
            seen.add(key)
            titles.add(title)
            (rest if key[0] in hosts else first).append(item)
            hosts.add(key[0])

    for i, item in enumerate(first + rest):
        if urlsplit(item["url"]).hostname=="news.google.com":
            item=_source(query,item['url'],item['title'],"","title")
        elif item["url"] not in deferred and i < _READS and monotonic() < deadline:
            page = _call(web_reader.read, item["url"], allowed, deadline)
            if isinstance(page, dict):
                url = _url(page.get("url"))
                text = page.get("text")
                if not url:
                    continue
                if (isinstance(text, str) and len(text) <= 12000
                        and page.get("sha256") == sha256(text.encode("utf-8", "replace")).hexdigest()):
                    body = _clean(text, 12000)
                    if body:
                        title = _clean(page.get("title"), 180) or item["title"]
                        item = _source(query, url, title, body, "page")
        if item:
            yield item


def _linked(info):
    return stat.S_ISLNK(info.st_mode) or bool(getattr(info, "st_file_attributes", 0)
                                              & stat.FILE_ATTRIBUTE_REPARSE_POINT)


def _references(query, directory, allowed, deadline, *, approved=(), matches=None):
    # Каталог задаёт локальный вызывающий код. Только NN.json, без обхода дерева и перехода по ссылкам.
    try:
        root = Path(directory)
        if (not root.is_absolute() or root.anchor.startswith(("\\\\", "//")) or ".." in root.parts
                or any(_linked(p.lstat()) for p in (*reversed(root.parents), root))
                or not root.is_dir()):
            return
    except (OSError, ValueError, TypeError):
        return
    opened = 0
    for number in range(100):
        if opened >= 60 or monotonic() >= deadline:
            break
        path = root / f"{number:02d}.json"
        try:
            info = path.lstat()
        except OSError:
            continue
        if (_linked(info) or not stat.S_ISREG(info.st_mode) or info.st_nlink != 1
                or not 0 < info.st_size <= _FILE_BYTES):
            continue
        research._permitted(allowed)
        try:
            opened += 1
            with path.open("rb") as f:
                if not os.path.samestat(info, os.fstat(f.fileno())):
                    continue
                raw = f.read(_FILE_BYTES + 1)
            if len(raw) != info.st_size:
                continue
            row = json.loads(raw.decode("utf-8-sig"))
        except (OSError, ValueError, RecursionError):
            continue
        if not isinstance(row, dict):
            continue
        url, paragraphs = _url(row.get("url")), row.get("paragraphs", [])
        if not url or not isinstance(paragraphs, list):
            continue
        text = "\n".join(p for p in paragraphs[:100] if isinstance(p, str))
        if urlsplit(url).hostname == "news.google.com":
            text = ""
        item = _source(query, url, _clean(row.get("title"), 180), _clean(text, 12000), "reference")
        if item:
            if matches is not None and row["url"] in approved and urlsplit(url).hostname != "news.google.com":
                matches.setdefault(url, set()).add(query)
            yield item


def _read_fresh(url):
    """Один GET по одобренному адресу. Любой редирект требует нового разрешённого адреса."""
    if not url or _url(url) != url or urlsplit(url).hostname == "news.google.com":
        return None
    parts = urlsplit(url)
    deadline = monotonic() + web_reader._TIMEOUT
    ip = web_reader._address(parts.hostname)
    remaining = deadline - monotonic()
    if remaining <= 0:
        return None
    with closing(web_reader._Pinned(parts.hostname, ip, min(4, remaining))) as conn:
        conn.request("GET", parts.path, headers={"User-Agent": "StreamXR-Roy/1.0", "Accept-Encoding": "identity",
                                                "Accept": "text/html, text/plain, application/xhtml+xml",
                                                "Cache-Control": "no-cache"})
        with closing(conn.getresponse()) as response:
            kind = response.getheader("Content-Type", "")
            size = response.getheader("Content-Length")
            if (response.status != 200 or response.getheader("Content-Encoding", "identity") != "identity"
                    or kind.split(";")[0].strip().lower() not in ("text/html", "application/xhtml+xml", "text/plain")
                    or size is not None and not 0 < int(size) <= web_reader._LIMIT):
                return None
            raw = response.read(web_reader._LIMIT + 1)
            if len(raw) > web_reader._LIMIT or size is not None and len(raw) != int(size):
                return None
    return web_reader._extract(raw, kind, url)


def _refresh(matches, allowed, deadline):
    for url, topics in list(matches.items())[:_READS]:
        if monotonic() >= deadline:
            break
        page = _call(_read_fresh, url, allowed, min(deadline, monotonic() + web_reader._TIMEOUT))
        if not isinstance(page, dict) or page.get("url") != url:
            continue
        text = page.get("text")
        if (not isinstance(text, str) or len(text) > 12000
                or sha256(text.encode("utf-8", "replace")).hexdigest() != page.get("sha256")):
            continue
        body, title = _clean(text, 12000), _clean(page.get("title"), 180)
        if len(body) < 40 or _key(body) == _key(title):
            continue
        for topic in sorted(topics):
            item = _source(topic, url, title, body, "page")
            if item:
                yield item
                break


def collect(query, allowed, reference_dir=None, *, terms=None, fresh_urls=None):
    """До 15 источников. SHA-256 относится к полному очищенному тексту или единственному заголовку.

    page — прочитано сейчас, reference — сохранённые публичные абзацы, snippet и title — выдача.
    Для повторного чтения нужны одобренные fresh_urls и буквальное совпадение с адресом
    подходящего материала из каталога. Не более восьми адресов, без переходов по редиректам.
    """
    research._permitted(allowed)
    query = research.projection({"question": query}, "search", query)
    if not query or _PRIVATE_TOPIC.search(query) or not public_search._terms(query):
        return []
    deadline = monotonic() + _SECONDS
    approved = {}
    if reference_dir is not None and isinstance(fresh_urls, (list, tuple, set, frozenset)):
        # Ограничиваем чтения по фактическим совпадениям, а не по позиции в списке.
        for raw in islice(fresh_urls, 100):
            url = _url(raw)
            if url and urlsplit(url).hostname != "news.google.com":
                approved[raw] = url
    online_end = deadline - min(16, _SECONDS / 3) if approved else deadline
    candidates = list(_online(query, allowed, online_end, terms, deferred=set(approved.values())))
    if reference_dir is not None and monotonic() < deadline:
        matches = {}
        aliases = {t.split()[0] for t in terms or () if t.split() and t.split()[0].isupper()
                   and len(t.split()[0]) >= 3}
        for topic in (query, *sorted(aliases)):
            candidates.extend(_references(topic, reference_dir, allowed, deadline, approved=approved, matches=matches))
        candidates[:0] = _refresh(matches, allowed, deadline)
    priority = {"page": 0, "reference": 1, "snippet": 2, "title": 3}
    urls, titles, bodies, result = set(), set(), set(), []
    for row in sorted(candidates, key=lambda r: priority[r["kind"]]):
        url, title = _identity(row["url"]), _key(row["title"])
        body = _key(row["excerpt"])
        if url in urls or title in titles or (len(body) >= 40 and body in bodies):
            continue
        urls.add(url)
        titles.add(title)
        bodies.add(body)
        result.append(dict(id=f"S{len(result) + 1}", **row))
        if len(result) == _LIMIT:
            break
    research._permitted(allowed)
    return result
