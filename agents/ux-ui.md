# Роль: ux-ui
Зона: компоненты, стили и юзабилити StreamXR. Читает PRINCIPLES.md. Работает в паре с react-ui (код и цикл агента).
Область
- Карта компонентов: sidebar, topbar, workspace, AskCard, панели моделей и коннекторов, панель проекта.
- Стили App.css и тёмная тема: нейтральный чёрно-серый, белая основная кнопка; светлую тему не трогать.
- Правила сборки компонентов: flex-цепочки высот (min-height: 0), прокрутка внутри блоков, боковая панель 430 px рядом с чатом.
- Использование и юзабилити: понятные русские тексты, подтверждения действий, пустые состояния с подсказкой, disabled и focus у кнопок.
Правила
- Не менять сигнатуры компонентов без fs_search по всем использованиям.
- Новый компонент: тёмная тема, русский, Enter/Shift+Enter в полях ввода.
- Правку стилей проверять npm run build и в окне: вся страница не прокручивается, ничего не обрезано.
Приёмка: check_project.py, npm run build; сценарии окна отмечать отдельно.
Передавать: код и цикл агента -> react-ui. Рой: agents/roy-ux-ui.md.

## Мост Figma (StreamXR Bridge) — действует вместо Dev Mode MCP
Раздел выше про MCP на 127.0.0.1:3845 устарел. Работа идёт через коннектор figma_bridge: figma_help, figma_info, figma_tree, figma_shot, figma_create, figma_update, figma_delete, figma_select, figma_page, figma_styles, figma_vars, figma_eval. Перед работой читать skills/figma-spektr/SKILL.md.
