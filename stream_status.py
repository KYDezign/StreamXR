# -*- coding: utf-8 -*-
# stream_status.py - реестр ядра СТРИМ: единый источник правды о состоянии.
# python stream_status.py            собрать stream_registry.json и .md
# python stream_status.py --export   напечатать снапшот для вставки любой ИИ
# python stream_status.py --check    показать без записи
import json, subprocess, sys, datetime
from pathlib import Path
ROOT = Path(__file__).resolve().parent
FRONT = ROOT / "frontend"

def read_json(p):
    try: return json.loads(p.read_text(encoding="utf-8-sig"))
    except Exception: return {}

def ver(p, key="version"):
    d = read_json(p) if p.suffix == ".json" else {}
    if not d and p.suffix == ".toml":
        for line in p.read_text(encoding="utf-8-sig").splitlines():
            if line.strip().startswith(key):
                return line.split("=")[1].strip().strip('"')
    return d.get(key, "")

def agents():
    out = []
    for f in sorted((ROOT / "agents").glob("*.md")):
        head = ""
        try:
            lines = f.read_text(encoding="utf-8-sig").splitlines()
            for l in lines[:6]:
                if l.startswith("Зона:") or l.startswith("Роль"):
                    head = l.strip("# ").strip(); break
        except Exception: pass
        out.append({"id": f.stem, "head": head})
    return out

def skills():
    out = []
    for d in sorted((ROOT / "skills").glob("*")) if (ROOT / "skills").exists() else []:
        sk = d / "SKILL.md"
        if sk.exists():
            first = sk.read_text(encoding="utf-8-sig").splitlines()
            trig = next((l for l in first[:12] if l.lower().startswith("когда")), "")
            out.append({"id": d.name, "trigger": trig})
    return out

def ollama_models():
    try:
        r = subprocess.run(["ollama", "list"], capture_output=True, text=True, timeout=20)
        if r.returncode != 0: return []
        return [l.split()[0] for l in r.stdout.splitlines()[1:] if l.strip()]
    except Exception: return []

def backlog_summary():
    try:
        d = read_json(ROOT / "backlog.json")
        ts = d.get("tasks", [])
        c = {"done": 0, "doing": 0, "todo": 0, "blocked": 0}
        for t in ts: c[t.get("status", "todo")] = c.get(t.get("status", "todo"), 0) + 1
        ready = [t for t in ts if t.get("status") in ("todo", "doing")][:12]
        return {"total": len(ts), "counts": c,
                "ready": [{"id": t.get("id"), "pri": t.get("pri"), "title": t.get("title")} for t in ready]}
    except Exception: return {"total": 0, "counts": {}, "ready": []}

def handoff_state():
    try:
        txt = (ROOT / "HANDOFF.md").read_text(encoding="utf-8-sig")
        keys = ("Последний запуск", "Статус", "Этап", "Установщик")
        return {k: next((l.split(":", 1)[1].strip() for l in txt.splitlines()
                         if l.strip().startswith("- " + k)), "") for k in keys}
    except Exception: return {}

def build():
    fs_tools = ["fs_roots", "fs_list", "fs_stat", "fs_read", "fs_search",
                "fs_edit", "fs_write", "fs_mkdir", "fs_delete"]
    return {
        "generated": datetime.datetime.now().strftime("%Y-%m-%d %H:%M"),
        "versions": {
            "package": ver(FRONT / "package.json"),
            "tauri": ver(FRONT / "src-tauri" / "tauri.conf.json"),
            "cargo": ver(FRONT / "src-tauri" / "Cargo.toml"),
        },
        "state": handoff_state(),
        "agents": agents(),
        "skills": skills(),
        "models": {
            "local": ollama_models(),
            "cloud": ["GigaChat-3-Ultra", "GigaChat-2-Max", "GigaChat-2-Pro", "GigaChat-2", "router"],
        },
        "tools": {
            "files": fs_tools,
            "shell": ["shell_run"],
            "web": ["web_search"],
            "backlog": ["backlog (python backlog.py)"],
            "mcp_sets": ["unreal", "blender", "figma", "powerpoint"],
        },
        "backlog": backlog_summary(),
    }

def to_md(r):
    L = ["# РЕЕСТР ЯДРА СТРИМ", "Обновлён: " + r["generated"], ""]
    v = r["versions"]
    L += ["## Версия", "- package.json: " + v["package"],
          "- tauri.conf.json: " + v["tauri"], "- Cargo.toml: " + v["cargo"], ""]
    st = r["state"]
    L += ["## Состояние"]
    for k in ("Последний запуск", "Статус", "Этап", "Установщик"):
        if st.get(k): L.append("- " + k + ": " + st[k])
    L.append("")
    b = r["backlog"]
    L += ["## Бэклог", "- всего задач: %d, готово: %d, в работе: %d, всего: %d, заблокировано: %d"
          % (b["total"], b["counts"].get("done", 0), b["counts"].get("doing", 0),
             b["counts"].get("todo", 0), b["counts"].get("blocked", 0))]
    for t in b["ready"][:8]:
        L.append("- %s (%s) %s" % (t["id"], t["pri"], t["title"]))
    L.append("")
    L += ["## Агенты (%d)" % len(r["agents"])]
    for a in r["agents"]:
        L.append("- %s%s" % (a["id"], (" - " + a["head"]) if a["head"] else ""))
    L.append("")
    L += ["## Навыки (%d)" % len(r["skills"])]
    for s in r["skills"]:
        L.append("- %s%s" % (s["id"], (" · " + s["trigger"]) if s["trigger"] else ""))
    L.append("")
    L += ["## Модели", "- локальные (%d): %s" % (len(r["models"]["local"]), ", ".join(r["models"]["local"]) or "Ollama недоступна"),
          "- облачные (%d): %s" % (len(r["models"]["cloud"]), ", ".join(r["models"]["cloud"]))]
    L.append("")
    tl = r["tools"]
    n = len(tl["files"]) + len(tl["shell"]) + len(tl["web"]) + len(tl["backlog"])
    L += ["## Инструменты", "- files (%d): %s" % (len(tl["files"]), ", ".join(tl["files"])),
          "- shell: shell_run (белый список)", "- web: web_search (отдельная группа, не сквозной поиск)",
          "- backlog: python backlog.py",
          "- MCP-наборы (подключаются в «Коннекторы»): %s" % ", ".join(tl["mcp_sets"]),
          "- всего базовых инструментов: %d" % n]
    L += ["", "## Что делать ИИ",
          "- Прочитай этот реестр перед работой: это фактическое состояние, а не догадки.",
          "- Управляй стримом инструментами: fs_read/fs_edit файлов ядра, shell_run проверок,",
          "  backlog для задач, web_search только когда не хватает знаний реестра.",
          "- Не заявляй о версиях и числе инструментов без чтения реестра."]
    return "\n".join(L) + "\n"

def main():
    args = sys.argv[1:]
    r = build()
    if "--export" in args:
        print(to_md(r)); return 0
    if "--check" not in args:
        (ROOT / "stream_registry.json").write_text(json.dumps(r, ensure_ascii=False, indent=1), encoding="utf-8")
        (ROOT / "stream_registry.md").write_text(to_md(r), encoding="utf-8")
    print("Реестр: агентов %d, навыков %d, моделей локальных %d, инструментов %d, задач %d"
          % (len(r["agents"]), len(r["skills"]), len(r["models"]["local"]),
             len(r["tools"]["files"]) + len(r["tools"]["shell"]) + len(r["tools"]["web"]),
             r["backlog"]["total"]))
    return 0

if __name__ == "__main__":
    sys.exit(main())
