import json
import os

LOG_FILE = r"D:\XR\StreamXR\logs\api_payloads.log"

def log_api_call(payload):
    """Записывает запрос в лог для отладки."""
    try:
        log_dir = os.path.dirname(LOG_FILE)
        os.makedirs(log_dir, exist_ok=True)
        with open(LOG_FILE, "a", encoding="utf-8") as f:
            f.write("--- GIGACHAT REQUEST ---\n")
            # Преобразуем payload в строку, чтобы избежать ошибок с кавычками
            f.write(json.dumps(payload, ensure_ascii=False, indent=2) + "\n")
            f.write("--- END ---\n\n")
    except Exception as e:
        print(f"[LOGGER ERROR]: {e}")
