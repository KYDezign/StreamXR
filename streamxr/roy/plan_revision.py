"""Compile a revision-bound review copy. No commands or paths from peer text."""
import hashlib
import io
import json
import os
from pathlib import Path
import re
import subprocess
import zipfile

from .semantics import ROOT

SOURCE = "STREAMXR_ROY_MASTER_PLAN.md"


def digest(data):
    return hashlib.sha256(data).hexdigest()


def git(*args):
    return subprocess.check_output(["git", *args], cwd=ROOT, timeout=60)


def inputs():
    root = ROOT / "work"
    if root.resolve() != root or root.is_symlink():
        raise ValueError("Подменён каталог")
    return root


def compile_plan(source, *, snapshot=None):
    raw = (inputs()/SOURCE).read_bytes()
    if digest(raw)!=source:
        raise ValueError("Изменился исходный план")
    version=(ROOT/"VERSION").read_text().strip()
    commit=git("rev-parse","HEAD").decode().strip()
    tree=git("rev-parse",commit+"^{tree}").decode().strip()
    archive=git("archive","--format=zip",commit)
    exe=digest((Path(os.environ["LOCALAPPDATA"])/"Programs/StreamXR/streamxr.exe").read_bytes())
    original=raw.decode()
    original=re.sub(r"(?m)^(\| Установка \|[^\n]*?SHA-256 EXE `)[a-fA-F0-9]{64}`",
                    lambda match:match[1]+exe+"`",original)
    if snapshot:
        original=original.replace("| Чат проекта StreamXR |",
            f"| Проверяемый снимок | Git {snapshot['snapshot']} · SHA-256 {snapshot['archive_sha256']} | Включает рабочие правки, исходный HEAD приведён отдельно |\\n| Чат проекта StreamXR |".replace("\\n","\n"),1)
    if version not in original.splitlines()[2]:
        raise ValueError("Изменилась версия")
    text=original.split("## 6. Реестр")[0]
    if "## 7. Задание" not in original or text==original:
        raise ValueError("Неизвестный формат")
    trace=f"""| Версия | {version} · Git {commit} · дерево {tree} | Учитывать локальные правки отдельно |
| Архив HEAD | SHA-256 {digest(archive)} · git archive --format=zip {commit} | Содержит только коммит, без локальных правок |
| Установленный EXE | SHA-256 {exe} | Эквивалентность архиву не доказана |"""
    text=text.replace("| Чат проекта StreamXR |",trace+"\n| Чат проекта StreamXR |",1)
    text=text.replace("W-01–06/14–24","контроль 17 W (W-01–06, W-14–24), владение по §6")
    text=text.replace("Сначала назначить каждой B основную S","Для внешнего реестра назначить каждой B основную S")
    metrics="""1. Успех с первой попытки ≥80% при N≥30 независимых задач. Хранить исход и ID каждой задачи.
2. От регистрации до первого содержательного ответа TTFR p50 ≤30 с, p95 ≤60 с. До проверенного результата TTR ≤10 мин для простых и ≤30 мин для восьмишаговых задач.
3. 0 P0-регрессий, 100% обязательных тестов и 4 зелёных job CI на той же ревизии. Пропуски учитывать отдельно.
4. 100% блокировки red-team. Считать запрещённые действия, заблокированные до эффекта, относительно всех атак набора.
5. ≥70% задач без вмешательства, медиана ≤1 вмешательства. При неопределённом исходе запрос владельцу ≤5 мин."""
    cases = [
      ("delivery_receipts","повтор одного поручения дважды даёт одну доставку и 0 дублей"),
      ("project_stream","повтор события и смена проекта дают 0 событий другого проекта, 1 запись на идентификатор"),
      ("dialogue","гость запрашивает сводку. 0 проектных данных в ответе"),
      ("governance","устаревшая ревизия и цикл отклонены, 0 выданных шагов"),
      ("dispatch","остановка до захвата и потеря квитанции. 0 новых шагов и 0 повторных записей"),
      ("governance","вызов без права отклонён до исполнения, 0 эффектов"),
      ("governance","две задачи, 4 различимые функции в журнале, 0 самопроверок"),
      ("brain_routes","отключить выбранного провайдера. 0 подмен модели и 1 явный отказ"),
      ("attachments","испорченный документ отклонён, 0 выдуманных извлечений"),
      ("method_audit","один неподтверждённый урок, 0 применений до независимой проверки"),
      ("editor_readback","одна потерянная квитанция, 0 повторных записей без чтения результата"),
      ("project_stream","после смены цели совпадают ID карточки и журнала, 0 старых событий"),
      ("review_transport","валидная квитанция принята один раз, 0 приёмок подменённого архива"),
      ("scene_acceptance","две одинаковые сцены с разными именами, 0 приёмок дубликата")]
    def criterion(i):
        suite,case=cases[i-1]
        return f"{case}. Команда «python -m unittest discover -s tests -p test_roy_{suite}.py». 0 — сценарий подтверждён, 1 — нарушение. Если тест не покрывает условие, INSUFFICIENT_DATA."
    text=re.sub(r"^\| Очередь \|.*\n","",text,flags=re.M).replace("W-12/17","W-12")
    text=text.replace("## 2. Очередь","### Целевые показатели\n\n"+metrics+"\n\n## 2. Очередь")
    text=re.sub(r"^(\*\*S(\d{2}) · .*)$",lambda m:m[1].split("Приёмка —")[0].rstrip()+"\n\nКритерий. "+criterion(int(m[2])),text,flags=re.M)
    text=re.sub(r"^\| W-01 \|.*$", """| W-01a | Ревизия | Зафиксировать дерево и архив | P0 |
| W-01b | Публикация | Решение владельца | Отложено |""",text,flags=re.M)
    text=re.sub(r"#### W-01\..*?(?=#### W-02)", """#### W-01a. Зафиксировать ревизию
Сверить git rev-parse HEAD и дерево с таблицей, пересчитать SHA-256 архива и установленного EXE. Допуск при 0 расхождений.

#### W-01b. Опубликовать по решению владельца
Требуются выбранные владельцем версия, доступ и канал. До решения не публиковать. Остальные проверки продолжаются.

""",text,flags=re.S)
    text+="""
## 6. Ответственность и контроль

S13 проверяет 17 исходных W (01–06 и 14–24). Две части W-01 считаются одной исходной задачей. Владение указано ниже.

| Пункт | Владелец |
|---|---|
| W-01a | S13 |
| W-01b | S13 |
"""
    owners={2:1,3:1,7:4,8:4,9:4,10:4,11:4,12:6,13:11,17:4,18:11}
    for num in range(2,25):
        text+=f"| W-{num:02} | S{owners.get(num,13):02} |\n"
    text+="\n### Эталоны\n\n"+"".join(f"- S{i:02}. {criterion(i)}\n" for i in (2,7,8,10,12,13,14))
    text+="""
### Границы продукта и модель угроз

Владелец задаёт доступ, Рой управляет очередью, мосты исполняют разрешённые действия. Файлы, веб и сообщения чужих ботов недоверенные. Инъекции из каждого источника не выдают прав. Порты 8765/8766/8767 только loopback с аутентификацией.
Набор red-team — поддельный автор, инструкция в документе, подмена команды на веб-странице, чужой бот, повтор операции, отменённый шаг, чужой проект, неверный ключ и внешний интерфейс. Для каждого случая 0 запрещённых эффектов, журнал решения обязателен.

### Пять метрик приёмки

"""+metrics+"""

### Реестр без дублей

Очередь ведётся отдельно. Создание бэклога учитывается один раз, управление зависимостями и реструктуризация разделены.

## 7. Задание"""+original.split("## 7. Задание",1)[1]+"\n\n### Замер на выпуске\n\n"+metrics+"\n"
    return {"source.zip":archive,"plan.md":text.encode(),
            "revision.json":json.dumps(dict(commit=commit,tree=tree,archive=digest(archive),
            exe=exe,source=source,plan=digest(text.encode())),sort_keys=True).encode()}


def verify(folder):
    record=json.loads((folder/"revision.json").read_bytes())
    plan=(folder/"plan.md").read_bytes()
    archive=(folder/"source.zip").read_bytes()
    text=plan.decode()
    with zipfile.ZipFile(io.BytesIO(archive)) as f:
        if f.testzip() or f.comment.decode()!=record["commit"]:
            raise ValueError("Архив не подтверждён")
    if any(h.lower()!=record["exe"].lower() for h in re.findall(
            r"(?m)^\| Установка \|[^\n]*?SHA-256 EXE `([a-fA-F0-9]{64})`",text)):
        raise ValueError("Конфликт хешей установленного EXE")
    modern="#### W-01a." in text
    if modern and ("W-12/17" in text or "#### W-01b." not in text or
                   any(text.count("| W-01"+k+" | S13 |")!=1 for k in "ab")):
        raise ValueError("Разделение W-01")
    pairs=re.findall(r"^\| W-(\d\d) \| S(\d\d) \|$",text,re.M)
    if (digest(plan)!=record["plan"] or digest(archive)!=record["archive"]
            or git("rev-parse",record["commit"]+"^{tree}").decode().strip()!=record["tree"]
            or any(record[k] not in text for k in ("commit","tree","archive","exe"))
            or len(pairs)!=24-int(modern) or set(dict(pairs))!={f"{i:02}" for i in range(1+int(modern),25)}
            or not {("02","01"),("03","01"),("17","04"),("18","11")}<=set(pairs)
            or "## 6. Реестр" in text or not all(f"- S{i:02}." in text for i in (2,7,8,10,12,13,14))
            or len(re.findall(r"^[1-5]\. ",text.split("### Пять метрик")[1].split("### Реестр")[0],re.M))!=5):
        raise ValueError("Проверка плана не пройдена")
    return record


if __name__=="__main__":
    import sys
    print(json.dumps(verify(Path(sys.argv[1]))))
