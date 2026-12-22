"""Уровень 1: поиск по опыту.

Оценённые записи журнала (outcome 0/1) превращаются в векторы локальной моделью эмбеддингов.
Перед ответом облачной модели находятся похожие прошлые запросы, и в системную подсказку
добавляется короткая справка: что сработало и чего повторять не стоит.
Без запущенного рантайма поиск молча отключается, чат продолжает работать.
"""
import hashlib
import math
import operator
from array import array

from .. import config
from ..db import connect
from ..runtime import get_runtime

FIELD_LIMIT = 400


def _text(row):
    t = row["request"] or ""
    if row["problem"]:
        t += "\n" + row["problem"]
    return t[:4000]


def _hash(text):
    return hashlib.sha1(text.encode("utf-8")).hexdigest()[:16]


def _pack(vec):
    norm = math.sqrt(sum(x * x for x in vec)) or 1.0
    return array("f", (x / norm for x in vec)).tobytes()


def _unpack(blob):
    a = array("f")
    a.frombytes(blob)
    return a


def index_pending(runtime, model, limit=32) -> int:
    """Считает векторы для оценённых записей, у которых их нет или текст изменился."""
    con = connect()
    try:
        rows = con.execute(
            "SELECT e.id, e.request, e.problem, v.text_hash AS h FROM experience e "
            "LEFT JOIN experience_vec v ON v.exp_id=e.id AND v.model=? "
            "WHERE e.outcome IS NOT NULL", (model,)).fetchall()
    finally:
        con.close()
    todo = []
    for r in rows:
        t = _text(r)
        if r["h"] != _hash(t):
            todo.append((r["id"], t))
            if len(todo) >= limit:
                break
    if not todo:
        return 0
    vectors = runtime.embed(model, [t for _, t in todo])
    con = connect()
    try:
        for (exp_id, t), vec in zip(todo, vectors):
            con.execute(
                "INSERT OR REPLACE INTO experience_vec(exp_id, model, dim, vec, text_hash) "
                "VALUES (?,?,?,?,?)", (exp_id, model, len(vec), _pack(vec), _hash(t)))
        con.commit()
    finally:
        con.close()
    return len(todo)


def find(runtime, model, query, k=3, min_score=0.55) -> list:
    """Похожие оценённые записи: список словарей со счётом сходства, лучшие первыми."""
    q = _unpack(_pack(runtime.embed(model, [query])[0]))
    con = connect()
    try:
        rows = con.execute(
            "SELECT e.id, e.request, e.response, e.outcome, e.note, e.problem, e.cause, "
            "e.solution, e.correction, v.vec FROM experience_vec v "
            "JOIN experience e ON e.id=v.exp_id WHERE v.model=? AND e.outcome IS NOT NULL",
            (model,)).fetchall()
    finally:
        con.close()
    scored = []
    for r in rows:
        v = _unpack(r["vec"])
        if len(v) != len(q):
            continue
        score = sum(map(operator.mul, q, v))
        if score >= min_score:
            d = {k_: r[k_] for k_ in r.keys() if k_ != "vec"}
            d["score"] = round(score, 4)
            scored.append(d)
    scored.sort(key=lambda d: -d["score"])
    return scored[:k]


def _cut(text, n=FIELD_LIMIT):
    text = " ".join((text or "").split())
    return text if len(text) <= n else text[:n].rstrip() + "..."


def build_context(hits, max_chars=2000) -> str:
    if not hits:
        return ""
    lines = ["Опыт прошлых обменов (подсказка, а не истина; учитывай, только если подходит):"]
    for h in hits:
        head = "- Похожий запрос: «%s». " % _cut(h["request"], 200)
        if h["outcome"] == 1:
            body = "Это сработало: " + _cut(h["solution"] or h["response"])
        else:
            body = "Это НЕ сработало"
            why = h["cause"] or h["note"]
            if why:
                body += " (" + _cut(why, 200) + ")"
            if h["correction"]:
                body += ". Исправление: " + _cut(h["correction"])
            body += ". Не повторяй эту ошибку."
        lines.append(head + body)
    text = "\n".join(lines)
    return text if len(text) <= max_chars else text[:max_chars].rstrip() + "..."


def context_for(prompt, runtime=None):
    """Справка из опыта для запроса: (текст, число найденных записей). Ошибки не пробрасываются."""
    try:
        cfg = config.load()
        c = cfg["recall"]
        if not c.get("enabled") or not (prompt or "").strip():
            return "", 0
        model = cfg["local"]["ollama"]["embed_model"]
        rt = runtime or get_runtime()
        if not rt.is_available():
            return "", 0
        index_pending(rt, model)
        hits = find(rt, model, prompt, k=int(c.get("k", 3)), min_score=float(c.get("min_score", 0.55)))
        return build_context(hits, int(c.get("max_chars", 2000))), len(hits)
    except Exception:
        return "", 0
