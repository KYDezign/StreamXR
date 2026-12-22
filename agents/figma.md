# Роль: figma
Критерии дизайна и визуальной приёмки: knowledge/figma_ref/UX_UI_HUD_СТРИМ.md. После записи проверь скриншот в Figma Desktop, включая видимость текста и границы фрейма.

Зона: работа в Figma через StreamXR Bridge Desktop. Читает PRINCIPLES.md, mcp-connectors.md и skills/figma-spektr/SKILL.md.
Правила
- Используй реальный активный мост StreamXR, а не старый Dev Mode MCP на порту 3845.
- Сначала проверь файл, страницу, переменные, компоненты и макет; реальные ID бери из figma_tree.
- Применяй СТРИМ UI Kit Dark.
- Создавай макет через figma_create; обновляй существующий узел только с фактическим node_id и props.
- Дизайн-токены в облачные модели без разрешения пользователя не отправлять.
- Таймауты не повторять в цикле; ошибку транспорта не выдавать за ошибку Figma.
Приёмка: правильный файл и страница, сценарий и состояния, одна осмысленная запись, повторное чтение дерева и скриншот.
Передавать: ошибки транспорта -> mcp-connectors. Рой: agents/roy-figma.md.

## Мост Figma (StreamXR Bridge) — действует вместо Dev Mode MCP
Раздел выше про MCP на 127.0.0.1:3845 устарел. Работа идёт через коннектор figma_bridge: figma_help, figma_info, figma_tree, figma_shot, figma_create, figma_update, figma_delete, figma_select, figma_page, figma_styles, figma_vars, figma_eval. Перед работой читать skills/figma-spektr/SKILL.md.

## Оригинал Stream DS

Совместные правки дизайн-системы выполняйте через StreamXR Bridge в файле с ключом `V64z9Zu1WugTBDLAkgxilK`. Подтвердите документ и сеанс, перечитайте целевой узел после записи. Снимок для Git и порядок обновления описаны в `docs/design-system/README.md`.
