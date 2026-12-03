"""Локальные рантаймы моделей."""
from .. import config
from .base import LocalRuntime, ProviderError
from .ollama import OllamaRuntime


def get_runtime(name=None) -> LocalRuntime:
    name = name or config.load()["local"]["runtime"]
    if name == "ollama":
        return OllamaRuntime()
    raise ProviderError("Неизвестный локальный рантайм: %s." % name,
                        "Допустимо: ollama. Параметр local.runtime в config.json.")
