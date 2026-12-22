"""Рантайм на основе Ollama (локальный HTTP API, по умолчанию порт 11434)."""
import requests

from .. import config
from .base import ChatResult, LocalRuntime, ProviderError

EMBED_BATCH = 32


class OllamaRuntime(LocalRuntime):
    id = "ollama"
    title = "Ollama"

    def __init__(self, url=None, session=None):
        self._url = url
        self._s = session or requests.Session()
        # Локальный сервер не должен идти через системный прокси.
        self._s.trust_env = False

    def _base(self):
        if self._url:
            return self._url.rstrip("/")
        return config.load()["local"]["ollama"]["url"].rstrip("/")

    def _request(self, method, path, timeout, **kw):
        try:
            return self._s.request(method, self._base() + path, timeout=timeout, **kw)
        except requests.exceptions.ConnectionError:
            raise ProviderError(
                "Ollama не запущена или недоступна.",
                "Запустите Ollama и проверьте адрес в config.json: local.ollama.url.")
        except requests.exceptions.Timeout:
            raise ProviderError(
                "Ollama не ответила вовремя.",
                "Первый запрос к большой модели загружает её в память: повторите через минуту.")
        except requests.RequestException as e:
            raise ProviderError("Ошибка связи с Ollama.", str(e))

    @staticmethod
    def _fail(r, what, model=""):
        detail = ""
        try:
            detail = str(r.json().get("error", ""))
        except Exception:
            detail = r.text[:300]
        hint = detail
        if r.status_code == 404 and model:
            hint = "Модель не найдена. Скачайте её командой: ollama pull %s" % model
        return ProviderError("%s (HTTP %d)." % (what, r.status_code), hint)

    # --- интерфейс
    def is_available(self):
        try:
            return self._request("GET", "/api/version", timeout=2).status_code == 200
        except ProviderError:
            return False

    def list_models(self):
        r = self._request("GET", "/api/tags", timeout=10)
        if r.status_code != 200:
            raise self._fail(r, "Не удалось получить список моделей Ollama")
        return [m.get("name") or m.get("model") for m in r.json().get("models", [])
                if m.get("name") or m.get("model")]

    def chat(self, model, messages):
        r = self._request("POST", "/api/chat", timeout=300,
                          json={"model": model, "messages": messages, "stream": False, "num_ctx": 32768, "num_predict": 4096})
        if r.status_code != 200:
            raise self._fail(r, "Ollama вернула ошибку", model)
        d = r.json()
        text = (d.get("message") or {}).get("content", "")
        p = int(d.get("prompt_eval_count") or 0)
        c = int(d.get("eval_count") or 0)
        return ChatResult(text=text, model=d.get("model", model),
                          prompt_tokens=p, completion_tokens=c, total_tokens=p + c)

    def embed(self, model, texts):
        out = []
        for i in range(0, len(texts), EMBED_BATCH):
            batch = list(texts[i:i + EMBED_BATCH])
            r = self._request("POST", "/api/embed", timeout=120,
                              json={"model": model, "input": batch})
            if r.status_code != 200:
                raise self._fail(r, "Не удалось получить эмбеддинги", model)
            vectors = r.json().get("embeddings")
            if not isinstance(vectors, list) or len(vectors) != len(batch):
                raise ProviderError("Ollama вернула неожиданный ответ на запрос эмбеддингов.",
                                    "Проверьте версию Ollama и модель: %s" % model)
            out.extend(vectors)
        return out
