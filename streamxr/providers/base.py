from dataclasses import dataclass


class ProviderError(Exception):
    def __init__(self, message, hint=""):
        super().__init__(message)
        self.message = message
        self.hint = hint


@dataclass
class ChatResult:
    text: str
    model: str
    prompt_tokens: int = 0
    completion_tokens: int = 0
    total_tokens: int = 0


class Provider:
    id = "base"
    title = "Base"

    def has_key(self) -> bool:
        raise NotImplementedError

    def list_models(self) -> list:
        raise NotImplementedError

    def chat(self, model: str, messages: list) -> ChatResult:
        raise NotImplementedError

    def balance(self) -> dict:
        """{"items": [{"name": str, "value": int}] | None, "note": str}"""
        return {"items": None, "note": "Остаток недоступен для этого провайдера."}

    def preferred_model(self, models: list) -> str:
        return models[0] if models else ""
