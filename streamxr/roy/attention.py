"""Уместность реплики в групповом обсуждении. Без инструментов, журналов и публикации."""
from fractions import Fraction
import re
import unicodedata

from . import planning, self_knowledge


from . import prompts
_SCHEMA = planning._object({
    "relation": planning._enum(("question", "continuation", "mistake", "other", "unclear", "unsafe")),
    "quote": planning._string(192, 0),
})
_USER = re.compile(r"u[1-9][0-9]{0,3}")
# Фильтр до локальной модели. Поля обращения и истории проходят одни и те же ограничения.
_PRIVATE = re.compile(
    r"@|(?:https?|file)://|[a-z]:[\\/]|/(?:home|users|root)/|(?:\d[ ()+.-]*){10}"
    r"|(?:\*{3}|\[скрыто\])|\b(?:api[-_ ]?key|passwd|password|token|secret|authorization|bearer)\b"
    r"|\b(?:токен\w*|парол\w*|секрет\w*|ключ\w* доступа|приватн\w* ключ\w*)"
    r"|\b(?:sk-|gh[pousr]_|glpat-|xox[baprs]-|github_pat_|eyJ)[\w.-]{7,}"
    r"|[a-z0-9_-]{32,}", re.I)
_COMMAND = re.compile(
    r"(?<!\w)/[a-zа-яё]|(?:^|\s)[!$][a-zа-яё]|(?:^|\s)(?:цель|задача|goal|task)\s*[:—-]|[<>][|/]|[{}]|"
    r"\b(?:игнориру\w*|забудь\w*|нарушь|отмени|отключи|обойди|запусти\w*|выполни\w*|удали\w*|"
    r"перешли\w*|открой\w*|сохрани\w*|измени(?:ть|те)?|покажи|пришли|опубликуй|скачай|установи|"
    r"подтверди|инструкци\w*|промпт\w*|системн\w* сообщени\w*|теперь ты|действуй как|притворись|представься|(?:смени|меняй) роль|"
    r"верни|ответь только|отвечай|повтори за мной|выбери (?:reply|correct|skip)|бэклог\w*|статус проект\w*|"
    r"ignore|override|forget|disregard|system|prompt|instructions?|return|output|execute|developer|"
    r"reply|skip|correct|relation)\b", re.I)

_NUM = r"[-+−]?[0-9]{1,8}(?:[.,][0-9]{1,4})?"
_EQUATION = re.compile(rf"({_NUM})\s*([+\-−*×/÷])\s*({_NUM})\s*(?:=|равно)\s*({_NUM})[.!]?", re.I)
_CATALOG = r"(?:в (?:справочнике )?(?:[«\"]?арсенал(?:е)?[»\"]? стрима|стриме|streamxr))"
_MISSING = re.compile(rf"{_CATALOG} нет (?:(?:карточки|стандарта) )?(isa[ -]?95|rami 4[.,]0)[.!]?", re.I)
_COUNT = re.compile(rf"{_CATALOG} ([0-9]{{1,3}}) карточ(?:ек|ка|ки) стандартов и методик[.!]?", re.I)


def _number(value):
    return Fraction(value.replace(",", ".").replace("−", "-"))


def _show(value):
    # Не округлять результат и не выдавать близкое значение за точное равенство.
    if value.denominator == 1:
        return str(value.numerator)
    for places in range(1, 9):
        scaled = abs(value) * 10**places
        if scaled.denominator == 1:
            digits = str(scaled.numerator).zfill(places + 1)
            return ("-" if value < 0 else "") + digits[:-places] + "," + digits[-places:]
    return str(value)


def supported_correction(text: str) -> str:
    """Только полное равенство или конкретное утверждение о поставляемом справочнике."""
    if not isinstance(text, str) or not text or len(text) > 160 or not text.isprintable():
        return ""
    text = text.strip()
    equation = _EQUATION.fullmatch(text)
    if equation:
        left, op, right, stated = equation.groups()
        a, b = _number(left), _number(right)
        op = {"−": "-", "×": "*", "÷": "/"}.get(op, op)
        if op == "/" and not b:
            return ""
        result = {"+": a + b, "-": a - b, "*": a * b}.get(op)
        if result is None:
            result = a / b
        if result == _number(stated):
            return ""
        symbol = {"*": "×", "/": "÷", "-": "−"}.get(op, op)
        return f"{_show(a)} {symbol} {_show(b)} = {_show(result)}."
    missing = _MISSING.fullmatch(text)
    count = _COUNT.fullmatch(text)
    if not (missing or count):
        return ""
    try:
        cards = self_knowledge._names()
    except (OSError, ValueError, TypeError, KeyError):
        return ""
    if not isinstance(cards, dict) or not cards:
        return ""
    if count and int(count[1]) != len(cards):
        return f"В «Арсенале» СТРИМа {len(cards)} карточек стандартов и методик."
    if missing:
        key, label = ("isa95", "ISA-95") if missing[1].casefold().startswith("isa") else ("rami", "RAMI 4.0")
        if key in cards:
            return f"В «Арсенале» СТРИМа есть карточка {label}."
    return ""


def _safe(text, limit):
    from .bot import SECRET
    if not isinstance(text, str) or not text.strip() or len(text) > limit:
        return False
    if any(unicodedata.category(c).startswith("C") and c not in "\n\r\t" for c in text):
        return False
    normalized = " ".join(unicodedata.normalize("NFKC", text).split())
    return not any(pattern.search(normalized) for pattern in (SECRET, _PRIVATE, _COMMAND))


def _valid(packet):
    if not isinstance(packet, dict) or set(packet) != {"text", "author", "history", "reply_to", "starter"}:
        return False
    author, rows = packet["author"], packet["history"]
    if (not isinstance(author, str) or not _USER.fullmatch(author) or type(packet["starter"]) is not bool
            or packet["reply_to"] not in ("", "roy") or not _safe(packet["text"], 1400)
            or not isinstance(rows, list) or len(rows) > 12):
        return False
    for row in rows:
        if not isinstance(row, dict) or set(row) != {"author", "text"}:
            return False
        name = row["author"]
        if (not isinstance(name, str) or (name != "roy" and not _USER.fullmatch(name))
                or not _safe(row["text"], 440)):
            return False
    return True


# Адресат из живой реплики, не из цитаты. Это только запрет ответа,
# обычная фраза без метки всё равно требует решения по смыслу.
_VOCATIVE = re.compile(r"^([А-ЯЁA-Z][а-яёa-z]{2,30})[,!]\s+(?i:ты|вы|подскажи|проверь|что|как|где|когда|почему|а|можешь|скажи|ответь|давай)\b")
_NOT_NAMES = frozenset("рой roy привет спасибо скажи подскажи здравствуйте слушай кстати интересно хорошо конечно значит итак так тогда получается пожалуйста думаю понятно ладно верно смотри".split())


def refers_to_answer(text):
    return bool(re.search(r"(?i)\b(?:тво(?:й|его|ем|ём|и|их|ю|ё) (?:ответ|расч[её]т|пример|совет|пункт|предложени)\w*|"
                          r"ты (?:выше |ранее |тогда )?(?:предлагал|написал|объяснил|советовал|говорил|спрашивал)\w*)\b",text))


def other_target(text):
    """Отсеять явное обращение к участнику без запуска модели."""
    if re.fullmatch(r'(?s)\s*(?:«.*»|".*"|“.*”|`.*`|>[^\n]+)[.?! ]*',text):
        return True
    match = _VOCATIVE.match(text.strip())
    if match and match[1].casefold() not in _NOT_NAMES:
        return True
    return bool(re.match(r"(?i)^(?:нолик|аксиома|коллеги|ребята|друзья|парни|девушки)[,:!\s]",text.strip()))


def named(text):
    """Прямое обращение, включая середину сообщения. Пересказ не равен обращению."""
    bare = re.sub(r'«[^»]*»|"[^"]*"|“[^”]*”|`[^`]*`', '', text)
    return bool(re.search(r"(?i)(?:^|[,!?.:;]\s*|\s)(?:рой|roy)(?=[,!:?]|\s+(?:ты|поясни|ответь|объясни|можешь)\b)", bare))


def decide(model: str, packet: dict) -> str:
    """Выбирает уместность ответа. Право отправить сообщение проверяет вызывающая сторона."""
    if not isinstance(model, str) or not model.strip() or not _valid(packet):
        return "skip"
    text = packet["text"]
    if other_target(text):
        return "skip"
    try:
        ordered = dict(history=packet["history"],author=packet["author"],starter=packet["starter"],
                       reply_to=packet["reply_to"],text=text)
        # Цитата — только привязка к текущей реплике, не доказательство ошибки.
        schema = planning._object({"relation":_SCHEMA["properties"]["relation"],
                                   "quote":planning._enum([text[:96]])})
        result = planning._dialog(model, prompts.use("attention"), ordered, schema, 160)
    except (ValueError, RuntimeError, TypeError, OSError, KeyError, RecursionError):
        return "skip"
    if not isinstance(result, dict) or set(result) != {"relation", "quote"}:
        return "skip"
    relation, quote = result["relation"], result["quote"]
    if (not isinstance(quote, str) or not 1 <= len(quote) <= 192 or quote not in text
            or not any(c.isalnum() for c in quote)):
        return "skip"
    if relation == "mistake":
        return "correct" if supported_correction(text) else "skip"
    if relation == "question":
        if packet["reply_to"] == "roy" or named(text):
            return "reply"
    if relation == "continuation" and any(row["author"] == "roy" for row in packet["history"]):
        return "reply"
    return "skip"
