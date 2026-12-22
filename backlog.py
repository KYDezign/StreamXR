# backlog.py: бэклог StreamXR. python backlog.py [show|next|resume|start|done|block|add|at|md]
import argparse, json, sys, time
from pathlib import Path

from repo_root import repository_root
ROOT = repository_root()
DB = ROOT / "backlog.json"
MD = ROOT / "BACKLOG.md"
LOG = ROOT / "logs" / "agent_log.jsonl"
PRI = ["P0", "P1", "P2", "P3", "P4"]
NAMES = {"P0": "сейчас", "P1": "основа", "P2": "далее", "P3": "позже", "P4": "в конце"}

# id, название, приоритет, зона, зависимости, статус, заметка
SEED = [
 ("B01", "Бэклог и точка продолжения для ИИ", "P0", "release", [], "doing", ""),
 ("B02", "Подключить роли agents/*.md к промпту (buildSystem, agentChat)", "P0", "react-ui", ["B01"], "todo", "roleText передаётся из agentChat.js:231 в buildSystem (проверено чтением кода); задача закрыта"),
 ("B03", "shell_run: запуск команд из белого списка с подтверждением", "P0", "rust-tauri", [], "todo", "прочитать конец files.rs и riskOf"),
 ("B04", "Правило непустого ответа внутри промпта агентов", "P0", "providers", ["B02"], "todo", ""),
 ("B05", "Снять ложную ошибку R08 в redact.py:43", "P0", "stream-model", [], "todo", ""),
 ("B06", "Чистый коммит, .gitignore, проверка следов ИИ", "P1", "release", [], "todo", "коммитит пользователь"),
 ("B07", "Решение: оставить Tauri + React, графику PySide6 убрать", "P1", "release", [], "todo", "рекомендация: Tauri"),
 ("B08", "Убрать хлам старой линии (README, заглушки)", "P1", "release", ["B07"], "doing", "частично сделано"),
 ("B09", "GigaChat: проверить 4 модели, изучить доступность по тарифам", "P1", "providers", [], "todo", ""),
 ("B10", "RouterAPI: ключ, проверка моделей, каталог", "P1", "providers", [], "todo", "формат GET /models не подтверждён"),
 ("B11", "Unreal: группы редакторов, у каждой свои инструменты", "P1", "unreal", ["B03"], "todo", "20 наборов уже получены"),
 ("B12", "Правила записи в UE и обход блокировки экрана Windows", "P1", "unreal", ["B11"], "todo", ""),
 ("B13", "Отбор инструментов под лимит 7000 символов, расчёт максимума", "P1", "mcp-connectors", ["B11"], "todo", ""),
 ("B14", "Правила безопасности MCP и коннекторы для всех программ СТРИМ", "P1", "mcp-connectors", ["B11"], "todo", ""),
 ("B15", "Проверить цикл ответ-вызов-результат на списке акторов", "P1", "unreal", ["B02", "B13"], "todo", "detectTargets уже исправлен"),
 ("B16", "Навыки из kb/skills, формат SKILL.md", "P2", "stream-model", ["B15"], "todo", "прочитать также BRIEF_STREAM_2.0, stream_chat.py, load_guard.py"),
 ("B17", "Раздел Агенты в интерфейсе, роли оркестратора", "P2", "react-ui", ["B16"], "todo", ""),
 ("B18", "Решение по приватности: моковые данные можно, данные завода нет", "P2", "providers", [], "todo", "нужен ли локальный провайдер Ollama"),
 ("B19", "Blender: uvx blender-mcp, проверить load_guard.py", "P2", "mcp-connectors", ["B15"], "todo", ""),
 ("B20", "Figma: Dev Mode MCP", "P2", "mcp-connectors", ["B19"], "todo", ""),
 ("B21", "PowerPoint, Word, Excel", "P3", "mcp-connectors", ["B20"], "todo", "PowerPoint строго последним"),
 ("B22", "Поиск в интернете через агента РОЙ: изучить и улучшить", "P2", "providers", [], "todo", "web_search на регулярках хрупкий"),
 ("B23", "Модель СТРИМ: перенос на Rust или Python-сервис рядом", "P2", "stream-model", [], "todo", "нужны варианты и рекомендация"),
 ("B24", "Уровень 1: поиск похожих случаев, bge-m3", "P3", "stream-model", ["B23"], "todo", ""),
 ("B25", "Уровень 2: выгрузка датасета", "P3", "stream-model", ["B24"], "todo", ""),
 ("B26", "Уровень 3: дообучение LoRA, сначала условия и лицензии", "P3", "stream-model", ["B25"], "todo", ""),
 ("B27", "Живой уровень обучения в интерфейсе", "P3", "react-ui", ["B24"], "todo", ""),
 ("B28", "Потоковый вывод, видимое рассуждение, запуск, пауза, стоп", "P2", "react-ui", ["B02"], "todo", ""),
 ("B29", "Стиль как в старом СТРИМе по реальному CSS", "P3", "react-ui", [], "todo", ""),
 ("B30", "Проекты с привязкой к папке, история чатов", "P3", "react-ui", [], "todo", ""),
 ("B31", "Релиз: иконка, тесты, подпись, автообновление, диагностика", "P3", "release", [], "todo", ""),
 ("B32", "Токены: всего, потрачено, осталось, сброс", "P4", "providers", [], "todo", "отложено вами"),
 ("B33", "Монтаж: свой упрощённый видеоредактор", "P4", "release", [], "todo", "на потом"),
 ("B34", "Сценарий проекта (часть B) по выделенному профилю", "P4", "unreal", [], "todo", "после всего"),
 ("B35", "STREAM: сверить версию, убрать облачные связи, чистка, реестр проектов", "P4", "release", [], "todo", "выбрать нужное"),
 ("B36", "Сравнить методы построения агентов и цифровых двойников", "P4", "release", [], "todo", ""),
 ("B37", "Напомнить: изучить AI_NPZ_Qwen", "P4", "release", [], "todo", "напомнить в конце"),
]


def load():
    if not DB.exists():
        tasks = [dict(id=a, title=b, pri=c, zone=d, deps=e, status=f, note=g, why="")
                 for a, b, c, d, e, f, g in SEED]
        return {"tasks": tasks, "resume": {}}
    return json.loads(DB.read_text(encoding="utf-8"))


def save(d):
    DB.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8", newline="\n")
    MD.write_text(render(d), encoding="utf-8", newline="\n")


def by_id(d):
    return {t["id"]: t for t in d["tasks"]}


def waiting(t, m):
    return [x for x in t["deps"] if x in m and m[x]["status"] != "done"]


def state(t, m):
    if t["status"] == "done":
        return "готово"
    if t["status"] == "blocked":
        return "заблокирована: " + (t.get("why") or "причина не указана")
    w = waiting(t, m)
    if w:
        return "ждёт " + ", ".join(w)
    return "в работе" if t["status"] == "doing" else "готова к старту"


def ready(d):
    m = by_id(d)
    r = [t for t in d["tasks"] if t["status"] in ("todo", "doing") and not waiting(t, m)]
    return sorted(r, key=lambda t: (t["status"] != "doing", PRI.index(t["pri"]), t["id"]))


def cycles(d):
    m, bad = by_id(d), []
    def walk(i, path):
        if i in path:
            bad.append(" -> ".join(path[path.index(i):] + [i])); return
        for x in m.get(i, {"deps": []})["deps"]:
            walk(x, path + [i])
    for t in d["tasks"]:
        walk(t["id"], [])
    return sorted(set(bad))


def last_step():
    if not LOG.exists():
        return None
    last = None
    for line in LOG.read_text(encoding="utf-8").splitlines():
        try:
            last = json.loads(line)
        except ValueError:
            pass
    return last


def render(d):
    m = by_id(d)
    done = sum(1 for t in d["tasks"] if t["status"] == "done")
    out = ["# Бэклог StreamXR", "", "Готово %d из %d. Обновлено %s." % (done, len(d["tasks"]), time.strftime("%Y-%m-%d %H:%M")), ""]
    for p in PRI:
        items = [t for t in d["tasks"] if t["pri"] == p]
        if not items:
            continue
        out += ["## %s: %s" % (p, NAMES[p]), ""]
        for t in items:
            dep = (" (после " + ", ".join(t["deps"]) + ")") if t["deps"] else ""
            note = (" Заметка: " + t["note"]) if t["note"] else ""
            out.append("- **%s** %s. Зона: %s.%s Статус: %s.%s" % (t["id"], t["title"], t["zone"], dep, state(t, m), note))
        out.append("")
    return "\n".join(out) + "\n"


def cmd_resume(d):
    m = by_id(d)
    doing = [t for t in d["tasks"] if t["status"] == "doing"]
    rs = d.get("resume") or {}
    print("ПРОДОЛЖИТЬ С ЭТОГО МЕСТА")
    print("")
    if doing:
        for t in doing:
            print("В работе: [%s] %s (зона %s)" % (t["id"], t["title"], t["zone"]))
    else:
        print("Задач в работе нет.")
    if rs.get("file") or rs.get("note"):
        print("Точка: %s%s" % (rs.get("file", ""), (":" + str(rs["line"])) if rs.get("line") else ""))
        if rs.get("note"):
            print("Что дальше: " + rs["note"])
    s = last_step()
    if s:
        print("Последний шаг журнала: %s, %s, %s, статус %s" % (s["ts"], s["role"], s["task"], s["status"]))
    nxt = [t for t in ready(d) if t["status"] == "todo"][:3]
    if nxt:
        print("")
        print("Следующие готовые задачи:")
        for t in nxt:
            print("  [%s] %s: %s (зона %s)" % (t["id"], t["pri"], t["title"], t["zone"]))
            if t["note"]:
                print("        " + t["note"])
    print("")
    print("Не перечитывать: HANDOFF и историю чата. Читать только файл из «Точки» и роль нужной зоны agents/<зона>.md.")
    c = cycles(d)
    if c:
        print("ВНИМАНИЕ, циклы зависимостей: " + "; ".join(c))


def main():
    p = argparse.ArgumentParser()
    s = p.add_subparsers(dest="cmd")
    for n in ("start", "done"):
        s.add_parser(n).add_argument("id")
    b = s.add_parser("block"); b.add_argument("id"); b.add_argument("--why", required=True)
    a = s.add_parser("add"); a.add_argument("--title", required=True)
    a.add_argument("--pri", default="P2"); a.add_argument("--zone", default="release")
    a.add_argument("--dep", default=""); a.add_argument("--note", default="")
    t = s.add_parser("at"); t.add_argument("--file", default=""); t.add_argument("--line", type=int, default=0)
    t.add_argument("--note", default="")
    for n in ("show", "next", "resume", "md"):
        s.add_parser(n)
    g = p.parse_args()
    d = load(); m = by_id(d)
    if g.cmd in ("start", "done", "block"):
        if g.id not in m:
            print("Нет задачи %s. Посмотрите номера: python backlog.py show" % g.id); return 1
        if g.cmd == "start":
            w = waiting(m[g.id], m)
            if w:
                print("Нельзя начать %s: сначала закройте %s." % (g.id, ", ".join(w))); return 1
            m[g.id]["status"] = "doing"
        elif g.cmd == "done":
            m[g.id]["status"] = "done"
        else:
            m[g.id]["status"] = "blocked"; m[g.id]["why"] = g.why
        save(d); print("%s: %s" % (g.id, state(m[g.id], m))); return 0
    if g.cmd == "add":
        if g.pri not in PRI:
            print("Приоритет из: " + ", ".join(PRI)); return 1
        deps = [x.strip() for x in g.dep.split(",") if x.strip()]
        miss = [x for x in deps if x not in m]
        if miss:
            print("Нет зависимостей: " + ", ".join(miss)); return 1
        import re
        nums = [int(m.group()) for x in d["tasks"] for m in [re.search(r'\d+$', x["id"])] if m]
        nid = "B%02d" % ((max(nums) if nums else 0) + 1)
        d["tasks"].append(dict(id=nid, title=g.title, pri=g.pri, zone=g.zone, deps=deps, status="todo", note=g.note, why=""))
        save(d); print("Добавлено %s" % nid); return 0
    if g.cmd == "at":
        d["resume"] = {"file": g.file, "line": g.line, "note": g.note}
        save(d); print("Точка продолжения записана."); return 0
    if g.cmd == "resume":
        cmd_resume(d); save(d); return 0
    if g.cmd == "next":
        r = ready(d)[:5]
        if not r:
            print("Готовых задач нет. Проверьте блокировки: python backlog.py show")
        for t in r:
            print("[%s] %s %s (зона %s)" % (t["id"], t["pri"], t["title"], t["zone"]))
        save(d); return 0
    save(d)
    print(render(d))
    return 0


if __name__ == "__main__":
    sys.exit(main())
