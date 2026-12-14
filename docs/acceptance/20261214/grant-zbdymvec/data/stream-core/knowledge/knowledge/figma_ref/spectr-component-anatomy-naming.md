# Спектр.UI-Component: анатомия компонента, варианты, состояния, именование

**Раздел:** ui · **Статус:** не проверено у нас · **Обновлено:** 2026-10-15

## Суть
Как устроены компоненты в файле: оси вариантов, состояния, размеры, привязка к переменным, правила имён. Источник — Figma Спектр.UI-Component (dzEo5Gt9Ohh7T6bwrH2oSr): гайды Button & Links (3782:185949), select (3782:188655), toggle (3782:187208), Calendar (страница 581:6983), Typography (3948:172791), переменные через `get_variable_defs`. Когда читать: строите/правите компонент UMG или описываете спецификацию для `ue-ui-builder`.

## Оси вариантов и состояния (из файла)
- **Button** (3782:185949): тип — Primary, Secondary, Tertiary, Ghost, Danger, Success; содержимое — Text, «+ Dropdown», «+ Optional split», Text & Icon, Complex, Icon; размер — L 40 px, M 32 px («Standart»), S 24 px; состояния — **Enabled, Disabled, Hover, Focus, Active**. **Links**: Primary; Inline / Icon & Text; размер D (default); состояния Enabled/Disabled.
- **Select** (3782:188655): Simple / Multiselect × Default / Error / Success; состояния Default, Enabled, Disabled, Hover, Focus, Active; отдельный вариант «Dropdown only».
- **Toggle** (3782:187208): позиция Right / Left / Double; состояния Enabled, Disabled, Active.
- **Calendar** (581:6983): свойство-пары `Type=Days|Days and hours|Months|Years|Settings, Period=on|off, Header=on|off, Footer=on|off`; состояния дня: enabled, hover, active, current, next-month, disabled, error, chosen, chosen-between, chosen-error, subscription; фоны `.bg-day / …` отдельно от содержимого (подписи «backgrounds» / «contents»).
- Общий набор состояний контролов: Enabled / Disabled / Hover / Focus / Active (+ Error / Success у полей). В гайдах каждая строка матрицы = состояние, столбец = содержимое/тип.

## Размеры и привязка (из файла)
- Размерная шкала контролов S/M/L = 24 / 32 / 40 px (в `guide / layout size`; M — «Standart»). Описание иконок в Figma содержит размер: «32 px» (в гайдах), «16 px» (иконки 16×16 на Cover).
- **Переменные цвета** (get_variable_defs): `Text / Accent` #FFFFFF, `Text / Main` #8C99B2, `Text / Contrast` #D7E2F2, `Text / Subscript` #606580, `Index / Plan` #0089FF, `Index / Fact` #FFFFFF, `Index / Blue1` #0F62FE, `Index / Error` #F7931E, `BG / Body` #1C1F2B (тёмная) / #FFFFFF, `BG / Dashboard&Forms` #12151E, `Border / Icon` #606580, `Border / Widget` #272A38, `Border / Forms` #4B5169, `Data / C6` #6FDC8C, `Data / C10` #FDD13A; эффект «01»: тень #0089FF66, радиус 16 (свечение выбранного). Категории палитры в гайде color: Grey, Background (BG), Index, Data Visualization, Border, Text, Exceptions, Gradient, Button, Chart Anatomy, Opacity.
- **Типографика** — переменные-стили (Tahoma): `H1 Bold – 17 px` (line-height 24), `H2 Bold – 15` (20), `H3 Bold – 13` (16), `Decor Bold/Regular – 29` (36), `Main Text – 13` (16), `Main Text2 – 15` (20), `H1 Regular – 17` (24), `Sub2 – 11` (16), `Subscription – 9` (12); подробнее [[spectr-typography-text-rules]].
- Отступы/радиусы в доступных гайдах как переменные не обнаружены (только размеры плашек и радиус 16 у «Guide tip»); не подтверждено.

## Именование (из файла)
- **Компонент**: человекочитаемое английское имя; на гайде — шапка «Primary Button» + тег `@name_component`. Русский подзаголовок гайда («Кнопки и ссылки», «Переключатель», «выбор») — для заказчика.
- **Свойства/варианты**: `Property=value` через запятую, Title Case значений (`Type=Days and hours`), булевы — `on|off`; состояния — слово с заглавной (Enabled, Hover).
- **Слои и пути**: иерархия через « / » (`guide template layout / toggle`, `.list item / with-check / choose`, `arrow / right`, `transport / tanker`, `Slider / _ / Enabled`); служебные/внутренние части — с **точкой** в начале (`.atom`, `.bg-day`, `.List`, `.calendar / separator`).
- **Иконки**: нижний регистр, разделители `-` или `_` или « / » (`arrow-top`, `calendar-day`, `oil_barrel`, `filter_funnel`), размер 16×16.
- **Переменные**: «Группа / Роль» (`Text / Main`), стили текста — «Роль – размер px».
- **Гайды**: `guide template layout / <Название>`; разделы — Atom / Component / Pattern.

## Как делаем у нас (не из файла)
- Для UMG состояния Hover/Active/Disabled — в `W.button(states=True)` ImpulseUIKit; Focus и Error у нас не оформлены (предложение — в [[spectr-vs-impulseuikit]]).
- Соответствие «варианты Figma ↔ параметры `ui_kit`»: Type/Size/State → аргументы функции; содержимое (Text/Icon/Complex) → слоты.

## Подводные камни
- Названия вариантов в файле — шаблонные; реальные наборы свойств компонентов (не гайдов) я не видел — компоненты лежат внутри символов гайдов, свойства читались по подписям.
- Значения переменных зависят от режима (Light/Dark): `get_variable_defs` по разным узлам даёт разные значения.

## Источники
- Figma Спектр.UI-Component (dzEo5Gt9Ohh7T6bwrH2oSr): 3782:185949, 3782:188655, 3782:187208, 581:6983, 3948:172791; переменные — get_variable_defs (3948:172791, 3782:185949).
- Связано: [[spectr-component-philosophy]], [[spectr-component-usage-rules]].

## История
- 2026-10-15: создана из чтения файла (только чтение).
