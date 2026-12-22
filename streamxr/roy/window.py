"""Локальное окно управления Роем. Все операции Tk выполняются в главном потоке."""

import os
from pathlib import Path
import queue
import re
import threading
import tkinter as tk
from tkinter import ttk
from urllib.parse import parse_qs, urlsplit

from . import service
from .control import read_setup


_BG, _PANEL, _FIELD = "#121315", "#1c1e21", "#121416"
_LINE, _SOFT, _TEXT = "#32353a", "#afb5be", "#f4f5f7"
_BLUE, _GREEN, _RED = "#acc9ff", "#81d6b1", "#ffaeaa"
_MODES = (("", "Закрыт"), ("read", "Сводки"), ("submit", "Поручения"))


def _safe_link(value, username):
    try:
        url = urlsplit(value)
        args = parse_qs(url.query, strict_parsing=True, max_num_fields=2)
    except ValueError:
        return False
    return (url.scheme == "tg" and url.netloc == "resolve" and not url.path and not url.fragment
            and set(args) == {"domain", "start"}
            and re.fullmatch(r"[a-zA-Z0-9_]{1,32}", args["domain"][0])
            and (not username or username.casefold() == args["domain"][0].casefold())
            and re.fullmatch(r"[a-zA-Z0-9_-]{1,64}", args["start"][0]) is not None)


def _load(events):
    try:
        events.put(("setup", read_setup()))
    except Exception:
        events.put(("load_failed", None))


class _Stop(threading.Event):
    """Не теряем нажатие «Остановить», даже если окно сразу закроется."""
    def __init__(self):
        super().__init__()
        self.instance = None

    def bind(self, instance):
        self.instance = instance
        if self.is_set():
            service.request_stop(instance)

    def set(self):
        super().set()
        if self.instance:
            service.request_stop(self.instance)


def _watch(events, stop, instance):
    try:
        service.monitor(instance, stop, lambda kind, value: events.put((kind, value)))
    except Exception:
        events.put(("error", "Не удалось проверить состояние фонового процесса."))
    finally:
        events.put(("finished", None))


def _observe(events, stop, instance):
    stop.bind(instance)
    threading.Thread(target=_watch, args=(events, stop, instance), daemon=True).start()


def _run(events, stop, token, username, rights):
    try:
        instance = service.start(token, username, rights)
    except Exception:
        events.put(("error", "Не удалось запустить Роя. Проверьте имя бота и настройки подключения."))
        events.put(("finished", None))
    else:
        _observe(events, stop, instance)


class _Window:
    def __init__(self, root):
        self.root = root
        self.events = queue.Queue()
        self.stop = None
        self.loading = self.ready = self.has_token = False
        self.discovery = 0
        self.link = self.name = ""
        self.access = {}
        self.options = {}
        self.dirty = set()
        self.failure = False
        w, h = root.winfo_screenwidth(), root.winfo_screenheight()
        self.scale = min(max(root.winfo_fpixels("1i") / 96, 1), 1.35, w / 1060, h / 830)
        p = self.px
        width, height = p(1080), p(714)
        root.title("Рой · Telegram")
        root.geometry(f"{width}x{height}+{max(0,(w-width)//2)}+{max(0,(h-height)//2-16)}")
        root.minsize(p(935), p(660))
        root.configure(bg=_BG)
        root.protocol("WM_DELETE_WINDOW", self.close)
        root.bind("<MouseWheel>", self._wheel)
        style = ttk.Style(root)
        style.theme_use("clam")
        style.configure("Vertical.TScrollbar", background="#494d54", troughcolor=_PANEL,
                        bordercolor=_PANEL, arrowcolor=_SOFT, lightcolor=_PANEL, darkcolor=_PANEL,
                        arrowsize=p(12))
        style.map("Vertical.TScrollbar", background=[("active", "#656c75")])
        self._header()
        self.label(root, "При закрытии окна Рой продолжит работу в фоне. Для отключения нажмите «Остановить».",
                   13, _SOFT).pack(side="bottom", anchor="w", padx=p(28), pady=p(15))
        area = tk.Frame(root, bg=_BG)
        area.pack(expand=True, fill="both", padx=p(26))
        area.columnconfigure(0, weight=1)
        area.rowconfigure(0, weight=1)
        left = tk.Frame(area, bg=_PANEL)
        left.grid(row=0, column=0, sticky="nsew", padx=(0, p(16)))
        right = tk.Frame(area, bg=_PANEL, width=p(350))
        right.grid(row=0, column=1, sticky="nsew")
        right.pack_propagate(False)
        self._projects(left)
        self._connection(right)
        self.refresh()
        root.after(80, self.poll)

    def px(self, n):
        return max(1, round(n * self.scale))

    def font(self, size, bold=False):
        return ("Segoe UI Semibold" if bold else "Segoe UI", -self.px(size))

    def label(self, parent, text, size=14, color=_TEXT, bold=False, **kw):
        return tk.Label(parent, text=text, bg=parent["bg"], fg=color, font=self.font(size, bold),
                        anchor="w", justify="left", bd=0, padx=0, pady=0, **kw)

    def button(self, parent, text, command, primary=False):
        return tk.Button(parent, text=text, command=command, font=self.font(14, True),
                         padx=self.px(13), pady=self.px(7), bd=0, relief="flat",
                         cursor="hand2", highlightthickness=0, disabledforeground="#828891",
                         bg=_TEXT if primary else _LINE, fg=_BG if primary else _TEXT,
                         activebackground="#dce4ef" if primary else "#444951",
                         activeforeground=_BG if primary else _TEXT)

    def _header(self):
        p = self.px
        bar = tk.Frame(self.root, bg=_BG)
        bar.pack(fill="x", padx=p(26), pady=p(10))
        try:
            avatar = Path(__file__).resolve().parents[2] / "frontend" / "src" / "roy.png"
            portrait = tk.PhotoImage(master=self.root, file=str(avatar))
            self.avatar = portrait.subsample(3 if self.scale > 1.22 else 4)
            self.root.iconphoto(True, portrait, self.avatar, portrait.subsample(8), portrait.subsample(16))
            tk.Label(bar, image=self.avatar, bg=_BG, borderwidth=0, padx=0, pady=0).pack(
                side="left", padx=(0, p(12)))
        except tk.TclError:
            # При неполной установке настройки и остановка остаются доступны.
            pass
        self.label(bar, "Рой", 24, bold=True).pack(side="left")
        self.label(bar, "  /  Telegram", 18, _SOFT).pack(side="left")
        self.state = self.label(bar, "", 14, bold=True)
        self.state.pack(side="right")

    def _projects(self, panel):
        p = self.px
        top = tk.Frame(panel, bg=_PANEL)
        top.pack(fill="x", padx=p(22), pady=p(20))
        self.reload = self.button(top, "Обновить", self.refresh)
        self.reload.pack(side="right")
        self.label(top, "Доступ к проектам", 21, bold=True).pack(anchor="w")
        self.count = self.label(top, "", 13, _SOFT)
        self.count.pack(anchor="w", pady=(p(4), 0))
        tk.Frame(panel, bg=_LINE, height=1).pack(fill="x")
        legend = tk.Frame(panel, bg=_PANEL)
        legend.pack(side="bottom", fill="x", padx=p(22), pady=p(16))
        self.label(legend, "Сводки открывают состояние и бэклог.", 13, _SOFT).pack(anchor="w")
        self.label(legend, "«Поручения» разрешают запуск /goal без дополнительного подтверждения. Для /task потребуется подтверждение.",
                   13, _SOFT, wraplength=p(490)).pack(anchor="w")
        tk.Frame(panel, bg=_LINE, height=1).pack(side="bottom", fill="x")
        self.scroll = ttk.Scrollbar(panel, orient="vertical", command=self._scroll)
        self.scroll.pack(side="right", fill="y")
        self.canvas = tk.Canvas(panel, bg=_PANEL, highlightthickness=0, yscrollcommand=self.scroll.set)
        self.canvas.pack(fill="both", expand=True)
        self.rows = tk.Frame(self.canvas, bg=_PANEL)
        item = self.canvas.create_window(0, 0, window=self.rows, anchor="nw")
        self.canvas.bind("<Configure>", lambda e: self.canvas.itemconfigure(item, width=e.width))
        self.rows.bind("<Configure>", lambda e: self.canvas.configure(scrollregion=self.canvas.bbox("all")))

    def _scroll(self, *args):
        if self.rows.winfo_reqheight() > self.canvas.winfo_height():
            self.canvas.yview(*args)
        else:
            self.canvas.yview_moveto(0)

    def _wheel(self, event):
        if event.delta and self.canvas.winfo_rootx() <= event.x_root <= self.canvas.winfo_rootx() + self.canvas.winfo_width():
            self._scroll("scroll", -1 if event.delta > 0 else 1, "units")

    def _connection(self, panel):
        p = self.px
        box = tk.Frame(panel, bg=_PANEL)
        box.pack(expand=True, fill="both", padx=p(22), pady=p(20))
        head = tk.Frame(box, bg=_PANEL)
        head.pack(fill="x")
        self.label(head, "Подключение", 21, bold=True).pack(side="left")
        self.register = self.button(head, "BotFather ↗", self.botfather)
        self.register.configure(font=self.font(13, True), padx=p(8), pady=p(4), fg=_BLUE)
        self.register.pack(side="right")
        for field, title in (("username", "Имя бота в Telegram"), ("token", "Токен бота")):
            self.label(box, title, 14, bold=True).pack(anchor="w", pady=(p(17), p(6)))
            entry = tk.Entry(box, font=self.font(15), bg=_FIELD, fg=_TEXT, relief="flat", bd=p(9),
                             disabledbackground=_FIELD, disabledforeground=_SOFT, insertbackground=_TEXT,
                             exportselection=False, show="●" if field == "token" else "")
            entry.pack(fill="x")
            setattr(self, field, entry)
        validate = self.root.register(lambda text: re.fullmatch(r"@?[A-Za-z0-9_]{0,32}", text) is not None)
        self.username.configure(validate="key", validatecommand=(validate, "%P"))
        for event in ("<<Copy>>", "<<Cut>>"):
            self.token.bind(event, lambda _: "break")
        # Вставка без переключения раскладки клавиатуры.
        paste = tk.Menu(self.token, tearoff=False)
        paste.add_command(label="Вставить", command=lambda: self.token.event_generate("<<Paste>>"))
        self.token.bind("<Button-3>", lambda event: paste.tk_popup(event.x_root, event.y_root))
        self.hint = self.label(box, "", 13, _SOFT, wraplength=p(300))
        self.hint.pack(fill="x", pady=(p(7), p(15)))
        self.primary = self.button(box, "Подключить", self.toggle, True)
        self.primary.pack(fill="x", ipady=p(3))
        tk.Frame(box, bg=_LINE, height=1).pack(fill="x", pady=p(17))
        self.identity = self.label(box, "Личный чат", 15, bold=True, wraplength=p(300))
        self.identity.pack(anchor="w")
        self.open_link = self.button(box, "Открыть в Telegram", self.open_telegram)
        self.instructions = self.label(box, "", 14, _SOFT, wraplength=p(300))
        self.instructions.pack(fill="x", pady=(p(6), p(12)))

    def _message(self, state, text, color=_SOFT):
        self.state.configure(text="●  " + state, fg=color)
        self.instructions.configure(text=text[:240], fg=_RED if color == _RED else _SOFT)

    def _set_link(self, value):
        self.link = value
        if value:
            self.open_link.pack(fill="x")
        else:
            self.open_link.pack_forget()

    def _controls(self):
        busy = self.loading or self.stop is not None
        stopping = self.stop is not None and self.stop.is_set()
        for button in (self.reload, self.register):
            button.configure(state="disabled" if busy else "normal")
        editable = "normal" if self.ready and not busy else "disabled"
        for widget in (self.username, self.token):
            widget.configure(state=editable)
        for group in self.options.values():
            for button in group.values():
                button.configure(state=editable)
        self.primary.configure(
            text="Останавливаю…" if stopping else "Остановить" if self.stop else "Подключить",
            state="disabled" if stopping or (not self.stop and (self.loading or not self.ready)) else "normal")
        self.hint.configure(text="Оставьте поле пустым, чтобы использовать сохранённый токен."
                            if self.has_token else "В BotFather проверьте /mybots. Для нового бота — /newbot. Вставьте ключ только сюда.")

    def _select(self, key, mode, initial=False):
        if not initial:
            self.dirty.add(key)
        if mode:
            self.access[key] = mode
        else:
            self.access.pop(key, None)
        for value, btn in self.options[key].items():
            chosen = value == mode
            bg = (_BLUE if mode else "#d2d6dc") if chosen else _FIELD
            fg = _BG if chosen else _SOFT
            btn.configure(bg=bg, fg=fg, disabledforeground=fg, activeforeground=fg,
                          activebackground=bg if chosen else _LINE)
        if not initial:
            self._count()

    def _count(self):
        active = len(self.access)
        tasks = sum(value == "submit" for value in self.access.values())
        self.count.configure(text=f"Всего {len(self.options)}     Сводки {active-tasks}     Поручения {tasks}")

    def _populate(self, projects, rights):
        p = self.px
        for widget in self.rows.winfo_children():
            widget.destroy()
        previous = self.access
        self.access, self.options = {}, {}
        names = [project["name"] for project in projects]
        if not projects:
            self.label(self.rows, "Откройте проект в СТРИМе и обновите список.", 14, _SOFT).pack(pady=p(36))
        for project in projects:
            key, name = project["id"], project["name"]
            row = tk.Frame(self.rows, bg=_PANEL)
            row.pack(fill="x", padx=p(20), pady=p(14))
            choices = tk.Frame(row, bg=_FIELD)
            choices.pack(side="right", padx=(p(8), 0))
            group = self.options[key] = {}
            for mode, title in _MODES:
                button = self.button(choices, title, lambda k=key, v=mode: self._select(k, v))
                button.configure(font=self.font(13, True), padx=p(9), pady=p(6))
                button.pack(side="left")
                button.bind("<FocusIn>", lambda e, r=row: self._reveal(r))
                group[mode] = button
            if names.count(name) > 1:
                name += f"  ·  {key}"
            label = self.label(row, name, 15, bold=True, wraplength=p(180))
            label.pack(side="left", fill="x", expand=True)
            label.bind("<Configure>", lambda e: e.widget.configure(wraplength=max(e.width-2, 1)))
            tk.Frame(self.rows, bg=_LINE, height=1).pack(fill="x", padx=p(20))
            mode = (previous if key in self.dirty else rights).get(key, "")
            self._select(key, mode if mode in group else "", initial=True)
        self.dirty.intersection_update(self.options)
        self.canvas.yview_moveto(0)
        self._count()

    def _reveal(self, row):
        top = self.canvas.canvasy(0)
        bottom = top + self.canvas.winfo_height()
        if row.winfo_y() < top or row.winfo_y() + row.winfo_height() > bottom:
            self.canvas.yview_moveto(max(0, row.winfo_y()-self.px(10)) / max(1, self.rows.winfo_height()))

    def refresh(self):
        if self.stop or self.loading:
            return
        self.loading = True
        self._controls()
        self.count.configure(text="Читаю список проектов…")
        self._message("Проверка", "Получаю настройки с этого компьютера.")
        threading.Thread(target=_load, args=(self.events,), daemon=True).start()

    def toggle(self):
        if self.stop:
            self.stop.set()
            self.failure = False
            self._set_link("")
            self._message("Остановка", "Завершаю соединение с Telegram.")
        elif self.ready and not self.loading:
            token = self.token.get().strip()
            self.token.delete(0, "end")
            self.name = self.username.get().strip().lstrip("@")
            if not token and not self.has_token:
                self._message("Нужен токен", "Вставьте токен от @BotFather.", _RED)
                self.token.focus_set()
                return
            self.failure = False
            self.stop = _Stop()
            self._message("Подключаю", "Проверяю бота и связь со СТРИМом.", _BLUE)
            # До передачи настроек через stdin не прерываем запуск при закрытии окна.
            threading.Thread(target=_run, args=(self.events, self.stop, token, self.name, self.access.copy()),
                             daemon=False).start()
        self._controls()

    def botfather(self):
        try:
            os.startfile("tg://resolve?domain=BotFather")
        except OSError:
            self._message("Нужен Telegram", "Установите Telegram Desktop или найдите @BotFather в Telegram.", _RED)

    def open_telegram(self):
        if not self.stop or self.stop.is_set() or not self.link:
            return
        try:
            os.startfile(self.link)
        except OSError:
            self._message("Нужен Telegram", "Проверьте установку Telegram Desktop и повторите открытие.", _RED)
            return
        self._set_link("")
        self._message("Жду привязки", "В личном чате с ботом нажмите «Запустить».", _BLUE)

    def _event(self, kind, value):
        if kind in ("setup", "load_failed"):
            self.loading = False
            self.ready = kind == "setup"
            if self.ready:
                projects, rights, self.has_token, username = value
                if not self.username.get().strip() and username:
                    self.username.configure(state="normal")
                    self.username.insert(0, username)
                self._populate(projects, rights)
                if not self.stop:
                    self._message("Не подключён", "Выберите доступ и нажмите «Подключить». "
                                  "Для первой привязки появится кнопка перехода в Telegram.")
            else:
                self.count.configure(text="Список недоступен")
                if not self.stop:
                    self._message("Нет подключения", "Откройте СТРИМ и нажмите «Обновить».", _RED)
            self._controls()
        elif kind == "finished":
            self.stop = None
            self._set_link("")
            self.identity.configure(text="Личный чат")
            if not self.failure:
                self._message("Остановлен", "Теперь можно изменить доступ или обновить список проектов.")
            self._controls()
        elif self.stop and not self.stop.is_set():
            if kind == "link":
                if not value:
                    self._set_link("")
                elif _safe_link(value, self.name):
                    self._set_link(value)
                    self._message("Жду привязки", "Откройте личный чат и нажмите «Запустить» в Telegram.", _BLUE)
                else:
                    self._set_link("")
                    self._message("Ошибка", "Не удалось проверить ссылку подключения.", _RED)
            elif kind in ("linked", "online"):
                self.failure = False
                self.has_token = True
                if re.fullmatch(r"@[A-Za-z0-9_]{1,32}", value):
                    self.identity.configure(text=value)
                if kind == "linked":
                    self._set_link("")
                    self._message("Владелец подключён", "Рой работает в фоне. /goal запускает цель без подтверждения "
                                  "в доступных для поручений проектах.", _GREEN)
                else:
                    self._message("Жду привязки", "Откройте личный чат и нажмите «Запустить» в Telegram.", _BLUE)
                self._controls()
            elif kind in ("status", "error"):
                self.failure = kind == "error"
                text = re.sub(r"(?i)(?:tg://\S+|https?://\S+|\d+:[A-Za-z0-9_-]{10,})", "[скрыто]", value)
                self._message("Ошибка" if self.failure else "Подключение", text, _RED if self.failure else _BLUE)

    def poll(self):
        for _ in range(50):
            try:
                kind, value = self.events.get_nowait()
            except queue.Empty:
                break
            self._event(kind, value)
        if self.stop is None:
            if not self.discovery:
                state = service.snapshot()
                if state:
                    self.stop = _Stop()
                    self.failure = False
                    self.name = state["username"]
                    self._controls()
                    _observe(self.events, self.stop, state["instance"])
            self.discovery = (self.discovery + 1) % 20
        self.root.after(80, self.poll)

    def close(self):
        self._set_link("")
        self.root.destroy()


def gui():
    root = tk.Tk()
    _Window(root)
    root.mainloop()
