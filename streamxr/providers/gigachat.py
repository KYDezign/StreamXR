import time
import uuid

import requests

from .. import config, secrets_store
from .base import ChatResult, Provider, ProviderError

TLS_HINT = ("Сертификат сервера Сбера не принят. Установите корневой сертификат Минцифры "
            "в Windows либо укажите путь к нему в config.json: gigachat.ca_bundle.")


class GigaChatProvider(Provider):
    id = "gigachat"
    title = "GigaChat (Сбер)"

    def __init__(self):
        self._token = ""
        self._expires = 0.0

    # --- настройки
    def _cfg(self):
        return config.load()["gigachat"]

    def _verify(self):
        c = self._cfg()
        if c.get("ca_bundle"):
            return c["ca_bundle"]
        return bool(c.get("verify", True))

    def has_key(self):
        return bool(secrets_store.get_key(self.id))

    # --- авторизация (токен живёт 30 минут)
    def _access_token(self, force=False):
        if not force and self._token and time.time() < self._expires - 60:
            return self._token
        key = secrets_store.get_key(self.id)
        if not key:
            raise ProviderError("Не задан ключ авторизации GigaChat.",
                                "Нажмите «Ключ API» и вставьте ключ из личного кабинета.")
        c = self._cfg()
        headers = {
            "Content-Type": "application/x-www-form-urlencoded",
            "Accept": "application/json",
            "RqUID": str(uuid.uuid4()),
            "Authorization": "Basic " + key,
        }
        try:
            r = requests.post(c["auth_url"], headers=headers, data={"scope": c["scope"]},
                              verify=self._verify(), timeout=30)
        except requests.exceptions.SSLError:
            raise ProviderError("Ошибка TLS при авторизации.", TLS_HINT)
        except requests.RequestException as e:
            raise ProviderError("Нет связи с сервером авторизации Сбера.", str(e))
        if r.status_code != 200:
            raise ProviderError("Авторизация не удалась (HTTP %d)." % r.status_code,
                                "Проверьте ключ и scope. Ответ сервера: " + r.text[:300])
        data = r.json()
        self._token = data["access_token"]
        exp = data.get("expires_at")
        self._expires = (exp / 1000.0) if exp else time.time() + 1700
        return self._token

    def _call(self, method, path, **kw):
        c = self._cfg()
        url = c["base_url"].rstrip("/") + path
        for attempt in (0, 1):
            headers = {"Authorization": "Bearer " + self._access_token(force=attempt == 1),
                       "Accept": "application/json"}
            try:
                r = requests.request(method, url, headers=headers, verify=self._verify(),
                                     timeout=kw.pop("timeout", 120), **kw)
            except requests.exceptions.SSLError:
                raise ProviderError("Ошибка TLS при запросе к GigaChat.", TLS_HINT)
            except requests.RequestException as e:
                raise ProviderError("Нет связи с GigaChat API.", str(e))
            if r.status_code == 401 and attempt == 0:
                continue
            return r
        return r

    # --- API
    def list_models(self):
        r = self._call("GET", "/models", timeout=30)
        if r.status_code != 200:
            raise ProviderError("Не удалось получить список моделей (HTTP %d)." % r.status_code,
                                r.text[:300])
        out = []
        for m in r.json().get("data", []):
            if m.get("type", "chat") == "chat":
                out.append(m["id"])
        return out

    def preferred_model(self, models):
        for needle in ("ultra", "max"):
            for m in models:
                if needle in m.lower():
                    return m
        return models[0] if models else ""

    def chat(self, model, messages):
        r = self._call("POST", "/chat/completions",
                       json={"model": model, "messages": messages, "stream": False})
        if r.status_code != 200:
            hint = r.text[:300]
            if r.status_code == 402:
                hint = "Закончились токены. Пополните баланс в личном кабинете."
            if r.status_code == 429:
                hint = "Слишком много запросов. Повторите чуть позже."
            raise ProviderError("GigaChat вернул ошибку (HTTP %d)." % r.status_code, hint)
        d = r.json()
        text = d["choices"][0]["message"].get("content", "")
        u = d.get("usage", {}) or {}
        return ChatResult(text=text, model=d.get("model", model),
                          prompt_tokens=u.get("prompt_tokens", 0),
                          completion_tokens=u.get("completion_tokens", 0),
                          total_tokens=u.get("total_tokens", 0))

    def balance(self):
        r = self._call("GET", "/balance", timeout=30)
        if r.status_code == 403:
            return {"items": None,
                    "note": "Остаток доступен только при оплате пакетами токенов (при оплате по факту сервер отвечает 403)."}
        if r.status_code != 200:
            raise ProviderError("Не удалось получить остаток (HTTP %d)." % r.status_code, r.text[:300])
        items = [{"name": e.get("usage", "?"), "value": e.get("value", 0)}
                 for e in r.json().get("balance", [])]
        return {"items": items, "note": ""}
