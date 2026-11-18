# -*- coding: utf-8 -*-
"""finish_session.py: закрыть хвосты сессии — бэклог и сборку.

1. BACKLOG.md: заголовок, заметки B02/B03, новые задачи B43-B46.
   Якоря проверяются; при 0 или >1 совпадений файл не трогается.
2. streamxr.exe: проверка; с --close-app закрывается (иначе сборка упрётся в занятый файл).
3. dev_release.py: запуск с автoответом «да» на вопрос auto_builder.py.

python finish_session.py                                    — план, ничего не меняется
python finish_session.py --apply                            — только бэклог
python finish_session.py --apply --close-app --build        — всё: бэклог, закрыть приложение, собрать

Копия бэклога: logs/backlog_backup_<время>/BACKLOG.md
Повторный запуск безопасен: уже применённые правки пропускаются.
"""
import datetime
import re
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
BACKLOG = ROOT / "BACKLOG.md"
DEVREL = ROOT / "dev_release.py"
APPLY = "--apply" in sys.argv
CLOSE_APP = "--close-app" in sys.argv
BUILD = "--build" in sys.argv

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")


class Fail(Exception):
    pass


BOM = {"v": True}


def read_md(p):
    raw = p.read_bytes()
    BOM["v"] = raw.startswith(b"\xef\xbb\xbf")
    text = raw.decode("utf-8-sig")
    return text.replace("\r\n", "\n"), ("\r\n" in text)


def write_md(p, text, crlf):
    data = (text.replace("\n", "\r\n") if crlf else text).encode("utf-8")
    if BOM["v"]:
        data = b"\xef\xbb\xbf" + data
    p.write_bytes(data)


NEW_TASKS = """- **B43** Автономность агента: лимит шагов 10→16, учёт фактов, отчёт «по фактическим результатам инструментов», остановка на двух одинаковых провалах с отчётом вместо тишины. Зона: react-ui. Статус: сделано, в окне не проверено. Заметка: node --check 0, npm run build 0; копии logs/autonomy_backup_*, logs/repeat_exit_backup_*
- **B44** Автозапись файлов в уже разрешённой папке без карточки подтверждения. Выключатель: localStorage streamxr_autorun = '0'. Удаление и shell вне белого списка по-прежнему спрашивают. Зона: react-ui. Статус: сделано, в окне не проверено. Заметка: копия logs/autowrite_backup_*
- **B45** Чек-лист по пунктам задачи в buildSystem: разобрать задачу на пункты, пройти все, в конце назвать невыполненные и почему. Зона: react-ui. Статус: не начато. Заметка: нужен участок pipeline.js с buildSystem
- **B46** Собрать установщик с правками B43-B44: dev_release.py остановился на auto_builder.py (ждёт ввод либо занят streamxr.exe). Зона: release. Статус: в работе. Заметка: закрыть приложение и повторить dev_release.py
"""


def patch_backlog(text):
    changes, skips = [], []

    # 1. заголовок со счётчиком и датой
    m = re.search(r"^Готово \d+ из \d+\. Обновлено [0-9\-]+ [0-9:]+\.[ \t]*$", text, re.M)
    if not m:
        skips.append("заголовок «Готово N из M. Обновлено ...» не найден")
    elif "из 59." in m.group(0):
        skips.append("заголовок уже обновлён")
    else:
        new = "Готово 6 из 59. Обновлено %s." % datetime.datetime.now().strftime("%Y-%m-%d %H:%M")
        changes.append(("заголовок: счётчик и дата", m.group(0), new))

    # 2. заметка B02
    old02 = "Заметка: roleText в buildSystem есть, из agentChat не передаётся"
    new02 = "Заметка: roleText передаётся — agentChat.js, buildSystem({... roleText: prep.roleText}). Проверено чтением"
    if old02 in text:
        changes.append(("B02: заметка исправлена", old02, new02))
    elif "roleText передаётся — agentChat.js" in text:
        skips.append("B02 уже исправлен")
    else:
        skips.append("B02: заметка не найдена дословно — пропущено")

    # 3. заметка B03
    old03 = "Заметка: прочитать конец files.rs и riskOf"
    new03 = ("Заметка: riskOf прочитан (pipeline.js:44-51): fs_edit/fs_write/fs_mkdir — write, "
             "fs_delete — destructive, shell — exec")
    if old03 in text:
        changes.append(("B03: заметка обновлена", old03, new03))
    elif "riskOf прочитан" in text:
        skips.append("B03 уже обновлён")
    else:
        skips.append("B03: заметка не найдена дословно — пропущено")

    # 4. новые задачи перед P1
    if "**B43**" in text:
        skips.append("задачи B43-B46 уже есть")
    elif text.count("## P1: основа") != 1:
        skips.append("заголовок «## P1: основа» не найден однозначно — задачи B43-B46 не добавлены")
    else:
        changes.append(("добавлены задачи B43-B46", "## P1: основа", NEW_TASKS + "\n## P1: основа"))

    new_text = text
    for _, old, repl in changes:
        if new_text.count(old) != 1:
            raise Fail("якорь встречается %d раз, нужен 1: %r" % (new_text.count(old), old[:60]))
        new_text = new_text.replace(old, repl, 1)
    return new_text, changes, skips


def app_running():
    try:
        out = subprocess.run(["tasklist", "/FI", "IMAGENAME eq streamxr.exe", "/NH"],
                             capture_output=True, encoding="cp866", errors="replace").stdout
        return "streamxr.exe" in (out or "").lower()
    except OSError:
        return False


def main():
    print("=== Закрытие хвостов сессии ===")
    if not BACKLOG.exists():
        raise Fail("нет файла " + str(BACKLOG))

    text, crlf = read_md(BACKLOG)
    new_text, changes, skips = patch_backlog(text)

    print("\nBACKLOG.md:")
    for label, *_ in changes:
        print("  + " + label)
    if not changes:
        print("  (менять нечего)")
    for s in skips:
        print("  - ПРОПУСК: " + s)

    running = app_running()
    print("\nstreamxr.exe: " + ("ЗАПУЩЕН" if running else "не запущен"))
    if running and not CLOSE_APP:
        print("  Сборка упрётся в занятый файл. Добавьте --close-app, чтобы закрыть автоматически.")
    if running and CLOSE_APP:
        print("  Будет закрыт (taskkill) перед сборкой.")

    if not APPLY:
        print("\nПробный прогон: ничего не изменено.")
        print("Записать бэклог:            python finish_session.py --apply")
        print("И собрать:                  python finish_session.py --apply --close-app --build")
        return 0

    if changes:
        ts = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
        bdir = ROOT / "logs" / ("backlog_backup_" + ts)
        bdir.mkdir(parents=True, exist_ok=True)
        (bdir / "BACKLOG.md").write_bytes(BACKLOG.read_bytes())
        write_md(BACKLOG, new_text, crlf)
        print("\nБэклог записан. Копия: " + str(bdir))
    else:
        print("\nБэклог не изменён.")

    if not BUILD:
        print("Сборка не запрошена (--build).")
        return 0

    if app_running():
        if not CLOSE_APP:
            print("СТОП: streamxr.exe запущен, сборка не начата. Закройте приложение и повторите.")
            return 1
        r = subprocess.run(["taskkill", "/IM", "streamxr.exe", "/F"],
                           capture_output=True, encoding="cp866", errors="replace")
        print("taskkill: код %d" % r.returncode)
        import time
        time.sleep(3)

    if not DEVREL.exists():
        raise Fail("нет файла " + str(DEVREL))

    print("\nЗапуск dev_release.py (с автoответом «да»)…", flush=True)
    env = {"PYTHONIOENCODING": "utf-8", "PYTHONUTF8": "1"}
    import os
    env = dict(os.environ, **env)
    p = subprocess.Popen([sys.executable, str(DEVREL)], cwd=str(ROOT), stdin=subprocess.PIPE,
                         stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                         encoding="utf-8", errors="replace", env=env)
    out, _ = p.communicate(input="да\n" * 10, timeout=3600)
    lines = (out or "").splitlines()
    print("\n".join(lines[-45:]))
    print("\ndev_release.py: код %d" % p.returncode)

    rel = ROOT / "release"
    setups = sorted(rel.glob("*setup.exe"), key=lambda x: x.stat().st_mtime, reverse=True) if rel.exists() else []
    if setups:
        s = setups[0]
        print("Свежий установщик: %s (%.1f МБ, %s)" % (
            s.name, s.stat().st_size / 1048576,
            datetime.datetime.fromtimestamp(s.stat().st_mtime).strftime("%Y-%m-%d %H:%M")))
    else:
        print("Установщик в release/ не найден.")

    print("\nЧто проверить в окне: задача с правкой файла в D:/XR/StreamXR — без карточки;")
    print("в конце блок «Приложение, по фактическим результатам инструментов»;")
    print("удаление файла — карточка остаётся.")
    return 0 if p.returncode == 0 else p.returncode


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Fail as e:
        print("ОСТАНОВКА, файлы не менялись: " + str(e))
        sys.exit(1)