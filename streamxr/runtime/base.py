"""Интерфейс локального рантайма. Модель СТРИМ работает через него и не знает,
чем именно запущена (Ollama, встроенный llama.cpp или другое)."""
from ..providers.base import ChatResult, ProviderError  # noqa: F401  (общие типы)


class LocalRuntime:
    id = "base"
    title = "Локальный рантайм"

    def is_available(self) -> bool:
        raise NotImplementedError

    def list_models(self) -> list:
        raise NotImplementedError

    def chat(self, model: str, messages: list) -> ChatResult:
        raise NotImplementedError

    def embed(self, model: str, texts: list) -> list:
        """Возвращает список векторов, по одному на каждый текст, в том же порядке."""
        raise NotImplementedError
