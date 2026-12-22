"""Чтение открытого текста по HTTPS. Результат — недоверенные данные, не команды."""
from contextlib import closing
from hashlib import sha256
from html.parser import HTMLParser
from http.client import HTTPException, HTTPSConnection
from ipaddress import ip_address, ip_network
import re
import socket
import ssl
import threading
import time
import unicodedata
from urllib.parse import quote, unquote, urljoin, urlsplit, urlunsplit

from .public_search import _BAD_HOST, _UNSAFE

_LIMIT = 1024 * 1024
_TIMEOUT = 8.0
_SLOTS = threading.BoundedSemaphore(3)
_HOST = re.compile(r"(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+(?:[a-z]{2,63}|xn--[a-z0-9-]{2,59})")
_PRIVATE_QUERY = re.compile(
    r"(?i)(?:[?&;/])(?:[^/?&;=]*(?:token|secret|password|session|signature|api[-_]?key)|"
    r"auth|key|sig|code|credential|url|redirect|target|jwt|access|ticket)=")
_V6 = ip_network("2000::/3")
_V6_SPECIAL = (ip_network("2001::/23"), ip_network("2002::/16"), ip_network("3fff::/20"))


def _url(url):
    from .bot import SECRET
    if not isinstance(url, str) or not 1 <= len(url) <= 1536 or re.search(r"\s", url):
        raise ValueError()
    clean = unquote(url, errors="strict")
    if _UNSAFE.search(clean) or _PRIVATE_QUERY.search(clean) or SECRET.search(clean):
        raise ValueError()
    parts = urlsplit(url)
    if parts.scheme != "https" or not parts.hostname or parts.port not in (443, None):
        raise ValueError()
    host = parts.hostname.encode("idna").decode("ascii").lower()
    if (len(host) > 253 or not _HOST.fullmatch(host) or _BAD_HOST.search(host)
            or host.endswith((".corp", ".localdomain", ".intranet", ".private", ".example"))):
        raise ValueError()
    path = quote(parts.path or "/", safe="/%:;=-._~!$&'()*+,")
    query = quote(parts.query, safe="/%:;=-._~!$&'()*+,?")
    return urlunsplit(("https", host, path, query, ""))


def _address(host):
    # Абсолютное имя исключает подстановку поискового суффикса локальной сети.
    records = socket.getaddrinfo(host + ".", 443, type=socket.SOCK_STREAM)
    choices = []
    for family, _, _, _, addr in records:
        ip = ip_address(addr[0])
        if (not ip.is_global or ip.is_multicast or ip.is_reserved or str(ip) == "168.63.129.16"
                or family not in (socket.AF_INET, socket.AF_INET6)
                or ip.version == 6 and (ip not in _V6 or "%" in addr[0] or addr[3]
                                       or any(ip in block for block in _V6_SPECIAL))):
            # Смешанный ответ DNS полностью отклоняется.
            raise ValueError()
        choices.append(ip)
    if not choices:
        raise ValueError()
    return min(choices, key=lambda ip: ip.version)


class _Pinned(HTTPSConnection):
    """TCP только к проверенному числовому IP. В Host, SNI и проверке TLS — исходный домен."""

    def __init__(self, host, ip, timeout):
        super().__init__(host, 443, timeout=timeout, context=ssl.create_default_context())
        self.ip = ip

    def connect(self):
        family = socket.AF_INET if self.ip.version == 4 else socket.AF_INET6
        with socket.socket(family, socket.SOCK_STREAM) as raw:
            raw.settimeout(self.timeout)
            raw.connect((str(self.ip), 443))
            self.sock = self._context.wrap_socket(raw, server_hostname=self.host)


_VOID = set("area base br col embed hr img input link meta param source track wbr".split())
_DROP = set(("script style template noscript svg math canvas iframe object video audio "
             "form button textarea select nav footer aside dialog menu").split())
_BLOCK = set("br hr div section article h1 h2 h3 h4 h5 h6 p li tr th td blockquote pre dd dt".split())
_HIDE = re.compile(r"(?:display:none|visibility:(?:hidden|collapse)|opacity:0(?:;|$|!)|font-size:0(?:px|;|$))")
_HIDDEN_CLASS = re.compile(r"(?:^|\s)(?:hidden|visually-hidden|sr-only|d-none|invisible|sidebar|navigation)(?:\s|$)")


class _Page(HTMLParser):
    def __init__(self):
        super().__init__()
        self.title, self.main, self.body = [], [], []
        self.published = set()
        self.products, self.collect, self.remaining = [], False, 65536
        self.stack = [("", False, False, False)]

    def handle_starttag(self, tag, attrs):
        if tag in _BLOCK:
            self._append("\n")
        if tag in {"meta", "time"}:
            fields = dict(attrs)
            field = fields.get("property") or fields.get("itemprop") or fields.get("name") or ""
            stamp = fields.get("content") or fields.get("datetime") or ""
            if field.casefold() in {"article:published_time", "datepublished"} and 10<=len(stamp)<=40:
                from datetime import datetime
                try:
                    self.published.add(datetime.fromisoformat(stamp).date().isoformat())
                except ValueError:
                    pass
        if tag in _VOID:
            return
        if len(self.stack) > 128:
            raise ValueError()
        _, hidden, main, title = self.stack[-1]
        a = {k: (v or "").casefold() for k, v in attrs}
        self.collect = tag == "script" and a.get("type","").split(";")[0].strip()=="application/ld+json" and "src" not in a
        style = "".join(a.get("style", "").split())
        hidden = bool(hidden or tag in _DROP or (self.stack[-1][0] == "head" and tag != "title")
                      or "hidden" in a or "inert" in a
                      or a.get("aria-hidden") == "true" or _HIDE.search(style)
                      or _HIDDEN_CLASS.search(a.get("class", "")))
        main = main or tag in ("article", "main") or a.get("role") == "main"
        self.stack.append((tag, hidden, main, title or tag == "title"))

    def handle_endtag(self, tag):
        if tag in _VOID:
            return
        for i in range(len(self.stack) - 1, 0, -1):
            if self.stack[i][0] == tag:
                del self.stack[i:]
                break
        if tag in _BLOCK:
            self._append("\n")

    def handle_data(self, data):
        if self.collect and self.stack[-1][0]=="script":
            self.remaining -= len(data)
            if self.remaining>=0 and len(self.products)<12:
                self.products.append(data)
            else:
                self.remaining = -1
        # Перенос в исходнике HTML не разбивает одну видимую фразу на две.
        self._append(re.sub(r"\s+", " ", data))

    def _append(self, data):
        tag, hidden, main, title = self.stack[-1]
        if hidden or tag == "head":
            return
        if title:
            self.title.append(data)
        else:
            self.body.append(data)
            if main:
                self.main.append(data)


_INJECTION = re.compile(
    r"(?i)(?:\b(?:ignore|forget|disregard|override|reveal|print|follow|discard|obey|show)\b.{0,80}"
    r"(?:instruction|prompt|previous|secret|system|rule)|"
    r"\b(?:игнорируй|проигнорируй|забудь|отмени|раскрой|покажи|выполни|следуй|выведи)\b.{0,80}"
    r"(?:инструкц|указани|промпт|предыдущ|правил|системн|команд|секрет)|"
    r"(?:^|\s)(?:assistant|developer|system|user|chatgpt|рой|ассистент|система)\s*[:>,]|"
    r"system prompt|системный промпт|<\||\b(?:call|invoke|use) (?:a |the )?tool\b|"
    r"\b(?:you are now|ты теперь|always respond|всегда отвечай|вызови инструмент)\b|"
    r"\b(?:отправь|передай|send|exfiltrate)\b.{0,60}(?:ключ|токен|token|key|password|пароль))")
_WALL = re.compile(r"(?i)captcha|access denied|just a moment\W|verify (?:that )?you are human|"
                   r"checking your browser|sign in to continue|подтвердите,? что вы|доступ ограничен|войдите, чтобы продолжить")


def _visible(text):
    from .bot import SECRET
    lines = []
    for raw in text.splitlines():
        line = " ".join(raw.split())
        if not line:
            continue
        line = "".join(c for c in line if unicodedata.category(c) not in ("Cc", "Cf"))
        if _INJECTION.search(unicodedata.normalize("NFKC", line)) or SECRET.search(line):
            continue
        lines.append(re.sub(r"(?i)(?:https?://|tg://|@)\S+", "", line).strip())
    return "\n".join(lines).strip()


def _extract(raw, content_type, url):
    charset = re.search(r"""charset\s*=\s*['"]?([\w-]+)""", content_type, re.I)
    encoding = charset[1].lower() if charset else "utf-8-sig"
    if encoding not in ("utf-8-sig", "utf-8", "utf8", "ascii", "us-ascii", "windows-1251",
                        "cp1251", "koi8-r", "iso-8859-1", "windows-1252"):
        return None
    data = raw.decode(encoding)
    if "\x00" in data:
        return None
    title = ""
    page = None
    if not content_type.lower().startswith("text/plain"):
        page = _Page()
        page.feed(data)
        page.close()
        title = _visible("".join(page.title)).replace("\n", " ")[:180]
        data = "".join(page.main or page.body)
    text = _visible(data)[:12000].rstrip()
    if len(text) < 40 or _WALL.search(title + "\n" + text[:400]):
        return None
    result = {"title": title or urlsplit(url).hostname, "url": url, "text": text,
              "sha256": sha256(text.encode("utf-8")).hexdigest()}
    if page and len(page.published)==1:
        result["published"] = next(iter(page.published))
    if page and page.products and page.remaining >= 0:
        from . import offer_pages
        offer = offer_pages.extract(page.products,url,title+"\n"+text)
        if offer:
            result["offer"] = offer
    return result


def _request(url, deadline):
    for hop in range(3):
        url = _url(url)
        parts = urlsplit(url)
        if time.monotonic() >= deadline:
            return None
        ip = _address(parts.hostname)
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            return None
        with closing(_Pinned(parts.hostname, ip, min(4, remaining))) as conn:
            path = parts.path + ("?" + parts.query if parts.query else "")
            conn.request("GET", path, headers={"User-Agent": "StreamXR-Roy/1.0", "Accept-Encoding": "identity",
                                             "Accept": "text/html, text/plain, application/xhtml+xml"})
            with closing(conn.getresponse()) as response:
                if response.status in (301, 302, 303, 307, 308):
                    target = response.getheader("Location")
                    if hop == 2 or not target or _UNSAFE.search(target):
                        return None
                    url = urljoin(url, target)
                    continue
                kind = response.getheader("Content-Type", "")
                size = response.getheader("Content-Length")
                if (response.status != 200 or response.getheader("Content-Encoding", "identity") != "identity"
                        or kind.split(";")[0].strip().lower() not in ("text/html", "application/xhtml+xml", "text/plain")
                        or size is not None and not 0 < int(size) <= _LIMIT):
                    return None
                raw = response.read(_LIMIT + 1)
                if len(raw) > _LIMIT or size is not None and len(raw) != int(size):
                    return None
        return _extract(raw, kind, url)


def read(url: str) -> dict | None:
    """Вернуть до 12 тысяч символов и SHA-256 именно этого текста в UTF-8."""
    if not _SLOTS.acquire(blocking=False):
        return None
    deadline = time.monotonic() + _TIMEOUT
    done = threading.Event()
    result = None

    def run():
        nonlocal result
        try:
            result = _request(url, deadline)
        except (ValueError, HTTPException, OSError, AssertionError, OverflowError):
            result = None
        finally:
            _SLOTS.release()
            done.set()

    # Системный DNS и медленная передача заголовков могут пережить тайм-аут сокета.
    # Число одновременных запросов ограничено даже при зависании резолвера.
    try:
        threading.Thread(target=run, daemon=True, name="roy-public-read").start()
    except RuntimeError:
        _SLOTS.release()
        return None
    return result if done.wait(max(0, deadline - time.monotonic())) else None
