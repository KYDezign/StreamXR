"""Scoped reviewer feedback. Never promote peer prose to commands or permissions."""
import json
import re
from . import peer_work, rooms

RULES = (
    "Каждый блок и пункт отчитай отдельно. Дай статус, файл и строку, команду с выводом, commit и SHA-256.",
    "Веди состояния и квитанции. Зависимый шаг только после приёмки предыдущего Ноликом.",
    "При блокировке укажи одной строкой препятствие, что проверено и предлагаемый вариант.",
    "Сначала изучи подходящий навык и укажи его в отчёте. Отметь противоречия.",
    "При возврате сообщи только изменения и результат повторения той же проверки.",
    "В ожидании приёмки выполняй разрешённые независимые пункты.",
    "Решай доступное самостоятельно. Запрашивай приёмку и помощь при неясности, повторном возврате или решении владельца.",
)
METHODS = {
    "W-02": "Проверять число наборов и сырую сводку npm test.",
    "W-03": "Проверять общий запуск по журналам трёх наборов и совпадению ревизии исходников.",
    "W-05": "Отличать отсутствующий старый файл от пропуска обязательного. Проверять переносимость путей.",
    "A": "Для проверки плана нужны plan.md, полные SHA-256 и вывод plan_revision.",
}


def capture(db,w,mid,body):
    if not peer_work.valid(db,w) or mid<=w["mid"]:
        return
    refs=re.findall(r"\bWORK-[A-Z0-9-]+",body.upper())
    if not refs or not all(r==w["ref"] or r.startswith(w["ref"]+"-") for r in refs):
        return
    db.execute("""CREATE TABLE IF NOT EXISTS roy_peer_lessons(
       goal INTEGER,plan TEXT,mid INTEGER,code TEXT,source TEXT,proof TEXT,
       PRIMARY KEY(goal,plan,mid,code))""")
    keys=set(re.findall(r"\b(?:W-\d{2}|S\d{2})\b",body))
    if re.search(r"\b(?:возврат|исправь|замечани[ея]|ошибк[аи])\b",body,re.I):
        keys.update(re.findall(r"\bWORK-[A-Z0-9-]+-([A-F])\b",body.upper()))
        keys.update(re.findall(r"(?i)блок\s+([A-F])\s+на возврате",body.upper()))
    if re.search(r"блок\s+[AА]\s+на возврате",body,re.I):
        keys.add("A")
    for code in keys:
        db.execute("INSERT OR IGNORE INTO roy_peer_lessons VALUES(?,?,?,?,?,NULL)",
                   (w["goal"],w["plan"],mid,code,peer_work.sha(body.encode())))


def record(db,w,code,raw):
    if rooms._exists(db,"roy_peer_lessons"):
        db.execute("UPDATE roy_peer_lessons SET proof=? WHERE goal=? AND plan=? AND code=?",
            (peer_work.sha(raw) if json.loads(raw)["ok"] else None,w["goal"],w["plan"],code))


def read(db,w):
    if not rooms._exists(db,"roy_peer_lessons") or not peer_work.valid(db,w):
        return []
    return [dict(message=mid,code=code,method=METHODS.get(code,"Сверить замечание с исходным заданием и повторить проверку после исправления."),localProof=proof)
        for mid,code,proof in db.execute("""SELECT mid,code,proof FROM roy_peer_lessons
          WHERE goal=? AND plan=? ORDER BY mid DESC,code LIMIT 32""",(w["goal"],w["plan"]))]


def observe(db):
    if not rooms._exists(db,"roy_peer_work"):
        return
    for w in db.execute("""SELECT w.* FROM roy_peer_work w JOIN goals g ON g.id=w.goal
           WHERE g.state IN ('active','paused','blocked')""").fetchall():
        if not peer_work.valid(db,w):
            continue
        for mid,body in db.execute("""SELECT mid,body FROM dialogue WHERE chat=? AND owner=? AND actor=?
              AND topic=? AND peer=1 AND mid>? AND instr(body,?) ORDER BY mid DESC LIMIT 20""",
              (w["chat"],w["owner"],w["peer"],w["topic"],w["mid"],w["ref"])):
            capture(db,w,mid,body)
