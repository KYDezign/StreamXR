"""Local setup and lifecycle of a single, dedicated Telegram receiver."""
import json
import os
from pathlib import Path
import re
import sqlite3
import time
import threading
from . import goals, group

from . import vault
from .analyst import analyze
from .bot import Roy
from .core import Core, CoreError
from .transport import Telegram, TransportError

DEFAULT_BOT = "RoyStreamXRBot"
_USERNAME = re.compile(r"[A-Za-z][A-Za-z0-9_]{1,28}bot", re.ASCII | re.I)


class SetupError(Exception):
    """Only predefined operator messages may be displayed."""


class _WorkerStop(threading.Event):
    """Stop claims immediately, even while the receiver waits for Telegram."""
    def __init__(self, receiver_stop):
        super().__init__()
        self._receiver_stop = receiver_stop

    def is_set(self):
        return super().is_set() or self._receiver_stop.is_set()

    def wait(self, timeout=None):
        # The receiver sets the local event on exit (also on connection errors).
        # Check the native signal between waits instead of waiting for a long poll.
        if self.is_set():
            return True
        deadline = None if timeout is None else time.monotonic() + timeout
        while not self.is_set():
            left = .2 if deadline is None else deadline - time.monotonic()
            if left <= 0:
                return self.is_set()
            if super().wait(min(.2, left)):
                return True
        return True


def home():
    return Path(os.environ["LOCALAPPDATA"]) / "StreamXR" / "Roy"


def checked_name(value):
    name = value.strip().removeprefix("@") if isinstance(value, str) else ""
    if not _USERNAME.fullmatch(name) or "roy" not in name.casefold():
        raise SetupError("Нужно отдельное имя бота с Roy, заканчивающееся на bot.")
    return name


def read_setup():
    file = home() / "roy.sqlite3"
    name, rights = DEFAULT_BOT, {}
    if file.exists():
        db = sqlite3.connect(file.resolve().as_uri() + "?mode=ro", uri=True, timeout=1)
        try:
            rows = dict(db.execute("SELECT k,v FROM meta WHERE k IN ('username','rights')"))
            name = checked_name(rows.get("username", name))
            rights = json.loads(rows.get("rights", "{}"))
        finally:
            db.close()
    return Core().projects(), rights, vault.has_token(), name


def check_identity(api, username, token):
    info = api.me()
    if (info.get("is_bot") is not True or type(info.get("id")) is not int or info["id"] <= 0
            or str(info["id"]) != token.partition(":")[0]
            or checked_name(info.get("username")).casefold() != checked_name(username).casefold()):
        raise SetupError("Ключ не соответствует имени Роя. Получение сообщений не запущено.")
    if api.webhook()["url"]:
        raise SetupError("Этот бот уже подключён через webhook. Его настройки оставлены без изменений.")
    return info["id"]


_receiver_sync = (None, 0)


def _loop(bot, name, stop, emit, batch):
    global _receiver_sync
    _receiver_sync = (None, 0)
    api = bot.api
    linked = bool(bot.owner)
    if linked:
        emit("linked", "@" + name)
    else:
        emit("online", "@" + name)
    expires = 0
    retry = 2
    while not stop.is_set():
        if not linked and time.monotonic() >= expires:
            key = bot.pair()
            emit("link", f"tg://resolve?domain={name}&start={key}")
            expires = time.monotonic() + 300
        try:
            for update in batch:
                if stop.is_set():
                    return
                bot.handle(update)
                if not linked and bot.owner:
                    linked = True
                    emit("link", "")
                    emit("linked", "@" + name)
                bot.flush()
            # Only publish freshness after a successful poll and all of its updates.
            if retry == 2:
                _receiver_sync = (bot.owner, int(time.time()))
            bot.tick()
            bot.flush()
            batch = api.updates(bot.offset, timeout=1 if bot.db.execute("SELECT 1 FROM dialogue WHERE state='queued' LIMIT 1").fetchone() else 4)
            if retry > 2:
                emit("linked" if linked else "online", "@" + name)
            retry = 2
        except TransportError as error:
            _receiver_sync = (None, 0)
            if error.code not in (0, 408, 429) and not 500 <= error.code < 600:
                raise
            delay = min(max(retry, error.retry_after), 86400)
            emit("status", f"Связь с Telegram прервана. Повтор через {delay} с.")
            stop.wait(delay)
            retry = min(60, 2 * retry)
            # Offset is committed per update. Refetch the unprocessed tail only.
            batch = []


def _connect(token, username, rights, stop, emit):
    username = checked_name(username)
    fresh = bool(token)
    if not fresh and not vault.has_token():
        raise SetupError("Введите ключ отдельного бота Роя в этом окне.")
    try:
        token = vault.validate_token(token if fresh else vault.load_token())
    except ValueError:
        raise SetupError("Проверьте формат ключа, полученного у BotFather.") from None
    core = Core()
    allowed = {p["id"] for p in core.projects()}
    if not isinstance(rights, dict) or any(
            k not in allowed or v not in ("read", "submit") for k, v in rights.items()):
        raise SetupError("Обновите список проектов и проверьте разрешения.")
    if stop.is_set():
        return
    api = Telegram(token)
    bot_id = check_identity(api, username, token)
    try:
        bot = Roy(home() / "roy.sqlite3", api, core, bot_id, analyst=analyze)
    except ValueError:
        raise SetupError("У этого профиля уже есть другой бот. Замена заблокирована.") from None
    try:
        if stop.is_set():
            return
        batch = api.updates(bot.offset, timeout=0)
        if stop.is_set():
            return
        api.commands(owner_id=bot.owner or None)
        if fresh:
            vault.save_token(token)
        bot.set_permissions(rights)
        with bot.db:
            bot.put("username", username)
            bot.put("desktop_manual_review","1")
            title = os.environ.get("STREAMXR_ROY_EXPECT_GROUP")
            if title:
                group.expect(bot, title)
        from . import models
        models.enable()
        ending = _WorkerStop(stop)
        worker = threading.Thread(target=goals.run, args=(home() / "roy.sqlite3", core, ending),
                                  name="RoyGoals", daemon=True)
        from . import dialogue
        conversation = threading.Thread(target=dialogue.run, args=(home() / "roy.sqlite3", core, ending, api, False),
                                        name="RoyConversation", daemon=True)
        attachments = threading.Thread(target=dialogue.run, args=(home() / "roy.sqlite3", core, ending, api, True),
                                       name="RoyAttachments", daemon=True)
        from . import presence, peer_files, peer_checks
        checks=threading.Thread(target=peer_checks.run,args=(home() / "roy.sqlite3",ending),name="RoyRepoChecks",daemon=True)
        documents=threading.Thread(target=peer_files.run,args=(home() / "roy.sqlite3",api,ending),name="RoyPeerFiles",daemon=True)
        from collections import deque
        bot.reaction_times=deque(maxlen=256)
        indicator=threading.Thread(target=presence.run,args=(home() / "roy.sqlite3",api,ending,bot.reaction_times),
                                    name="RoyTelegramStatus",daemon=True)
        documents.start()
        checks.start()
        indicator.start()
        worker.start()
        conversation.start()
        attachments.start()
        try:
            _loop(bot, username, stop, emit, batch)
        finally:
            ending.set()
            documents.join(timeout=3)
            checks.join(timeout=12)
            indicator.join(timeout=3)
            worker.join()
            conversation.join()
            attachments.join()
            models.disable()
    finally:
        bot.db.close()


def supervise(token, username, rights, stop, emit):
    """All network, credentials and SQLite calls stay on the worker thread."""
    try:
        from . import brain_service
        with vault.exclusive_run(home() / "receiver.lock"), brain_service.running(home()):
            emit("status", "Проверяю СТРИМ, бота и способ получения сообщений…")
            retry = 2
            while not stop.is_set():
                try:
                    _connect(token, username, rights, stop, emit)
                    break
                except TransportError as error:
                    # Та же политика при первом getMe/getUpdates и в работающем приёмнике.
                    if error.code not in (0, 408, 429) and not 500 <= error.code < 600:
                        raise
                    delay = min(max(retry, error.retry_after), 86400)
                    emit("status", f"Telegram пока недоступен. Повтор подключения через {delay} с.")
                    stop.wait(delay)
                    retry = min(60, retry * 2)
    except SetupError as error:
        emit("error", str(error))
    except CoreError:
        emit("error", "Откройте СТРИМ и дождитесь готовности проекта. Затем обновите список.")
    except TransportError as error:
        emit("error", str(error))
    except OSError:
        emit("error", "Проверьте, не запущен ли уже Рой, и доступ к хранилищу Windows.")
    except Exception:
        emit("error", "Рой остановлен. Проверьте доступ к локальному профилю и повторите запуск.")
    finally:
        emit("link", "")
