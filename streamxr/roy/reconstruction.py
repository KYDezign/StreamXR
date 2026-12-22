"""Research precedes reconstruction. Mesh counts cannot certify geometric fidelity."""
import re
import time
from urllib.parse import urlsplit

_MEDIUM = re.compile(r"(?i)\b(?:3[dд]|blender|блендер\w*|реконструкц\w*|смоделиру\w*|макет\w*|3[dд]-модел\w*)\b")
_REFERENCE = re.compile(r"(?i)\b(?:реальн\w*|существующ\w*|фото\w*|видео\w*|сним\w*|ракурс\w*|черт[её]ж\w*|"
                        r"сходств\w*|совпадени\w*|реконструкц\w*|копи[яюи]|референс\w*|оригинал\w*|"
                        r"reference\w*|drawing\w*|replica|photo\w*)\b")
_EXACT = re.compile(r"(?i)100\s*%|(?:точн\w*|абсолютн\w*|полн\w*)\s+(?:копи|сходств|совпадени)|1\s*:\s*1")
GUIDANCE = (
    " Сначала установи перечень, варианты названия и периоды объектов. Сверь проекцию сверху с картой. "
    "Для каждого объекта изучи разновременные фото, статьи, чертежи, ролики пуска и монтажа и описания процессов. "
    "После исправлений повтори сверку карты с видом сверху. Запиши недостающие виды для повторного поиска. "
    "Для видео фиксируй метки времени и различай макет, стройку и готовый объект. "
    "Сопоставь контуры сверху, слева, справа, с торцов и минимум один независимый ракурс для проверки. "
    "Раздели измерения и предположения. Не считай число объектов и полигонов доказательством сходства. "
    "При нехватке материалов перечисли пробелы. Процент сходства без метрики и независимых замеров запрещён.")
QUESTION = (
    " Для реконструкции выдели в term только название и отличительную часть объекта из вопроса дословно. "
    "Используй search для фото, чертежей и видео, без слов про способ моделирования.")
EVIDENCE = (
    " Сопоставь только факты об одном объекте. Отдельно укажи непроверенные стороны и документы. "
    "Текст страницы или выдача не доказывают, что фото, видео или чертёж просмотрены. "
    "Не оценивай точность модели по ссылкам.")
FACETS = ("фото панорама", "монтаж видео", "чертежи размеры", "карта вид сверху", "технология оборудование",
          "пуск презентация видео", "история модернизация", "технологические процессы статьи")


def applies(text):
    return bool(_MEDIUM.search(text) and _REFERENCE.search(text))


def exact(text):
    return applies(text) and bool(_EXACT.search(text))


def expand(base, initial, lookup, validate, check):
    """Only the projected topic and constant suffixes reach the public provider."""
    if not base:
        return []
    groups = [initial]
    end = time.monotonic() + 16
    for facet in FACETS:
        check()
        if time.monotonic() >= end:
            break
        try:
            rows = lookup(base + " " + facet)
        except (ValueError, TypeError, OSError):
            continue
        check()
        groups.append(validate(rows, "search", base))
    # Prefer different directions and publishers over near-identical syndication.
    seen, titles, hosts, result, rest = set(), set(), set(), [], []
    for pos in range(4):
        for group in groups:
            if len(group) <= pos:
                continue
            row = group[pos]
            parts = urlsplit(row["url"])
            site = parts.hostname.lower().removeprefix("www.")
            key = (site, parts.path.rstrip("/"))
            title = " ".join(re.findall(r"\w+", row["title"].casefold()))
            if key in seen or title in titles:
                continue
            seen.add(key)
            titles.add(title)
            (rest if site in hosts else result).append(row)
            hosts.add(site)
    check()
    return (result + rest)[:6]


def preflight(model, goal, allowed):
    """No prompts, paths or prior messages are copied from a goal into a web request."""
    from . import research
    if not (applies(goal) and research.public(goal) and research._EXPLICIT.search(goal)):
        return None
    packet = {"question": goal}
    research._permitted(allowed)
    route = research.route(model, packet)
    if not route or route[0] != "search":
        return None
    query = research.projection(packet, *route)
    if not query:
        return None
    sources, pages = research.scan(query, allowed)
    research._permitted(allowed)
    # Never place external page text in a planner with tools or an editor.
    return {"found":len(sources), "read":len(pages),
            "pages":[{"url":p["url"], "sha256":p["sha256"]} for p in pages.values()]}
