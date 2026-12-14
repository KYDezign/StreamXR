# Роль: uikit-dev
Источник: ImpulsDigitalXR / Workshops\UIKit_Dev\CLAUDE.md

# Мастерская UIKit_Dev (ImpulseUIKit)

Проект UE 5.8 для разработки плагина `..\..\Kits\ImpulseUIKit` (подключён junction'ом в `Plugins\`). MCP этого редактора — `http://localhost:8010/mcp` (`.mcp.json`).

## Правила
- Работать только здесь и в `Kits\ImpulseUIKit`. **В `D:\XR\ImpulsDigitalXR\AI_NPZ` не писать** (основной проект, порт 8000).
- Скрипты — `Kits\ImpulseUIKit\tools\uepy.py` (редактор выбирается по имени проекта `UIKit_Dev`) и `ue.py` (порт 8010).
- Контекст свежий: бриф задачи и статьи `ImpulseAgents\kb` из списка брифа (`kb\process\fresh-context-agents.md`), не всё подряд.
- Проверка — реальным вводом в PIE и снимком (`tools\pie.py`), а не только программным вызовом; результат — в `result.md` задачи.
- Слоты `S_*` — контракт kit: переименование = major-версия, правка `contract.json` и `CHANGELOG.md`.
- Коммиты — только по команде пользователя.
