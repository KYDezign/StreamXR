# -*- coding: utf-8 -*-
r"""Агент ошибок StreamXR (mistakes): память об ошибках, их исправлении и правилах «как надо».

  python mistakes.py brief [область ...]   правила перед работой (--all: все записи)
  python mistakes.py list                  все записи кратко
  python mistakes.py check                 проверка кода по известным ошибкам (код выхода 1 при ошибках)
  python mistakes.py learn FILE            разобрать лог (BUILD_LOG.txt и т.п): известные ошибки засчитать, новые в очередь
  python mistakes.py learn --journal [PATH] то же по журналу приложения (события mistake)
  python mistakes.py ingest                принять knowledge\new_mistake.json (его создаёт ИИ через fs_write)
  python mistakes.py add --title T --area A --cause C --fix F --rule R [--sig REGEX] [--keys REGEX] [--scope always|chat|dev]
  python mistakes.py seen ID               запись повторилась: счётчик +1

База: knowledge\mistakes.json (хранится в git). Очередь новых ошибок: logs\mistakes_inbox.jsonl.
Те же записи при сборке попадают в приложение: ИИ в чате получает правила в системном сообщении
и подсказку «как исправить», когда вызов инструмента вернул известную ошибку.
"""
import datetime
import hashlib
import json
import os
import re
import sys
import warnings
from pathlib import Path

ROOT = Path(__file__).resolve().parent
KB = ROOT / "knowledge" / "mistakes.json"
NEW = ROOT / "knowledge" / "new_mistake.json"
INBOX = ROOT / "logs" / "mistakes_inbox.jsonl"
CURSOR = ROOT / "logs" / "mistakes_cursor.json"
SKIP = {".git", "node_modules", "target", "dist", "release", "legacy", "logs", "gen", "_snapshot", "_to_delete", ".venv", "venv"}
AREAS = {"rust", "js", "css", "scripts", "chat", "build", "windows", "ai-behavior", "git", "release"}

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")


def load():
    if not KB.exists():
        return {"version": 1, "entries": []}
    return json.loads(KB.read_text(encoding="utf-8-sig"))


def save(d):
    KB.parent.mkdir(parents=True, exist_ok=True)
    KB.write_text(json.dumps(d, ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")


def today():
    return datetime.date.today().isoformat()


def next_id(d):
    nums = [int(e["id"][1:]) for e in d["entries"] if re.fullmatch(r"M\d+", e.get("id", ""))]
    return "M%03d" % (max(nums, default=0) + 1)


def sig_match(entry, text):
    for s in entry.get("sig", []):
        try:
            if re.search(s, text, re.I):
                return True
        except re.error:
            pass
    return False


def mask(text):
    text = re.sub(r"(?i)((?:api[_-]?key|token|password|secret|authorization)\s*[:=]\s*)\S+", r"\1***", text)
    text = re.sub(r"(?i)([A-Za-z]:\\Users\\)[^\\\r\n]{1,40}", r"\1<user>", text)
    return text


def show(e, full=True):
    print("%s [%s] %s%s" % (e["id"], e.get("area", ""), e["title"], "  (не решено)" if e.get("status") == "open" else ""))
    if full:
        print("   Как надо: " + e["rule"])
        print("   Исправить: " + e["fix"])
        print("   Причина: " + e["cause"])


def cmd_brief(args):
    d = load()
    want = [a for a in args if not a.startswith("--")]
    out = [e for e in d["entries"] if "--all" in args or e.get("scope") == "always" or e.get("area") in want
           or any(w.lower() in (e["title"] + e.get("keys", "")).lower() for w in want)]
    if not out:
        print("Записей нет.")
    for e in out:
        show(e)
    return 0


def cmd_list(_):
    for e in load()["entries"]:
        print("%s [%s] %s (встречалась %s)" % (e["id"], e.get("area", ""), e["title"], e.get("seen", 1)))
    return 0


def valid_entry(x):
    miss = [k for k in ("title", "cause", "fix", "rule") if not str(x.get(k, "")).strip()]
    if miss:
        return "не заполнено: " + ", ".join(miss)
    for s in x.get("sig", []) + ([x["keys"]] if x.get("keys") else []):
        try:
            re.compile(s)
        except re.error as e:
            return "неверное регулярное выражение %r: %s" % (s, e)
    if x.get("area") not in AREAS:
        return "area должна быть одной из: " + ", ".join(sorted(AREAS))
    return ""


def put(x):
    d = load()
    for e in d["entries"]:
        if e["title"].strip().lower() == x["title"].strip().lower():
            e["seen"] = e.get("seen", 1) + 1
            e["last"] = today()
            for k in ("fix", "rule", "cause"):
                if x.get(k):
                    e[k] = mask(x[k])
            save(d)
            print("Уже была запись %s, счётчик %d, текст обновлён." % (e["id"], e["seen"]))
            return e
    e = {"id": next_id(d), "title": mask(x["title"]), "area": x["area"], "scope": x.get("scope", "dev"),
         "sig": x.get("sig", []), "keys": x.get("keys", ""), "cause": mask(x["cause"]), "fix": mask(x["fix"]),
         "rule": mask(x["rule"]), "seen": 1, "first": today(), "last": today(), "status": x.get("status", "fixed")}
    d["entries"].append(e)
    save(d)
    print("Записано " + e["id"] + ": " + e["title"])
    return e


def cmd_add(args):
    x, i = {"sig": []}, 0
    while i < len(args):
        a = args[i]
        if a.startswith("--") and i + 1 < len(args):
            k, v = a[2:], args[i + 1]
            if k == "sig":
                x["sig"].append(v)
            else:
                x[k] = v
            i += 2
        else:
            i += 1
    err = valid_entry(x)
    if err:
        print("Не записано: " + err)
        return 1
    put(x)
    return 0


def cmd_ingest(_):
    if not NEW.exists():
        print("Нет файла " + str(NEW))
        return 1
    try:
        x = json.loads(NEW.read_text(encoding="utf-8-sig"))
    except ValueError as e:
        print("Файл не читается как JSON: " + str(e))
        return 1
    if isinstance(x.get("sig"), str):
        x["sig"] = [x["sig"]]
    x.setdefault("sig", [])
    err = valid_entry(x)
    if err:
        print("Не записано: " + err)
        return 1
    put(x)
    NEW.unlink()
    return 0


def cmd_seen(args):
    d = load()
    for e in d["entries"]:
        if args and e["id"] == args[0]:
            e["seen"] = e.get("seen", 1) + 1
            e["last"] = today()
            save(d)
            print("%s: встречалась %d раз." % (e["id"], e["seen"]))
            return 0
    print("Нет записи " + (args[0] if args else ""))
    return 1


ERR_LINE = re.compile(r"^\s*(error(\[E\d+\])?:|Error:|Traceback|SyntaxError|\w+Error:|npm error|ERROR\b|✖)", re.I)


def inbox(source, text):
    key = hashlib.sha1(re.sub(r"\d+", "#", text).encode("utf-8")).hexdigest()[:12]
    INBOX.parent.mkdir(parents=True, exist_ok=True)
    have = INBOX.read_text(encoding="utf-8").splitlines() if INBOX.exists() else []
    if any(('"key": "%s"' % key) in l for l in have):
        return False
    with INBOX.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps({"key": key, "ts": today(), "source": source, "text": mask(text)[:600]}, ensure_ascii=False) + "\n")
    return True


def learn_text(source, blocks):
    d = load()
    hit, new = {}, []
    for text in blocks:
        m = next((e for e in d["entries"] if sig_match(e, text)), None)
        if m:
            hit[m["id"]] = hit.get(m["id"], 0) + 1
        elif inbox(source, text):
            new.append(text)
    for e in d["entries"]:
        if e["id"] in hit:
            e["seen"] = e.get("seen", 1) + 1
            e["last"] = today()
    if hit:
        save(d)
    for i, n in hit.items():
        print("Известная ошибка %s повторилась. Правило: %s" % (i, next(e["rule"] for e in d["entries"] if e["id"] == i)))
    for t in new:
        print("НОВАЯ ошибка (в очереди logs\\mistakes_inbox.jsonl): " + mask(t).splitlines()[0][:200])
    if new:
        print("После исправления запишите: python mistakes.py add --title ... --area ... --cause ... --fix ... --rule ...")
    if not hit and not new:
        print("Новых ошибок нет.")


def cmd_learn(args):
    if "--journal" in args:
        rest = [a for a in args if a != "--journal"]
        p = Path(rest[0]) if rest else Path(os.environ.get("APPDATA", "")) / "com.streamxr.desktop" / "journal.jsonl"
        if not p.exists():
            print("Журнала нет: " + str(p))
            return 1
        cur = json.loads(CURSOR.read_text(encoding="utf-8")) if CURSOR.exists() else {}
        last, top, blocks = cur.get(str(p), 0), 0, []
        for line in p.read_text(encoding="utf-8", errors="ignore").splitlines():
            try:
                ev = json.loads(line)
            except ValueError:
                continue
            if ev.get("type") == "mistake" and ev.get("t", 0) > last:
                blocks.append("%s: %s" % (ev.get("label", ""), ev.get("error", "")))
                top = max(top, ev.get("t", 0))
        learn_text("journal", blocks)
        if top:
            CURSOR.parent.mkdir(parents=True, exist_ok=True)
            cur[str(p)] = top
            CURSOR.write_text(json.dumps(cur), encoding="utf-8")
        return 0
    if not args:
        print("Укажите файл лога или --journal.")
        return 1
    p = Path(args[0])
    if not p.is_absolute():
        p = ROOT / p
    if not p.exists():
        print("Нет файла " + str(p))
        return 1
    lines = p.read_text(encoding="utf-8", errors="ignore").splitlines()
    blocks, seen = [], set()
    for i, l in enumerate(lines):
        if ERR_LINE.match(l) and l.strip() not in seen:
            seen.add(l.strip())
            blocks.append("\n".join(lines[i:i + 4]))
        if len(blocks) >= 15:
            break
    learn_text(p.name, blocks)
    return 0


# ---------------- проверка кода ----------------
def files(exts, base=None):
    for dp, dn, fn in os.walk(base or ROOT):
        dn[:] = [x for x in dn if x not in SKIP]
        for f in fn:
            if f.endswith(exts):
                yield Path(dp) / f


def rel(p):
    return p.relative_to(ROOT).as_posix()


def entry(d, eid):
    return next((e for e in d["entries"] if e["id"] == eid), None)


def cmd_check(_):
    d = load()
    errors, warns = [], []
    rs = list(files((".rs",), ROOT / "frontend" / "src-tauri" / "src")) if (ROOT / "frontend" / "src-tauri" / "src").exists() else []
    texts = {rel(p): p.read_text(encoding="utf-8", errors="ignore") for p in rs}
    # M002: атрибут команды стоит не на функции
    bad_attr = re.compile(r"#\[tauri::command\][^\n]*\n(?:[ \t]*(?://[^\n]*|#\[[^\]]*\])[ \t]*\n)*[ \t]*(?:pub(?:\([^)]*\))?[ \t]+)?(struct|enum|const|static|use|type|impl|mod|trait)\b")
    for name, t in texts.items():
        for m in bad_attr.finditer(t):
            errors.append(("M002", "%s:%d  #[tauri::command] стоит перед «%s», а не перед функцией" % (name, t.count("\n", 0, m.start()) + 1, m.group(1))))
    # M001: invoke -> функция -> generate_handler!
    defined, registered = set(), set()
    cmd_re = re.compile(r"#\[tauri::command\][^\n]*\n(?:[ \t]*(?://[^\n]*|#\[[^\]]*\])[ \t]*\n)*[ \t]*(?:pub(?:\([^)]*\))?[ \t]+)?(?:async[ \t]+)?fn[ \t]+(\w+)")
    for t in texts.values():
        defined |= set(cmd_re.findall(t))
        m = re.search(r"generate_handler!\[(.*?)\]", t, re.S)
        if m:
            body = re.sub(r"//[^\n]*", "", m.group(1))
            registered |= {x.strip().split("::")[-1] for x in body.split(",") if x.strip()}
    invoked = {}
    src = ROOT / "frontend" / "src"
    if src.exists():
        for p in files((".js", ".jsx"), src):
            for n in re.findall(r"\binvoke\(\s*['\"]([A-Za-z0-9_]+)['\"]", p.read_text(encoding="utf-8", errors="ignore")):
                invoked.setdefault(n, rel(p))
    if registered:
        for n, where in sorted(invoked.items()):
            if n not in defined:
                errors.append(("M001", "%s: invoke('%s') — в Rust нет такой команды с #[tauri::command]" % (where, n)))
            elif n not in registered:
                errors.append(("M001", "%s: invoke('%s') — команда не внесена в generate_handler!" % (where, n)))
        for n in sorted(defined - registered):
            warns.append(("M001", "команда %s описана, но не внесена в generate_handler!" % n))
    # M014: некорректные escape-последовательности в строках Python
    for p in files((".py",)):
        try:
            code = p.read_text(encoding="utf-8-sig")
        except OSError:
            continue
        with warnings.catch_warnings(record=True) as w:
            warnings.simplefilter("always")
            try:
                compile(code, str(p), "exec")
            except SyntaxError:
                continue
            for x in w:
                if issubclass(x.category, (SyntaxWarning, DeprecationWarning)):
                    warns.append(("M014", "%s:%s  %s" % (rel(p), x.lineno, str(x.message)[:80])))
    for lst, title in ((errors, "ОШИБКИ"), (warns, "Предупреждения")):
        if lst:
            print("%s (%d):" % (title, len(lst)))
            for eid, msg in lst[:30]:
                e = entry(d, eid)
                print("  [%s] %s" % (eid, msg))
                if e:
                    print("        Как надо: " + e["rule"])
    if not errors and not warns:
        print("Известных ошибок в коде не найдено.")
    elif not errors:
        print("Блокирующих ошибок нет.")
    return 1 if errors else 0


def main(argv):
    cmd, args = (argv[0], argv[1:]) if argv else ("brief", [])
    fn = {"brief": cmd_brief, "list": cmd_list, "add": cmd_add, "seen": cmd_seen, "learn": cmd_learn,
          "ingest": cmd_ingest, "check": cmd_check}.get(cmd)
    if not fn:
        print(__doc__)
        return 1
    return fn(args)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
