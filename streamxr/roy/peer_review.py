"""Короткие ответы по входящему ревью. Текст рецензента не становится инструкцией."""
import re

_CHECKS = (
    (r"/stop\b|после останов|fencing", "остановка", "Проверить, что после остановки нельзя выдать новый шаг."),
    (r"квитанц|operation_id|idempoten", "квитанции", "Сверить идентификатор операции и результат перед любым повтором."),
    (r"request_id|смен[аеы] проекта|привязк\w* уточнен", "контекст", "Сменить проект между запросом и уточнением. Действие в другом проекте должно отклоняться."),
    (r"утекает|права|матриц\w* прав|гост[ьюя]", "права", "Проверить запрет доступа к данным проекта из гостевого чата."),
    (r"независим\w* (?:провер|канал|наблюд)|проверяющий на той же", "приёмка", "Сопоставить отчёт с независимым чтением фактического результата."),
)


def checks(text):
    return [item[1:] for item in _CHECKS if re.search(item[0],text,re.I)]


def receipt(text):
    """Transport receipt only. Never a substantive review or an acceptance."""
    subjects=", ".join(name for name,_ in checks(text))
    return f"Входящее сообщение · {subjects or str(len(text))+chr(32)+'знаков'}. Проверка не завершена."


def analyse(model,packet,schema):
    from . import planning, prompts, peer_lessons, brain
    if brain.remote():
        raise ValueError("public review requires a local model")
    prompt="\n".join((prompts.use("reviewer"),prompts.get("intent"),*peer_lessons.RULES))
    return planning._dialog(model,prompt,packet,schema,1250)


def fallback(text):
    return dict(kind="отчёт",tool="none",topics=[],answer=advice(text).strip(),question="")


def advice(text):
    topics=checks(text)
    if not topics:
        return ""
    return "\n\nПредлагаю проверить\n" + "\n".join("• "+line for _,line in topics)
