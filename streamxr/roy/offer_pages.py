"""Предложения только из уже прочитанных страниц. Не обращается к адресам из разметки."""
from datetime import date, datetime
from decimal import Decimal
import json
import re
from urllib.parse import urljoin, urlsplit

from . import catalog, public_search, web_reader

_SCHEMA = ("https://schema.org", "http://schema.org")
_ACCESSORY = re.compile(r"(?i)\b(?:чехол|чехл\w+|ремешок|запчаст\w*|переходник\w*|накладк\w*|аксессуар\w*|кабель|замена|case|cover|adapter)\b")
_PRICE = re.compile(r"[0-9]{1,9}(?:[.,][0-9]{1,2})?")
_SHOWN = re.compile(r"(?i)(?<![\d.,])(\d{1,3}(?:[ \u00a0\u202f]\d{3}){1,2}|\d{1,9})"
                    r"(?:[.,](\d{1,2}))?\s*(?:₽|руб(?:ля|лей)?\b|RUB\b)")
_NO_STOCK = re.compile(r"(?i)\b(?:нет в наличии|распродан\w*|под заказ|out of stock|предзаказ\w*)\b")
_NAME = re.compile(r"[\w .,'’+()№°×/«»\-–—]{3,170}")


def _unique(pairs):
    row = dict(pairs)
    if len(row) != len(pairs):
        raise ValueError()
    return row


def _products(block):
    for item in block if isinstance(block, list) else [block]:
        if not isinstance(item, dict):
            continue
        context = item.get("@context", "")
        for product in [item] + (item["@graph"] if isinstance(item.get("@graph"), list) else []):
            if isinstance(product, dict) and product.get("@type") == "Product":
                schema = product.get("@context", context)
                if not isinstance(schema, str) or schema.rstrip("/") not in _SCHEMA:
                    raise ValueError()
                yield product


def _address(page, node):
    url = node.get("url", page)
    if not isinstance(url, str) or not url or re.search(r"[\s\\@]",url):
        raise ValueError()
    final = urljoin(page, url)
    if not public_search._safe_link(final) or web_reader._url(final) != page:
        raise ValueError()


_VARIANT = re.compile(r"(?i)\b(?:pro|max|plus|ultra|mini|lite|neo|se|air|xl|fe|go|плюс|про|макс|ультра|мини|лайт)\b")
_VARIANT_ALIAS = dict(плюс="plus",про="pro",макс="max",ультра="ultra",мини="mini",лайт="lite")


def active(offer):
    """Respect offer time zones when provided; a day-only end date includes that day."""
    for key in ("validFrom","validThrough","priceValidUntil","availabilityStarts","availabilityEnds"):
        if key not in offer:
            continue
        value = offer[key]
        lower = key in ("validFrom","availabilityStarts")
        if not isinstance(value, str):
            return False
        if re.fullmatch(r"\d{4}-\d\d-\d\d", value):
            boundary, now = date.fromisoformat(value), date.today()
        else:
            boundary = datetime.fromisoformat(value)
            now = datetime.now(boundary.tzinfo)
        if (lower and boundary>now) or (not lower and boundary<now):
            return False
    return True


def _variant(text):
    return {_VARIANT_ALIAS.get(t,t) for t in _VARIANT.findall(text.casefold())}


def variant_matches(name, query, question):
    """An added model modifier, accessory or different size must not silently win on price."""
    wanted = query + " " + question
    if _ACCESSORY.search(name) and not _ACCESSORY.search(wanted):
        return False
    if _variant(wanted) and _variant(wanted) != _variant(name):
        return False
    if re.search(r"\d",wanted) and _variant(name) != _variant(wanted):
        return False
    digits = lambda s: set(re.findall(r"\d+(?:\.\d+)?",s))
    if not digits(wanted) <= digits(name):
        return False
    # Model 7A is different from 7, even when both contain the digit 7.
    for token in re.findall(r"\b\d+[a-z]*\b",wanted.lower()):
        if not re.search(r"\b"+re.escape(token)+r"\b",name.lower()):
            return False
    codes = lambda s: set(re.findall(r"\b[a-z]+\d+[a-z0-9]*\b",s.casefold()))
    if not codes(wanted) <= codes(name):
        return False
    brands = lambda s: set(re.findall(r"\b[a-z]{2,}\b",s.casefold()))-{"buy","price","where","find","for","in","the"}
    return brands(wanted) <= brands(name)


def _extract(product, url):
    name = product.get("name")
    if (not isinstance(name, str) or not _NAME.fullmatch(name) or not name.strip()
            or web_reader._visible(name) != name or public_search._SPAM.search(name)
            or re.search(r"(?i)www\.|\b[\w-]+\.[a-zа-я]{2,}\b|(?:^|\s)/\w",name)):
        raise ValueError()
    _address(url,product)
    offers = product.get("offers")
    prices = set()
    for offer in offers if isinstance(offers,list) else [offers]:
        if (not isinstance(offer,dict) or offer.get("@type") != "Offer"
                or offer.get("priceCurrency") != "RUB"
                or offer.get("availability") not in ("InStock","https://schema.org/InStock","http://schema.org/InStock")
                or offer.get("itemCondition","").split("/")[-1] not in ("","NewCondition")
                or "itemOffered" in offer):
            raise ValueError()
        _address(url,offer)
        if not active(offer):
            raise ValueError()
        raw = str(offer.get("price"))
        if not _PRICE.fullmatch(raw):
            raise ValueError()
        amount = Decimal(raw.replace(",","."))
        if not 0 < amount <= 100_000_000:
            raise ValueError()
        prices.add(int(amount * 100))
    price, = prices
    return name,price


def extract(blocks, url, visible):
    """Однозначная карточка. Ни сырой JSON, ни адрес из Offer не уходят в ответ."""
    try:
        if (not blocks or len(url)>250 or urlsplit(url).query or not public_search._safe_link(url)
                or web_reader._url(url)!=url or _NO_STOCK.search(visible)):
            return None
        found = set()
        for block in blocks:
            doc=json.loads(block,object_pairs_hook=_unique,parse_float=Decimal)
            for product in _products(doc):
                found.add(_extract(product,url))
        name,price = next(iter(found)) if len(found)==1 else (None,None)
        shown = {100 * int("".join(whole.split())) + int(fraction.ljust(2, "0"))
                 for whole, fraction in _SHOWN.findall(visible)}
        if (name and price in shown and public_search._terms(name).issubset(public_search._terms(visible))
                and set(re.findall(r"\d+",name)).issubset(re.findall(r"\d+",visible))):
            return {"name":name,"kopecks":price}
    except (ValueError,TypeError,AttributeError,ArithmeticError,RecursionError):
        # A malformed price invalidates the entire offer. Leave the text available for ordinary reading.
        return None
    return None


def render(pages, query, question):
    """Сравниваем только в рамках одного товара и одной валюты."""
    wanted = public_search._terms(catalog._REQUEST.sub(" ",catalog._REMOVE.sub(" ",query)))
    if not wanted:
        return ""
    items = {}
    for page in pages.values():
        offer = page.get("offer")
        if not offer:
            continue
        name,price,url = offer["name"],offer["kopecks"],page["url"]
        if (not wanted.issubset(public_search._terms(name))
                or not variant_matches(name,query,question)):
            continue
        items.setdefault(url,set()).add((price,name))
    ranked = sorted((*next(iter(values)),url) for url,values in items.items() if len(values)==1)
    lines = []
    for price,name,url in ranked:
        amount = f"{price//100:,}".replace(","," ")
        if price%100:
            amount += f",{price%100:02d}".rstrip("0")
        line = f"{amount} ₽ · {name}\n{url}"
        if len("\n\n".join([*lines, line])) <= 1000:
            lines.append(line)
        if len(lines) == 3:
            break
    return "\n\n".join(lines)
