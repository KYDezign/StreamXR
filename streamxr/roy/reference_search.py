"""Справочный поиск по открытым API Википедии, MDN и Microsoft Learn."""
from contextlib import closing
from http.client import HTTPException, HTTPSConnection
import json
import re
from time import monotonic
from urllib.parse import quote, unquote, urlencode, urlsplit

from . import public_search, web_reader


_LIMIT = 256 * 1024
_MDN = "developer.mozilla.org"
_LEARN = "learn.microsoft.com"
_WEB = re.compile(r"(?i)\b(?:html|css|javascript|js|dom|http|https|web|браузер\w*|веб\w*)\b")


def _providers(query):
    russian = bool(re.search("[а-яё]", query, re.I))
    wiki = "ru.wikipedia.org" if russian else "en.wikipedia.org"
    yield wiki, "/w/rest.php/v1/search/page?" + urlencode({"q":query, "limit":6})
    mdn = (_MDN, "/api/v1/search?" + urlencode({
        "q":query, "locale":"ru" if russian else "en-US", "size":6}))
    learn = (_LEARN, "/api/search?" + urlencode({
        "search":query, "locale":"ru-ru" if russian else "en-us", "$top":6,
        "$filter":"category eq 'Documentation'"}))
    yield from ((mdn, learn) if _WEB.search(query) else (learn, mdn))


def _request(host, path, timeout):
    with closing(HTTPSConnection(host, timeout=timeout)) as conn:
        conn.request("GET", path, headers={"Accept":"application/json","User-Agent":"StreamXR-Roy/1.0"})
        with closing(conn.getresponse()) as response:
            if response.status != 200:
                return {}
            raw = response.read(_LIMIT + 1)
    if len(raw) > _LIMIT:
        return {}
    return json.loads(raw)


def _records(host, data, terms):
    if not isinstance(data, dict):
        return []
    field = {_MDN:"documents", _LEARN:"results"}.get(host, "pages")
    rows = data.get(field)
    if not isinstance(rows, list):
        return []
    hits, seen = [], set()
    for row in rows[:6]:
        if not isinstance(row, dict):
            continue
        try:
            if host == _MDN:
                url, snippet = "https://" + host + row["mdn_url"], row["summary"]
                if not re.match(r"^/(?:ru|en-US)/docs/",row["mdn_url"],re.I):
                    continue
            elif host == _LEARN:
                url, snippet = row["url"], row["description"]
                if not re.match(r"^https://learn\.microsoft\.com/(?:ru-ru|en-us)/(?!answers/)",url,re.I):
                    continue
            else:
                key = row["key"]
                if not re.fullmatch(r"[\w.()+,’'-]+", key):
                    continue
                url = "https://" + host + "/wiki/" + quote(key, safe="()+")
                snippet = row.get("excerpt") or row["description"]
            parts = urlsplit(url)
            path = unquote(parts.path, errors="strict")
            if (not public_search._safe_link(url) or parts.netloc != host or parts.query or parts.fragment
                    or ".." in path.split("/") or re.search(r"[%?#:]", path)):
                continue
            title = public_search._text(row["title"],175)
            excerpt = public_search._text(snippet,480)
        except (ValueError, KeyError, TypeError, AttributeError):
            continue
        text = title + " " + excerpt
        if (not title or not excerpt or url in seen or title.casefold() in seen
                or public_search._SPAM.search(text) or web_reader._INJECTION.search(text)):
            continue
        matches = terms & public_search._terms(text)
        if len(matches) < min(2, len(terms)) or any("." in word for word in terms - matches):
            continue
        if host in (_LEARN, _MDN) and not terms.intersection(public_search._terms(title)):
            continue
        seen.update((url,title.casefold()))
        hits.append({"title":title,"url":url,"snippet":excerpt})
        if len(hits) == 4:
            break
    return hits


def lookup(query: str) -> list[dict]:
    """Запрашивает ключевые слова без истории. Возвращаемые ссылки здесь не открываются."""
    from .research import public
    if (not isinstance(query, str) or not re.fullmatch(r"[\w .+'’\-]{2,100}",query)
            or "_" in query or not public(query)):
        return []
    query = " ".join(query.split())
    terms = public_search._terms(query)
    if not terms:
        return []
    deadline = monotonic() + 8
    for host,path in _providers(query):
        remaining = deadline - monotonic()
        if remaining <= 0:
            break
        try:
            data = _request(host, path, min(remaining, 3))
            if monotonic() > deadline:
                break
            hits = _records(host, data, terms)
            if hits:
                return hits
        except (HTTPException, OSError, ValueError, RecursionError):
            continue
    return []
