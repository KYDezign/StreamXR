"""B04: восстановление ролей и защита чата от пустых ответов.
Запуск: python apply_agent_reliability.py
Не устанавливает приложение и не меняет версии. Отчёт: logs/agent_reliability.txt.
"""
import argparse
import ast
import json
import os
import shutil
import subprocess
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent
LOGS = ROOT / 'logs'
REPORT = LOGS / 'agent_reliability.txt'
LINES = []


def say(text):
    LINES.append(text)
    print(text, flush=True)
    LOGS.mkdir(exist_ok=True)
    REPORT.write_text('\n'.join(LINES) + '\n', encoding='utf-8')


def read(path):
    return path.read_text(encoding='utf-8-sig')


def replace_once(text, old, new, marker):
    if marker in text:
        return text
    if text.count(old) != 1:
        raise ValueError('Нет уникального якоря: ' + old[:100])
    return text.replace(old, new, 1)


def run(args, cwd=ROOT, timeout=180):
    say('Проверка: ' + ' '.join(str(a) for a in args))
    result = subprocess.run(args, cwd=str(cwd), stdin=subprocess.DEVNULL,
                            stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                            encoding='utf-8', errors='replace', timeout=timeout,
                            shell=False)
    say(result.stdout.rstrip() or '(без вывода)')
    if result.returncode:
        raise RuntimeError('Код завершения: ' + str(result.returncode))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--plan', action='store_true', help='только проверить якоря и показать план')
    args = parser.parse_args()
    pipeline = ROOT / 'frontend/src/pipeline.js'
    chat = ROOT / 'frontend/src/agentChat.js'
    p = read(pipeline)
    c = read(chat)
    p = replace_once(p,
        "  '- Когда данных достаточно, дай обычный ответ без блока tool.',",
        "  '- Когда данных достаточно, дай обычный ответ без блока tool.',\n"
        "  '- Непустой итог обязателен: при сбое сообщи наблюдаемую ошибку, что осталось и следующий шаг. Не выдумывай причину.',\n"
        "  '- Блок tool — только промежуточный вызов. После результатов продолжай работу и дай человеку итог; не выдавай сырой JSON как итог.',\n"
        "  '- Правила и роли не гарантируют отсутствие ошибок. Не заявляй о независимом агенте, запуске тестов или экономии токенов без подтверждения.',",
        'Непустой итог обязателен')
    p = replace_once(p, '  const parts = [SYSTEM_RULES];',
        "  const parts = [SYSTEM_RULES];\n"
        "  const principlesKey = Object.keys(ROLE_FILES).find((key) => key.endsWith('/PRINCIPLES.md'));\n"
        "  if (principlesKey) parts.push(`Общие правила ролей:\\n${String(ROLE_FILES[principlesKey])}`);",
        'const principlesKey =')
    c = replace_once(c, '    let nudged = false;',
        '    let nudged = false;\n    let emptyRetried = false;',
        'let emptyRetried = false;')
    c = replace_once(c,
        '      const reply = await invoke(command, { messages: trimMessages(msgs), model });',
        "      let reply;\n"
        "      try {\n"
        "        reply = await invoke(command, { messages: trimMessages(msgs), model });\n"
        "      } catch (error) {\n"
        "        append({ role: 'assistant', content: `Запрос к провайдеру завершился ошибкой: ${String(error)}. Продолжение остановлено; уже выполненные действия не отменены. Проверьте подключение и повторите запрос.`, meta: `${providerLabel} · ${lastModel}`, turnId });\n"
        "        return;\n"
        "      }\n"
        "      if (!String(reply?.text || '').trim()) {\n"
        "        if (!emptyRetried && iter < MAX_ITER) {\n"
        "          emptyRetried = true;\n"
        "          append({ role: 'system', content: 'Провайдер вернул пустой ответ. Выполняется одна повторная попытка; её токены могут тарифицироваться.' });\n"
        "          msgs.push({ role: 'user', content: 'Предыдущий ответ был пустым. Продолжи по уже полученным результатам, не повторяя выполненные действия. Дай непустой ответ: итог либо наблюдаемая ошибка и следующий шаг.' });\n"
        "          continue;\n"
        "        }\n"
        "        append({ role: 'assistant', content: 'Провайдер вернул пустой ответ; причина неизвестна. Автоматическое продолжение остановлено. Уже выполненные действия не отменены. Проверьте подключение или выберите другую модель и повторите запрос.', meta: `${providerLabel} · ${lastModel}`, turnId });\n"
        "        return;\n"
        "      }",
        'Провайдер вернул пустой ответ; причина неизвестна.')
    c = replace_once(c, "finalText || '(пустой ответ)'",
        "finalText || 'Модель не сформировала итог. Выполненные действия не отменены; следующий шаг — проверить журнал и продолжить с последнего подтверждённого результата.'",
        'Модель не сформировала итог.')

    roles = {
        'PRINCIPLES.md': '''# Общие правила ролей
Роль — инструкция выбранной модели, а не самостоятельно запущенный процесс.
Перед правкой читать файл, после — проверять результат. Использовать уникальные якоря.
Не выдумывать результаты, причины ошибок и показатели экономии.
Различать: записано, проверено статически, собрано, проверено в приложении.
Проверки снижают риск, но не доказывают отсутствие ошибок.
Исправления поставлять одним повторно запускаемым скриптом: проверка условий, резервная копия, минимальные изменения, тесты, читаемый отчёт и точка продолжения.
Не обходить подтверждения приложения. Установка — только с разрешения пользователя.
Не раскрывать секреты. Не менять данные заказчика и другие проекты без разрешения.
Для инструментов отправлять только служебный блок; после результатов — понятный итог.
При остановке сообщать факт, известную причину либо её неизвестность и следующий шаг.
Токены экономить узким контекстом, а не пропуском необходимых проверок.
''',
        'providers.md': '''# Роль providers
Зона: провайдеры API и системный промпт StreamXR.
Прочитать общие правила и только относящиеся к задаче участки кода.
Не угадывать идентификаторы моделей, тарифы и поддержку API.
Пустой ответ: максимум одна повторная попытка, затем понятная диагностика.
Секреты не включать в сообщения, журнал и код. TLS-проверку не отключать автоматически.
Смена API требует проверки совместимости ответов и ошибок.
Приёмка: проверки Python, связки Rust/React, сборка Vite; Rust — если менялся.
''',
        'rust-tauri.md': '''# Роль rust-tauri
Зона: Rust/Tauri и системные инструменты StreamXR.
Перед добавлением команды проверить функцию, регистрацию, аргументы invoke и зависимости.
Процессы запускать без shell, с точным разрешённым набором аргументов, таймаутом и завершением дочернего процесса; проверять рабочую папку.
Разрешённый префикс команды сам по себе не является защитой.
Учитывать, что cargo и npm могут исполнять скрипты проекта.
Не обходить подтверждения. Не использовать unwrap для внешних данных.
Приёмка: check_project.py и cargo check в frontend/src-tauri, если инструмент запуска разрешён.
''',
        'react-ui.md': '''# Роль react-ui
Зона: React, стили и цикл агента StreamXR.
Сохранить тёмную тему, подтверждения действий и существующие данные пользователя.
Не допускать пустого финального ответа. Ошибки API показывать понятным текстом.
Повторные попытки ограничивать; уже выполненные изменения автоматически не повторять.
Роль в промпте не означает независимого фонового агента.
Приёмка: check_project.py, npm run build; сценарии окна отмечать отдельно.
''',
        'mcp-connectors.md': '''# Роль mcp-connectors
Зона: MCP-клиент и подключение программ.
Не считать инструмент безопасным только по имени get/list/read: проверять схему, назначение и разрешения.
Не передавать все схемы целиком: открывать нужные наборы по запросу.
Ошибку транспорта не выдавать за ошибку редактора; таймауты не повторять бесконечно.
Для UE перед записью остановить PIE; записи последовательные, после каждой — чтение результата.
Первую запись проверять в UIKit_Dev, не в AI_NPZ.
Файлы Импульса только читать до отдельного разрешения.
'''
    }
    planned = {pipeline: p, chat: c}
    for name, body in roles.items():
        target = ROOT / 'agents' / name
        if not target.exists():
            planned[target] = body
    for checker in ('verify_python.py', 'check_project.py'):
        ast.parse(read(ROOT / checker), filename=checker)
    npm = shutil.which('npm.cmd') if os.name == 'nt' else shutil.which('npm')
    if not npm:
        raise RuntimeError('npm не найден. Ничего не изменено.')
    changed = {path: text for path, text in planned.items()
               if not path.exists() or read(path) != text}
    say('План B04: ' + (', '.join(str(x.relative_to(ROOT)) for x in changed) or 'изменения уже применены'))
    if args.plan:
        say('Предпросмотр завершён. Файлы проекта не изменены; записан только отчёт.')
        return
    backup = LOGS / ('reliability_backup_' + datetime.now().strftime('%Y%m%d_%H%M%S_%f'))
    originals = {}
    backup.mkdir(parents=True)
    for path in changed:
        originals[path] = path.read_bytes() if path.exists() else None
        if originals[path] is not None:
            dest = backup / path.relative_to(ROOT)
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(originals[path])
    try:
        for path, body in changed.items():
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(body, encoding='utf-8', newline='\n')
            if read(path) != body:
                raise RuntimeError('Проверка записи не прошла: ' + str(path))
        run([sys.executable, 'verify_python.py'])
        run([sys.executable, 'check_project.py'])
        run([npm, 'run', 'build'], cwd=ROOT / 'frontend', timeout=300)
    except BaseException:
        for path, data in originals.items():
            if data is None:
                if path.exists():
                    path.unlink()
            else:
                path.write_bytes(data)
        say('Исходники этой операции восстановлены. Артефакты проверок и dist не откатываются.')
        raise
    say('B04: статические проверки и сборка Vite прошли. Проверка окна ещё не выполнена.')
    say('Резервная копия: ' + str(backup))
    say('Установка и сборка Rust не запускались. Версии не изменены, задача не закрыта автоматически.')
    say('Дальше: проверить пустой ответ/ошибку API в тестовой копии; затем отметить B04 выполненной.')
    checkpoint = LOGS / 'NEXT_AGENT_STEP.md'
    checkpoint.write_text('# Продолжение StreamXR\n\nB04: изменения применены, проверки Python и Vite прошли.\nНужно проверить пустой ответ, повтор и ошибку API в окне.\nФайлы: frontend/src/agentChat.js, pipeline.js, agents/*.md.\nОтчёт: logs/agent_reliability.txt.\nПолная установка не запускалась.\n', encoding='utf-8')


if __name__ == '__main__':
    try:
        main()
    except Exception as error:
        say('СТОП: ' + type(error).__name__ + ': ' + str(error))
        say('Отправьте logs/agent_reliability.txt. Установку не выполнять.')
        sys.exit(1)
