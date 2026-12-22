# agent_log.py: бортовой самописец агентов StreamXR
# python agent_log.py add --role R --task T --files "a;b" --check "x=ок" --status записано --note N
# python agent_log.py [--all] [--role R] [--stats]
import argparse, json, logging, re, sys, time
from pathlib import Path
ROOT = Path(__file__).resolve().parent
J = ROOT / "logs" / "agent_log.jsonl"
ST = ("записано", "собрано", "проверено в окне", "не удалось")
S1 = re.compile(r"(?i)\b(api[_-]?key|token|password|пароль|ключ)\b\s*[:=]\s*\S+")
S2 = re.compile(r"(?i)([A-Z]:\\Users\\)[^\\\s]+")

def clean(t):
    return S2.sub(lambda m: m.group(1) + "***", S1.sub(lambda m: m.group(1) + ": ***", t)).strip()

def steps():
    if not J.exists():
        return []
    out = []
    for line in J.read_text(encoding="utf-8").splitlines():
        try:
            out.append(json.loads(line))
        except json.JSONDecodeError as e:
            logging.warning(f"Ошибка декодирования JSON: {e}. Строка: {line}")
    return out

def main():
    p = argparse.ArgumentParser()
    sub = p.add_subparsers(dest="cmd")
    a = sub.add_parser("add")
    a.add_argument("--role", required=True)
    a.add_argument("--task", required=True)
    a.add_argument("--files", default="")
    a.add_argument("--check", default="")
    a.add_argument("--status", default="записано")
    a.add_argument("--note", default="")
    p.add_argument("--all", action="store_true")
    p.add_argument("--role")
    p.add_argument("--stats", action="store_true")
    g = p.parse_args()
    if g.cmd == "add":
        if g.status not in ST:
            print("Статус: " + ", ".join(ST)); return 1
        s = {"ts": time.strftime("%Y-%m-%d %H:%M:%S"), "role": clean(g.role),
             "task": clean(g.task), "files": [clean(x) for x in g.files.split(";") if x.strip()],
             "checks": [{"name": clean(k), "verdict": clean(v)} for k, v in
                        (i.split("=", 1) for i in g.check.split(";") if "=" in i)],
             "status": g.status, "note": clean(g.note)}
        J.parent.mkdir(exist_ok=True)
        with open(J, "a", encoding="utf-8", newline="\n") as f:
            f.write(json.dumps(s, ensure_ascii=False) + "\n")
        print("Шаг записан: %s · %s · %s" % (s["ts"], s["role"], s["status"])); return 0
    d = steps()
    if g.role:
        d = [x for x in d if x.get("role") == g.role]
    if g.stats:
        c = {}
        for x in d:
            k = (x.get("role"), x.get("status")); c[k] = c.get(k, 0) + 1
        print("Всего шагов: %d" % len(d))
        for k in sorted(c, key=str):
            print("  %-16s %-18s %d" % (k[0], k[1], c[k]))
        return 0
    for i, s in enumerate(d if g.all else d[-10:], 1):
        print("[%d] %s  %s" % (i, s["ts"], s["role"]))
        print("    задача  : " + s["task"])
        if s["files"]: print("    файлы   : " + ", ".join(s["files"]))
        for c in s["checks"]: print("    проверка: %s - %s" % (c["name"], c["verdict"]))
        print("    статус  : " + s["status"])
        if s["note"]: print("    заметка : " + s["note"])
        print("")
    if not d: print("Записей пока нет.")
    return 0

if __name__ == "__main__":
    sys.exit(main())
