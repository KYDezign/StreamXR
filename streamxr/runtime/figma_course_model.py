"""Local, dependency-free model client for a packaged Figma learning process."""
import json
from urllib.request import ProxyHandler, Request, build_opener


class CourseModel:
    def __init__(self):
        self._http = build_opener(ProxyHandler({}))

    def _json(self, path, payload=None, timeout=8):
        encoded = None if payload is None else json.dumps(payload, ensure_ascii=False).encode("utf8")
        request = Request("http://127.0.0.1:11434" + path, data=encoded,
                          headers={"Content-Type": "application/json"})
        with self._http.open(request, timeout=timeout) as response:
            return json.load(response)

    def list_models(self):
        return [item.get("name") or item.get("model") for item in self._json("/api/tags").get("models", [])]

    def chat(self, model, messages, *, schema=None):
        response = self._json("/api/chat", {"model": model, "messages": messages, "stream": False,
                    "format": schema if schema is not None else "json", "options": {"num_ctx": 8192, "num_predict": 2048}, "think": False}, 240)
        text = response.get("message", {}).get("content")
        if not isinstance(text, str) or not text.strip():
            raise ValueError("Локальная модель не вернула содержание")
        return text
