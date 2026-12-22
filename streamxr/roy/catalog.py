"""Предложения публичной витрины. Цены формируются из карточек без генерации."""
import math
import re
from urllib.parse import urlsplit

from . import public_search

_REQUEST=re.compile(r"(?i)\b(?:купить|прода[её]тся|цен[уыа]|подешевле|дешевле|магазин\w*|заказать|стоимость)\b")
_REMOVE=re.compile(r"(?i)\b(?:купить|ищи|поищи|где|найди|дешевле|подешевле|цены|стоимость|сравни|хочу|такую|можно|чем|лучше)\b")


def offers(query, allowed, features=""):
    from datetime import date
    from . import products, offer_pages
    category=" ".join(_REMOVE.sub(" ",query).split())
    if not category or not allowed():return ""
    try:
        rows=products.lookup(category)
    except (ValueError,TypeError,OSError):
        return ""
    if not rows or not allowed():return ""
    items={}
    for item in rows:
        try:
            title,price,url=item["title"],item["price"],item["url"]
            if not (isinstance(title,str) and 3<=len(title)<=260 and not re.search(r"(@|://|[\n\r])",title)
                    and type(price) in (float,int) and math.isfinite(price) and 0<price<=100000000
                    and isinstance(url,str) and public_search._safe_link(url) and len(url)<180
                    and urlsplit(url).hostname in ("zoozavr.ru","www.zoozavr.ru")):
                continue
            if not offer_pages.variant_matches(title,category,""):
                continue
            wanted=set(products.features(features))
            matched=wanted.intersection(item.get("features",[]))
            score=sum(1 if k in {"крышка","серый","прозрачный"} else 2 for k in matched)
            items[url]=(price,-score,title,sorted(matched))
        except (KeyError,ValueError,TypeError):
            continue
    if not items:return ""
    picked=sorted(items,key=items.get)
    # Сначала соответствие, затем стоимость внутри лучшей группы.
    if wanted:
        best=min(items[k][1] for k in picked)
        if best==0 or (len(wanted)>=3 and best>-3):return ""
        picked=[k for k in picked if items[k][1]==best]
    lines=["Зоозавр · по возрастанию цены среди найденных предложений · проверено "+date.today().strftime("%d.%m.%Y")]
    for url in picked[:3]:
        price,_,title,matched=items[url]
        amount=f"{price:,.2f}".replace(","," ").rstrip("0").rstrip(".").replace(".",",")
        detail=""
        if matched:
            detail="\nСовпадает — "+", ".join(matched)[:90]
            missing=wanted.difference(matched)
            if missing:detail+="\nНет подтверждения — "+", ".join(sorted(missing))[:90]
        lines.append(f"{amount} ₽ · {title[:118]}{detail}\n{url}")
        if len("\n\n".join(lines))>1050:
            lines.pop()
            break
    lines.append("Проверьте размер и доставку в свой город перед заказом.")
    return "\n\n".join(lines)
