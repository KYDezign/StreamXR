"""Журнал опыта: что просили, что ответили, сработало ли.
Это сырьё для обучения локальной модели СТРИМ (поиск по опыту, затем LoRA).

Все тексты проходят фильтр чувствительных данных до записи (memory/redact.py).
"""
from ..db import connect
from .redact import redact

# Поля структурированной записи. Имена колонок берутся только из этого списка.
DETAIL_FIELDS = ("problem", "cause", "solution", "verified_by", "correction")


def add(mode, provider, model, request, response, source="cloud") -> int:
    req, n1 = redact(request)
    resp, n2 = redact(response)
    con = connect()
    try:
        cur = con.execute(
            "INSERT INTO experience(mode, provider, model, request, response, source, redactions)"
            " VALUES (?,?,?,?,?,?,?)",
            (mode, provider, model, req, resp, source or "", n1 + n2),
        )
        con.commit()
        return int(cur.lastrowid)
    finally:
        con.close()


def _clean_details(details):
    out, hidden = {}, 0
    for key, value in details.items():
        if key not in DETAIL_FIELDS or value is None:
            continue
        text, n = redact(str(value))
        out[key] = text
        hidden += n
    return out, hidden


def annotate(exp_id, **details):
    """Дописать структурированные поля (problem, cause, solution, verified_by, correction)."""
    fields, hidden = _clean_details(details)
    if not fields:
        return
    sets = ", ".join("%s=?" % k for k in fields) + ", redactions=redactions+?"
    con = connect()
    try:
        con.execute("UPDATE experience SET %s WHERE id=?" % sets,
                    list(fields.values()) + [hidden, int(exp_id)])
        con.commit()
    finally:
        con.close()


def mark(exp_id, ok, note="", **details):
    """Оценка ответа: 1 сработало, 0 не сработало. Если не сказано иное, проверил пользователь."""
    note_clean, n = redact(note or "")
    fields, hidden = _clean_details(details)
    fields.setdefault("verified_by", "user")
    sets = "outcome=?, note=?, redactions=redactions+?" + "".join(", %s=?" % k for k in fields)
    con = connect()
    try:
        con.execute("UPDATE experience SET %s WHERE id=?" % sets,
                    [1 if ok else 0, note_clean, n + hidden] + list(fields.values()) + [int(exp_id)])
        con.commit()
    finally:
        con.close()


def get(exp_id):
    con = connect()
    try:
        row = con.execute("SELECT * FROM experience WHERE id=?", (int(exp_id),)).fetchone()
        return dict(row) if row else None
    finally:
        con.close()


def stats():
    con = connect()
    try:
        total = con.execute("SELECT COUNT(*) FROM experience").fetchone()[0]
        worked = con.execute("SELECT COUNT(*) FROM experience WHERE outcome=1").fetchone()[0]
        failed = con.execute("SELECT COUNT(*) FROM experience WHERE outcome=0").fetchone()[0]
        described = con.execute(
            "SELECT COUNT(*) FROM experience WHERE problem<>'' OR solution<>'' OR correction<>''"
        ).fetchone()[0]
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
            "unrated": total - rated, "described": described,
            "level": level, "level_title": title}
