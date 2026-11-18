# СТРИМ UI Kit v1 — собственная дизайн-система

Дата: 27.10.2026. Рабочий файл Figma: https://www.figma.com/design/FN2wPv9WjLUFqI3IO7ZAy3. Требование: файл должен быть приватным, доступ только у нас. Настройку доступа проверяет владелец в окне Share.
Черновик в команде Stream XR (Vb3ULb0AEhlOMKbzdF8QQi) устарел, его можно удалить.
В рабочем файле Theme — одна коллекция с режимами Light/Dark, все страницы готовы: «Обложка и принципы» с примером доски в двух темах, «Основы», «Компоненты».
Система независима от СПЕКТР. Стиль — середина между СПЕКТР/Сбером и Apple:
- **От Apple:** иерархия раскладкой без рамок, крупные жирные заголовки, серые Apple-нейтрали, скругления по правилу концентричности, материал с размытием только для навигации, пружинная анимация.
- **От Сбера:** спокойные карточки, крупные скругления, залитые поля ввода и второстепенные кнопки.
- **От СПЕКТР:** плотность для рабочих экранов, строгие статусы (цвет получают только отклонения, ISA-101).

Основание выбора — [Философия_продукта_2026-10-27.md](Философия_продукта_2026-10-27.md).

## Токены (переменные Figma)

| Коллекция | Что внутри | Кол-во |
|---|---|---|
| Primitives | indigo 50–950, neutral 0–1000 (Apple-серые), green/amber/red/blue, alpha (scrim, material, fill) | 57 |
| Theme (Light / Dark) | смысловые роли `color/bg/*`, `text/*`, `icon/*`, `border/*`, `accent/*`, `danger/*`, `success/*`, `status/*`, `mentor` | 46 |
| Dimensions | space 2–64, radius 6/8/12/16/24/full, size control 32/40/48, icon 16/20/24, border 1 / focus 3 | 25 |
| Motion | spring standard (380, ζ=1) и expressive (260, ζ=0,8); длительности 120/200/320 как запасной вариант | 7 |

Ключевые значения:
- **Акцент.** Индиго `#4A4FE0` в светлой теме и `#5B63F0` в тёмной. Белый текст на них даёт контраст 6,5 и 4,75.
- **Светлая тема.** Подложка `#F2F2F7`, поверхность `#FFFFFF`, текст `#000`.
- **Тёмная тема.** Подложка `#000`, поверхность `#1C1C1E`.

Код: CSS-имена `--stream-*`, они уже прописаны в WEB code syntax каждой переменной.

**Ограничение тарифа Starter.** Тариф разрешает один режим на коллекцию. Поэтому светлая и тёмная темы — две параллельные коллекции с одинаковыми именами переменных. Компоненты привязаны к Light. На Professional коллекции сливаются в одну с режимами Light и Dark, и тема переключается одной кнопкой.

## Стили
- **Текст.** Inter и JetBrains Mono (для чисел и кода):
  - Display L/M — Bold 40/32;
  - Heading L/M/S — 24/20/16;
  - Body L/M — 16/14;
  - Label M/S, Caption 12 (минимум);
  - Numeric L — 28 моно;
  - Mono M — 13.
- **Эффекты.** Elevation 1/2/3 — мягкие широкие тени. Material/Bar — размытие фона 30.

## Компоненты (страница «Компоненты»)

| Компонент | Варианты | Свойства |
|---|---|---|
| Icon/* (12) | check, close, plus, search, chevron-down, info, warning, check-circle, error, loader, sparkle, inbox | сетка 24, линия 1.75 |
| Button | Primary/Secondary/Ghost/Danger × Default/Hover/Pressed/Focus/Disabled (20) | Label, Show icon, Icon (swap) |
| Input | Default/Hover/Focus/Error/Disabled | Label, Value, Helper, Show helper, Show icon |
| Checkbox | On/Off × Default/Hover/Focus/Disabled | Label |
| Toggle | On/Off × Default/Disabled | Label |
| Badge | Neutral/Info/Success/Warning/Danger | Label, Show icon |
| Alert | Info/Success/Warning/Danger | Title, Body, Show action, Dismissible |
| Toast | Neutral/Success/Danger | Message, Show action |
| Task Card | Waiting/Running/Done × Default/Hover | Title, Meta |
| Metric | Neutral/Up/Down | Label, Value, Delta |
| Screen State | Loading/Empty/Error | Title, Body, Show action |

Правила использования записаны в описании каждого компонента в Figma.

## Статус на 27.10.2026 (вечер)
Сделано:
- **Figma.**
  - страницы «Инфографика» (7 компонентов и сводная панель в двух темах) и «Логотип — варианты» (6 концепций);
  - 59 ролей темы.
- **Код СТРИМ (`main`, локально).**
  - токены и генератор: QML, CSS, Unreal Engine;
  - JetBrains Mono;
  - QML только на токенах, проверка встроена в сборку;
  - клавиатура (`Tap`), экраны состояний (`StateView`), переключатель темы;
  - словарь и голос — `kb/ux/stream-glossary-voice.md`.
- **Брендбук:** [СТРИМ_Брендбук.md](СТРИМ_Брендбук.md).

Ждёт решения заказчика: какой знак логотипа выбрать. Рекомендация — 01 «Поток» + 03 «Орбита С».

Дальше:
- перенести выбранный знак в приложение (`Logo.qml`, иконка `.ico`);
- компоненты инфографики в QML (`ProgressRing`, `Sparkline`, `StageTracker`);
- `StateView` на остальные экраны.
