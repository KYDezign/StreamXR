"""Предложения к методикам Роя. Внешний текст не попадает в навыки или подсказки."""
import hashlib
import json
import re

from . import assignment, public_search, roster, semantics, web_reader


# В поисковик уходит только открытая тема, выбранная по ключу из справочника.
_TOPICS = {
    "planning": "task planning", "project_status": "project status",
    "architecture": "architecture", "backlog": "backlog", "document": "document",
    "calculation": "spreadsheet", "unreal_scene": "unreal engine",
    "unreal_blueprint": "unreal blueprint", "unreal_map": "unreal level",
    "blender_model": "blender", "ux_flow": "user flow", "figma_layout": "figma",
    "figma_tokens": "figma tokens", "react_component": "react",
    "code": "coding", "tauri_api": "tauri", "mcp_connection": "mcp",
    "model_provider": "llm", "model_learning": "evaluation", "build": "build",
    "release": "release", "install_review": "installation", "code_review": "code review",
    "acceptance": "acceptance",
}

# Идентифицируем конкретную карточку навыка, не выдачу, репозиторий или установщик.
_SLUG = r"[A-Za-z0-9][A-Za-z0-9_.-]{0,80}"
_CARD = re.compile(rf"https://skills\.sh/{_SLUG}/{_SLUG}/{_SLUG}/?")
_MARKDOWN = re.compile(rf"https://github\.com/({_SLUG}/{_SLUG})/blob/"
                       rf"({_SLUG}/(?:(?:{_SLUG}|\.(?:agents|claude))/){{0,8}}SKILL\.md)")
_HASH = re.compile("[0-9a-f]{64}")

# Страница может предложить только понятие для проверки. Формулировки локальные,
# не превращаются в команды, результаты приёмки или запросы новых разрешений.
_VISUAL = {"blender_model", "unreal_scene", "unreal_map"}
_UI = {"ux_flow", "figma_layout", "figma_tokens", "react_component"}
_CHECKS = (
    (_VISUAL, r"orthographic|top.view|front.view|side.view|multi.view",
     "Сопоставить вид сверху и боковые проекции с эталоном."),
    (_VISUAL, r"topology|manifold|normals|intersections",
     "Проверить геометрию, пересечения и направление нормалей."),
    (_VISUAL | {"document", "calculation"}, r"units|dimensions|scale",
     "Сверить единицы измерения и контрольные размеры."),
    (_UI, r"keyboard|focus|accessibility", "Проверить переходы с клавиатуры и видимость фокуса."),
    (_UI, r"contrast|wcag", "Измерить контраст текста и элементов управления."),
    (_UI | _VISUAL, r"screenshots?|visual.diff|reference.image",
     "Сравнить снимок с эталоном при одинаковом масштабе."),
    (None, r"baseline|benchmark", "Сопоставить результат с исходным замером при одинаковых условиях."),
    (None, r"validation|edge.cases?|negative.test|failure",
     "Проверить отказ на некорректном входе."),
    (None, r"rollback|recovery|backup", "Уточнить способ восстановления и проверить его на копии."),
    (None, r"sources?|provenance|citations?", "Сверить утверждения с первоисточниками."),
    (None, r"reproduc\w*|regression|repeatability", "Повторить проверку на другом примере."),
)


def _source(url):
    if not isinstance(url, str) or len(url) > 512:
        return None
    if _CARD.fullmatch(url) and public_search._safe_link(url):
        return url.rstrip("/")
    match = _MARKDOWN.fullmatch(url)
    if match and public_search._safe_link(url):
        # Для просмотра GitHub берём текст без меню, скриптов и связанных ресурсов.
        return f"https://raw.githubusercontent.com/{match[1]}/{match[2]}"
    return None


def _checks(key, text):
    return [label for scope, pattern, label in _CHECKS
            if (scope is None or key in scope)
            and re.search(rf"\b(?:{pattern})\b", text, re.I)][:3]


def _binding(key):
    role, reviewer = assignment.select_pair(key, enabled=None)
    resource, _, _ = semantics.binding(role, roster.WORK_TYPES[key].skill, reviewer, key)
    return resource


def _adapt(key, skill, url, page):
    if not isinstance(page, dict) or page.get("url") != _source(url):
        return None
    text = page.get("text")
    if not isinstance(text, str) or not 40 <= len(text) <= 12000:
        return None
    digest = hashlib.sha256(text.encode()).hexdigest()
    if digest != page.get("sha256") or web_reader._INJECTION.search(text):
        return None
    words = public_search._terms(text)
    if not set(_TOPICS[key].split()) <= words:
        return None
    if _MARKDOWN.fullmatch(url) and not re.search(r"(?im)^description\s*:", text):
        return None
    checks = _checks(key, text)
    if not checks:
        return None
    return dict(state="quarantine", work_type=key, url=url, sha256=digest, skill=skill["id"],
                skill_hash=skill["sha256"], checks=checks)


def discover(work_type, still_allowed):
    """Ищет до двух идей для назначенного типа работы после разрешения публичного поиска.

    Запускать вне транзакции. При отзыве разрешения отбрасываем и уже прочитанное.
    SHA-256 относится к видимому тексту web_reader. Автоустановки нет.
    """
    if (not callable(still_allowed) or not isinstance(work_type, str)
            or work_type not in _TOPICS or work_type not in roster.WORK_TYPES):
        return []
    skill = _binding(work_type)
    results, seen = [], set()
    for site, word in (("skills.sh", "skills"), ("github.com", "SKILL.md")):
        if not still_allowed():
            return []
        try:
            rows = public_search.lookup(f"site:{site} {_TOPICS[work_type]} {word}")
        except (OSError, ValueError):
            continue
        for row in rows[:4] if isinstance(rows, list) else ():
            url = row.get("url") if isinstance(row, dict) else None
            target = _source(url)
            if not target or target in seen:
                continue
            if not still_allowed():
                return []
            seen.add(target)
            try:
                page = web_reader.read(target)
            except (OSError, ValueError):
                page = None
            if not still_allowed():
                return []
            candidate = _adapt(work_type, skill, url, page)
            if candidate and all(candidate["sha256"] != r["sha256"] for r in results):
                results.append(candidate)
            if len(results) >= 2 or len(seen) >= 3:
                return results
        if results:
            break
    return results


def _valid(row):
    if (not isinstance(row, dict) or row.get("state") != "quarantine"
            or set(row) != {"state", "work_type", "skill", "skill_hash", "url", "sha256", "checks"}):
        return False
    key = row["work_type"]
    if not isinstance(key, str) or key not in _TOPICS or not _source(row["url"]):
        return False
    skill = _binding(key)
    checks = row["checks"]
    allowed = {label for scope, _, label in _CHECKS if scope is None or key in scope}
    return (row["skill"] == skill["id"] and row["skill_hash"] == skill["sha256"]
            and isinstance(row["sha256"], str) and _HASH.fullmatch(row["sha256"]) is not None
            and isinstance(checks, list) and 1 <= len(checks) <= 3
            and all(isinstance(c, str) and c in allowed for c in checks))


def summary(records):
    """Только для владельца. Текст отчёта нельзя использовать для исполнения или обучения."""
    lines = []
    for row in records[:2] if isinstance(records, list) else ():
        if not _valid(row):
            continue
        lines.append(f"{row['skill']} · {roster.WORK_TYPES[row['work_type']].subject}\n" +
                     "\n".join(f"• {check}" for check in row['checks']) +
                     f"\n{row['url']}\nSHA-256 текста {row['sha256'][:12]}…")
    if not lines:
        return "Не нашёл подходящих проверок в открытых описаниях навыков."
    return "На проверку. Внешние навыки в карантине, установка отключена.\n\n" + "\n\n".join(lines)


_FIND = re.compile(r"(?i)\b(?:найди|поищи|подбери|ищи|отыщи|find|search)\b")
_NOUN = re.compile(r"(?i)\b(?:навык\w*|скилл?\w*|skills?)\b")
_MENU = re.compile(r"(?i)(?:покажи\s+)?карантин\s+(?:навыков|скиллов)(?:\s+([1-9]\d?))?[.?! ]*")


def install(db):
    # Отдельная таблица без связи с реестром разрешений и активными методиками.
    db.execute("""CREATE TABLE IF NOT EXISTS roy_skill_quarantine(
        id INTEGER PRIMARY KEY, owner INTEGER NOT NULL, work_type TEXT NOT NULL,
        digest TEXT NOT NULL, record TEXT NOT NULL, UNIQUE(owner,work_type,digest))""")


def requested(text):
    return bool(_FIND.search(text) and _NOUN.search(text))


def permitted(text):
    from . import research
    return (requested(text) and research.public(text)
            and not re.search(r"(?i)\b(?:не|нельзя|запрещаю|don't|never|not|локальн\w*|local|offline|без интернета)\b", text))


def _owner(db, owner):
    from . import brain
    return type(owner) is int and owner > 0 and brain.owner(db) == owner


def find(db, row, model):
    """Только текущая просьба владельца. Решение о типе работы принимает выбранная модель."""
    from . import brain, planning
    owner = row["owner"]
    profile = brain.snapshot(db)

    def authorized():
        return (row["actor"] == row["chat"] == owner and _owner(db, owner)
                and brain.snapshot(db) == profile and not row["peer"]
                and brain.remote() == (None if profile["provider"] == "local" else profile)
                and db.execute("""SELECT 1 FROM dialogue WHERE chat=? AND mid=? AND actor=?
                    AND owner=? AND state='queued' AND quote_kind='skill_source' AND body=?
                    AND photo_id='' AND auto_token='' AND peer=0""",
                    (owner, row["mid"], owner, owner, row["body"])).fetchone() is not None)

    if not authorized() or not permitted(row["body"]):
        return "Для внешнего поиска нужна прямая просьба владельца с общедоступной темой.", []
    catalog = {k: v.subject for k, v in roster.WORK_TYPES.items() if k in _TOPICS}
    answer = planning._dialog(model,
        "Определи тип работы, для которой пользователь явно попросил поискать внешний навык. "
        "Выбери ключ из каталога. Если указана только локальная библиотека, запроса на поиск "
        "навыка нет или предмет неясен, выбери none.",
        {"request": row["body"], "catalog": catalog},
        planning._object({"work_type": planning._enum([*catalog, "none"])}), 64)
    key = answer.get("work_type") if isinstance(answer, dict) else None
    if not isinstance(key, str) or key not in catalog:
        return "Уточните, для какой работы искать внешний навык.", []
    records = discover(key, authorized)
    if not authorized():
        return "Запрос или профиль изменился. Новые предложения не сохранил.", []
    msg = summary(records)
    if records:
        msg += "\nИсточники можно открыть по запросу «покажи карантин навыков»."
    return msg, records


def save(db, owner, records):
    """Вызывается только в транзакции успешного ответа. Не сохраняем тело диалога или страниц."""
    if not _owner(db, owner):
        return
    for row in records[:2]:
        if _valid(row):
            db.execute("""INSERT OR REPLACE INTO roy_skill_quarantine(owner,work_type,digest,record)
                VALUES(?,?,?,?)""", (owner, row["work_type"], row["sha256"],
                                     json.dumps(row, ensure_ascii=False)))
    db.execute("""DELETE FROM roy_skill_quarantine WHERE owner=? AND id NOT IN
        (SELECT id FROM roy_skill_quarantine WHERE owner=? ORDER BY id DESC LIMIT 24)""", (owner, owner))


def menu(db, owner, text):
    match = _MENU.fullmatch(text)
    if not match or not _owner(db, owner):
        return None
    page = int(match[1] or "1")
    rows = []
    for key, digest, body in db.execute("""SELECT work_type,digest,record FROM roy_skill_quarantine
            WHERE owner=? ORDER BY id DESC LIMIT 24""", (owner,)):
        try:
            row = json.loads(body)
            if _valid(row) and row["work_type"] == key and row["sha256"] == digest:
                rows.append(row)
        except (ValueError, TypeError, RecursionError):
            continue
    if not 1 <= page <= len(rows):
        return "На этой странице нет предложений для текущей версии навыков."
    suffix = f"\nДалее — «карантин навыков {page+1}»." if page < len(rows) else ""
    return f"Предложение {page} из {len(rows)}\n" + summary([rows[page-1]]) + suffix
