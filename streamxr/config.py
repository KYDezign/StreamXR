import copy
import json
import os
import warnings

from .paths import user_dir

DEFAULTS = {
    "provider": "gigachat",
    "model": "",
    "gigachat": {
        "scope": "GIGACHAT_API_PERS",
        # С 17.07.2026 основной адрес API: https://api.giga.chat
        "base_url": "https://api.giga.chat/v1",
        "auth_url": "https://ngw.devices.sberbank.ru:9443/api/v2/oauth",
        # TLS: если Windows не доверяет сертификату Сбера, укажите путь к
        # сертификату Минцифры в ca_bundle. verify=false отключает проверку (небезопасно).
        "verify": True,
        "ca_bundle": "",
    },
    "limits": {
        "gigachat": {"reset_date": ""},
    },
    # Локальная модель СТРИМ. Рантайм заменяем: остальной код знает только LocalRuntime.
    "local": {
        "runtime": "ollama",
        "ollama": {
            "url": "http://127.0.0.1:11434",
            "chat_model": "",
            "embed_model": "bge-m3",
        },
    },
    # Поиск по опыту: сколько записей подмешивать и с какого сходства (0..1).
    "recall": {"enabled": True, "k": 3, "min_score": 0.55, "max_chars": 2000},
}


def _merge(base, extra):
    for k, v in extra.items():
        if isinstance(v, dict) and isinstance(base.get(k), dict):
            _merge(base[k], v)
        else:
            base[k] = v
    return base


def _path():
    return user_dir() / "config.json"


def load() -> dict:
    cfg = copy.deepcopy(DEFAULTS)
    try:
        # utf-8-sig: файл, сохранённый с BOM, тоже читается
        with open(_path(), "r", encoding="utf-8-sig") as f:
            _merge(cfg, json.load(f))
    except FileNotFoundError:
        # Первый запуск: файла ещё нет, это норма.
        return cfg
    except (OSError, ValueError) as e:
        # ValueError покрывает json.JSONDecodeError; OSError — права и диск.
        warnings.warn(f"config.json не прочитан, взяты значения по умолчанию: {e}")
    return cfg


def save(cfg: dict) -> None:
    tmp = str(_path()) + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(cfg, f, ensure_ascii=False, indent=2)
    os.replace(tmp, _path())


def update(**kw) -> dict:
    cfg = load()
    cfg.update(kw)
    save(cfg)
    return cfg
