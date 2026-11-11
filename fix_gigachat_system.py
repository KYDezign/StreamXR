# -*- coding: utf-8 -*-
r"""Исправление GigaChat 400: «system message must be the first message».
GigaChat принимает system-сообщение только первым. Приложение отправляет несколько
(инструкция СТРИМ и, при включённом поиске, результаты поиска). Скрипт добавляет в lib.rs
слияние всех system-сообщений в одно первое, только для GigaChat.

Запуск из D:\XR\StreamXR:   python fix_gigachat_system.py
Потом пересоберите: python auto_builder.py (приложение перед этим закройте).
Скрипт делает копию lib.rs.bak_<время> и не трогает остальной код."""
import re, shutil, sys, time
from pathlib import Path

LIB = Path(__file__).resolve().parent / "frontend" / "src-tauri" / "src" / "lib.rs"

HELPER = '''// GigaChat принимает system-сообщение только первым: все system сливаем в одно в начале.
fn gigachat_messages(messages: &[ChatMessage]) -> Vec<ChatMessage> {
    let mut system: Vec<String> = Vec::new();
    let mut rest: Vec<ChatMessage> = Vec::new();
    for m in messages {
        if m.role == "system" {
            system.push(m.content.clone());
        } else {
            rest.push(m.clone());
        }
    }
    if system.is_empty() {
        return rest;
    }
    let mut out = vec![ChatMessage {
        role: "system".to_string(),
        content: system.join("\\n\\n"),
    }];
    out.extend(rest);
    out
}

'''


def main():
    if not LIB.exists():
        sys.exit(f"Не найден {LIB}. Запускайте скрипт из D:\\XR\\StreamXR.")
    raw = LIB.read_bytes().decode("utf-8")
    crlf = "\r\n" in raw
    text = raw.replace("\r\n", "\n")
    if "fn gigachat_messages" in text:
        print("Исправление уже применено.")
        return
    m = re.search(r"async fn gigachat_chat\b", text)
    if not m:
        sys.exit("Не найдена функция gigachat_chat в lib.rs: файл изменён, нужна ручная правка.")
    start = m.start()
    attr = text.rfind("#[tauri::command]", 0, start)
    if attr < 0:
        sys.exit("Не найден атрибут #[tauri::command] перед gigachat_chat.")
    pat = re.compile(r'\.json\(&json!\(\{\s*"model":\s*model,\s*"messages":\s*messages\s*\}\)\)')
    tail = text[start:]
    sm = pat.search(tail)
    if not sm:
        sys.exit("В gigachat_chat не найден привычный вызов .json(...). Пришлите мне lib.rs.")
    new_call = '.json(&json!({ "model": model, "messages": gigachat_messages(&messages) }))'
    tail = tail[:sm.start()] + new_call + tail[sm.end():]
    text = text[:attr] + HELPER + text[attr:start] + tail
    backup = LIB.with_name(f"lib.rs.bak_{time.strftime('%Y%m%d_%H%M%S')}")
    shutil.copy2(LIB, backup)
    out = text.replace("\n", "\r\n") if crlf else text
    LIB.write_bytes(out.encode("utf-8"))
    print(f"Готово. Копия старого файла: {backup.name}")
    print("Теперь закройте StreamXR и запустите: python auto_builder.py")


if __name__ == "__main__":
    main()
