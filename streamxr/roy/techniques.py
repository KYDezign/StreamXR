"""Проверяемые приёмы поиска. Никакого кода или инструкций из выдачи."""
from collections import Counter
import hmac
import re
import time
import unicodedata
from urllib.parse import urlsplit

from . import room_history, rooms
from .public_search import _terms

# Ревизия задаёт исполнимую последовательность. Новый набор действий
# требует нового кода инструмента. Обучение параметризует только порядок.
_REV = 1
_PAGE = 12
_ACTIONS = {"search": "Веб", "literature": "Публикации"}
_HASH = re.compile("[0-9a-f]{64}")
_HOST = re.compile(r"(?:[a-z0-9-]{1,63}\.)+[a-z]{2,24}")
_GENERIC = _terms("купить цена дешевле сколько стоит пример покажи сравни найти")


def install(db):
    # Для личной переписки нет соли журнала группы. Отдельная соль этой установки
    # сохраняет узнаваемость темы между перезапусками без общего словаря хешей.
    db.execute("""CREATE TABLE IF NOT EXISTS roy_method_seed(
        id INTEGER PRIMARY KEY CHECK(id=1),salt BLOB NOT NULL)""")
    db.execute("INSERT OR IGNORE INTO roy_method_seed VALUES(1, randomblob(32))")
    db.execute("""CREATE TABLE IF NOT EXISTS roy_methods(
        id INTEGER PRIMARY KEY AUTOINCREMENT,owner INTEGER,chat INTEGER,topic INTEGER,
        action TEXT,host TEXT,rev INTEGER,uses INTEGER DEFAULT 0,off INTEGER DEFAULT 0,
        UNIQUE(owner,chat,topic,action,host,rev))""")
    db.execute("""CREATE TABLE IF NOT EXISTS roy_trials(
        method INTEGER,request TEXT,location TEXT,digest TEXT,proof TEXT,tags TEXT,
        PRIMARY KEY(method,request), UNIQUE(method,location), UNIQUE(method,digest))""")
    db.execute("""CREATE TABLE IF NOT EXISTS roy_method_audit(
        method INTEGER PRIMARY KEY,stamp INTEGER NOT NULL)""")
    # И очистка истории, и /skills off удаляют подтверждающие примеры.
    db.execute("""CREATE TRIGGER IF NOT EXISTS roy_drop_method_audit AFTER DELETE ON roy_trials
        BEGIN DELETE FROM roy_method_audit WHERE method=OLD.method; END""")
    db.execute("""CREATE TRIGGER IF NOT EXISTS roy_drop_trials AFTER DELETE ON roy_methods
        BEGIN DELETE FROM roy_trials WHERE method=OLD.id; END""")
    db.execute("""CREATE TRIGGER IF NOT EXISTS roy_drop_methods AFTER DELETE ON roy_room_history
        BEGIN DELETE FROM roy_methods WHERE chat=OLD.chat; END""")


def _host(url):
    if not isinstance(url,str):
        return ""
    try:
        p = urlsplit(url)
        name = (p.hostname or "").removeprefix("www.")
        if (p.scheme == "https" and _HOST.fullmatch(name)
                and p.username is None and p.port in (None,443)):
            return name
    except (TypeError, ValueError):
        return ""
    return ""


def _owner(db, owner):
    return type(owner) is int and owner>0 and bool(
        db.execute("SELECT 1 FROM meta WHERE k='owner' AND v=?", (str(owner),)).fetchone())


def _confirmed_by(db, mid, latest=""):
    """Вернуть ключ примера, впервые подтвердившего общую тему."""
    seen = set()
    # Проверяем новый пример последним. Не датируем старые навыки днём обновления.
    for request,tags in db.execute("""SELECT request,tags FROM roy_trials
            WHERE method=? ORDER BY request=?""", (mid,latest)):
        terms = tags.split()
        if seen.intersection(terms):
            return request
        seen.update(terms)
    return None


def audit_summary(db, owner):
    """Для личной сводки. Ни запросов, ни адресов, ни номеров бесед."""
    if not all(rooms._exists(db,t) for t in ("meta","roy_methods","roy_trials","roy_method_audit")):
        return []
    if not _owner(db,owner):
        return []
    return [dict(id=mid,stamp=stamp,uses=uses,rev=rev,kind=_ACTIONS[action])
            for mid,stamp,uses,rev,action in db.execute("""
                SELECT m.id,a.stamp,m.uses,m.rev,m.action
                FROM roy_method_audit a JOIN roy_methods m ON m.id=a.method
                WHERE m.owner=? AND m.off=0 AND m.rev=? AND m.action IN (?,?)
                ORDER BY a.stamp DESC,m.id DESC LIMIT 8""", (owner,_REV,*_ACTIONS))]


class Learning:
    def __init__(self,db,row):
        self.db = db
        self.scope = (row["owner"],row["chat"],row["topic"])
        self.used, self.pending = set(), []
        self._key = self._current_key()

    def _current_key(self):
        owner,chat,topic = self.scope
        if (type(chat) is not int or type(topic) is not int or not 0 <= topic < 2**31
                or not _owner(self.db, owner) or not rooms._exists(self.db, "roy_method_seed")):
            return None
        if chat == owner:
            seed = self.db.execute("SELECT salt FROM roy_method_seed WHERE id=1").fetchone()
            if not seed:
                return None
            salt,nonce = seed[0],""
        else:
            room = room_history._room(self.db,chat)
            if not room or not room[3] or room[0] != owner:
                return None
            # При повторном включении истории даже в той же комнате соль меняется.
            salt,nonce = room[3],room[1]
        return hmac.digest(salt, f"{owner}:{chat}:{topic}:{nonce}".encode(), "sha256")

    def enabled(self):
        return self._key is not None and self._key == self._current_key()

    def _digest(self, field, text):
        return hmac.digest(self._key, (field+"\0"+text).encode(), "sha256").hex()

    def _keys(self, query):
        return {self._digest("term", k)[:20] for k in _terms(query) - _GENERIC}

    def rank(self, action, query, rows):
        """Выбирает, какие страницы читать первыми. Не добавляет адресов."""
        if not self.enabled() or action not in _ACTIONS or not rows:
            return rows
        keys = self._keys(query)
        hosts = sorted({_host(r.get("url","")) for r in rows} - {""})
        if not hosts or not keys:
            return rows
        scores = {}
        # Используем индекс текущей беседы. Прочие домены и отключённые
        # методы остаются в БД, даже если накоплено много старых испытаний.
        for start in range(0, len(hosts), 64):
            batch = hosts[start:start + 64]
            slots = ",".join("?" for _ in batch)
            for mid,host,tags in self.db.execute(f"""SELECT m.id,m.host,t.tags
                 FROM roy_methods m JOIN roy_trials t ON t.method=m.id
                 WHERE owner=? AND chat=? AND topic=? AND action=? AND rev=? AND off=0
                 AND m.host IN ({slots})""", (*self.scope,action,_REV,*batch)):
                # Два независимых примера должны подтверждать одну общую тему.
                counts, _ = scores.setdefault(host, (Counter(), mid))
                counts.update(keys.intersection(tags.split()))
        def priority(item):
            counts,mid = scores.get(_host(item.get("url","")),({},None))
            n = max(counts.values(), default=0)
            if n<2:
                return 0
            self.used.add(mid)
            return -n
        return sorted(rows,key=priority)

    def proof(self, action, query, url, sha256, quote):
        # Вызывается только после сверки цитаты с содержимым прочитанной страницы.
        host = _host(url)
        if not (self.enabled() and host and action in _ACTIONS and isinstance(sha256,str)
                and _HASH.fullmatch(sha256) and isinstance(query,str) and isinstance(quote,str)
                and len(quote.strip())>=16):
            return
        tags = " ".join(sorted(self._keys(query)))
        words = re.findall(r"\w+", unicodedata.normalize("NFKC",quote).casefold())
        if not tags or not words:
            return
        location = self._digest("path",host+urlsplit(url).path.rstrip("/"))
        self.pending.append((action,host,self._digest("request",tags),location,
                             self._digest("page",sha256),self._digest("proof"," ".join(words)),tags))

    def commit(self):
        """Вызывается в той же транзакции, что готовый ответ."""
        if not self.enabled():
            self.used.clear()
            self.pending.clear()
            return
        db = self.db
        for mid in self.used:
            db.execute("UPDATE roy_methods SET uses=uses+1 WHERE id=? AND off=0",(mid,))
        for action,host,*trial in self.pending:
            key = (*self.scope,action,host,_REV)
            db.execute("""INSERT OR IGNORE INTO roy_methods(owner,chat,topic,action,host,rev)
                          VALUES(?,?,?,?,?,?)""",key)
            inserted = db.execute("""INSERT OR IGNORE INTO roy_trials SELECT id,?,?,?,?,? FROM roy_methods
                   WHERE owner=? AND chat=? AND topic=? AND action=? AND host=? AND rev=? AND off=0
                   AND NOT EXISTS (SELECT 1 FROM roy_trials WHERE method=roy_methods.id AND proof=?)
                   AND (SELECT COUNT(*) FROM roy_trials WHERE method=roy_methods.id)<64""",
                   (*trial,*key,trial[3]))
            if inserted.rowcount:
                mid = db.execute("SELECT method FROM roy_trials WHERE rowid=?",
                                 (inserted.lastrowid,)).fetchone()[0]
                if _confirmed_by(db,mid,trial[0]) == trial[0]:
                    db.execute("INSERT OR IGNORE INTO roy_method_audit VALUES(?,?)", (mid,int(time.time())))
        self.used.clear()
        self.pending.clear()


def menu(db, owner, arg):
    if not _owner(db,owner):
        return "Приём не найден."
    if re.fullmatch(r"off [1-9]\d{0,14}",arg):
        mid = int(arg.split()[1])
        if db.execute("UPDATE roy_methods SET off=1 WHERE id=? AND owner=?",(mid,owner)).rowcount:
            db.execute("DELETE FROM roy_trials WHERE method=?",(mid,))
            return "Приём отключён, примеры удалены."
        return "Приём не найден."
    if arg and not re.fullmatch(r"[1-9]\d{0,8}",arg):
        return "Список /skills · страница /skills 2 · отключение /skills off номер"
    count = db.execute("""SELECT COUNT(*) FROM roy_methods m WHERE owner=? AND off=0
        AND EXISTS(SELECT 1 FROM roy_trials WHERE method=m.id)""",(owner,)).fetchone()[0]
    pages = max(1,(count+_PAGE-1)//_PAGE)
    page = min(int(arg or 1),pages)
    lines = [f"Приёмы поиска · {page}/{pages} · сначала читать знакомый источник, затем заново проверять цитату"]
    for mid,kind,host,rev,uses,n in db.execute("""SELECT m.id,m.action,m.host,m.rev,m.uses,COUNT(*)
            FROM roy_methods m JOIN roy_trials t ON m.id=t.method
            WHERE owner=? AND off=0 GROUP BY m.id ORDER BY m.id DESC LIMIT ? OFFSET ?""",
            (owner,_PAGE,(page-1)*_PAGE)):
        state = "действует для общей темы" if _confirmed_by(db,mid) else "кандидат"
        lines.append(f"№{mid} · {_ACTIONS.get(kind,'Поиск')} v{rev} · {host[:56]} · {state} · примеров {n} · применений {uses}")
    if pages>1:
        lines.append(" · ".join(f"/skills {p}" for p in (page-1,page+1) if 1<=p<=pages))
    lines.append("Для отключения /skills off номер" if count else "Ещё нет сверенных примеров.")
    return "\n".join(lines)
