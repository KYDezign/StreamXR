# Сопоставление: принципы Спектр.UI-Component и ImpulseUIKit

**Раздел:** ui · **Статус:** сравнение по чтению (Figma + `Kits/ImpulseUIKit`, только чтение); предложения НЕ применены · **Обновлено:** 2026-10-15

## Суть
Как принципы Figma Спектр.UI-Component (dzEo5Gt9Ohh7T6bwrH2oSr; [[spectr-component-philosophy]], [[spectr-component-anatomy-naming]], [[spectr-component-usage-rules]], [[spectr-typography-text-rules]]) соотносятся с нашим kit: `D:/XR/ImpulsDigitalXR/Kits/ImpulseUIKit` (`tools/ui_kit.py`, `tools/ui_tokens.py`, `contract.json` v0.2.0, `CHANGELOG.md`, `kb/ue/workshops-ui-kit.md`). Токены, Kits и AI_NPZ **не менялись**. Когда читать: до любого изменения токенов/kit.

## Таблица соответствия
| Принцип Спектр (из файла) | Как у нас | Расхождение | Предложение на утверждение |
|---|---|---|---|
| Три уровня Atom / Component / Pattern | Атомы (icon, label, value, chip, glass, divider), молекулы (kpi_cell, dock_item, mode_switch), организмы (top_bar, kpi_strip, dock, compass) — `ui_kit.Kit`; в `contract.json` поле `level` | У нас четыре ступени, а «Pattern» ≈ организм; в Спектре «Component» объединяет наши молекулы и часть атомов | Принять соответствие: Atom=атом, Component=молекула, Pattern=организм; зафиксировать в `kb/ue/workshops-ui-kit.md` |
| Гайд на каждый компонент по шаблону (Важно / Инструкция / Комментарий, Pattern, Component, матрица) | Gallery (`WBP_Gallery`, `L_Gallery`) — витрина с состояниями; описания в `kb/ui/*` | Нет шаблона гайда и блоков «Важно/Инструкция/Комментарий»; нет do/don't | Завести шаблон `kb/ui/_component_guide.md` по структуре Спектр; Gallery — ссылка на статью |
| Состояния Enabled · Disabled · Hover · Focus · Active (+ Error/Success у полей) | `umg.W.button(states=True)` — hover/pressed; нет Focus, Error, Success | Нет Focus и ошибок/успеха; Active ≈ pressed | Добавить Focus и Disabled в kit; Error/Success — для будущих полей ввода |
| Оси: Type (Primary…Success) × Size (24/32/40) × содержимое | `chip(status: norm/good/warn/bad/info)`, `icon(name,size,color)`, свободные размеры | Нет шкалы S/M/L; тип кнопки не кодифицирован; статус у нас = цвет по ISA-101 | Принять шкалу 24/32/40 px для контролов; Type кнопки — Primary (Принять) / Secondary / Danger (Отклонить критично) |
| Внутренние части с точкой в имени (`.bg-day`) | Нет соглашения; общий `WBP_Base`, `W`-хелперы | Приватные части не отличаются | Префикс `_` или `.` для внутренних виджетов (напр. `WBP__Seg`), не публиковать в Gallery |
| Именование: Title Case, `Property=value`, пути « / » | Python-функции snake_case (`kpi_cell`), ассеты `WBP_*`, слоты `S_<pre>KV<n>` | Разные языки имён; в Figma-макетах СТРИМ — Спектр | Таблица соответствия «имя Figma → функция kit → WBP»; в `contract.json` добавить поле `figma` |
| Переменные цвета/типографики; режимы Light/Dark | `ui_tokens.py`: `C` (светлое стекло), `UI` (тёмное), `TYPE`, `SPACE`, `STATUS` | См. отдельные строки ниже; в UE нет режимов — две таблицы | Единый источник токенов + экспорт Figma → `ui_tokens` (скрипт) |
| Палитра: Text/Main 8C99B2, Contrast D7E2F2, Subscript 606580, Accent/Plan 0089FF, Error F7931E, BG/Body 1C1F2B, BG/Dashboard 12151E | `UI`: ink F2F5F8, sub 93A0AD, faint 6B7785, accent 45A6FA, ok 3FBF6F, warn F2A533, bad EF4D4D, bg 0B1118 | **Значения разные** (акцент 0089FF vs 45A6FA; фон 12151E/1C1F2B vs 0B1118; предупреждение F7931E vs F2A533); имена разные (`Index / Plan` vs `accent`) | Решение заказчика: какая палитра канон; таблица `UI.* ↔ Спектр`; не менять до утверждения |
| Типографика: Tahoma, 9/11/13/15/17/29 px, H1–H3, Main, Sub | Inter (R/L/S/B), `TYPE`: 10/11/13/18/26 pt | **Гарнитура и шкала различаются**; в Спектре гайды набраны Inter, компоненты — Tahoma | Вопрос заказчику: Inter (бренд СПЕКТР CLAUDE.md §6) или Tahoma; привести шкалу к 9/11/13/15/17/29 px→pt |
| Правила символов (₽, −, –, «», неразрывные пробелы) | Нет явных правил для чисел | Риск расхождений в КПЭ | Внести в `kb/ui/umg-widget-patterns.md` как правила форматирования |
| Кнопка не для навигации; название с заглавной | Кнопки рекомендаций ИИ; переход — крошки/док | Совпадает по смыслу | Закрепить правило в `kb/ui/levels-navigation.md` |
| Боковое меню: пункт со стрелкой не ссылка; сводная страница первой | `dock`, `SetLevel`, разделы дока | Правила не описаны | Добавить правило в `kb/ui/levels-navigation.md` (сводный пункт первым) |
| Размеры S/M/L: M 32 «Standart» | Сегмент `MODE_SEG_H` 64, пилюля 44, ячейка дока 104 | У нас крупнее (видеостена) | Оставить большие размеры как «XL для видеостены», описать в kit |
| Версионирование/устаревание — в файле **не найдено** | semver в `.uplugin`, `CHANGELOG.md`, `contract.json`, golden-снимки, правило major/minor/patch | У нас строже | Оставить как есть; добавить статус `deprecated` в `contract.json` (идея) |
| Слоты/API компонента — не видны в файле | Имена `S_*` — контракт с графами | В Figma аналога нет | Оставить; в гайде компонента вести список слотов |
| Две темы Light/Dark | Светлое стекло — только плашки объектов; тёмное — основная тема (`UI`) | В UE режим темы не переключается | Не вводить переключатель до возвращения общего слоя токенов (`CLAUDE.md` §6) |
| Иконки 16×16, имена kebab/snake, ~55 в библиотеке | Иконки СПЕКТР импортированы (37) в `Content/Icons`, 12 в `contract.json` | Неполное покрытие; размеры иконок в kit — 20 px по умолчанию | Сверить список с Cover (27:15), недостающие импортировать |

## Расхождения, требующие решения заказчика (приоритет)
1. Палитра: Спектр.UI-Component (0089FF/12151E/…) против `ui_tokens.UI`.
2. Гарнитура: Tahoma против Inter; шкала размеров.
3. Набор состояний kit: добавить Focus/Disabled/Error.
4. Соглашение об именах и таблица соответствия Figma ↔ kit.

## Подводные камни
- Файл Спектр.UI-Component может быть устаревшей/параллельной системой (старый «Prizm»-ряд); не подтверждено. Не переписывать токены kit по нему без решения заказчика.
- Сравнение палитр сделано по чтению hex из `get_variable_defs`; контрасты — в [[ux-spectr-visual-foundation]].
- 2026-10-15: Спектр.UI-Component: палитра (акцент 0089FF, фоны 12151E/1C1F2B) и гарнитура Tahoma расходятся с ui_tokens (45A6FA, 0B1118, Inter) — нужно решение заказчика, токены не менять. (ui-architect; Figma Спектр.UI-Component, get_variable_defs)

## Источники
- Figma Спектр.UI-Component (dzEo5Gt9Ohh7T6bwrH2oSr); `Kits/ImpulseUIKit/contract.json`, `tools/ui_kit.py`, `tools/ui_tokens.py`, `CHANGELOG.md`; `kb/ue/workshops-ui-kit.md`.

## История
- 2026-10-15: создана при чтении Спектр.UI-Component; изменений в kit нет.
