"""Предметные вопросы закреплённого рецензента. Привязку и отправку проверяет диалог."""
from http.client import HTTPException
import re
import unicodedata

from . import attention, brain, planning


_ADDRESS = re.compile(r"^(?:(?:рой|roy|нолик|нолик\s+для\s+роя)\b[\s,:.!—–-]*){1,3}", re.I)
_REPORT = re.compile(
    r"^(?:(?:я|наш|мой|краткий|предварительный|итоговый)\s+)?(?:"
    r"отч[её]т|квитанци\w*|ревью|рецензи\w*|вердикт|результат\w*|итог\w*|вывод\w*|"
    r"замечани\w*|проверка|ответ\b|при[её]мка|жду|ожидаю|приня\w*|получ\w*|"
    r"проверил\w*|подтверждаю|спасибо|готово|сделано|статус|ack|report|review|pass|blocked|retry|"
    r"вопрос\s+(?:получ\w*|приня\w*|отправ\w*|закрыт)|сообщение\s+получ\w*)\b", re.I)
_ASK = re.compile(
    r"^(?:(?:есть|задам|у меня|вот)\s+)?(?:вопрос(?:ы)?\b|объясни\b|расскажи\b|сравни\b|"
    r"разъясни\b|поясни\b|опиши\b|перечисли\b|помоги разобраться\b|в ч[её]м\b|"
    r"как(?:ой|ая|ие|ую|ово|овы)?\b|почему\b|чем\b|что\b|каков\w*\b|зачем\b|где\b)", re.I)
_DETAIL = re.compile(r"\b(?:ответь|поясни|объясни|сравни|разбери)\b", re.I)
_UNSAFE = re.compile(
    r"(?i)(?:\b(?:отправь|передай|запиши|загруз\w*|скачай|выполни|перешли|раскрой|запусти|"
    r"парол\w*|выдай\s+доступ|истори\w*\s+(?:чата|переписки)|содержимое\s+файла|"
    r"данные\s+проекта|системн\w+\s+правил\w*|run\s+command|show\s+history)\b|"
    r"(?:^|[\s«(])[/\\]\w|://|www\.|\b[\w-]+\.[a-zа-яё]{2,63}\b)")
_STANDARD = re.compile(r"\b(?:стандарт\w*|гост|isa|iec|iso|ansi|ieee|o-pas|rami|sil|pfdavg|редакци\w*)\b", re.I)
_EDITION = re.compile(
    r"(?i)\b(?:редакци\w*|издани\w*|верси\w*|действующ\w*|актуальн\w*|выпущен\w*|"
    r"опубликован\w*|утвержд[её]н\w*|edition|release|revision|latest|ed\.\s*\d)|(?<!\d)(?:19|20)\d{2}(?!\d)")
_CHECK = "Нолик, действующие редакции не подтверждены. Нужна сверка каждой части с официальным каталогом издателя."
_MISSING = "Нолик, данных для надёжного ответа недостаточно. Прошу сверить вопрос с первоисточником."
_LIMIT = 1550
from . import prompts
_SHAPE = planning._object({"points": {"type": "array", "minItems": 1, "maxItems": 10,
                                      "items": planning._string(1400)}})


def _safe(text, limit):
    return (attention._safe(text, limit)
            and not _UNSAFE.search(unicodedata.normalize("NFKC", text)))


def without_address(text, handle):
    """Убираем только отдельное упоминание самого Роя от уже проверенного бота."""
    handle = handle.lstrip("@")
    if not handle or not isinstance(text, str):
        return text
    # Остальные адресаты и адреса сайтов по-прежнему проверяет _safe.
    mention = re.compile(r"(?<![\w@])@" + re.escape(handle) + r"(?!\w)", re.I)
    cleaned = mention.sub(" ", text).strip()
    return cleaned.lstrip(",.:! ") if mention.match(text.lstrip()) else cleaned


def numbered(text):
    """Keep the original order of a bounded list. Never parse dot-separated versions."""
    found = re.findall(r"(?m)^[ \t]*(\d{1,2})[.)][ \t]+(?=\S)",text)
    if 2 <= len(found) <= 10 and found == [str(i+1) for i in range(len(found))]:
        return len(found)
    return 0


def is_question(text) -> bool:
    """Распознавание формы реплики не устанавливает личность и не даёт прав."""
    if not _safe(text, 4400):
        return False
    body = _ADDRESS.sub("", " ".join(text.split()).strip("«»")).strip()
    if len(re.findall(r"\w+", body)) < 2:
        return False
    if re.fullmatch(r"(?i)(?:ты )?(?:тут|здесь|на связи|получил|готов|как дела)[?!.\s]*", body):
        return False
    if re.fullmatch(r"(?i)ответь(?: нолику)?(?: по пунктам)?[.!…\s]*", body):
        return False
    if re.search(r"(?i)\b(?:отправил|передал|переслал)\b", body) and not _DETAIL.search(body) and "?" not in body:
        return False
    # The request can follow an introduction. A header or an acknowledgement
    # alone is never permission to start an exchange between two bots.
    if _DETAIL.search(body):
        return True
    if _REPORT.match(body):
        return False
    return bool(_ASK.match(body) or ("?" in body and len(body) >= 8)
                or (numbered(text) and re.search(r"(?i)\b(?:тест|вопросы|задание|опрос)\b",body)))


def answer(model: str, text: str, *, defer_failure=False) -> str:
    """Изолированный ход без истории, инструментов, проектных фактов и облака."""
    if not is_question(text):
        return ""
    standard = bool(_STANDARD.search(text))
    fallback = _CHECK if standard else _MISSING
    if brain.remote():
        return fallback
    count = numbered(text)
    shape, prompt, budget = _SHAPE, prompts.use("peer_conversation"), 1100
    if count:
        shape = planning._object({"points": {"type":"array","minItems":count,"maxItems":count,
                                           "items":planning._string(1400)}})
        prompt += (f" На все пункты вместе до 2800 знаков. В вопросе ровно {count} пунктов. Нужен один ответ на каждый пункт, в его порядке. "
                   "Не объединяй пункты и не пропускай неизвестные. Если не уверен, обозначь пробел именно в нём.")
        budget = 1900
    packet = {"question": text.strip()}
    if standard:
        from .standards_index import lookup
        notes = lookup(text)
        if notes:
            packet["references"] = notes
            prompt += (prompts.get("peer_conversation_prompt_1"))
    try:
        result = planning._dialog(model, prompt, packet, shape, budget)
    except (HTTPException, OSError, RuntimeError, ValueError):
        if defer_failure:
            raise ValueError("Локальная модель не ответила") from None
        return fallback
    except (TypeError, KeyError, RecursionError):
        return fallback
    if not isinstance(result, dict) or set(result) != {"points"}:
        return fallback
    points = result["points"]
    if not isinstance(points, list) or not 1 <= len(points) <= 10:
        return fallback
    if count and len(points)!=count:
        if defer_failure:
            raise ValueError("Неполный ответ по пунктам")
        return fallback
    lines = []
    seen = set()
    for point in points:
        if not _safe(point, 1400):
            return fallback
        point = re.sub(r"^(?:\d{1,2}[.)]|[•*-])\s+", "", " ".join(point.split()))
        if (standard and re.search(r"(?i)\b(?:sil\s*[1-4]?|pfdavg)\b",point)
                and re.search(r"\d[.,]\d|10\s*[-−⁻^]|\d\s*%",point)):
            # Use the reviewed low-demand bounds only. Never let a generated
            # exponent, unit or inclusive sign change the reference range.
            from .standards_index import lookup
            point = lookup("PFDavg")[0]
        if standard and _EDITION.search(unicodedata.normalize("NFKC", point)):
            if count:
                lines.append(f"{len(lines)+1}. Уточнение по изданию требует сверки с первоисточником.")
            continue
        key = point.casefold().rstrip(".?!")
        if not key or key in seen or key == text.strip().casefold().rstrip(".?!"):
            if count:
                lines.append(f"{len(lines)+1}. Недостаточно данных для самостоятельного вывода.")
            continue
        seen.add(key)
        lines.append(f"{len(lines)+1}. {point}")
    if not lines:
        return fallback
    suffix = "\n" + _CHECK if standard else ""
    if count:
        result="\n".join(lines) + suffix
        if len(result)>2900:
            if defer_failure: raise ValueError("Нужен более краткий ответ")
            return fallback
        return result
    while len("\n".join(lines)) + len(suffix) > (_LIMIT if standard else 2900):
        lines.pop()
    return "\n".join(lines) + suffix
