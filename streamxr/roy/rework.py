"""Карта повторной сверки. Не меняет граф, права, маршруты и результаты шагов."""
import re

from .dispatch import MAX_ATTEMPTS


# Обе проверки используют только полученные на этой попытке факты.
# Старый ответ и замечания проверяющего не являются свидетельствами.
_CHECKS = {
    "project_status": (
        "Привязка свежей сводки к текущему проекту и полям критерия.",
        "Сверка каждого поля с новой сводкой без переноса старых значений.",
    ),
    "backlog": (
        "Открытые задачи только из свежей выборки с указанием её границ.",
        "Построчная сверка задач. Общий размер очереди требует отдельного подтверждения.",
    ),
    "calculation": (
        "Проверка исходных величин и пересчёт пропущенного выражения.",
        "Расчёт заново по исходным данным и проверка обратной подстановкой.",
    ),
    "answer": (
        "Сопоставление замечания с пропущенной частью критерия.",
        "Построение ответа заново из проверенных данных без опоры на прошлый вывод.",
    ),
}
_FOCUS = (
    (re.compile(r"сравн|отлич|разниц|отклонен|дельт|compare|delta", re.I),
     "Общая база сравнения, период и направление разницы."),
    (re.compile(r"%|единиц|размерност|точност|округл|процент|precision|units", re.I),
     "Единицы, масштаб и точность итогового значения."),
    (re.compile(r"источник|ссылк|свидетельств|доказательств|source|evidence", re.I),
     "Связь каждого утверждения с доступным свидетельством."),
    (re.compile(r"формат|таблиц|столбц|пункт|пол(?:е|я|ей|ях)\b|спис(?:ок|к)|json|format", re.I),
     "Полнота обязательных полей и соответствие формы ответа."),
)


def strategy(step, previous):
    """Сводка для контекста до claim. Пустой словарь ничего не разрешает.

    previous — уже отобранные диспетчером зависимости после governance.verified.
    Принимаем его проекцию и полные записи. Содержимое задач, квитанций и ответов
    не переносится. Проверка привязки и права повтора остаётся у диспетчера.
    """
    if not isinstance(step, dict) or not isinstance(previous, (list, tuple)):
        return {}
    attempts = step.get("attempts")
    criterion = step.get("criterion")
    if (type(attempts) is not int or not 1 <= attempts < MAX_ATTEMPTS
            or not isinstance(criterion, str) or not criterion.strip() or len(criterion) > 260
            or step.get("state", "ready") != "ready"):
        return {}
    work = step.get("work_type")
    if step.get("kind") == "action" and work in ("project_status", "backlog"):
        mode = work
    elif step.get("kind") == "answer":
        mode = "calculation" if work == "calculation" else "answer"
    else:
        return {}

    seq = step.get("seq", 8)
    if type(seq) is not int or not 1 <= seq <= 8 or len(previous) >= seq:
        return {}
    deps = step.get("depends_on", list(range(1, len(previous) + 1)))
    if (not isinstance(deps, (list, tuple)) or len(deps) != len(previous)
            or any(type(n) is not int or not 0 < n < seq for n in deps)
            or len(set(deps)) != len(deps)):
        return {}
    for row in previous:
        if (not isinstance(row, dict) or row.get("state", "pass") != "pass"
                or row.get("verified", True) is not True):
            return {}
        # Без метаданных проверки допустима только точная проекция диспетчера.
        if "verified" not in row and not {"task", "answer"}.issubset(row):
            return {}
    if any("seq" in row for row in previous):
        ids = [row.get("seq") for row in previous]
        if any(type(n) is not int for n in ids) or sorted(ids) != sorted(deps):
            return {}

    checks = [_CHECKS[mode][0 if attempts == 1 else 1]]
    if previous:
        checks.append("Сохранение подтверждённых результатов зависимостей без повторной выдачи.")
    checks.extend(note for pattern, note in _FOCUS if pattern.search(criterion))
    checks.append("По каждому условию критерия — подтверждение или явный пробел.")
    return {"attempt": attempts + 1, "mode": mode, "verified_count": len(previous), "checks": checks}
