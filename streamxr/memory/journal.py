"""Журнал опыта: что просили, что ответили, сработало ли.
Это сырьё для обучения локальной модели СТРИМ (поиск по опыту, затем LoRA)."""
from ..db import connect


def add(mode, provider, model, request, response) -> int:
    con = connect()
    try:
        cur = con.execute(
            "INSERT INTO experience(mode, provider, model, request, response) VALUES (?,?,?,?,?)",
            (mode, provider, model, request, response),
        )
        con.commit()
        return int(cur.lastrowid)
    finally:
        con.close()


def mark(exp_id, ok, note=""):
    con = connect()
    try:
        con.execute("UPDATE experience SET outcome=?, note=? WHERE id=?",
                    (1 if ok else 0, note or "", int(exp_id)))
        con.commit()
    finally:
        con.close()


def stats():
    con = connect()
    try:
        total = con.execute("SELECT COUNT(*) FROM experience").fetchone()[0]
        worked = con.execute("SELECT COUNT(*) FROM experience WHERE outcome=1").fetchone()[0]
        failed = con.execute("SELECT COUNT(*) FROM experience WHERE outcome=0").fetchone()[0]
    finally:
        con.close()
    rated = worked + failed
    if rated < 20:
        level, title = 0, "сбор опыта"
    elif rated < 200:
        level, title = 1, "поиск по опыту"
    elif rated < 1000:
        level, title = 2, "готов набор для дообучения"
    else:
        level, title = 3, "дообучение"
    return {"total": total, "worked": worked, "failed": failed,
            "unrated": total - rated, "level": level, "level_title": title}
