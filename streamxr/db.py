import sqlite3
import threading

from .paths import user_dir

SCHEMA = """
CREATE TABLE IF NOT EXISTS usage (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ts TEXT NOT NULL DEFAULT (datetime('now')),
    provider TEXT NOT NULL,
    model TEXT NOT NULL,
    prompt_tokens INTEGER NOT NULL DEFAULT 0,
    completion_tokens INTEGER NOT NULL DEFAULT 0,
    total_tokens INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS experience (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ts TEXT NOT NULL DEFAULT (datetime('now')),
    mode TEXT NOT NULL,
    provider TEXT NOT NULL,
    model TEXT NOT NULL,
    request TEXT NOT NULL,
    response TEXT NOT NULL,
    outcome INTEGER,
    note TEXT NOT NULL DEFAULT ''
);
"""

# Версия 2: структурированная запись опыта.
#   problem, cause, solution: что не так, почему, чем решено
#   verified_by: как проверено (user, test, tool ...)
#   correction: исправленный ответ, если ответ модели был неверным
#   source: откуда ответ (cloud, local, user)
#   redactions: сколько фрагментов скрыл фильтр чувствительных данных
V2_COLUMNS = {
    "problem": "TEXT NOT NULL DEFAULT ''",
    "cause": "TEXT NOT NULL DEFAULT ''",
    "solution": "TEXT NOT NULL DEFAULT ''",
    "verified_by": "TEXT NOT NULL DEFAULT ''",
    "correction": "TEXT NOT NULL DEFAULT ''",
    "source": "TEXT NOT NULL DEFAULT ''",
    "redactions": "INTEGER NOT NULL DEFAULT 0",
}
VERSION = 4

_lock = threading.Lock()
_ready = set()


def _migrate_v2(con):
    have = {r["name"] for r in con.execute("PRAGMA table_info(experience)")}
    for name, ddl in V2_COLUMNS.items():
        if name not in have:
            con.execute("ALTER TABLE experience ADD COLUMN %s %s" % (name, ddl))


def _migrate_v3(con):
    """Строки, записанные до появления фильтра, очищаются один раз."""
    from .memory.redact import redact
    rows = con.execute("SELECT id, request, response, note FROM experience").fetchall()
    for r in rows:
        req, n1 = redact(r["request"])
        resp, n2 = redact(r["response"])
        note, n3 = redact(r["note"])
        con.execute(
            "UPDATE experience SET request=?, response=?, note=?, redactions=?, "
            "source=CASE WHEN source='' THEN 'cloud' ELSE source END WHERE id=?",
            (req, resp, note, n1 + n2 + n3, r["id"]))


def _migrate_v4(con):
    """Векторы для поиска по опыту (memory/recall.py). vec: float32, нормированный."""
    con.execute(
        "CREATE TABLE IF NOT EXISTS experience_vec ("
        "exp_id INTEGER NOT NULL, model TEXT NOT NULL, dim INTEGER NOT NULL, "
        "vec BLOB NOT NULL, text_hash TEXT NOT NULL, PRIMARY KEY (exp_id, model))")


def _migrate(con):
    ver = con.execute("PRAGMA user_version").fetchone()[0]
    if ver < 2:
        _migrate_v2(con)
        con.execute("PRAGMA user_version=2")
        con.commit()
    if ver < 3:
        _migrate_v3(con)
        con.execute("PRAGMA user_version=3")
        con.commit()
    if ver < 4:
        _migrate_v4(con)
        con.execute("PRAGMA user_version=4")
        con.commit()


def connect() -> sqlite3.Connection:
    path = str(user_dir() / "streamxr.db")
    con = sqlite3.connect(path, timeout=10)
    con.row_factory = sqlite3.Row
    con.executescript(SCHEMA)
    if path not in _ready:
        with _lock:
            if path not in _ready:
                try:
                    _migrate(con)
                except Exception:
                    con.close()
                    raise
                _ready.add(path)
    return con
