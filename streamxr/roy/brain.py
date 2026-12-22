"""Профиль владельца Роя. Снимок на один ход, без прав на редакторы и без истории."""
from contextlib import contextmanager
from contextvars import ContextVar
from copy import deepcopy
import re
import threading
import time

_LOCAL = dict(provider="local", model="auto", effort="auto", revision=0)
_PROVIDERS = ("codex", "qwen")
_active = ContextVar("roy_brain", default=None)
_cache = {}
_refresh = threading.Lock()
_BLOCK = re.compile(
    r"(?i)\b(?:только (?:локально|на этом компьютере)|локально только|"
    r"без (?:облак(?:а|ов)?|интернета?|сети|внешних (?:сервисов|моделей))|офф?лайн(?:е)?|"
    r"не (?:передавай|отправляй) (?:данные )?(?:в )?облако|offline only|local only|no cloud)\b")


class Unavailable(RuntimeError):
    """Проверяемая ошибка до передачи действия исполнителю."""


def install(db):
    db.execute("""CREATE TABLE IF NOT EXISTS roy_brain (
        owner INTEGER PRIMARY KEY, provider TEXT NOT NULL, model TEXT NOT NULL,
        effort TEXT NOT NULL, revision INTEGER NOT NULL, updated INTEGER NOT NULL)""")


def owner(db):
    r = db.execute("SELECT v FROM meta WHERE k='owner'").fetchone()
    return int(r[0]) if r and r[0] else 0


_scope = ContextVar("roy_scope", default=None)


@contextmanager
def scoped(n):
    token = _scope.set(n)
    try:
        yield
    finally:
        _scope.reset(token)


def snapshot(db):
    if _scope.get() is not None:
        from . import project_stream
        if isinstance(_scope.get(),dict):
            return project_stream.desktop_state(db,_scope.get())
        chosen = project_stream.binding(db, _scope.get())
        if not chosen or chosen["provider"] == "unavailable":
            raise Unavailable("Выбранная модель проекта недоступна.")
        return chosen
    if not db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='roy_brain'").fetchone():
        return _LOCAL.copy()
    row = db.execute("SELECT provider,model,effort,revision FROM roy_brain WHERE owner=?", (owner(db),)).fetchone()
    return dict(zip(_LOCAL, row)) if row else _LOCAL.copy()


def refresh():
    """Вызовы локальных CLI вне транзакции Telegram. Не запрашивает генерацию."""
    if not _refresh.acquire(blocking=False):
        return
    try:
        for name in _PROVIDERS:
            try:
                from importlib import import_module
                adapter = import_module("." + name + "_mcp", __package__)
                info = adapter.probe()
                from .bot import SECRET
                ids = [m for m in info.get("models", []) if not SECRET.search(m) and re.fullmatch(r"[a-zA-Z0-9._:-]{1,80}", m)]
                levels = list(adapter.VALID_EFFORTS)
                options = {m: [v for v in levels if v in info.get("efforts_by_model", {}).get(m, levels)]
                           for m in ids}
                _cache[name] = dict(available=bool(info["available"] and ids), models=ids,
                                    efforts=levels, efforts_by_model=options,
                                    detail=str(info.get("detail", ""))[:160])
            except Exception:
                _cache[name] = _absent("Проверьте установку и вход в профиль.")
    finally:
        _refresh.release()


def _absent(detail):
    return dict(available=False, models=[], efforts=[], efforts_by_model={}, detail=detail)


def catalog():
    result = {"local": dict(available=True, models=["auto"], efforts=["auto"],
                            efforts_by_model={"auto": ["auto"]}, detail="Автовыбор в Ollama")}
    for name in _PROVIDERS:
        result[name] = deepcopy(_cache.get(name, _absent("Обновляю список моделей.")))
    return result


def _validate(provider, model, effort):
    info = catalog().get(provider)
    if not info or not info["available"] or model not in info["models"] or effort not in info.get(
            "efforts_by_model", {}).get(model, info["efforts"]):
        raise ValueError("Эта комбинация модели и мощности недоступна.")


def select(db, provider, model, effort, expected_revision):
    """CAS в транзакции вызывающего. Старые кнопки не переключают профиль."""
    who = owner(db)
    if not who or type(expected_revision) is not int or expected_revision < 0:
        raise ValueError("Не удалось подтвердить профиль.")
    _validate(provider, model, effort)
    rev = expected_revision + 1
    values = (provider, model, effort, rev, int(time.time()), who)
    if expected_revision == 0:
        r = db.execute("INSERT OR IGNORE INTO roy_brain(provider,model,effort,revision,updated,owner) VALUES(?,?,?,?,?,?)", values)
    else:
        r = db.execute("""UPDATE roy_brain SET provider=?,model=?,effort=?,revision=?,updated=?
                          WHERE owner=? AND revision=?""", (*values, expected_revision))
    if r.rowcount != 1:
        raise ValueError("Выбор устарел. Откройте список ещё раз.")
    db.execute("INSERT INTO events VALUES(?,?,?)", (values[4], "brain." + provider + "." + model + "." + effort, rev))
    return snapshot(db)


def label(state):
    if state["provider"] == "local":
        return "Локально · авто"
    return f"MCP · {state['provider'].capitalize()} · {state['model']} · {state['effort']}"


def preferred(core):
    from .core import CoreError
    from .models import _BASE
    try:
        return core.chat_model()
    except CoreError:
        # Chat needs no open workspace. The local adapter still checks the model digest.
        return _BASE


def local_only(text):
    return bool(_BLOCK.search(" ".join(text.split())))


@contextmanager
def turn(db, actor, text="", *, private=True, state=None):
    picked = _LOCAL.copy()
    if private and not local_only(text):
        candidate = snapshot(db)
        if candidate["provider"] != "local" and type(actor) is int and actor > 0 and owner(db) == actor:
            picked = candidate
    if state is not None and state != picked:
        raise Unavailable("Выбор модели изменился. Повторите запрос.")
    token = _active.set((picked, db, actor))
    try:
        yield picked
    finally:
        _active.reset(token)


def remote():
    entry = _active.get()
    return entry[0] if entry and entry[0]["provider"] != "local" else None


def infer(system, data, schema, budget):
    from . import brain_mcp
    state = remote()
    if not state:
        raise Unavailable("Нет разрешения на передачу запроса.")
    _, db, who = _active.get()
    if who != owner(db) or state != snapshot(db):
        raise Unavailable("Выбор модели изменился. Повторите запрос.")
    try:
        _validate(state["provider"], state["model"], state["effort"])
        result = brain_mcp.call({**{k: state[k] for k in ("provider","model","effort")},
                               "system": system, "data": data, "schema": schema, "budget": budget})
    except (ValueError, RuntimeError, OSError, TypeError, RecursionError, KeyError):
        raise Unavailable(label(state) + " не вернул проверяемый ответ. Проверьте вход или смените модель.") from None
    # Владелец мог отозвать передачу или сменить профиль в другом окне
    # за время ответа. Старый результат не идёт в историю и на следующие шаги.
    if who != owner(db) or state != snapshot(db):
        raise Unavailable("Выбор модели изменился. Повторите запрос.")
    return result
