"""Открытая витрина Зоозавра. Цена из предложения конкретной карточки в рублях."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from http.client import HTTPException, HTTPSConnection
import json
import re
from time import monotonic
from urllib.parse import quote

from . import public_search


_HOST = "zoozavr.ru"
_LIMIT = 1024 * 1024
_CARDS = re.compile(r'<section\b[^>]*data-product-id="([0-9]{1,14})"[^>]*>(.*?)</section>', re.S)
_JSON = re.compile(r'<script\b[^>]*type="application/ld\+json"[^>]*>(.*?)</script>', re.S)
_CAGE = re.compile(r"(?i)\bклетк[аиуе]\b")
_HAMSTER = re.compile(r"(?i)\bхомя(?:к|чк|чок)\w*")
_FEATURES = {
    "колесо": r"колес(?:о|а|у|е|ом|ами|ах|ик\w*)",
    "тоннель": r"т[оу]нн?ел\w*|труб(?:а|ы|у|е|ой|ами|ах|к[аиуе]|кой)",
    "домик": r"домик\w*",
    "платформа": r"платформ\w*|площадк[аиуе]|площадкой",
    "крышка": r"крыш(?:к[аиуе]|кой|ками|ках|ек)",
    "горка": r"горк[аиуе]|горкой",
    "лестница": r"лестниц\w*|лесенк\w*",
    "поилка": r"поилк\w*",
    "кормушка": r"кормушк\w*",
    "миска": r"миск\w*",
    "поддон": r"поддон\w*",
    "ручка": r"ручк[аиуе]|ручкой",
    "двухэтажный": r"двухэтажн\w*|двухъярусн\w*|(?:2|два)\s+этажа",
    "прозрачный": r"прозрачн\w*",
    "серый": r"сер(?:ый|ой|ая|ого|ых|ом|ые|ым|ыми|ую|ое|о)",
    "белый": r"бел(?:ый|ой|ая|ого|ых|ом|ые|ым|ыми|ую|ое|о)",
    "черный": r"черн\w*",
    "зеленый": r"зелен\w*",
    "розовый": r"розов\w*",
    "голубой": r"голуб(?:ой|ая|ого|ых|ом|ые|ым|ыми|ую|ое|о)",
    "синий": r"син(?:ий|яя|ей|его|их|ем|ие|им|ими|юю|ее|е)",
    "красный": r"красн\w*",
    "желтый": r"желт\w*",
    "бирюзовый": r"бирюзов\w*",
    "персиковый": r"персиков\w*",
    "оранжевый": r"оранжев\w*",
    "фиолетовый": r"фиолетов\w*",
}
_MISSING = re.compile(r"\b(?:без|нет|отсутству\w*|не содержит|не включает|не предусмотрен\w*)\b.*")
_EXTRA = re.compile(r"\b(?:(?:в комплект\w* )?не вход\w*|(?:прода\w*|приобрета\w*) отдельно)\b")


def features(text: str) -> list[str]:
    """Один словарь для описания снимка и явных признаков из карточки."""
    if not isinstance(text, str):
        return []
    clauses = re.split(r"[,.;!?\n]", text[:8000].casefold().replace("ё","е"))
    positive = " ".join(_MISSING.sub("", clause) for clause in clauses if not _EXTRA.search(clause))
    return [name for name, pattern in _FEATURES.items() if re.search(r"\b(?:"+pattern+r")\b", positive)]


def _get(path, deadline):
    remaining = deadline - monotonic()
    if remaining <= 0:
        return ""
    try:
        with closing(HTTPSConnection(_HOST, timeout=min(remaining, 4))) as con:
            con.request("GET", path, headers={"Accept":"text/html","User-Agent":"StreamXR-Roy/1.0"})
            with closing(con.getresponse()) as response:
                if response.status != 200:
                    return ""
                raw = response.read(_LIMIT+1)
        if len(raw) <= _LIMIT and monotonic() <= deadline:
            return raw.decode("utf-8")
    except (OSError, HTTPException, ValueError):
        return ""
    return ""


def _card(html, path, cage, hamster, terms):
    from . import offer_pages
    url = "https://" + _HOST + path
    found = None
    for raw in _JSON.findall(html)[:10]:
        try:
            product = json.loads(raw, object_pairs_hook=offer_pages._unique)
            if product["@type"] != "Product":
                continue
            offer = product["offers"]
            if (offer["@type"] != "Offer" or offer["url"] != url or offer["priceCurrency"] != "RUB"
                    or offer["availability"] not in ("InStock","https://schema.org/InStock","http://schema.org/InStock")
                    or not offer_pages.active(offer)):
                continue
            price = offer["price"]
            if not re.fullmatch(r"[1-9][0-9]{0,7}(?:\.0{1,2})?", str(price)):
                continue
            title = public_search._text(product["name"], 175)
            description = public_search._text(product.get("description"), 1600)
            if not title or public_search._SPAM.search(title):
                continue
            if cage and not _CAGE.search(title):
                continue
            if hamster and not _HAMSTER.search(title + " " + description):
                continue
            if terms and not terms.issubset(public_search._terms(title)):
                continue
            row = {"title":title,"url":url,"price":int(float(price)),
                   "features":features(title + "\n" + description)}
            if found and found != row:
                return None
            found = row
        except (ValueError, KeyError, TypeError, AttributeError, RecursionError):
            continue
    return found


def lookup(query: str) -> list[dict]:
    """Принимает только публичное название товара, без условий доставки и истории."""
    from .bot import SECRET
    if (not isinstance(query,str) or not re.fullmatch(r"[а-яА-ЯёЁa-zA-Z0-9 .-]{2,100}",query)
            or SECRET.search(query) or re.search(r"\d{7}",query)):
        return []
    query = " ".join(query.split())
    cage, hamster = bool(_CAGE.search(query)), bool(_HAMSTER.search(query))
    query = _CAGE.sub("клетка", query)
    terms = public_search._terms(_HAMSTER.sub("", _CAGE.sub("", query)))
    if not (terms or cage or hamster):
        return []
    if cage and (hamster or re.search(r"(?i)\bгрызун",query)):
        path = "/catalog/index/name/rodent_cage/"
    else:
        path = "/search/results/?qt=" + quote(query) + "&searchType=common&searchMode=common"
    deadline = monotonic() + 10
    paths = []
    for ident, card in _CARDS.findall(_get(path,deadline)):
        address = "/product/index/id/" + ident + "/"
        if (address not in paths and 'data-testid="productPrice"' in card and "₽" in card
                and 'href="https://' + _HOST + address + '"' in card
                and (not cage or _CAGE.search(card))):
            paths.append(address)
        if len(paths) == 15:
            break
    if not paths:
        return []
    def read(address):
        return _card(_get(address,deadline),address,cage,hamster,terms)
    with ThreadPoolExecutor(max_workers=3) as pool:
        return [row for row in pool.map(read,paths) if row]
