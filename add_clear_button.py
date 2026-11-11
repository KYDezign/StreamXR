# -*- coding: utf-8 -*-
r"""Добавляет в чат StreamXR кнопку «Очистить» (сбрасывает разговор текущего проекта и режима).
Меняет только frontend/src/App.jsx и дописывает одно правило в App.css, делает копии *.bak_<время>.
Запуск из D:\XR\StreamXR:   python add_clear_button.py
Потом пересоберите: python auto_builder.py (приложение перед этим закройте)."""
import re, shutil, sys, time
from pathlib import Path

SRC = Path(__file__).resolve().parent / "frontend" / "src"
APP = SRC / "App.jsx"
CSS = SRC / "App.css"
RULE = ".compose-row button.ghost { background: var(--card-2); border: 1px solid var(--border-2); color: var(--text); font-weight: 400; }"


def read(p):
    raw = p.read_bytes().decode("utf-8")
    return raw.replace("\r\n", "\n"), "\r\n" in raw


def write(p, text, crlf):
    p.write_bytes((text.replace("\n", "\r\n") if crlf else text).encode("utf-8"))


def main():
    if not APP.exists():
        sys.exit(f"Не найден {APP}. Запускайте скрипт из D:\\XR\\StreamXR.")
    text, crlf = read(APP)
    if "onClear" in text:
        print("Кнопка уже добавлена.")
        return
    stamp = time.strftime("%Y%m%d_%H%M%S")

    # 1. параметр onClear в компоненте Workspace
    m = re.search(r"function Workspace\(\{([^}]*)\}\)", text)
    if not m:
        sys.exit("Не найден компонент Workspace в App.jsx: файл сильно изменён. Пришлите мне App.jsx.")
    text = text[:m.start()] + "function Workspace({" + m.group(1).rstrip() + ", onClear })" + text[m.end():]

    # 2. кнопка рядом с «Отправить»
    b = re.search(r"([ \t]*)(<button[^>]*onClick=\{submit\}[^>]*>[^<]*</button>)", text)
    if not b:
        sys.exit("Не найдена кнопка «Отправить» в App.jsx. Пришлите мне App.jsx.")
    indent = b.group(1)
    button = (f'{indent}<button className="ghost" onClick={{onClear}} '
              f'disabled={{busy || messages.length === 0}} title="Начать разговор заново">Очистить</button>')
    text = text[:b.end()] + "\n" + button + text[b.end():]

    # 3. передаём обработчик из App
    if "setChats" not in text or "chatKey" not in text:
        sys.exit("В App.jsx нет setChats или chatKey: структура изменена. Пришлите мне App.jsx.")
    w = re.search(r"<Workspace\b", text)
    if not w:
        sys.exit("Не найден <Workspace> в App.jsx. Пришлите мне App.jsx.")
    text = text[:w.end()] + " onClear={() => setChats((all) => ({ ...all, [chatKey]: [] }))}" + text[w.end():]

    shutil.copy2(APP, APP.with_name(f"App.jsx.bak_{stamp}"))
    write(APP, text, crlf)

    # 4. стиль кнопки
    if CSS.exists():
        css, ccrlf = read(CSS)
        if RULE not in css:
            shutil.copy2(CSS, CSS.with_name(f"App.css.bak_{stamp}"))
            write(CSS, css.rstrip("\n") + "\n\n" + RULE + "\n", ccrlf)
    print(f"Готово. Копия App.jsx: App.jsx.bak_{stamp}")
    print("Теперь закройте StreamXR и запустите: python auto_builder.py")


if __name__ == "__main__":
    main()
