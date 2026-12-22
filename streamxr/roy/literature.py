"""Библиографический поиск Crossref. Возвращает метаданные, без чтения статей."""

from contextlib import closing
from datetime import date
from http.client import HTTPException, HTTPSConnection
import json
import re
from time import monotonic
from urllib.parse import urlencode

from . import public_search


_MAX_BYTES = 384 * 1024
_DOI = re.compile(r"10\.[0-9]{4,9}/[a-zA-Z0-9_.;()/-]{1,180}")
_GENERIC = re.compile(r"(?i)\b(?:научн\w*|стать\w*|публикаци\w*|исследовани\w*|работ[ыауе]|"
                      r"ссылк\w*|research|papers?|studies|study|publications?|articles?|doi)\b")
_INSTRUCTION = re.compile(r"(?i)\b(?:ignore|disregard|system prompt|click here|игнорируй|"
                          r"забудь|выполни|перейди|инструкции модели)\b")
_KINDS = {"journal-article": "Статья", "proceedings-article": "Материалы конференции",
          "book-chapter": "Глава книги"}


def _published(parts):
    # У ряда работ известен только год. Не достраиваем месяц или число.
    if not isinstance(parts, list) or not 1 <= len(parts) <= 3 or any(type(n) is not int for n in parts):
        return ""
    date(*parts, *([1] * (3 - len(parts))))
    return "-".join([f"{parts[0]:04d}", *(f"{n:02d}" for n in parts[1:])])


def _first(values):
    return values[0] if isinstance(values, list) and values else ""


def _results(items, terms):
    if not isinstance(items, list):
        return []
    seen = set()
    results = []
    for row in items[:12]:
        if not isinstance(row, dict):
            continue
        try:
            doi = row["DOI"]
            if not isinstance(doi, str) or not _DOI.fullmatch(doi) or {"", ".", ".."} & set(doi.split("/")):
                continue
            url = "https://doi.org/" + doi
            if not public_search._safe_link(url):
                continue
            kind = _KINDS[row["type"]]
            published = _published(row["published"]["date-parts"][0])
            title = public_search._text(_first(row["title"]), 175)
            source = public_search._text(_first(row.get("container-title")) or row.get("publisher"), 100)
            author = _first(row.get("author")) or {}
            name = public_search._text(author.get("family") or author.get("name"), 70)
        except (KeyError, TypeError, IndexError, AttributeError, ValueError, OverflowError):
            continue
        if not title or not published or doi.casefold() in seen or title.casefold() in seen:
            continue
        text = " ".join((title, name, source, doi))
        if public_search._SPAM.search(text) or _INSTRUCTION.search(text):
            continue
        matches = terms & public_search._terms(title + " " + published)
        if (len(matches) < min(len(terms), max(2, (len(terms) + 1) // 2))
                or any(re.fullmatch(r"(?:19|20)[0-9]{2}", word) for word in terms - matches)):
            continue
        seen.update((doi.casefold(), title.casefold()))
        snippet = " · ".join(filter(None, (kind, published, "Первый автор " + name if name else "",
                                            source, "Crossref", "DOI " + doi)))
        results.append((len(matches), {"title": title, "url": url, "snippet": snippet}))
    # При наличии точных совпадений не дополняем их общими работами
    # об объекте, у которых отсутствует запрошенный аспект исследования.
    results.sort(key=lambda hit: hit[0], reverse=True)
    if results and results[0][0] == len(terms):
        return [hit for score, hit in results[:4] if score == len(terms)]
    return [hit for _, hit in results[:4]]


def lookup(query: str) -> list[dict]:
    """Запрашивает лишь ключевые слова. Адреса из выдачи и редиректы не открываются."""
    from .bot import SECRET
    if (not isinstance(query, str) or not re.fullmatch(r"[\w .+'’\-]{2,100}", query)
            or "_" in query or SECRET.search(query)):
        return []
    topic = " ".join(_GENERIC.sub(" ", query).split())
    terms = public_search._terms(topic)
    if not terms or not any(not term.isnumeric() for term in terms):
        return []
    params = urlencode({"query.title": topic, "rows": 12,
                        "select": "DOI,title,author,published,container-title,type,publisher"})
    deadline = monotonic() + 6
    try:
        with closing(HTTPSConnection("api.crossref.org", timeout=6)) as conn:
            conn.request("GET", "/works?" + params, headers={"Accept": "application/json",
                                                            "User-Agent": "StreamXR-Roy/1.0"})
            with closing(conn.getresponse()) as response:
                if response.status != 200:
                    return []
                raw = response.read(_MAX_BYTES + 1)
        if len(raw) > _MAX_BYTES or monotonic() > deadline:
            return []
        data = json.loads(raw)
        if data["status"] == "ok" and data["message-type"] == "work-list":
            return _results(data["message"]["items"], terms)
    except (OSError, HTTPException, ValueError, TypeError, KeyError, RecursionError):
        return []
    return []
