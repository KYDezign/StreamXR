"""Приватный указатель проверенных методов. Квитанции не являются командами."""
import hashlib
import json
import os
from pathlib import Path
import re


# Только редакторские формулировки. Файл индекса не задаёт ни текста, ни правил доступа.
# Последнее поле объясняет переносимость. Пустое поле всегда требует совпадения проекта.
METHODS = {
    "local": ("providers stream-model roy", "модел|провайдер|локальн|ollama",
              "Локальный маршрут проверяется по установленной модели и отсутствию удалённого адреса до передачи истории.",
              "Условие локальной обработки одинаково для любых входных данных."),
    "separate": ("architect reviewer roy", "профил|знани|библиотек|обуч",
                 "Для общей библиотеки пригоден метод, сохраняющий смысл при замене всех данных заказчика.",
                 "Критерий отделяет метод от любых данных проекта."),
    "bind": ("architect mcp-connectors coder rust-tauri", "документ|файл|проект|ключ|хеш",
             "При чтении проверяются и привязка ключа к проекту, и совпадение отпечатка содержимого.",
             "Проверка целостности и принадлежности не зависит от объекта."),
    "repeat": ("verifier reviewer stream-model roy", "при[её]м|навык|провер|обуч|урок",
               "Для повторного применения навыка требуется независимая проверка на другой задаче с отдельным артефактом.",
               "Проверяется независимость двух наблюдений, содержание не переносится."),
    "restore": ("builder release rust-tauri", "архив|восстан|релиз|сборк",
                "Контрольное восстановление проходит в пустом каталоге со сверкой описи и контрольных сумм.",
                "Порядок проверки копии не зависит от продукта."),
    "grant": ("blender mcp-connectors verifier", "blender|блендер|доступ|прав",
              "Отказ и успех после решения владельца фиксируются отдельно. Успех чтения не доказывает право записи.", ""),
    "artifact": ("blender verifier coder", "черт[её]ж|квитанц|артефакт|восстан",
                 "Проверка артефакта включает отказ при подмене файла и успешное чтение восстановленной версии.", ""),
    "backlog": ("backlog roy", "б[еэ]клог|задач|статус",
                "После отказа смены статуса важны фактическая карточка, её зависимости и повторное чтение статуса.", ""),
    "canvas": ("figma ux-ui", "figma|фигм|макет|сло[йя]|фрейм",
               "После ошибки создания слоя сверяется актуальное дерево. Отсутствие нового узла проверяется до повтора.", ""),
    "read": ("coder builder rust-tauri", "файл|путь|код",
             "Перед повтором чтения после ошибки сверяются каталог, имя и доступность файла в выбранном проекте.", ""),
    "connect": ("mcp-connectors unreal blender", "подключ|коннектор|мост|сесси",
                "После отказа подключения отдельно проверяются доступность коннектора и активная сессия.", ""),
    "figma.auto-layout.padding": ("figma ux-ui", "отступ|padding|auto.?layout",
                                  "Отступы сверяются по четырём сторонам контейнера и фактическим границам вложенных элементов.",
                                  "Геометрия отступов не зависит от документа."),
    "figma.auto-layout.grid-resize": ("figma ux-ui react-ui", "сетк|grid|ширин|размер",
                                      "Сетка проверяется при двух ширинах по переносу элементов и сохранению промежутков.",
                                      "Проверяется поведение одной схемы компоновки на разных примерах."),
    "figma.text.reflow": ("figma ux-ui react-ui", "текст|строк|перенос|подпис",
                          "При изменении ширины текста сверяются перенос строк, высота блока и отсутствие обрезки.",
                          "Признак корректного переноса применим к произвольной строке."),
    "widget": ("unreal ux-ui coder", "виджет|дерев|интерфейс",
               "В дереве сверяются имена виджетов. После повторной загрузки проверяются размеры и перекрытие кнопок.", ""),
    "camera": ("unreal verifier", "камер|масштаб|карт|маршрут",
               "При смене масштаба отдельно сверяются цель камеры, видимый путь и возврат к исходному объекту.", ""),
    "materials": ("unreal builder release", "материал|шейдер|shader|сборк",
                  "Успех сборки дополняется проверкой ошибок компиляции материалов и кадра на целевой платформе.", ""),
    "gesture": ("unreal ux-ui verifier", "жест|ввод|нажат|клик|мыш",
                "Для ввода различаются попадание на экране, событие и видимое изменение состояния. Проверяется обратный ход.", ""),
    "contrast": ("unreal ux-ui react-ui", "фон|контраст|панел|текст",
                 "Контраст подписей оценивается после наложения на сцену на светлом и тёмном фоне.", ""),
    "handoff": ("unreal verifier", "переход|экран|загруз|кадр",
                "Готовность данных и первый отрисованный кадр проверяются раздельно, включая границы перехода.", ""),
    "units": ("office architect reviewer", "показател|единиц|данны|связ",
              "У показателя сверяются объект, единица измерения, источник и время. Внутренние связи учитываются однократно.", ""),
    "session": ("unreal builder", "редактор|перезапуск|сесси|сборк",
                "Перед перезапуском учитываются несохранённые данные. После запуска сверяются активный проект и видимая сцена.", ""),
}


def location():
    root = Path(os.environ["LOCALAPPDATA"])
    path = root / "StreamXR" / "Roy" / "learned" / "index.json"
    if not root.is_absolute() or path.resolve() != path:
        raise ValueError("Недоступен локальный каталог уроков.")
    return path


def scope(project_id):
    if not isinstance(project_id, str) or not re.fullmatch(r"[\w.-]{1,128}", project_id) or project_id in (".", ".."):
        raise ValueError("Нужен идентификатор проекта.")
    return hashlib.sha256(("roy-project:" + project_id).encode()).hexdigest()


def _load():
    try:
        with location().open("rb") as stream:
            doc = json.loads(stream.read(262145))
        if doc["version"] != 1 or not isinstance(doc["entries"], list) or not isinstance(doc["counts"], dict):
            raise ValueError
        for row in doc["entries"]:
            reason = METHODS[row["key"]][3]
            if ((row["scope"] != "*" if reason else not re.fullmatch("[0-9a-f]{64}", row["scope"]))
                    or not isinstance(row["proof"], list) or not row["proof"]
                    or not all(re.fullmatch("[0-9a-f]{64}", value) for value in row["proof"])):
                raise ValueError
        if not all(type(n) is int and 0 <= n < 10**9 for n in doc["counts"].values()):
            raise ValueError
        return doc["entries"], doc["counts"]
    except (ValueError, KeyError, TypeError, OSError, RuntimeError):
        return [], {}


def brief(role: str, task: str, project_id: str) -> str:
    try:
        current = scope(project_id)
    except ValueError:
        return ""
    if not isinstance(role, str) or not isinstance(task, str):
        return ""
    matches = []
    for row in _load()[0]:
        roles, pattern, text, _ = METHODS[row["key"]]
        if (row["scope"] in (current, "*") and role.removeprefix("roy-") in roles.split()
                and re.search(pattern, task[:2000], re.I)):
            matches.append((row["scope"] == "*", text))
    notes = []
    for text in dict.fromkeys(t for _, t in sorted(matches)):
        if len("\n".join(notes + [text])) <= 600:
            notes.append(text)
    return "\n".join(notes)


def summary() -> str:
    rows, counts = _load()
    if not rows:
        return "Проверенная библиотека методов пока недоступна."
    shared = sum(row["scope"] == "*" for row in rows)
    try:
        distinct = len({row["key"] for row in rows})
        return (f"Разных методов — {distinct}, из них общих — {shared}. Проектных привязок — {len(rows)-shared}. "
                f"Журнал проекта — {counts['verified']} из {counts['lessons']} записей с проверенными файлами. "
                f"Контрольные раунды — {counts['rounds']}. Подтверждённых упражнений курса — {counts['course']}. "
                f"Запросов наставника на доработку — {counts['revise']}. "
                f"Событий инструментов — {counts['events']}, из них ошибок — {counts['errors']}. "
                f"Решений приёмки — {counts['decisions']}. Уроки подбираются по роли и проекту. "
                "Веса модели не менялись.")[:700]
    except KeyError:
        return "Недостаточно данных об охвате."


_PRACTICE = (
    "figma.auto-layout.padding",
    "figma.auto-layout.grid-resize",
    "figma.text.reflow",
)


def practice(role: str, skill_id: str) -> str:
    """Пример повторной проверки из курса. Упражнения не прибавляют проектных приёмок."""
    if not isinstance(role, str) or skill_id not in ("ui-kit", *_PRACTICE):
        return ""
    role = role.removeprefix("roy-")
    # Только опубликованные в локальной описи общие упражнения с парой квитанций.
    # Описания берём из METHODS. Содержимое курса в подсказку не переносится.
    eligible = {row["key"] for row in _load()[0]
                if row["scope"] == "*" and len(set(row["proof"])) >= 2}
    for key in _PRACTICE:
        roles, _, check, _ = METHODS[key]
        if key in eligible and skill_id in ("ui-kit", key) and role in roles.split():
            return "Пример проверки макета из курса. " + check
    return ""


# Фиксированный приём, без текста проекта и команд. Его текст входит в ревизию
# сравнения. Проверки доступа, профиля и доказательств обязательны в обеих группах.
TRIAL_HINTS = {
    "document": ("Документ", "Сопоставь каждый пункт запроса с фрагментом черновика. "
                 "Восполни пропуски по исходным данным, отдели факты от допущений."),
    "code": ("Код", "Проверь предлагаемый код на граничном вводе и на типовом примере. "
             "Отдели ожидаемый результат от фактически выполненной проверки."),
    "project_status": ("Состояние", "Раздели подтверждённое состояние и недостающие данные. "
                       "Отметь, какой факт повлиял на следующий шаг."),
    "backlog": ("Задачи", "Проверь порядок задач по зависимостям. Различай закрытые задачи, "
                "доступные следующие шаги и задачи, ожидающие решения."),
}
