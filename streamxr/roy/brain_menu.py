"""Выбор модели в личном чате владельца. Транзакцией управляет Roy.handle."""
import json
import re
import secrets

from . import brain


_TTL = 600
_NAMES = {"local": "Локальная модель", "codex": "Codex", "qwen": "Qwen"}
_PROVIDER = {
    "local": r"local|локально|локалк[уае]|локальн(?:ую|ая|ой|ый|ом)(?: модел[ьи]| qwen| квен[еа]?)?|стрим[еа]?",
    "codex": r"codex|кодекс[еа]?",
    "qwen": r"qwen(?: code)?|кв[еэ]н[еа]?",
}
_CHANGE = re.compile(
    r"(?:(?:давай|сейчас|теперь|ты|дальше|снова|пожалуйста) )*"
    r"(?:переключись|переключайся|переключи(?: модель)?|перейди|переходи|вернись|"
    r"работай|отвечай|смени модель|выбери|включи|используй) "
    r"(?:(?:теперь|дальше|снова|обратно|пожалуйста) )*(?:(?:на|через|с) )?(?:модел[ьи] )?(.+)"
)
_STALE = "Этот выбор устарел. Откройте /brain ещё раз."


def install(db):
    db.execute("""CREATE TABLE IF NOT EXISTS roy_brain_menu(
        owner INTEGER PRIMARY KEY, revision INTEGER, stamp INTEGER, nonce TEXT,
        step TEXT, provider TEXT, model TEXT, effort TEXT, choices TEXT)""")


def quoted(msg):
    entities = msg.get("entities") or []
    return ("quote" in msg or not isinstance(entities, list)
            or any(not isinstance(item, dict) or item.get("type") in
                   ("blockquote", "expandable_blockquote", "code", "pre") for item in entities))


def _private(roy):
    source = getattr(roy, "_incoming", None)
    return (roy.owner > 0 and source == (roy.owner, roy.owner)
            and all(type(value) is int for value in source))


def _current(state):
    name = _NAMES[state["provider"]]
    return name if state["provider"] == "local" else f"{name} · {state['model']} · {state['effort']}"


def _close(roy):
    roy.db.execute("DELETE FROM roy_brain_menu WHERE owner=?", (roy.owner,))


def _ask(roy, state, question, step, options, provider="", model="", effort=""):
    # Порядок моделей в кэше может измениться между показом и нажатием.
    nonce = secrets.token_urlsafe(12)
    roy.db.execute("INSERT OR REPLACE INTO roy_brain_menu VALUES(?,?,?,?,?,?,?,?,?)",
                   (roy.owner, state["revision"], int(roy.now()), nonce, step, provider,
                    model, effort, json.dumps(list(options))))
    buttons = [[(label, f"brain:{nonce}:{i}")] for i, label in enumerate(options.values())]
    buttons.append([("Отмена", f"brain:{nonce}:cancel")])
    roy.queue(f"Сейчас работаю в режиме «{_current(state)}».\n{question}", buttons)


def menu(roy):
    if not _private(roy):
        return
    state, catalog = brain.snapshot(roy.db), brain.catalog()
    options = {key: title if catalog[key]["available"] else title + " · недоступно"
               for key, title in _NAMES.items()}
    _ask(roy, state, "Какой режим выбрать? Можно ответить названием или нажать кнопку.",
         "provider", options)


def _apply(roy, state, provider, model, effort):
    try:
        selected = brain.select(roy.db, provider, model, effort, state["revision"])
    except ValueError:
        roy.queue("Не удалось сменить модель. Проверьте доступные варианты в /brain.")
        return
    roy.queue(f"Продолжаем этот разговор. Теперь работаю в режиме «{_current(selected)}». "
              "Сменить режим можно в /brain.")


def _choose(roy, state, provider, model="", effort="", *, confirmed=False):
    from .bot import SECRET, clean
    _close(roy)
    info = brain.catalog()[provider]
    models = [value for value in info["models"] if not SECRET.search(value)]
    efforts = info.get("efforts_by_model", {}).get(model, info["efforts"])
    if not info["available"] or not models or (model in models and not efforts):
        detail = clean(info.get("detail"), 160) or "Проверьте подключение."
        roy.queue(f"{_NAMES[provider]} · выбор недоступен. {detail}\n"
                  f"Текущий режим — {_current(state)}. Повторить выбор — /brain.")
    elif provider == "local":
        _apply(roy, state, provider, "auto", "auto")
    elif model not in models:
        note = "Такой модели сейчас нет. " if model else ""
        _ask(roy, state, f"{note}Какую модель {_NAMES[provider]} выбрать?", "model",
             {value: value for value in models}, provider, effort=effort)
    elif effort not in efforts:
        note = "Этот уровень недоступен. " if effort else ""
        _ask(roy, state, f"{note}{_NAMES[provider]} · {model}\nКакую мощность использовать?",
             "effort", {value: f"{_LEVELS[value][0]} · {value}" if value in _LEVELS else value
                        for value in efforts}, provider, model)
    elif confirmed:
        _apply(roy, state, provider, model, effort)
    else:
        name = _NAMES[provider]
        _ask(roy, state, f"Выбрано — {name} · {model} · {effort}.\n"
             f"До следующего переключения я буду передавать в облако {name} ваши запросы, "
             "недавнюю историю личного разговора, названия проектов, контекст задач и нужные данные проекта. "
             "Обсуждения в группах и работа с редакторами останутся локальными.\nРазрешаете передачу?",
             "confirm", {"confirm": f"Разрешаю передачу в {name}"}, provider, model, effort)


def _pending(roy):
    row = roy.db.execute("SELECT * FROM roy_brain_menu WHERE owner=?", (roy.owner,)).fetchone()
    if row:
        if 0 <= roy.now() - row["stamp"] < _TTL:
            return row
        _close(roy)
    return None


def _answer(roy, row, value):
    state = brain.snapshot(roy.db)
    if row["revision"] != state["revision"]:
        _close(roy)
        roy.queue(_STALE)
    elif value == "cancel":
        _close(roy)
        roy.queue(f"Выбор отменён. Текущий режим — {_current(state)}.")
    elif row["step"] == "provider":
        _choose(roy, state, value)
    elif row["step"] == "model":
        _choose(roy, state, row["provider"], value, row["effort"])
    elif row["step"] == "effort":
        _choose(roy, state, row["provider"], row["model"], value)
    elif row["step"] == "confirm":
        _choose(roy, state, row["provider"], row["model"], row["effort"], confirmed=True)


def callback(roy, data):
    if not isinstance(data, str) or not data.startswith("brain:"):
        return False
    if not _private(roy):
        return True
    row = _pending(roy)
    match = re.fullmatch(r"brain:([A-Za-z0-9_-]{16}):(cancel|[0-9]{1,3})", data)
    if match and row and match[1] == row["nonce"]:
        choices = json.loads(row["choices"])
        if match[2] == "cancel" or int(match[2]) < len(choices):
            _answer(roy, row, "cancel" if match[2] == "cancel" else choices[int(match[2])])
            return True
    roy.queue(_STALE)
    return True


_LEVELS = {
    "low": ("Низкая", r"(?:низк|минимальн)(?:ая|ую|ой|ий|ый)"),
    "medium": ("Средняя", r"средн(?:яя|юю|ей|ий)|обычн(?:ая|ую|ой|ый)"),
    "high": ("Высокая", r"высок(?:ая|ую|ой|ий)"),
    "xhigh": ("Очень высокая", r"(?:очень |сверх)высок(?:ая|ую|ой|ий)|extra high"),
    "max": ("Максимум", r"макс"),
    "ultra": ("Ультра", r"ультра"),
}


def _power(text, choices):
    text = re.sub(r"^(?:(?:на|с|со|мощност(?:ь|ью)) )+", "", text)
    text = re.sub(r" мощност(?:ь|ью|и)$", "", text)
    if text == "максимум" and "max" in choices:
        return "max"
    if re.fullmatch(r"максимум|(?:максимальн|полн)(?:ая|ую|ой|ый)", text):
        return next((level for level in reversed(_LEVELS) if level in choices), "")
    for value in choices:
        if text == value.casefold() or value in _LEVELS and re.fullmatch(_LEVELS[value][1], text):
            return value
    return ""


def _model(text, choices):
    text = re.sub(r"^модел[ьи] ", "", text)
    for model in sorted(choices, key=len, reverse=True):
        name = model.casefold()
        for alias in (name, name.replace("-", " ")):
            if text == alias or text.startswith(alias + " "):
                return model, text[len(alias):].strip()
    return "", text


def _provider(text):
    for name, pattern in _PROVIDER.items():
        match = re.match(f"(?:{pattern})(?: |$)", text)
        if match:
            return name, text[match.end():]
    return "", text


def _request(roy, target):
    provider, tail = _provider(target)
    if provider == "local" and tail:
        return False
    if not provider and not target.startswith(("gpt", "qwen")):
        return False
    catalog = brain.catalog()
    if not provider:
        matches = [key for key in ("codex", "qwen") if _model(target, catalog[key]["models"])[0]]
        if len(matches) != 1:
            menu(roy)
            return True
        provider = matches[0]
    info = catalog[provider]
    model, tail = _model(tail, info["models"])
    efforts = info.get("efforts_by_model", {}).get(model, info["efforts"])
    effort = _power(tail, efforts)
    _choose(roy, brain.snapshot(roy.db), provider, model, effort)
    return True


def command(roy, text):
    """Только самостоятельная команда или точный ответ на последний вопрос меню."""
    from .bot import SECRET
    if not isinstance(text, str) or not _private(roy):
        return False
    raw = text.strip().casefold()
    if not raw or len(raw) > 320 or len(raw.splitlines()) != 1:
        return False
    raw = re.sub(r"^(?:рой|roy)[,!\s]+", "", raw)
    raw = " ".join(raw.replace(",", " ").split()).rstrip("!.").removesuffix(" пожалуйста")
    cmd, _, target = raw.partition(" ")
    slash = cmd == "/brain" or (cmd.startswith("/brain@") and len(cmd) > 7
                                and cmd[7:] == roy.get("username").casefold())
    change = _CHANGE.fullmatch(raw)
    if slash or change:
        if SECRET.search(text):
            roy.queue("Уберите ключи и пароли. Открыть выбор модели можно через /brain.")
            return True
        if _request(roy, target if slash else change[1]):
            return True
        if slash:
            menu(roy)
            return True
        return False
    row = _pending(roy)
    if not row:
        return False
    if raw in ("отмена", "отмени выбор", "отмени переключение", "не переключайся") or (
            row["step"] == "confirm" and raw in ("нет", "не разрешаю", "не надо")):
        _answer(roy, row, "cancel")
        return True
    choices = json.loads(row["choices"])
    if row["step"] == "provider":
        value, tail = _provider(raw)
        if tail:
            return False
    elif row["step"] == "model":
        value, tail = _model(raw, choices)
        if tail:
            return False
    elif row["step"] == "effort":
        value = _power(raw, choices)
    elif raw in ("да", "разрешаю", "подтверждаю"):
        roy.queue("Для передачи данных в облако нужна кнопка под вопросом о согласии.")
        return True
    else:
        return False
    if value not in choices:
        return False
    _answer(roy, row, value)
    return True
