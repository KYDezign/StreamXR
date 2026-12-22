"""One versioned vocabulary for the installed learning screen and Figma Bridge."""
from datetime import datetime, timezone
from functools import lru_cache
import json
from pathlib import Path


@lru_cache(maxsize=1)
def load_model():
    model = json.loads(Path(__file__).with_name("figma_activity_model.json").read_bytes())
    nodes = {node["id"] for node in model["nodes"]}
    if len(nodes) != len(model["nodes"]) or not all(set(path["nodes"]) <= nodes for path in model["paths"]):
        raise ValueError("Нарушена структура модели обучения")
    return model


def short(value):
    return " ".join(str(value or "").split())[:230]


def instant(value):
    if isinstance(value, (float, int)):
        return datetime.fromtimestamp(value, timezone.utc).isoformat(timespec="seconds")
    return value or None


def live_flow(db, tables, research, practice, *, alive_research, alive_practice, paused, at=None):
    model = load_model()
    labels = {node["id"]:node["label"] for node in model["nodes"]}
    now = (at or datetime.now(timezone.utc)).isoformat(timespec="seconds")
    def lane(role, state, detail, time, *, override=None):
        phase = override or next((group for group,states in model["states"][role].items() if state in states), "unknown")
        if paused:
            phase = "paused"
        return {"id":role,"phase":phase,"label":labels[phase],"detail":short("Обучение приостановлено пользователем" if paused else detail),
                "at":instant(time)}
    queued = 0
    latest = active = None
    if "course_mentor_reviews" in tables:
        active = db.execute("""SELECT status,claimed_at,requested_at FROM course_mentor_reviews
            WHERE status IN ('reviewing','queued') ORDER BY (status='reviewing') DESC, requested_at LIMIT 1""").fetchone()
        queued = db.execute("SELECT count(*) FROM course_mentor_reviews WHERE status='queued'").fetchone()[0]
        latest = db.execute("""SELECT status,completed_at FROM course_mentor_reviews
            WHERE completed_at IS NOT NULL ORDER BY completed_at DESC LIMIT 1""").fetchone()
    research_state = research.get("state")
    current = research.get("current") or {}
    research_detail = current.get("title") or current.get("url") or research.get("lastEvent") or "Исследователь ещё не сообщил о работе"
    if research_state == "catalog_idle":
        research_detail = research.get("lastEvent") or "Все доступные адреса текущего каталога просмотрены"
    researcher = lane("research",research_state,research_detail,research.get("updatedAt"),
                      override="unknown" if alive_research is False else None)
    state = practice.get("state")
    detail = practice.get("detail")
    pending = 0
    if {"practice_capability_requests","practice_targets"} <= tables:
        pending = db.execute("""SELECT count(*) FROM practice_capability_requests q WHERE NOT EXISTS
            (SELECT 1 FROM practice_targets t WHERE t.source=q.source)""").fetchone()[0]
    if state == "waiting_for_adapter" and pending:
        detail = f"Темам нужен способ проверки в Figma · {pending}"
    if state == "passed":
        detail = "Последняя работа принята. Ожидаю следующее доступное упражнение."
    returned = (state in {"model_pending","model_generating","ready","locally_verified"} and practice.get("revision",1)>1)
    student = lane("practice",state,detail or "Ученик ещё не сообщил о работе",practice.get("updatedAt"),
                   override="unknown" if alive_practice is False else "revision" if returned else None)
    if active:
        phase,claimed,requested = active
        mentor = lane("mentor",phase,("Проверяет результат и критерии" if phase=="reviewing" else "Получена работа")+
                     (f" · в очереди {queued}" if queued else ""), claimed or requested)
    elif "course_mentor_reviews" in tables:
        interrupted=db.execute("SELECT COUNT(*) FROM course_mentor_reviews WHERE status='needs_attention'").fetchone()[0]
        mentor = lane("mentor","needs_attention" if interrupted else "idle",
                      f"Прерванных проверок · {interrupted}" if interrupted else "Новых работ на проверку нет",
                      latest[1] if latest else None)
    else:
        mentor = lane("mentor",None,"Журнал наставника ещё не создан",None)
    return {"schemaVersion":1,"modelVersion":model["version"],"observedAt":now,"paused":paused,"staleAfterSeconds":90,
            "model":{key:model[key] for key in ("version","title","lanes","nodes","paths")},
            "lanes":[researcher,student,mentor],"awaitingCapability":pending}
