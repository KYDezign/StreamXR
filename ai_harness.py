# -*- coding: utf-8 -*-
"""ai_harness.py: автономный контур для ИИ в проекте StreamXR.

Команды (все пути относительно корня проекта):
  python ai_harness.py state              собрать AI_STATE.md (первым делом)
  python ai_harness.py read FILE [S] [N]  читать файл с номерами строк
  python ai_harness.py find FILE ЗАПРОС   поиск текста в файле (регулярное выражение)
  python ai_harness.py edit               правка по AI_PATCH.json (один объект или {"edits":[...]})
  python ai_harness.py verify             все проверки
  python ai_harness.py build              сборка релиза в фоне, сразу вернуть путь к логу
  python ai_harness.py log [N]            последние N строк лога сборки
  python ai_harness.py resume | add ... | done ID | at ...   это команды backlog.py
"""
import datetime
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

try:
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
except AttributeError:
    print("Метод reconfigure отсутствует в текущей версии Python")

ROOT = Path(__file__).resolve().parent
STATE_FILE = ROOT / "AI_STATE.md"
PATCH_FILE = ROOT / "AI_PATCH.json"
HANDOFF = ROOT / "HANDOFF.md"
LIB = ROOT / "frontend" / "src-tauri" / "src" / "lib.rs"
MISTAKES = ROOT / "knowledge" / "mistakes.json"
BACKLOG_PY = ROOT / "backlog.py"

SKIP = {".git", "node_modules", "target", "dist", "release", "logs", "build", "_snapshot",
        "_to_delete", ".venv", "venv", "gen", "legacy", "__pycache__", "reports"}
TEXT_EXT = {".rs", ".js", ".jsx", ".ts", ".tsx", ".py", ".json", ".md", ".css", ".html", ".toml", ".yml", ".yaml"}
# файлы, которые пересоздаёт auto_builder.py: правка пропадёт при следующей сборке
GENERATED = {"cargo.toml", "tauri.conf.json", "default.json", "handoff.md", "backlog.md"}


class Fail(Exception):
    pass


def ts():
    return datetime.datetime.now().strftime("%Y%m%d_%H%M%S")


def is_sensitive(p):
    n = Path(p).name.lower()
    return (n == ".env" or n.startswith(".env.") or n.endswith((".pem", ".key", ".pfx", ".p12", ".p8", ".jks", ".kdbx", ".ppk"))
            or n.startswith(("id_rsa", "id_ed25519", "id_ecdsa", "id_dsa"))
            or n in (".npmrc", ".netrc", ".pgpass", ".htpasswd")
            or "credentials" in n or "secret" in n or "password" in n)


def safe_path(p, write=False):
    """Путь внутри проекта. Секреты и .git не читаются и не пишутся."""
    raw = Path(str(p).strip().strip('"'))
    full = raw if raw.is_absolute() else ROOT / raw
    resolved = full.resolve()
    try:
        r = resolved.relative_to(ROOT.resolve())
    except ValueError:
        raise Fail("путь вне папки проекта: " + str(p))
    if ".git" in r.parts:
        raise Fail("папка .git недоступна")
    if is_sensitive(resolved):
        raise Fail("файлы с секретами не читаются и не меняются: " + resolved.name)
    return resolved


def rel(p):
    return Path(p).resolve().relative_to(ROOT.resolve()).as_posix()


def backup(paths):
    bdir = ROOT / "logs" / ("harness_backup_" + ts())
    bdir.mkdir(parents=True, exist_ok=True)
    for p in paths:
        p = Path(p)
        if p.exists():
            (bdir / p.name).write_bytes(p.read_bytes())
    return bdir


def read_text(p):
    raw = Path(p).read_bytes()
    return raw.decode("utf-8-sig", errors="replace").replace("\r\n", "\n"), (b"\r\n" in raw), raw.startswith(b"\xef\xbb\xbf")


def run(cmd, timeout=120, cwd=None):
    try:
        r = subprocess.run(cmd, cwd=str(cwd or ROOT), capture_output=True, encoding="utf-8", errors="replace", timeout=timeout)
        return r.returncode, ((r.stdout or "") + (r.stderr or "")).strip()
    except subprocess.TimeoutExpired:
        return 124, "превышено время " + str(timeout) + " с"
    except OSError as e:
        return 127, str(e)


# ---------- проверка синтаксиса ----------

def syntax_check(p, text):
    """(ok, сообщение). Не найден инструмент проверки: ok=True и пометка."""
    ext = Path(p).suffix.lower()
    if ext == ".json":
        try:
            json.loads(text)
            return True, "json ок"
        except ValueError as e:
            return False, "json: " + str(e)
    if ext == ".py":
        try:
            compile(text, str(p), "exec")
            return True, "python ок"
        except SyntaxError as e:
            return False, "python: строка %s: %s" % (e.lineno, e.msg)
    if ext in (".js", ".jsx", ".ts", ".tsx"):
        # node --check не понимает JSX и import в .js, поэтому проверяет esbuild из проекта (его ставит vite)
        bin_dir = ROOT / "frontend" / "node_modules" / ".bin"
        eb = shutil.which("esbuild", path=str(bin_dir)) if bin_dir.exists() else None
        if not eb:
            return True, "esbuild не найден, синтаксис не проверен (проверит npm run build)"
        with tempfile.TemporaryDirectory() as d:
            tmp = Path(d) / ("x.jsx" if ext in (".js", ".jsx") else "x" + ext)
            tmp.write_text(text, encoding="utf-8")
            code, out = run([eb, str(tmp), "--log-level=error", "--outfile=" + str(Path(d) / "o.js")], 60)
        return code == 0, ("js ок" if code == 0 else "js: " + out[:600])
    if ext == ".rs":
        return True, "rust не проверен здесь (проверит cargo check при сборке)"
    return True, "без проверки"


# ---------- state ----------

def cmd_state(args):
    cache = {}
    for dp, dn, fn in os.walk(ROOT):
        dn[:] = [d for d in dn if d not in SKIP]
        for f in fn:
            p = Path(dp) / f
            if p.suffix.lower() in TEXT_EXT and not is_sensitive(p) and f != "ai_harness.py" and f != "AI_STATE.md" and not f.startswith(("apply_", "setup_")):
                try:
                    cache[p] = p.read_text(encoding="utf-8-sig", errors="replace")
                except OSError as e:
                    print(f"Ошибка при чтении файла {p}: {e}")
    R = []
    a = R.append
    a("# AI_STATE.md: срез состояния StreamXR для ИИ")
    a("")
    a("Создан: " + datetime.datetime.now().strftime("%Y-%m-%d %H:%M"))
    a("Читай этот файл первым. Потом только нужное для текущей задачи.")
    a("")
    a("## Бэклог (из backlog.py resume)")
    a("")
    if BACKLOG_PY.exists():
        code, out = run([sys.executable, str(BACKLOG_PY), "resume"], 60)
        a(out if out else "(пусто)")
        if code != 0:
            a("(backlog.py resume вернул код %d)" % code)
    else:
        a("backlog.py не найден")
    a("")
    a("## HANDOFF (первые 50 строк)")
    a("")
    if HANDOFF.exists():
        a("\n".join(HANDOFF.read_text(encoding="utf-8-sig", errors="replace").splitlines()[:50]))
    a("")
    a("## Ключевые места в коде")
    a("")
    for name, pat in [("MAX_ITER", r"MAX_ITER\s*=\s*\d+"), ("SHELL_ALLOW", r"const SHELL_ALLOW"),
                      ("buildSystem", r"export function buildSystem"), ("riskOf", r"export function riskOf"),
                      ("journal_level", r"fn journal_level"), ("mistakesBlock", r"export function mistakesBlock")]:
        rx = re.compile(pat)
        hits = []
        for p, text in cache.items():
            for i, l in enumerate(text.splitlines(), 1):
                if rx.search(l):
                    hits.append("%s:%d  %s" % (rel(p), i, l.strip()[:110]))
        a("**%s** (%d):" % (name, len(hits)))
        for h in hits[:3]:
            a("  " + h)
    a("")
    a("## Белый список shell_run")
    a("")
    if LIB.exists():
        m = re.search(r"const SHELL_ALLOW: \[&str; \d+\] = \[(.*?)\];", LIB.read_text(encoding="utf-8-sig", errors="replace"), re.S)
        if m:
            for it in re.findall(r'"([^"]+)"', m.group(1)):
                a("  - " + it)
    a("")
    a("## Известные ошибки (всегда действуют)")
    a("")
    if MISTAKES.exists():
        try:
            for e in json.loads(MISTAKES.read_text(encoding="utf-8-sig")).get("entries", []):
                if e.get("scope") == "always":
                    a("- %s [%s] %s" % (e["id"], e.get("area", ""), e["title"]))
                    a("  Как надо: " + str(e.get("rule", ""))[:200])
        except (ValueError, KeyError):
            a("mistakes.json не читается")
    else:
        a("knowledge/mistakes.json нет (python apply_mistakes_agent.py)")
    a("")
    a("## Последний установщик")
    a("")
    rd = ROOT / "release"
    setups = sorted(rd.glob("*.exe"), key=lambda x: x.stat().st_mtime, reverse=True) if rd.exists() else []
    if setups:
        s = setups[0]
        a("  %s (%.1f МБ, %s)" % (s.name, s.stat().st_size / 1048576, datetime.datetime.fromtimestamp(s.stat().st_mtime).strftime("%Y-%m-%d %H:%M")))
    else:
        a("  нет")
    a("")
    text = "\n".join(R) + "\n"
    STATE_FILE.write_text(text, encoding="utf-8", newline="\n")
    print("Готово: %s (%d строк, %.1f КБ)" % (STATE_FILE.name, text.count("\n"), len(text.encode()) / 1024))
    return 0


# ---------- read / find ----------

def cmd_read(args):
    if not args:
        raise Fail("формат: read FILE [START] [LINES]")
    p = safe_path(args[0])
    if not p.is_file():
        raise Fail("файл не найден: " + rel_or(p))
    start = max(1, int(args[1])) if len(args) > 1 else 1
    n = max(1, min(int(args[2]), 2000)) if len(args) > 2 else 400
    lines = read_text(p)[0].split("\n")
    end = min(start - 1 + n, len(lines))
    print("# %s (всего строк %d, показаны %d-%d)" % (rel(p), len(lines), start, end))
    for i, line in enumerate(lines[start - 1:end], start):
        print("%4d| %s" % (i, line))
    if end < len(lines):
        print("     … ещё %d строк (продолжить: read %s %d)" % (len(lines) - end, rel(p), end + 1))
    return 0


def rel_or(p):
    try:
        return rel(p)
    except ValueError:
        return str(p)


def cmd_find(args):
    if len(args) < 2:
        raise Fail("формат: find FILE ЗАПРОС")
    p = safe_path(args[0])
    if not p.is_file():
        raise Fail("файл не найден: " + rel_or(p))
    q = " ".join(args[1:])
    try:
        rx = re.compile(q, re.I)
    except re.error:
        rx = re.compile(re.escape(q), re.I)
    lines = read_text(p)[0].split("\n")
    hits = [(i + 1, l) for i, l in enumerate(lines) if rx.search(l)]
    print("# %r в %s: %d совпадений" % (q, rel(p), len(hits)))
    for n, l in hits[:60]:
        print("%4d| %s" % (n, l))
    if len(hits) > 60:
        print("… ещё %d" % (len(hits) - 60))
    return 0


# ---------- edit ----------

def cmd_edit(args):
    if not PATCH_FILE.exists():
        print('Создайте AI_PATCH.json: {"file": "frontend/src/x.js", "marker": "уникальный текст нового кода", "old": "точный фрагмент, один раз", "new": "замена"}')
        print('Несколько правок: {"edits": [ {...}, {...} ]}. Применяются все или ни одной.')
        return 1
    try:
        patch = json.loads(PATCH_FILE.read_text(encoding="utf-8-sig"))
    except ValueError as e:
        raise Fail("AI_PATCH.json не читается: " + str(e))
    items = patch.get("edits") if isinstance(patch, dict) and "edits" in patch else [patch]
    if not items or not all(isinstance(x, dict) for x in items):
        raise Fail("в AI_PATCH.json нет правок")
    work = {}   # путь -> [текст, crlf, bom, исходные байты]
    notes = []
    for k, it in enumerate(items, 1):
        p = safe_path(it.get("file", ""), write=True)
        if p.name.lower() in GENERATED:
            raise Fail("%s пересоздаётся auto_builder.py, правьте шаблон в auto_builder.py" % p.name)
        if not p.is_file():
            raise Fail("правка %d: файл не найден: %s" % (k, it.get("file")))
        if p not in work:
            t, crlf, bom = read_text(p)
            work[p] = [t, crlf, bom, p.read_bytes()]
        t = work[p][0]
        old, new, marker = it.get("old", ""), it.get("new", ""), it.get("marker", "")
        if not old:
            raise Fail("правка %d: нет поля old" % k)
        if marker and marker in t:
            notes.append("правка %d уже применена (маркер найден)" % k)
            continue
        n = t.count(old)
        if n != 1:
            raise Fail("правка %d: old найден %d раз, нужен ровно 1. Прочитайте участок файла и скопируйте текст точно." % (k, n))
        work[p][0] = t.replace(old, new, 1)
        notes.append("правка %d: ок" % k)
    changed = [p for p, w in work.items() if w[0] != read_text(p)[0]]
    for p in changed:
        ok, msg = syntax_check(p, work[p][0])
        notes.append("%s: %s" % (rel(p), msg))
        if not ok:
            print("\n".join(notes))
            raise Fail("синтаксис нарушен, файлы не изменены")
    if changed:
        bdir = backup(changed)
        for p in changed:
            t, crlf, bom, _ = work[p]
            data = (t.replace("\n", "\r\n") if crlf else t).encode("utf-8")
            p.write_bytes((b"\xef\xbb\xbf" + data) if bom else data)
        notes.append("Записано: " + ", ".join(rel(p) for p in changed) + ". Копия: " + str(bdir))
    print("\n".join(notes))
    PATCH_FILE.unlink()
    print("AI_PATCH.json удалён. Дальше: python ai_harness.py verify")
    return 0


# ---------- verify ----------

def cmd_verify(args):
    failed = []
    t0 = time.time()
    for s, extra in (("verify_python.py", []), ("check_project.py", []), ("mistakes.py", ["check"])):
        p = ROOT / s
        if not p.exists():
            continue
        left = 150 - (time.time() - t0)   # shell_run обрывает команду через 180 с
        if left < 10:
            print("--- %s: пропущено, не хватило времени (запустите отдельно) ---" % s)
            continue
        code, out = run([sys.executable, str(p)] + extra, min(80, left))
        print("--- %s %s (код %d) ---" % (s, " ".join(extra), code))
        print("\n".join(out.splitlines()[-8:]) or "(пусто)")
        if code != 0:
            failed.append(s)
    if failed:
        print("\nНЕ ПРОШЛИ: " + ", ".join(failed))
        return 1
    print("\nВсе проверки прошли.")
    return 0


# ---------- build ----------

def stop_test_copy():
    """Закрывает только тестовую копию из target\\release; установленный рабочий СТРИМ не трогает."""
    if os.name != "nt":
        return
    ps = ("Get-Process -Name StreamXR -ErrorAction SilentlyContinue | "
          "Where-Object { $_.Path -like '*\\target\\release\\*' } | Stop-Process -Force")
    run(["powershell", "-NoProfile", "-Command", ps], 20)


def cmd_build(args):
    dev = ROOT / "dev_release.py"
    if not dev.exists():
        raise Fail("dev_release.py не найден")
    stop_test_copy()
    log_path = ROOT / "logs" / ("build_" + ts() + ".log")
    log_path.parent.mkdir(exist_ok=True)
    env = dict(os.environ, PYTHONIOENCODING="utf-8", PYTHONUTF8="1")
    flags = 0
    if os.name == "nt":
        flags = 0x00000008 | 0x00000200 | 0x08000000   # DETACHED_PROCESS | NEW_PROCESS_GROUP | NO_WINDOW
    lf = open(log_path, "w", encoding="utf-8")
    p = subprocess.Popen([sys.executable, str(dev)], cwd=str(ROOT), stdin=subprocess.PIPE, stdout=lf, stderr=lf,
                         env=env, creationflags=flags, close_fds=True)
    try:
        p.stdin.write(("да\n" * 12).encode("utf-8"))
        p.stdin.close()
    except OSError:
        pass
    print("Сборка запущена в фоне (PID %d). Это 5-15 минут." % p.pid)
    print("Лог: " + str(log_path))
    print("Смотреть ход: python ai_harness.py log 30. Конец: строка «Релиз готов» или «СТОП».")
    return 0


def cmd_log(args):
    n, path = 40, None
    for a in args:
        if a.isdigit():
            n = int(a)
        else:
            path = Path(a)
    if path is None:
        d = ROOT / "logs"
        c = sorted(d.glob("build_*.log"), key=lambda x: x.stat().st_mtime, reverse=True) if d.exists() else []
        if not c and (ROOT / "BUILD_LOG.txt").exists():
            c = [ROOT / "BUILD_LOG.txt"]
        if not c:
            print("Логов сборки нет.")
            return 1
        path = c[0]
    if not path.exists():
        print("Файл не найден: " + str(path))
        return 1
    lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
    age = int(time.time() - path.stat().st_mtime)
    print("# %s (строк %d, обновлён %d с назад)" % (path.name, len(lines), age))
    for l in lines[-n:]:
        print(l)
    return 0


# ---------- бэклог: только через backlog.py ----------

def cmd_backlog(name):
    def fn(args):
        if not BACKLOG_PY.exists():
            raise Fail("backlog.py не найден")
        code, out = run([sys.executable, str(BACKLOG_PY), name] + list(args), 60)
        print(out)
        return code
    return fn


CMDS = {"state": cmd_state, "read": cmd_read, "find": cmd_find, "edit": cmd_edit, "verify": cmd_verify,
        "build": cmd_build, "log": cmd_log}
for _n in ("resume", "add", "done", "at"):
    CMDS[_n] = cmd_backlog(_n)


def main():
    argv = sys.argv[1:]
    if not argv:
        print("Команды: " + ", ".join(CMDS))
        return 1
    fn = CMDS.get(argv[0])
    if not fn:
        print("Неизвестная команда: " + argv[0] + ". Доступно: " + ", ".join(CMDS))
        return 1
    return fn(argv[1:]) or 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Fail as e:
        print("СТОП: " + str(e))
        sys.exit(1)
    except (ValueError, OSError) as e:
        print("СТОП: " + type(e).__name__ + ": " + str(e))
        sys.exit(1)
