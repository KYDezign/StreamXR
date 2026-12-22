"""Bibliographic lookup for public, user-supplied book titles. No chat access."""
from contextlib import closing
from html import unescape
from http.client import HTTPException, HTTPSConnection
import json
import re
from time import monotonic
from urllib.parse import quote

from . import public_search

_BOOK = re.compile(r"(?i)\b(?:книг[уаеойи]*|книжк[ауи]|роман[ае]?|трактат[ае]?|издани[ея]|book|novel)\b")
_MARKED = re.compile(r'[«"“„]([^«»"“”„\n]{2,100})[»"”]')
_TITLE = re.compile(r'(?i)\b(?:названи(?:е|ем)|называется)\s*(?:[:—–-]\s*)?|\s*[-–—:]\s+')
_LABEL = re.compile(r"(?i)\b(?:книг\w*|роман|трактат|автор\w*|писател\w*|назван\w*|называется|ищу|поиск|book|novel|title)\b")
_TITLE_TAG = re.compile(r'<a\b([^>]{1,1200})>([^<]{1,340})</a>',re.I)
_AUTHOR = re.compile(r'<p\b[^>]{0,300}class="card__text\b[^"]*"[^>]*>([^<]{1,180})</p>',re.I)
_HOSTS = {"ast.ru","openlibrary.org","www.labirint.ru"}


def title(packet, proposed, project, noise):
    """Only material from the already authorised question may become a query."""
    topic=packet["question"]
    if not _BOOK.search(topic):
        return ""
    match=_MARKED.search(topic)
    split=_TITLE.split(topic,maxsplit=1)
    choices=[]
    if match:
        choices.append(match[1])
    if len(split)>1:
        choices.append(split[1])
    for candidate in (proposed,topic):
        words=noise.sub(" ",candidate)
        words=_LABEL.sub(" ",words)
        choices.append(words)
    for candidate in choices:
        value=" ".join(candidate.strip(" \t,.!?—–-:;«»\"").split())
        if value and public_search._terms(value) and project(packet,"search",value):
            return value
    return ""


def _get(host,path,timeout):
    if host not in _HOSTS or not path.startswith("/"):
        raise ValueError
    with closing(HTTPSConnection(host,timeout=timeout)) as conn:
        conn.request("GET",path,headers={"User-Agent":"StreamXR-Roy/1.0","Accept":"application/json,text/html"})
        with closing(conn.getresponse()) as response:
            if response.status!=200 or response.getheader("Content-Type","").split(";")[0].lower() not in ("application/json","text/html"):
                raise ValueError
            raw=response.read(1100001)
    if len(raw)>1100000:
        raise ValueError
    return raw.decode("utf8")


def _list(host,raw):
    if host=="openlibrary.org":
        result=json.loads(raw)
        if not isinstance(result,dict) or not isinstance(result.get("docs"),list):
            raise ValueError
        for item in result["docs"][:10]:
            if not isinstance(item,dict):
                continue
            key,authors=item.get("key"),item.get("author_name")
            if (isinstance(key,str) and re.fullmatch(r"/works/OL[0-9]{1,14}W",key)
                    and isinstance(authors,list) and authors and all(isinstance(a,str) for a in authors[:3])):
                yield key,item.get("title"),", ".join(authors[:3])
        return
    ast=host=="ast.ru"
    for m in _TITLE_TAG.finditer(raw):
        attrs=m[1]
        if not re.search(r'\sclass="(?:'+('card__title' if ast else 'product-card__name')+r')\b',attrs):
            continue
        path=re.search(r'\shref="(/book/[a-zA-Z0-9-]{1,160}/)"' if ast else r'\shref="(/books/\d{1,12}/)"',attrs)
        if not path:
            continue
        # The author must be in this card, never borrowed from the next title.
        tail=raw[m.end():m.end()+1200]
        if ast:
            author=_AUTHOR.match(tail.lstrip())
            if author:
                yield path[1],m[2],author[1]
        else:
            tail=tail.split('class="product-card__name',1)[0]
            box=re.search(r'<div class="product-card__author">(.{1,650}?)</div>',tail,re.S)
            if box:
                authors=re.findall(r'<a href="/authors/\d+/" title="([^"]{1,120})"',box[1])
                if authors:
                    yield path[1],m[2],", ".join(authors[:3])


def _clean(s):
    if not isinstance(s,str) or len(s)>340:
        return ""
    text=" ".join(unescape(s).split())
    if (re.search(r"[\ud800-\udfff<>@]|://",text) or public_search._UNSAFE.search(text)
            or public_search._SPAM.search(text)):
        return ""
    return public_search._text(text,180)


def _key(s):
    return " ".join(re.findall(r"[\w]+",s.lower().replace("ё","е")))


_CENTURY = re.compile(r"\b(?:[IVXLCDM]{1,9}|\d{1,2})\s+(?:в\.|век\w*|столет\w*)",re.I)
_DATES = re.compile(r"\b(?:когда|дат[ауые]|год\w*|век\w*|столет\w*|биограф\w*|период\w*)\b", re.I)


def supported(answer,topic,row,quote):
    """Keep title and author tied to this card. Drop unsolicited parenthetical dating."""
    if not isinstance(answer,str):
        return ""
    if not _DATES.search(topic):
        answer=re.sub(r"\s*\(([^()]{1,80})\)",lambda m:"" if _CENTURY.search(m[1]) else m[0],answer)
    if any(_key(m[0]) not in _key(quote) for m in _CENTURY.finditer(answer)):
        return ""
    if not _key(row["title"]) or " "+_key(row["title"])+" " not in " "+_key(answer)+" ":
        return ""
    names=public_search._terms(row["snippet"])
    if not names or not names & public_search._terms(answer):
        return ""
    # A nationality adjective in the question is not evidence about the author.
    for match in re.finditer(r"\b([а-яё]{2,}ск)(?:ий|ая|ого|ому|им|ой|ие|их|ими)\b",answer.lower()):
        stem=match[1]
        if stem in quote.lower() or stem in row["title"].lower():
            continue
        if stem in topic.lower() and re.search(r"\bне\s+$",answer[:match.start()],re.I):
            continue
        return ""
    return answer


def lookup(q,check):
    """Catalogue entries and author names, never articles, ads, or search placeholders."""
    encoded=quote(q,safe="")
    paths=[("openlibrary.org","/search.json?title="+encoded+"&limit=8&fields=title,author_name,key")]
    if re.search("[а-яё]",q,re.I):
        paths.insert(0,("ast.ru","/search/?q="+encoded))
        paths.append(("www.labirint.ru","/search/"+encoded+"/"))
    deadline=monotonic()+9
    seen=set()
    rows=[]
    for host,path in paths:
        check()
        remaining=deadline-monotonic()
        if remaining<=0:
            break
        try:
            raw=_get(host,path,min(remaining,3.8))
            for link,name,author in _list(host,raw):
                name,author=_clean(name),_clean(author)
                same=_key(q)==_key(name)
                if (not name or not author or not public_search._terms(q)<=public_search._terms(name)
                        or (host,_key(name),_key(author)) in seen):
                    continue
                seen.add((host,_key(name),_key(author)))
                rows.append(dict(title=name,snippet=author,url="https://"+host+link,exact=same))
            if len({r["url"].split("/")[2] for r in rows if r["exact"]})>=2:
                break
        except (HTTPException,OSError,ValueError,RecursionError):
            continue
    check()
    # Retain exact matches first, prefer readable publisher pages, keep distinct authors.
    ordered=sorted(rows,key=lambda r:(not r["exact"],r["url"].startswith("https://openlibrary.org/")))
    exact=[r for r in ordered if r["exact"]]
    return (exact or ordered)[:4]
