УСТАРЕЛО. Это описание старого продукта Spectr-XR, не текущей архитектуры СТРИМ.
Актуальный источник истины: docs/ARCHITECTURE.md и core/architecture.json.

# СПЕКТР XR: архитектура дизайн-системы в UE (Atomic Design, витрина, Карта, Иконки)

**Раздел:** ui · **Статус:** проект по чтению (Figma, веб, `Kits/ImpulseUIKit`); в UE не реализовано · **Обновлено:** 2026-10-22

## Суть
План сборки запускаемой витрины «СПЕКТР XR»: токены → атомы → компоненты → паттерны (+ шаблоны), отдельные группы «Иконки» и «Карта», витрина с интерактивным просмотром состояний в PIE. Полный документ: `D:\XR\ImpulseDigitalTwin\Docs\СПЕКТР_XR_архитектура.md`. Читать до любых работ над `ImpulseUIKit` v0.4+.

## Как делаем у нас (рецепт)
1. **Источники Figma** (актуальные): Спектр.UI Component `dzEo5Gt9Ohh7T6bwrH2oSr` (основной), Spectr.Web.Component `ZMQH26Oe5KQlUjiMYRM1Yd` (правила и доп. компоненты), Spectr.Pattern `Grm2nXviGY9eaX71D8mtxL`, Spectr.Map `AkkU0aIn1hcyJ05LsZuM2W`, Spectr.Icons `amugCeEwFK2drDF6rtlbES`. Старый `4tPn4LgFILQZneo4to9YhH` и старая библиотека иконок `JVppT29UFiRBODWYNWfRU` — не использовать.
2. **Иерархия берём из самого Figma:** страница Widgets = Grid / Pattern / Component / Atom; на страницах компонентов — атом (`toggle-atom`, `Accordion-item`) и собранный компонент. Соответствие: Atom = атом, Component = молекула, Pattern = организм/шаблон. Слой собирается только из нижних (линтер каталога).
3. **Свойства виджетов — по Properties Спектра:** `State` Default/Hover/Press/Disable/Focus; `Status` Accent/Neutral/Success/Alarm/Warning/Attention; `Appearance` Primary/Secondary/Tertiary; `Size` S/M/L; `val <Name>`, `show <Name>`, `isName`; `Type` для подвидов.
4. **Страница компонента в витрине:** Copy me (живой экземпляр) → Anatomy → Specification (матрица состояний) → Behavior (интерактив) → Theme → Best practice → «Где используется». Каталог — DataTable `DT_Catalog`, строки генерируются скриптом из Figma, а не руками.
5. **Интерактив в PIE:** настоящие hover/press/focus/disabled; принудительные состояния и Loading/Error кнопками панели свойств; стили — style-ассеты по аналогии с `CommonButtonStyle` (кисть+текст на состояние).
6. **Карта** (Spectr.Map): Point = символ 16 px + форма (Square — транзитные зоны, Pin — активы компании, Circle — общественные места, None — динамические) + иконка 24 px + подпись + Tooltip при hover; Cluster (Default/Hover/Press, счётчик); Label (Name/Icon; бейдж по сторонам; виден при hover, при удалении — всегда); Controls (зум/навигация, инфоблок, слои); линии/полигоны/маршруты (плановый, прогнозный, трек); динамические точки.
7. **Переиспользование `ImpulseUIKit` 0.3.4:** токены (`spectr_full_colors.json`), шрифты Inter, `spectr_ui.py`, `spectr_groups*.py` (данные о вариантах — в `DT_Catalog`), `pie.py`/`showcase_run.py`/golden-тесты. Иконки 47 шт. — временные, заменить после Spectr.Icons. Версия 0.4.0.
8. **План (≈12–16 сессий, один редактор):** 0 вход (ключ иконок, решение по Table) → 1 каталог+токены → 2 оболочка витрины → 3 атомы → 4 компоненты пачками по 8–10 → 5 иконки → 6 паттерны (Auth, Filter×4, Widget, Zoom control…) → 7 Карта → 8 приёмка 1.0.
9. **XR-ориентиры:** hover-подсветка на каждом интерактиве; цель ≥ 48 px при 1080p, для XR ≈ 60 pt (≈2,5°, ≈4,4 см на 1 м, visionOS WWDC25).

## Иконки Spectr.Icons (изучено)
- 798 иконок, все 16×16, 21 категория (Editor 131, Arrows 99, Settings 65, Production 57, Multimedia 51, Documents 50, Ice 42, Notifications 40, Shapes 37, Charts 33, Communication 31, Date 29, Logistics 27, Finance 21, Map 16, Data 16, Situation 13, Other 12, User 10, Power 9, Books 8) + New (`tree-map`); отдельно ≈250 флагов (16×12/24×18/32×24).
- Стиль: линия 1,3 px, square cap, round join, цвет-заглушка #9747FF; переменные `spectr-icon-size=16`, `spectr-icon-weight=1.3`. Нейминг kebab-case; варианты — отдельные иконки (`-fill`, `-line`, `-slash`, `-empty`); транспорт `…-side-view`. Опечатки в исходных именах (`forvard-step`, `subskrit-up`, `shareing`) — таблица алиасов.
- Доменные для ИМПУЛЬС: Production (`factory`, `oil-tank`, `tank`, `pump`, `pipe-valve`, `pipeline-v1/v2`, `lng-storage`), Logistics (`ship-side-view`, `tankcar-oil-side-view`, `truck-gasoline-side-view`, `train-cargo`), Map (`compass`, `map-pin`, `globe`, `location-dot`), Situation/Ice (`iceberg`, `ice-*`).
- Экспорт в UE: источник — страница `Export to developers` (796 кадров 16×16; публикуемая единица — `.svg`; `get_design_context` на кадр отдаёт SVG) → PNG 64×64 белые (покраска токеном в UMG) → атласы 1024×1024 (256 иконок на лист) + `DT_Icons` + `M_IconAtlas`. Ice/Flags — по требованию. Подробно — в документе, §2.5.

## Подводные камни
- Новый UI Component не содержит Table и графиков (в старом были) → вынесены в «Визуализацию данных»; Table брать из Web.Component, графики — после появления файла.
- Spectr.Map ещё подписан Prizm.Map; ⛔-страницы (Проектирование, Припы, Погода, Карта течений) не готовы — не переносить.
- Figma `get_metadata` на больших страницах (Registration, Filter) обрывается по размеру — использовать `get_screenshot` и узкие `nodeId`. `get_variable_defs` требует выделенного слоя в десктопном Figma.
- Meta Horizon / MRTK не проверены (поиск пуст) — для VR-режима перепроверить.
- Ограничения нагрузки (ОЗУ ~80 %): один редактор, DSL-блоки ≤ 30 вызовов, сохранять после каждой группы.

## Источники
- Figma: перечисленные в п. 1 файлы (страницы Toggle `3426:67069`, Widgets `3632:2683`, Accordion `5452:408936`, Properties `12379:142769`, Zoom control `5391:414098`, Spectr.Map Point/Cluster/Controls/Lable `1:870/871/873/874`, `📐 ico map` `1907:6251`).
- Веб: bradfrost.com (Atomic Design); primer.style/guides/contribute/documentation; обзоры ones.com, uxpin.com; Apple WWDC25 сессия 303; unreal-garden.com (Common UI).
- Опыт проекта: 2026-10-22, `Kits/ImpulseUIKit` (CHANGELOG 0.3.4, contract.json), `Workshops/UIKit_Dev/CLAUDE.md`; [[spectr-vs-impulseuikit]], [[spectr-component-anatomy-naming]].

## История
- 2026-10-22: создана (исследование + проект); добавлен разбор Spectr.Icons. Не изучено: детали Polygon/Line/Marine и тексты Behavior паттернов Pattern.
