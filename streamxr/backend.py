import json
import threading

from PySide6.QtCore import QObject, Signal, Slot

from . import config, paths, secrets_store, usage
from .memory import journal, recall
from .providers import registry
from .providers.base import ProviderError

SYSTEM = {
    "dev": "Ты СТРИМ - помощник по разработке продуктов: код, архитектура, Unreal Engine, "
           "Blender, Figma. Отвечай по-русски, коротко и по делу.",
    "pres": "Ты СТРИМ - помощник по презентациям и отчётам: структура, тексты слайдов, "
            "PowerPoint, Word, Excel. Отвечай по-русски, коротко и по делу.",
    "montage": "Ты СТРИМ - помощник по видео и промороликам: сценарий, раскадровка, монтаж. "
               "Отвечай по-русски, коротко и по делу.",
}
HISTORY_LIMIT = 20


def _dump(obj):
    return json.dumps(obj, ensure_ascii=False)


class Backend(QObject):
    chatReply = Signal(str)
    modelsLoaded = Signal(str)
    balanceLoaded = Signal(str)
    usageChanged = Signal()

    def __init__(self):
        super().__init__()
        self._history = []
        self._balance = {"items": None, "note": ""}

    @staticmethod
    def _bg(fn):
        threading.Thread(target=fn, daemon=True).start()

    # ---------- общее
    @Slot(result=str)
    def appVersion(self):
        try:
            return (paths.root() / "VERSION").read_text(encoding="utf-8").strip()
        except Exception:
            return "dev"

    @Slot(result=str)
    def providersJson(self):
        return _dump(registry.available())

    @Slot(result=str)
    def selectionJson(self):
        c = config.load()
        return _dump({"provider": c["provider"], "model": c["model"]})

    @Slot(str, str)
    def setSelection(self, provider, model):
        config.update(provider=provider, model=model)
        self.usageChanged.emit()

    # ---------- ключ и модели
    @Slot(str, result=bool)
    def hasKey(self, provider):
        try:
            return registry.get(provider).has_key()
        except Exception:
            return False

    @Slot(str, str, result=bool)
    def saveKey(self, provider, key):
        try:
            secrets_store.set_key(provider, key)
            return True
        except Exception:
            return False

    @Slot(str)
    def loadModels(self, provider):
        def work():
            try:
                prov = registry.get(provider)
                models = prov.list_models()
                cfg = config.load()
                selected = cfg["model"] if cfg["model"] in models else prov.preferred_model(models)
                config.update(provider=provider, model=selected)
                self.modelsLoaded.emit(_dump({"ok": True, "models": models, "selected": selected}))
            except ProviderError as e:
                self.modelsLoaded.emit(_dump({"ok": False, "error": e.message, "hint": e.hint}))
            except Exception as e:
                self.modelsLoaded.emit(_dump({"ok": False, "error": "Неожиданная ошибка.", "hint": str(e)}))
        self._bg(work)

    # ---------- чат
    @Slot()
    def clearChat(self):
        self._history = []

    @Slot(str, str)
    def send(self, prompt, mode):
        cfg = config.load()
        pid, model = cfg["provider"], cfg["model"]
        history = list(self._history)

        def work():
            try:
                if not model:
                    raise ProviderError("Модель не выбрана.", "Выберите модель в верхней панели.")
                system = SYSTEM.get(mode, SYSTEM["dev"])
                recalled = 0
                try:
                    extra, recalled = recall.context_for(prompt)
                    if extra:
                        system = system + "\n\n" + extra
                except Exception:
                    recalled = 0
                msgs = [{"role": "system", "content": system}]
                msgs += history + [{"role": "user", "content": prompt}]
                res = registry.get(pid).chat(model, msgs)
                self._history = (history + [{"role": "user", "content": prompt},
                                            {"role": "assistant", "content": res.text}])[-HISTORY_LIMIT:]
                usage.record(pid, res.model, res.prompt_tokens, res.completion_tokens, res.total_tokens)
                exp_id = journal.add(mode, pid, res.model, prompt, res.text)
                self.chatReply.emit(_dump({"ok": True, "id": exp_id, "text": res.text,
                                           "tokens": res.total_tokens,
                                           "recalled": recalled}))
                self.usageChanged.emit()
            except ProviderError as e:
                self.chatReply.emit(_dump({"ok": False, "error": e.message, "hint": e.hint}))
            except Exception as e:
                self.chatReply.emit(_dump({"ok": False, "error": "Неожиданная ошибка.", "hint": str(e)}))
        self._bg(work)

    @Slot(int, bool, str)
    def markOutcome(self, exp_id, ok, note):
        journal.mark(exp_id, ok, note)

    @Slot(int, str)
    def annotateExperience(self, exp_id, detailsJson):
        """Структурированные поля опыта: {"problem", "cause", "solution", "verified_by", "correction"}."""
        try:
            details = json.loads(detailsJson or "{}")
            if isinstance(details, dict):
                journal.annotate(exp_id, **details)
        except Exception:
            pass

    # ---------- токены и остаток
    @Slot(result=str)
    def usageJson(self):
        c = config.load()
        pid = c["provider"]
        data = usage.summary(pid)
        data["balance"] = self._balance["items"]
        data["balance_note"] = self._balance["note"]
        data["reset"] = c.get("limits", {}).get(pid, {}).get("reset_date", "")
        return _dump(data)

    @Slot()
    def loadBalance(self):
        pid = config.load()["provider"]

        def work():
            try:
                self._balance = registry.get(pid).balance()
            except ProviderError as e:
                self._balance = {"items": None, "note": e.message}
            except Exception as e:
                self._balance = {"items": None, "note": str(e)}
            self.usageChanged.emit()
        self._bg(work)

    # ---------- обучение
    @Slot(result=str)
    def journalStatsJson(self):
        return _dump(journal.stats())
