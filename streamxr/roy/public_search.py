"""Публичная выдача для Роя. Принимает только уже проверенный запрос, без истории."""
from contextlib import closing
from html import unescape
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from http.client import HTTPException, HTTPSConnection
import re
import time
from urllib.parse import quote_plus, unquote, urlsplit
from xml.etree import ElementTree

_MAX_BYTES = 384 * 1024
_BING = ("www.bing.com", "/search?format=rss&q={}")
_NEWS = ("news.google.com", "/rss/search?hl=ru&gl=RU&ceid=RU:ru&q={}")
_HOST = re.compile(r"(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}", re.I | re.ASCII)
_BAD_HOST = re.compile(r"(?:^|\.)(?:localhost|local|internal|onion|invalid|lan|home|test|arpa|"
                       r"t\.me|bit\.ly|tinyurl\.com|goo\.gl|is\.gd|t\.co|clck\.ru|vk\.cc|nip\.io|sslip\.io)$", re.I)
_UNSAFE = re.compile(r'[\x00-\x1f\x7f\u200b-\u200f\u202a-\u202e\u2066-\u2069\\<>"@]')
_SPAM = re.compile(r"\b(?:казино|букмекер\w*|промокод\w*|casino|betting|porn|viagra|"
                   r"ignore previous|игнорируй предыдущие)\b", re.I)
_SKIP = frozenset(("the for how why what with from are and find search web internet online site "
                   "official version latest news today current release information documentation "
                   "как что где когда это или про для какие какая какой найди поищи поиск интернете "
                   "сети новости последняя свежие сегодня сайт официальный версия документация").split())


def _terms(text):
    words = re.findall(r"[а-яa-z0-9]{2,}(?:\.\d+)*|\d+(?:\.\d+)+", text.casefold().replace("ё", "е"))
    # Для русских слов учитываем типичные окончания («Москва», «Москве»).
    return {re.sub(r"(?<=[а-я]{4})(?:ами|ом|ем|ой|[аеиоуыюя])$", "", w)
            for w in words if w not in _SKIP and (len(w) >= 3 or w.isascii() or w in {"ии","рф","ес","вс"})}


def _safe_link(url):
    if not url.startswith("https://") or len(url) > 512 or re.search(r"\s", url):
        return False
    if _UNSAFE.search(unquote(url)) or re.search(r"(?i)(?:[?&](?:url|redirect|target|token|key)=|\.exe\b)", url):
        return False
    host = urlsplit(url).netloc
    return bool(_HOST.fullmatch(host) and not _BAD_HOST.search(host))


def _text(value, limit):
    value = unescape((value or "")[:2048])
    value = re.sub(r"<[^>]*>|(?:https?://|tg://|@)\S+", " ", value, flags=re.I)
    return " ".join(_UNSAFE.sub(" ", value).split())[:limit]


def _results(raw, terms, news, query, *, fresh=False):
    xml = raw.decode("utf-8")
    if "<!DOCTYPE" in xml or "<!ENTITY" in xml or "\x00" in xml:
        return []
    hits = []
    seen = set()
    for item in ElementTree.fromstring(xml).findall("./channel/item")[:100]:
        link = item.findtext("link", "")
        try:
            if not _safe_link(link):
                continue
        except ValueError:
            continue
        title = _text(item.findtext("title"), 160)
        # В новостной ленте description повторяет заголовок и содержит HTML.
        snippet = _text(item.findtext("pubDate") if news else item.findtext("description"), 360)
        if news:
            if not re.fullmatch(r"https://news\.google\.com/rss/articles/[\w-]+(?:\?oc=\d+)?", link):
                continue
            snippet = "Заголовок новости, дата публикации " + snippet if snippet else "Заголовок новости"
        text = title + " " + snippet
        if not title or not snippet or _SPAM.search(text) or link in seen or title.casefold() in seen:
            continue
        matches = terms.intersection(_terms(text))
        if len(matches) < min(2, len(terms)) or any("." in w for w in terms - matches):
            continue
        seen.update((link, title.casefold()))
        # При равном совпадении сохраняем порядок выдачи. Для новостей особенно
        # важна фраза целиком, поскольку в заголовке может быть случайное упоминание.
        published=0
        if fresh:
            try:
                date=parsedate_to_datetime(item.findtext("pubDate",""))
                age=(datetime.now(timezone.utc)-date).total_seconds()
            except (TypeError,IndexError,ValueError,OverflowError):
                continue
            if not -3600<=age<=7*86400:continue
            published=-age
            snippet="Дата публикации заголовка (UTC) "+date.astimezone(timezone.utc).date().isoformat()
        score = (published, query.casefold() in title.casefold(), len(matches))
        hits.append((score, {"title": title, "url": link, "snippet": snippet}))
    hits.sort(key=lambda hit: hit[0], reverse=True)
    return [result for _, result in hits[:4]]


def lookup(query: str) -> list[dict]:
    """Запрашивает только фиксированные RSS-ленты. Ссылки и редиректы не открываются."""
    if not isinstance(query, str) or not 1 <= len(query) <= 240 or _UNSAFE.search(query):
        return []
    from .bot import SECRET
    terms = _terms(query)
    if not terms or SECRET.search(query) or "://" in query:
        return []
    # Свежесть оцениваем по дате публикации, а не по позиции в выдаче.
    fresh = bool(re.search(r"(?i)\b(?:новости|новостей|news|свежие|последние)\b",query))
    if fresh:
        query=re.sub(r"(?i)\b(?:свежие|последние|latest)\b","",query).strip()
        terms=_terms(query)
        if not terms:return []
    russian = bool(re.search("[а-яё]", query, re.I))
    deadline = time.monotonic() + 9
    providers=(_NEWS,) if fresh else ((_BING,_NEWS) if russian else (_BING,))
    for host, path in providers:
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            break
        try:
            with closing(HTTPSConnection(host, timeout=min(5, remaining))) as conn:
                conn.request("GET", path.format(quote_plus(query.strip()+(" when:7d" if fresh else ""))), headers={
                    "User-Agent": "StreamXR-Roy/1.0", "Accept": "application/rss+xml, application/xml",
                    "Accept-Language": "ru-RU,ru;q=0.9,en;q=0.8" if russian else "en-US,en;q=0.9",
                })
                with closing(conn.getresponse()) as response:
                    if response.status != 200:
                        continue
                    raw = response.read(_MAX_BYTES + 1)
            if len(raw) <= _MAX_BYTES and time.monotonic() <= deadline:
                hits = _results(raw, terms, host == _NEWS[0], query.strip(), fresh=fresh)
                if hits:
                    return hits
        except (HTTPException, OSError, ValueError, ElementTree.ParseError):
            continue
    return []
