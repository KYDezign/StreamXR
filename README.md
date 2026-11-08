# StreamXR

ИИ-приложение для разработки продуктов, презентаций, отчётов и видео-промороликов
через MCP в Unreal Engine, Blender, Figma, Word, Excel и PowerPoint.
Стек: Python + PySide6/QML (как STREAM). Установщик: PyInstaller + Inno Setup.

## Быстрый старт

    python -m venv .venv
    .venv\Scripts\pip install -r requirements-dev.txt
    run_dev.bat

При первом запуске нажмите «Ключ API» и вставьте ключ авторизации GigaChat из
личного кабинета Сбера (scope GIGACHAT_API_PERS). Ключ хранится в диспетчере
учётных данных Windows, не в файлах проекта.

## Сборка установщика

    .venv\Scripts\python release\build.py

Нужен Inno Setup 6 (ISCC.exe). Результат: `release\out\StreamXR-Setup-<версия>.exe`,
ставится в Program Files на диске C.

## Структура

    streamxr/            код приложения
      providers/         ИИ-провайдеры (GigaChat; дальше другие)
      memory/            журнал опыта: основа для обучения локальной модели
      connectors/        MCP-клиенты Blender / Unreal / Figma / PowerPoint (заготовки)
    qml/Main.qml         интерфейс
    release/             build.py и installer.iss
    legacy/              справочная копия кода STREAM (не в git, не в сборке)
    docs/ARCHITECTURE.md план и соответствие legacy -> новый код
