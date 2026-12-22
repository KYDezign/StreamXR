"""Опыт одной версии методики в проекте. Состояние служит подсказкой при повторе.

Вызывающий код фиксирует результат проверки шага в своей транзакции. В журнале
нет текста целей, ответов, путей и данных артефактов. ID цели различает задания,
но сам по себе не доказывает независимость результатов.
"""
import hashlib
import re

from . import lessons


def install(db):
    db.execute("""CREATE TABLE IF NOT EXISTS roy_experience (
        project_hash TEXT NOT NULL, method_hash TEXT NOT NULL,
        goal INTEGER NOT NULL CHECK(goal > 0),
        seq INTEGER NOT NULL CHECK(seq > 0),
        kind TEXT NOT NULL CHECK(kind IN ('answer','action')),
        accepted INTEGER NOT NULL CHECK(accepted IN (0,1)),
        rejected INTEGER NOT NULL CHECK(rejected IN (0,1)),
        CHECK(accepted OR rejected),
        PRIMARY KEY(project_hash,method_hash,goal,seq)
    ) WITHOUT ROWID""")
    # При отдельном использовании счётчиков нет целей и нельзя назначать сравнения.
    if db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='goals'").fetchone():
        db.execute("""CREATE TABLE IF NOT EXISTS roy_hint_trials (
            goal INTEGER PRIMARY KEY, seq INTEGER NOT NULL,
            scope TEXT NOT NULL, method TEXT NOT NULL, work TEXT NOT NULL,
            revision TEXT NOT NULL, previous TEXT, version TEXT NOT NULL,
            sample TEXT NOT NULL, base1 INTEGER NOT NULL, base2 INTEGER NOT NULL,
            arm TEXT NOT NULL CHECK(arm IN ('plain','hint','apply')),
            UNIQUE(scope, method, revision, sample)
        )""")


def _identity(project_id, role, skill_id, skill_hash):
    if (not all(isinstance(s, str) and re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_.-]{0,127}", s)
                for s in (role, skill_id))
            or not isinstance(skill_hash, str) or not re.fullmatch("[0-9a-fA-F]{64}", skill_hash)):
        return None
    try:
        project = lessons.scope(project_id)
    except ValueError:
        return None
    # Разделитель исключён из идентификаторов. В БД не остаются имена и пути.
    version = "\0".join(("roy-method-v1", role, skill_id, skill_hash.lower()))
    return project, hashlib.sha256(version.encode()).hexdigest()


def record(db, project_id, role, skill_id, skill_hash, goal_id, seq, passed, kind):
    """Добавить итог приёмки шага. Повторы одного исхода идемпотентны.

    Передавать версию, использованную исполнителем, и уже сверенный вердикт.
    Сбой связи, ожидание квитанции и отмена не являются отказом в приёмке.
    Возвращает True только при добавлении нового наблюдения. Транзакция у вызывающего.
    """
    identity = _identity(project_id, role, skill_id, skill_hash)
    if (identity is None or type(passed) is not bool or kind not in ("answer", "action")
            or not all(type(n) is int and 0 < n < 2**63 for n in (goal_id, seq))):
        return False

    # Повторный запуск шага может дать другой исход. Успех не стирает отказ.
    # Изменившийся тип шага не должен превращать ответ в проверенное действие.
    change = db.execute("""INSERT INTO roy_experience
        (project_hash,method_hash,goal,seq,kind,accepted,rejected) VALUES (?,?,?,?,?,?,?)
        ON CONFLICT(project_hash,method_hash,goal,seq) DO UPDATE SET
            accepted=max(accepted,excluded.accepted),
            rejected=max(rejected,excluded.rejected)
        WHERE kind=excluded.kind
          AND (accepted<excluded.accepted OR rejected<excluded.rejected)""",
        (*identity, goal_id, seq, kind, int(passed), int(not passed)))
    return change.rowcount == 1


def status(db, project_id, role, skill_id, skill_hash):
    """Число целей с проверенными шагами по каждому виду результата.

    trial — один пример. candidate — повод для независимого повторения.
    review — есть отказ по этой версии, даже если позже прошла доработка.
    """
    identity = _identity(project_id, role, skill_id, skill_hash)
    if identity is None:
        return {}
    rows = db.execute("""SELECT kind, count(*), sum(failed)
        FROM (SELECT kind, goal, max(rejected) AS failed FROM roy_experience
              WHERE project_hash=? AND method_hash=? GROUP BY kind,goal)
        GROUP BY kind ORDER BY kind""", identity)
    result = {}
    for kind, goals, failures in rows:
        clean = goals - failures
        state = "review" if failures else "candidate" if clean >= 2 else "trial"
        result[kind] = {"state": state, "goals": goals, "clean": clean, "failures": failures}
    return result


def guidance(db, project_id, role, skill_id, skill_hash):
    """Только локальная подсказка. Исходные данные и команды в неё не включаются."""
    history = status(db, project_id, role, skill_id, skill_hash)
    if not history:
        return ""
    lines = []
    for kind, counts in history.items():
        label = "Действия" if kind == "action" else "Текстовые ответы"
        state = counts["state"]
        if state == "review":
            note = (f"Целей с отказами — {counts['failures']} из {counts['goals']}. "
                    "Разбери причину и перепроверь метод до повторного применения.")
        elif state == "candidate":
            note = (f"Шаги прошли приёмку в {counts['clean']} разных целях. "
                    "Сверь применимость к новому случаю.")
        else:
            note = "Опыт пока ограничен одной целью."
        lines.append(f"{label}. {note}")
    lines.append("Для этой версии нужна независимая проверка на другой задаче с отдельным артефактом.")
    exercise = lessons.practice(role, skill_id)
    if exercise:
        lines.append(exercise)
    return " ".join(lines)
