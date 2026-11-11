"""Актуализация документации StreamXR без удаления кода и запуска установки."""
import ast
import datetime
import json
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
MARKER = "B08: актуализация инструкций"
NEXT = """## Что дальше (по порядку)
1. Актуальную задачу выбирать по backlog.json и python backlog.py resume. Старая точка закрытой задачи не является указанием к повторной разработке.
2. B08: отдельно проверить оставшиеся QML-файлы и ссылки на старую графическую оболочку. Без проверки ничего не удалять.
3. B06: проверить изменения и подготовить коммит; B09/B10: проверить доступность моделей у провайдеров.
4. B11: группы редакторов с собственными инструментами; затем безопасность и отбор инструментов MCP.
5. Навыки прежнего проекта изучать по мере задач. Blender и Figma проверять отдельно; PowerPoint подключать последним среди основных коннекторов.
6. Python-модули опыта и Ollama сохранять. Токены и монтаж отложены.

"""


def update_text(text):
    """Меняет только подтверждённые устаревшие инструкции."""
    lines = text.splitlines(keepends=True)
    changed = []
    for index, line in enumerate(lines):
        if line.startswith("- Открытый вопрос: Tauri + React"):
            lines[index] = "- Стек StreamXR: Tauri v2 + React. Возврат графической оболочки на PySide6 не планируется. Python-модули опыта и Ollama сохраняются; QML не удаляется без проверки ссылок.\n"
            changed.append("решение о стеке")
        elif line.startswith("Агенты (папка `ImpulseAgents"):
            lines[index] = "Роли StreamXR находятся в agents/*.md и подмешиваются в системный промпт по запросу через pipeline.js. Это инструкции модели, а не самостоятельные фоновые процессы. Подключение прежних навыков и интерфейс управления агентами — отдельные задачи.\n"
            changed.append("состояние ролей")
        elif line.startswith("## Процесс СТРИМ (обычный чат"):
            lines[index] = "## Процесс СТРИМ: чат с инструментами\n"
        elif line.startswith("## Файловый коннектор (встроен"):
            lines[index] = "## Файловый коннектор\n"
        elif line.startswith("Слабые модели (GigaChat)"):
            lines[index] = "При отказе модели от инструментов приложение использует напоминание. Подтверждено пользователем: сборка 0.1.4; проверки Python и связок Rust/React; сборка Vite после B04; B04 отмечена пользователем проверенной в окне. Доступность каждой модели и поведение отдельных MCP-серверов проверяются отдельно.\n"
            changed.append("статусы проверок")
    text = "".join(lines)
    start = text.find("## Что дальше (по порядку)\n")
    if start < 0:
        raise ValueError("Не найден раздел «Что дальше»")
    end = text.find("\n## ", start + 1)
    placeholder = text.find("{notes}", start)
    if placeholder >= 0 and (end < 0 or placeholder < end):
        end = placeholder
    if end < 0:
        raise ValueError("Не найдена граница раздела «Что дальше»")
    text = text[:start] + NEXT + text[end:].lstrip("\n")
    return text, changed


def note_tail(text):
    marker = "## Заметки сессии"
    return text.split(marker, 1)[1] if marker in text else None


def main():
    report = []
    originals = {}
    backup = None
    try:
        paths = [ROOT / "auto_builder.py", ROOT / "HANDOFF.md"]
        for path in paths:
            originals[path] = path.read_bytes()
        builder = originals[paths[0]].decode("utf-8-sig")
        handoff = originals[paths[1]].decode("utf-8-sig")
        tree = ast.parse(builder)
        assignments = [node for node in tree.body if isinstance(node, ast.Assign)
                       and any(isinstance(t, ast.Name) and t.id == "HANDOFF_TEMPLATE" for t in node.targets)]
        if len(assignments) != 1:
            raise ValueError("Ожидалось одно определение HANDOFF_TEMPLATE")
        node = assignments[0]
        if not isinstance(node.value, ast.Constant) or not isinstance(node.value.value, str):
            raise ValueError("HANDOFF_TEMPLATE должен быть строковым литералом")
        template, changes = update_text(node.value.value)
        # Проверяем подстановки до записи; фигурные скобки нельзя потерять.
        template.format(state="проверка", history="проверка", notes="проверка")
        source_lines = builder.splitlines(keepends=True)
        source_lines[node.lineno - 1:node.end_lineno] = ["HANDOFF_TEMPLATE = " + repr(template) + "\n"]
        new_builder = "".join(source_lines)
        compile(new_builder, str(paths[0]), "exec")
        new_handoff, _ = update_text(handoff)
        if note_tail(handoff) != note_tail(new_handoff):
            raise ValueError("Изменились заметки сессии — запись отменена")
        stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S_%f")
        backup = ROOT / "logs" / ("b08_backup_" + stamp)
        backup.mkdir(parents=True, exist_ok=False)
        for path, content in originals.items():
            (backup / path.name).write_bytes(content)
        paths[0].write_text(new_builder, encoding="utf-8", newline="\n")
        paths[1].write_text(new_handoff, encoding="utf-8", newline="\n")
        for filename in ("verify_python.py", "check_project.py"):
            if not (ROOT / filename).is_file():
                raise FileNotFoundError(filename)
            result = subprocess.run([sys.executable, str(ROOT / filename)], cwd=ROOT,
                                    capture_output=True, text=True, encoding="utf-8", errors="replace",
                                    timeout=180)
            output = result.stdout + result.stderr
            print(output)
            report.append(filename + "\n" + output)
            if result.returncode:
                raise RuntimeError(filename + ": код " + str(result.returncode))
        if paths[0].read_text(encoding="utf-8") != new_builder:
            raise RuntimeError("Проверка записанного сборщика не прошла")
        if paths[1].read_text(encoding="utf-8") != new_handoff:
            raise RuntimeError("Проверка записанного HANDOFF не прошла")
        report.append("УСПЕХ: " + MARKER + ". Заметки сохранены. Изменения: " + ", ".join(changes))
        print(report[-1])
        print("B08 не закрыта: аудит старых файлов ещё не завершён.")
        print("Cargo.toml, версии, QML, Python-модули и бэклог не изменены. Сборка и установка не запускались.")
        print("Резервная копия: " + str(backup))
        return 0
    except Exception as exc:
        if backup is not None:
            for path, content in originals.items():
                path.write_bytes(content)
        message = "ОСТАНОВКА: " + str(exc)
        report.append(message)
        print(message)
        print("При наличии изменений исходные файлы восстановлены. Сборку не запускайте до разбора отчёта.")
        return 1
    finally:
        logs = ROOT / "logs"
        logs.mkdir(parents=True, exist_ok=True)
        (logs / "b08_report.txt").write_text("\n\n".join(report) + "\n", encoding="utf-8")
        print("Отчёт: " + str(logs / "b08_report.txt"))


if __name__ == "__main__":
    sys.exit(main())
