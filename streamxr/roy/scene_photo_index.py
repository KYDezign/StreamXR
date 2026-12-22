"""Поиск по публичным индексам. Заголовок в выдаче не служит подписью к фотографии."""
from hashlib import sha256
from html.parser import HTMLParser
import json
import re
from time import monotonic
from urllib.parse import quote

from . import public_search, research, scene_research as web, web_reader

_ENGINES = ("https://yandex.ru/images/search?text=", "https://www.bing.com/images/search?q=")
_COMMON = {w[:6] for w in ("объект установка участок комплекс блок здание сооружение канд условно "
                          "предприятие завод фото общий вид сбоку сверху монтаж реконструкция пуск обзор").split()}
_VIEWS = ("сверху|аэро|дрон|aerial|overhead", "слева|left", "справа|right", "фасад|спереди|front",
          "сзади|тыл|rear", "сбоку|side", "панорам|общий вид|panorama", "монтаж|строительств|construction")


# Typography varies between gallery captions and search cards. Keep the suffix
# attached to its own name, including when a publisher uses a non-breaking hyphen.
_PLUS_NAME = re.compile(
    r"(?i)\b([а-яёa-z]{2,24})(?:\s*[+＋](?![\w+＋])|(?:\s+|\s*[-‐‑–—]\s*)(?:плюс|plus)\b)"
)


def _plus_forms(text):
    return {match[1].casefold().replace("ё","е") for match in _PLUS_NAME.finditer(text)}


def alternate(text):
    """Expand a spelled-out suffix without adding any new words to a public query."""
    return _PLUS_NAME.sub(lambda match: match[1]+"+",text)


def _words(text):
    text=_PLUS_NAME.sub(lambda match:match[1]+" плюс",text)
    words = set()
    for w in re.findall(r"[а-яa-z]+|\d+", text.casefold().replace("ё", "е")):
        if w.isdigit():
            words.add(w)
        elif len(w) >= 2 and w[:6] not in _COMMON:
            words.add(re.sub(r"(?<=[а-я]{4})[аеияыу]$", "", w)[:6])
    words.update(letter.casefold() for letter in re.findall(r"\b([A-ZА-ЯЁ])(?:[-–—]\s*|[ ]?№[ ]*|[ ]?)\d+", text))
    return words


def subject(label):
    # Catalog qualifiers often contain the name of the site to exclude. They belong
    # in the visual review but not in the positive query or its relevance score.
    text = re.split(r"\s+(?:вне|кроме|за исключением)\s+", label, flags=re.I)[0]
    return re.sub(r"\s*\((?:канд\.?|условно|предположительно)\)", "", text, flags=re.I).strip()


def _units(text):
    """Keep the number adjacent to its code. An unrelated date cannot rescue a conflicting code."""
    return {(code.casefold(), number) for code, number in
            re.findall(r"\b([А-ЯЁA-Z]{1,10})[\s\-–—№]*(\d+)", text)}


def score(target, text):
    """Specific designation (including unit numbers) outranks common site words."""
    expected_suffix=_plus_forms(subject(target["label"])) | _plus_forms(subject(target.get("alias","")))
    if expected_suffix and expected_suffix.isdisjoint(_plus_forms(text)):
        return 0
    present = _words(text)
    codes = _units(text)
    expected = _units(subject(target["label"])) | _units(subject(target.get("alias", "")))
    if any((prefix, n) not in codes and any(k == prefix for k, _ in codes) for prefix, n in expected):
        return 0
    if codes & expected:
        return 2
    best = 0
    for label in (target["label"], target.get("alias", "")):
        names = _words(subject(label))
        if not names or not any(w.isalpha() for w in names & present):
            continue
        if any(w.isdigit() for w in names - present):
            continue
        count = len(names & present)
        if count >= min(2, len(names)):
            best = max(best, count)
    return best


def _site(words, target):
    names = _words(target["label"] + " " + target.get("alias", ""))
    location = _words(" ".join(words)) - names
    if len(words) == 2 and len(words[0]) > 3 and words[1].isupper() and len(words[1]) >= 2:
        # A named site with a generic uppercase classification may also appear
        # as an acronym. The classification alone doesn't identify this site.
        site = _words(words[0]) - names
        if site:
            location = site | _words(words[0][0] + words[1])
    return location


def site_matches(words, target, text):
    """Accept an initial + generic site abbreviation and its expanded form in both directions."""
    site = _site(words, target)
    if not site or not site.isdisjoint(_words(text)):
        return True
    return any((first[0] + unit).casefold() in site
               for first, unit in re.findall(r"\b([а-яА-ЯёЁa-zA-Z]{3,})\s+([А-ЯЁA-Z]{2,6})\b", text))


def view(title):
    return next((str(i) for i, pattern in enumerate(_VIEWS) if re.search(pattern, title, re.I)), "")


class _Index(HTMLParser):
    def __init__(self):
        super().__init__()
        self.rows = []

    def handle_starttag(self, tag, attrs):
        if len(self.rows) >= 60:
            return
        values = dict(attrs)
        try:
            state = values.get("data-state") or ""
            if "origUrl" in state:
                listing = json.loads(state)["initialState"]["serpList"]["items"]["entities"]
                if not isinstance(listing, dict):
                    return
                for item in list(listing.values())[:60]:
                    if not isinstance(item, dict) or item.get("censored") or item.get("isShockDoc"):
                        continue
                    snippet = item.get("snippet")
                    if isinstance(snippet, dict):
                        self.rows.append((snippet.get("url"), item.get("origUrl"),
                                          snippet.get("title"), item.get("alt")))
            elif tag == "a" and "iusc" in (values.get("class") or "").split():
                item = json.loads(values.get("m") or "")
                if isinstance(item, dict) and not item.get("adult"):
                    self.rows.append((item.get("purl"), item.get("murl"), item.get("t"), item.get("desc")))
        except (ValueError, KeyError, TypeError, RecursionError):
            return


def _parse(raw, target, query, stats=None, galleries=None):
    from .scene_photos import _address, _DECORATION

    parser = _Index()
    try:
        body = raw.decode("utf-8-sig")
        if "\0" in body or web_reader._WALL.search(body[:1200]):
            return []
        parser.feed(body)
        parser.close()
    except (ValueError, AssertionError, RecursionError):
        return []
    # A provider may return an unrelated default page. Require both the site
    # and a distinct object term whenever the approved query supplied both.
    site = query.split()[:2]
    if stats is not None:
        stats["index_rows"] += len(parser.rows)
    result = []
    for page, image, title, alt in parser.rows[:60]:
        page, image = _address(page), _address(image)
        if not page:
            continue
        usable_image = image and not _DECORATION.search(image)
        if stats is not None and usable_image:
            stats["public_urls"] += 1
        if any(isinstance(v, str) and re.search(r"[\ud800-\udfff]", v) for v in (title, alt)):
            continue
        title, alt = web._clean(title, 180), web._clean(alt, 260)
        title = title or alt[:180]
        text = title + " " + alt
        if not title or not site_matches(site, target, text):
            continue
        if stats is not None:
            stats["site_rows"] += 1
        if not usable_image or not score(target, text):
            # A caption can be absent or a thumbnail link private. The public
            # article may still have the exact designation in its body or gallery.
            if galleries is not None and len(galleries)<35 and not _units(text)-_units(target["label"]):
                galleries.setdefault(page, dict(url=page,title=title,excerpt="",kind="title",
                                                sha256=sha256(title.encode()).hexdigest()))
            continue
        if alt == title:
            alt = ""
        row = dict(url=page, title=title, excerpt=alt, kind="snippet" if alt else "title",
                   sha256=sha256((alt or title).encode("utf-8")).hexdigest())
        result.append((row, image))
    return result


def lookup(queries, target, allowed, deadline, check, *, stats=None, galleries=None):
    """Only bounded owner-scoped keywords. No URLs or terms from provider responses."""
    from .scene_photos import _fetch

    usable = []
    for raw in queries[:16]:
        if (not isinstance(raw, str) or not re.fullmatch(r"[a-zA-Zа-яА-ЯёЁ0-9 +\-]{3,100}", raw)
                or web._PRIVATE_TOPIC.search(raw) or re.search(r"\d{6}", raw)
                or not research.projection({"question": raw}, "search", raw)
                or not public_search._terms(raw) or not score(target, raw)):
            continue
        if raw not in usable:
            usable.append(raw)
    if stats is not None:
        stats.update(query_count=0, responses=0, matched_assets=0, index_rows=0, public_urls=0, site_rows=0)
    if not usable:
        return []
    cutoff = min(deadline, monotonic() + 16)
    first = min((q for q in usable if q.endswith(" фото")), key=len, default=usable[0])
    second = next((q for q in usable if q != first and re.search("сверху|сбоку|общий вид", q)), usable[-1])
    output = {}
    terms = [first, second]
    for angle in ("вид сверху", "вид сбоку", "монтаж","реконструкция","история пуск"):
        found = next((q for q in usable if q.endswith(angle) and q not in terms), None)
        if found:
            terms.append(found)
    variants = [q for q in usable if q not in terms and q.endswith(" фото")]
    jobs = [(_ENGINES[0], first), (_ENGINES[1], first)] + [(_ENGINES[0], q) for q in terms[1:4]]
    jobs += [(_ENGINES[1],second)]
    jobs += [(_ENGINES[0],q) for q in variants[:1]+terms[4:]]
    for pos, (host, query) in enumerate(dict.fromkeys(jobs[:8])):
        if monotonic() >= cutoff or (pos >= 3 and len(output) >= 18):
            break
        check()
        if stats is not None:
            stats["query_count"] += 1
        response = _fetch(host + quote(query), False, allowed, min(cutoff, monotonic() + 5))
        if not response:
            continue
        if stats is not None:
            stats["responses"] += 1
        for row, image in _parse(response[1], target, query, stats, galleries):
            output.setdefault(image, row)
    if stats is not None:
        stats["matched_assets"] = len(output)
    return [(row, image) for image, row in output.items()]
