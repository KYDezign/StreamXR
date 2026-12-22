# Точки восстановления StreamXR

Каждая успешная сборка помечена тегом `v0.X.Y` на коммите пайплайна.

## Список версий
`git tag --list "v0.*" --format="%(refname:short)  %(taggerdate:short)"`

## Вернуть исходники версии
`git switch -c restore/0.41.0 v0.41.0`

## Пересобрать и поставить
`powershell -NoProfile -ExecutionPolicy Bypass -File tools\sx_pipeline.ps1 -Build -Version 0.41.0`

Порядок внутри пайплайна: версия во всех манифестах, затем `core_knowledge.py build`
(сид включает номер версии), затем `verify_python.py`, `scripts/stream_release.py prepare`,
`npm run tauri -- build --no-bundle`, установка копированием.

## Полные бэкапы всех веток
`D:\XR\_git_backup_*.bundle` — восстановление: `git clone <bundle> restored`

## Что вне репозитория
Установленная копия, профиль `data/profile`, модели Ollama, знания проектов.
Восстановление кода их не затрагивает.