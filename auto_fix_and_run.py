import os
import re
import json
import shutil
import subprocess
import glob

# --- КОНФИГУРАЦИЯ ---
PROJECT_ROOT = r"D:\XR\StreamXR"
TARGET_CLIENT_FILE = r"D:\XR\StreamXR\legacy\stream\desk\app\gigachat_client.py"
LOGS_DIR = r"D:\XR\StreamXR\logs"
API_LOG_FILE = os.path.join(LOGS_DIR, "api_payloads.log")
BACKUP_SUFFIX = ".auto_fix_backup"

# Пути к скриптам диагностики, которые нужно удалить, чтобы не мешали сборке
DIAG_SCRIPTS = [
    r"D:\XR\StreamXR\diagnose_and_fix.py",
    r"D:\XR\StreamXR\run_and_fix.py",
    r"D:\XR\StreamXR\find_dynamic_messages_issue.py",
    r"D:\XR\StreamXR\install_api_logger.py"
]
# --------------------

def create_logs_dir():
    os.makedirs(LOGS_DIR, exist_ok=True)

def backup_file(file_path, suffix):
    backup_path = file_path + suffix
    if not os.path.exists(backup_path):
        shutil.copy2(file_path, backup_path)
        return True
    return False

def fix_gigachat_client(file_path):
    print("🔧 ШАГ 1: Исправление gigachat_client.py...")
    if not os.path.exists(file_path):
        print(f"❌ Файл клиента не найден: {file_path}")
        return False
    if not backup_file(file_path, BACKUP_SUFFIX):
        print("ℹ️  Резервная копия уже существует.")

    try:
        with open(file_path, 'r', encoding='utf-8') as f:
            content = f.read()
        
        pattern = re.compile(r'("messages"\s*:\s*\[)(.*?)(\])', re.DOTALL)
        
        def replacer(match):
            prefix, body, suffix = match.groups()
            roles = re.findall(r'"role"\s*:\s*"(\w+)"', body, re.IGNORECASE)
            if roles and roles[0].lower() != 'system':
                system_msg = '{\n        "role": "system",\n        "content": "Ты — полезный ИИ-ассистент."\n    }'
                body_clean = body.strip().lstrip(',')
                if body_clean and not body_clean.endswith(','):
                    body = f"    {system_msg},\n        {body_clean}"
                else:
                    body = f"    {system_msg},\n        {body_clean.strip()}"
            return f"{prefix}{body}{suffix}"

        new_content, count = pattern.subn(replacer, content)
        
        if count > 0:
            with open(file_path, 'w', encoding='utf-8') as f:
                f.write(new_content)
            print(f"✅ Код исправлен. Изменено блоков: {count}")
            return True
        else:
            print("✅ Код клиента в порядке.")
            return True
    except Exception as e:
        print(f"❌ Ошибка при исправлении: {e}")
        return False

def inject_logger(file_path, log_path):
    print("🔧 ШАГ 2: Внедрение логгера...")
    try:
        with open(file_path, 'r', encoding='utf-8') as f:
            lines = f.readlines()
            
        ask_line_idx = -1
        for i, line in enumerate(lines):
            if "def ask(self, prompt:" in line:
                ask_line_idx = i
                break
                
        if ask_line_idx == -1:
            print("❌ Не найдена функция 'ask'.")
            return False
            
        logger_code = f'''
    # --- AUTO LOGGER START ---
    import json
    import os
    log_dir = os.path.dirname(r"{log_path}")
    os.makedirs(log_dir, exist_ok=True)
    try:
        with open(r"{log_path}", "a", encoding="utf-8") as log_f:
            log_f.write("--- GIGACHAT REQUEST ---\\n")
            log_f.write(json.dumps({{
                "model": self.model,
                "messages": payload.get("messages", []),
                "temperature": payload.get("temperature")
            }}, ensure_ascii=False, indent=2) + "\\n")
    except Exception as log_err:
        print(f"[LOG] Write Error: {{log_err}}")
    # --- AUTO LOGGER END ---

'''
        lines.insert(ask_line_idx + 1, logger_code)
        
        with open(file_path, 'w', encoding='utf-8') as f:
            f.writelines(lines)
        print("✅ Логгер внедрен.")
        return True
    except Exception as e:
        print(f"❌ Ошибка внедрения логгера: {e}")
        return False

def clean_up_diagnostic_tools():
    print("\n🧹 ШАГ 3: Очистка временных скриптов диагностики...")
    removed_any = False
    for script_path in DIAG_SCRIPTS:
        if os.path.exists(script_path):
            try:
                os.remove(script_path)
                print(f"   🗑️  Удален: {os.path.basename(script_path)}")
                removed_any = True
            except Exception as e:
                print(f"   ⚠️  Не удалось удалить {script_path}: {e}")
    
    if not removed_any:
        print("   ℹ️  Временные скрипты не найдены или уже удалены.")
    return True

def run_build_process():
    print("\n" + "=" * 70)
    print("🚀 ШАГ 4: ЗАПУСК СБОРКИ ПРОЕКТА")
    print("=" * 70)
    try:
        # Используем shell=True для Windows, чтобы сработали команды типа 'npm'
        result = subprocess.run("python auto_builder.py", shell=True, check=True)
        return True
    except subprocess.CalledProcessError as e:
        print(f"\n❌ Сборка завершилась с кодом {e.returncode}.")
        return False
    except FileNotFoundError:
        print("❌ Не найден auto_builder.py. Запустите из корня проекта.")
        return False

def main():
    print("🛠️  ЗАПУСК АВТО-ИСПРАВЛЕНИЯ И СБОРКИ")
    print("=" * 50)
    
    create_logs_dir()
    
    if not fix_gigachat_client(TARGET_CLIENT_FILE):
        return
        
    if not inject_logger(TARGET_CLIENT_FILE, API_LOG_FILE):
        return
        
    clean_up_diagnostic_tools()
    
    print("\n" + "=" * 70)
    print("🚀 ПОПЫТКА СБОРКИ ПРОЕКТА")
    print("=" * 70)
    
    if run_build_process():
        print("\n🎉 СБОРКА ЗАВЕРШЕНА УСПЕШНО!")
        print("✅ Ошибка порядка сообщений должна быть исправлена.")
    else:
        print("\n⚠️  Сборка не удалась. Проверьте логи выше.")
        
    print("\n🎯 ДАЛЬНЕЙШИЕ ДЕЙСТВИЯ:")
    print("1. Если .exe создался, запустите его.")
    print("2. Попробуйте отправить сообщение в чат.")
    print("3. Если ВДРУГ снова будет 400, проверьте файл:")
    print(f"   -> {API_LOG_FILE}")
    print("\n✅ Процесс завершен.")

if __name__ == "__main__":
    main()