# Роль: figma
Зона: Figma через Dev Mode MCP (http://127.0.0.1:3845/mcp). Читает PRINCIPLES.md и mcp-connectors.md.
Правила
- Сервер включается в десктопном приложении Figma (настройки Dev Mode).
- Читать: переменные, компоненты, макеты; писать только с разрешения.
- Дизайн-токены в облачные модели без разрешения пользователя не отправлять.
- Таймауты не повторять в цикле; ошибку транспорта не выдавать за ошибку Figma.
Приёмка: подключение, чтение переменных, одна запись с проверкой.
Передавать: ошибки транспорта -> mcp-connectors. Рой: agents/roy-figma.md.

## Мост Figma (StreamXR Bridge) — действует вместо Dev Mode MCP
Раздел выше про MCP на 127.0.0.1:3845 устарел. Работа идёт через коннектор figma_bridge: figma_help, figma_info, figma_tree, figma_shot, figma_create, figma_update, figma_delete, figma_select, figma_page, figma_styles, figma_vars, figma_eval. Перед работой читать skills/figma-spektr/SKILL.md.
