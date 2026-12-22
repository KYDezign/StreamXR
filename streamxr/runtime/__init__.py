"""Локальные рантаймы моделей."""
from .base import LocalRuntime, ProviderError


def __getattr__(name):
    if name == "OllamaRuntime":
        from .ollama import OllamaRuntime
        return OllamaRuntime
    raise AttributeError(name)


def get_runtime(name=None) -> LocalRuntime:
    from .. import config

    name = name or config.load()["local"]["runtime"]
    if name == "ollama":
        from .ollama import OllamaRuntime
        return OllamaRuntime()
    raise ProviderError("Неизвестный локальный рантайм: %s." % name,
                        "Допустимо: ollama. Параметр local.runtime в config.json.")
