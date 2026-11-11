# StreamXR

Настольное приложение с ИИ для разработки продуктов, презентаций, отчётов и видео-промороликов.
Работает через MCP с Unreal Engine, Blender, Figma, Word, Excel и PowerPoint.

Стек: Tauri v2 (Rust) + React на Vite. Установщик: NSIS.

## Сборка

    cd D:\XR\StreamXR
    python check_project.py
    python auto_builder.py

`check_project.py` проверяет синтаксис, регистрацию Rust-команд, вызовы из React и версии.
`auto_builder.py` поднимает версию, спрашивает подтверждение и собирает установщик в `release/`.
Ключи ИИ-провайдеров хранятся в хранилище учётных данных Windows и в проект не попадают.

## Структура

    frontend/src/            интерфейс (React): чат, подключения, коннекторы, цикл агента
    frontend/src-tauri/src/  Rust: lib.rs (провайдеры, команды), mcp.rs (MCP-клиент), files.rs (доступ к файлам)
    streamxr/                Python-часть: журнал опыта, поиск по опыту, рантайм Ollama (пока не подключена к окну)
    tests/                   тесты Python-части
    docs/                    архитектура
    release/                 готовые установщики (не в git)
