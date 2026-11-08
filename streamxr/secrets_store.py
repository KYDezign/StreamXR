"""Ключи API в диспетчере учётных данных Windows (через keyring)."""
import keyring

SERVICE = "StreamXR"


def get_key(provider: str) -> str:
    try:
        return keyring.get_password(SERVICE, provider) or ""
    except Exception:
        return ""


def set_key(provider: str, value: str) -> None:
    value = (value or "").strip()
    if value.lower().startswith("basic "):
        value = value[6:].strip()
    if value:
        keyring.set_password(SERVICE, provider, value)
    else:
        try:
            keyring.delete_password(SERVICE, provider)
        except Exception:
            pass
