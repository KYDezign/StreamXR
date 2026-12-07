# StreamXR — карта пайплайна

Сгенерировано: 04.12.2026 15:46

## Источники истины (репо)
- Репозиторий: `D:\XR\StreamXR`, ветка `streamxr/design-system-20261203`
- Плагин Figma: `figma-bridge/{code.js,ui.html,manifest.json}` + реестр `versions.json`
- Комплект курса: собирается в `frontend/src-tauri/target/figma-course/`, манифест `course-files.json`
- Ядро знаний: `core_knowledge.py build` -> `frontend/src-tauri/src/knowledge_seed.factory.json`

## Установка (артефакты, не править руками)
- `C:\Users\Карпович Ян\AppData\Local\Programs\StreamXR`
- Профиль: `data\profile\stream-core\{agents.json,skills.json,knowledge\,skills\,projects\}`
- Runtime курса: `data\profile\runtime\figma-course\<SHA256>\`

## Контракты (нарушение = отказ сборки/запуска)
- `BRIDGE_RELEASE` в code.js == `UI_RELEASE` в ui.html; версия строго новее всех в versions.json
- После правки плагина: `python scripts/stream_release.py register-bridge`
- `STREAMXR_BRIDGE_VERSION` и `STREAMXR_COURSE_SHA256` вшиваются при компиляции (stream_release.py native)
- Манифест курса в установке обязан совпадать по SHA-256 с вшитым, иначе курс не стартует

## Порядок сборки (обязательный)
1. Синхронизировать версию: tauri.conf.json, Cargo.toml, package.json, package-lock.json (2 поля), VERSION
2. `cargo update -p streamxr --offline` (Cargo.lock)
3. `python core_knowledge.py build` — ПОСЛЕ версии, сид включает её
4. `python core_knowledge.py verify`
5. `python verify_python.py`
6. `python scripts/stream_release.py prepare`
7. `npm run tauri -- build --no-bundle` (NSIS не собирается)
8. Установка копией exe + ресурсы; для КАТАЛОГОВ копировать содержимое (`-Path src\*`), не сам каталог

## Порты
- 8765 — relay моста Figma (плагин общается только с ним)
- 8766 — MCP `streamxr 2.0.0`, 14 инструментов sx_*

## Текущие версии
- Приложение установлено: 0.19.5
- VERSION репо: 0.19.5
- Мост: 0.11.8

##_known issues
- Наблюдения разбора живут в figma.clientStorage (данные Figma Desktop), не в ядре
- Шаблон ссылки в studySelection принимает только community/file/<digits>, не design/<key>
- Кнопка обучения стартует включённой; нет поля ввода источника
- NSIS: Plugin not found, установщик не собирается

## Архитектура знаний (обязательно для всех ИИ)

**Редакторный плагин = инструмент. Ядро StreamXR = единственное хранилище знаний.**

- Реестр редакторов: `stream-core/editors/registry.json`
- Знания редактора: `stream-core/editors/<editor>/observations.json`
- Плагин НЕ является источником истины. Его локальное хранилище — только кэш.
- Приём состояния из ядра: `figma_study_notes` с аргументом `records` (мост >= 0.11.8).
- Новый редактор добавляется записью в registry.json + своим плагином-инструментом; схема хранения та же.

## Обслуживание
- `tools/sx_pipeline.ps1` — зеркалирование знаний + ротация снимков
- `tools/sx_pipeline.ps1 -Build -Version 0.19.6` — полный цикл сборки и установки
- Ротация: держать 3 свежих `exports/before-update-*.json`, остальные в архив

## Архитектура знаний (обязательно для всех ИИ)

**Редакторный плагин = инструмент. Ядро StreamXR = единственное хранилище знаний.**

- Реестр редакторов: `stream-core/editors/registry.json`
- Знания редактора: `stream-core/editors/<editor>/observations.json`
- Плагин НЕ является источником истины. Его локальное хранилище — только кэш.
- Приём состояния из ядра: `figma_study_notes` с аргументом `records` (мост >= 0.11.8).
- Новый редактор добавляется записью в registry.json + своим плагином-инструментом; схема хранения та же.

## Обслуживание
- `tools/sx_pipeline.ps1` — зеркалирование знаний + ротация снимков
- `tools/sx_pipeline.ps1 -Build -Version 0.19.6` — полный цикл сборки и установки
- Ротация: держать 3 свежих `exports/before-update-*.json`, остальные в архив

## Архитектура знаний (обязательно для всех ИИ)

**Редакторный плагин = инструмент. Ядро StreamXR = единственное хранилище знаний.**

- Реестр редакторов: `stream-core/editors/registry.json`
- Знания редактора: `stream-core/editors/<editor>/observations.json`
- Плагин НЕ является источником истины. Его локальное хранилище — только кэш.
- Приём состояния из ядра: `figma_study_notes` с аргументом `records` (мост >= 0.11.8).
- Новый редактор добавляется записью в registry.json + своим плагином-инструментом; схема хранения та же.

## Обслуживание
- `tools/sx_pipeline.ps1` — зеркалирование знаний + ротация снимков
- `tools/sx_pipeline.ps1 -Build -Version 0.19.6` — полный цикл сборки и установки
- Ротация: держать 3 свежих `exports/before-update-*.json`, остальные в архив

## Архитектура знаний (обязательно для всех ИИ)

**Редакторный плагин = инструмент. Ядро StreamXR = единственное хранилище знаний.**

- Реестр редакторов: `stream-core/editors/registry.json`
- Знания редактора: `stream-core/editors/<editor>/observations.json`
- Плагин НЕ является источником истины. Его локальное хранилище — только кэш.
- Приём состояния из ядра: `figma_study_notes` с аргументом `records` (мост >= 0.11.8).
- Новый редактор добавляется записью в registry.json + своим плагином-инструментом; схема хранения та же.

## Обслуживание
- `tools/sx_pipeline.ps1` — зеркалирование знаний + ротация снимков
- `tools/sx_pipeline.ps1 -Build -Version 0.19.6` — полный цикл сборки и установки
- Ротация: держать 3 свежих `exports/before-update-*.json`, остальные в архив

## Архитектура знаний (обязательно для всех ИИ)

**Редакторный плагин = инструмент. Ядро StreamXR = единственное хранилище знаний.**

- Реестр редакторов: `stream-core/editors/registry.json`
- Знания редактора: `stream-core/editors/<editor>/observations.json`
- Плагин НЕ является источником истины. Его локальное хранилище — только кэш.
- Приём состояния из ядра: `figma_study_notes` с аргументом `records` (мост >= 0.11.8).
- Новый редактор добавляется записью в registry.json + своим плагином-инструментом; схема хранения та же.

## Обслуживание
- `tools/sx_pipeline.ps1` — зеркалирование знаний + ротация снимков
- `tools/sx_pipeline.ps1 -Build -Version 0.19.6` — полный цикл сборки и установки
- Ротация: держать 3 свежих `exports/before-update-*.json`, остальные в архив

## Архитектура знаний (обязательно для всех ИИ)

**Редакторный плагин = инструмент. Ядро StreamXR = единственное хранилище знаний.**

- Реестр редакторов: `stream-core/editors/registry.json`
- Знания редактора: `stream-core/editors/<editor>/observations.json`
- Плагин НЕ является источником истины. Его локальное хранилище — только кэш.
- Приём состояния из ядра: `figma_study_notes` с аргументом `records` (мост >= 0.11.8).
- Новый редактор добавляется записью в registry.json + своим плагином-инструментом; схема хранения та же.

## Обслуживание
- `tools/sx_pipeline.ps1` — зеркалирование знаний + ротация снимков
- `tools/sx_pipeline.ps1 -Build -Version 0.19.6` — полный цикл сборки и установки
- Ротация: держать 3 свежих `exports/before-update-*.json`, остальные в архив

## Архитектура знаний (обязательно для всех ИИ)

**Редакторный плагин = инструмент. Ядро StreamXR = единственное хранилище знаний.**

- Реестр редакторов: `stream-core/editors/registry.json`
- Знания редактора: `stream-core/editors/<editor>/observations.json`
- Плагин НЕ является источником истины. Его локальное хранилище — только кэш.
- Приём состояния из ядра: `figma_study_notes` с аргументом `records` (мост >= 0.11.8).
- Новый редактор добавляется записью в registry.json + своим плагином-инструментом; схема хранения та же.

## Обслуживание
- `tools/sx_pipeline.ps1` — зеркалирование знаний + ротация снимков
- `tools/sx_pipeline.ps1 -Build -Version 0.19.6` — полный цикл сборки и установки
- Ротация: держать 3 свежих `exports/before-update-*.json`, остальные в архив

## Архитектура знаний (обязательно для всех ИИ)

**Редакторный плагин = инструмент. Ядро StreamXR = единственное хранилище знаний.**

- Реестр редакторов: `stream-core/editors/registry.json`
- Знания редактора: `stream-core/editors/<editor>/observations.json`
- Плагин НЕ является источником истины. Его локальное хранилище — только кэш.
- Приём состояния из ядра: `figma_study_notes` с аргументом `records` (мост >= 0.11.8).
- Новый редактор добавляется записью в registry.json + своим плагином-инструментом; схема хранения та же.

## Обслуживание
- `tools/sx_pipeline.ps1` — зеркалирование знаний + ротация снимков
- `tools/sx_pipeline.ps1 -Build -Version 0.19.6` — полный цикл сборки и установки
- Ротация: держать 3 свежих `exports/before-update-*.json`, остальные в архив

## Архитектура знаний (обязательно для всех ИИ)

**Редакторный плагин = инструмент. Ядро StreamXR = единственное хранилище знаний.**

- Реестр редакторов: `stream-core/editors/registry.json`
- Знания редактора: `stream-core/editors/<editor>/observations.json`
- Плагин НЕ является источником истины. Его локальное хранилище — только кэш.
- Приём состояния из ядра: `figma_study_notes` с аргументом `records` (мост >= 0.11.8).
- Новый редактор добавляется записью в registry.json + своим плагином-инструментом; схема хранения та же.

## Обслуживание
- `tools/sx_pipeline.ps1` — зеркалирование знаний + ротация снимков
- `tools/sx_pipeline.ps1 -Build -Version 0.19.6` — полный цикл сборки и установки
- Ротация: держать 3 свежих `exports/before-update-*.json`, остальные в архив

## Архитектура знаний (обязательно для всех ИИ)

**Редакторный плагин = инструмент. Ядро StreamXR = единственное хранилище знаний.**

- Реестр редакторов: `stream-core/editors/registry.json`
- Знания редактора: `stream-core/editors/<editor>/observations.json`
- Плагин НЕ является источником истины. Его локальное хранилище — только кэш.
- Приём состояния из ядра: `figma_study_notes` с аргументом `records` (мост >= 0.11.8).
- Новый редактор добавляется записью в registry.json + своим плагином-инструментом; схема хранения та же.

## Обслуживание
- `tools/sx_pipeline.ps1` — зеркалирование знаний + ротация снимков
- `tools/sx_pipeline.ps1 -Build -Version 0.19.6` — полный цикл сборки и установки
- Ротация: держать 3 свежих `exports/before-update-*.json`, остальные в архив

## Архитектура знаний (обязательно для всех ИИ)

**Редакторный плагин = инструмент. Ядро StreamXR = единственное хранилище знаний.**

- Реестр редакторов: `stream-core/editors/registry.json`
- Знания редактора: `stream-core/editors/<editor>/observations.json`
- Плагин НЕ является источником истины. Его локальное хранилище — только кэш.
- Приём состояния из ядра: `figma_study_notes` с аргументом `records` (мост >= 0.11.8).
- Новый редактор добавляется записью в registry.json + своим плагином-инструментом; схема хранения та же.

## Обслуживание
- `tools/sx_pipeline.ps1` — зеркалирование знаний + ротация снимков
- `tools/sx_pipeline.ps1 -Build -Version 0.19.6` — полный цикл сборки и установки
- Ротация: держать 3 свежих `exports/before-update-*.json`, остальные в архив
