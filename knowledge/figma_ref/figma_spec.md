# Спецификация Figma «Спектр.UI Component (Inter)» (4tPn4LgFILQZneo4to9YhH) — снято get_design_context 2026-10-22

Палитра файла (НЕ spectr-color-* из spectr_full_colors.json!): Index/Plan 0089FF · Blue1 0F62FE · G9-G4 303549 · G8-G5 4B5169 · BG/Body 1C1F2B · BG/Dashboard&Forms 12151E ·
Border/Forms 4B5169 · Text/Main 8C99B2 · Text/Contrast D7E2F2 · Text/Subscript 606580 · Accent/white FFFFFF · Index/Critical FF1D25 · Index/Error(=warning) F7931E ·
Index/Green1 00A73D · .Red2 DA181E · .Green2 118F3F · Opacity-20 = цвет с α 0.2. Data/C1..C11: D4BBFF 9154DC 8090F0 78A9FF 45C5FA 6FDC8C 08BDBA 007D79 FF7D96 FDD13A 8C99B2.
Общее: радиус 2 px; hover = тень 0 4 4 rgba(0,0,0,.25) (+ у Primary фон 0F62FE); focus = внешняя рамка 1px 0089FF; disabled = opacity .5; шрифт Inter.

Button (Default 32): px16 py8, gap 8, иконка 16, текст 14/16 SemiBold. Размеры: L40, M32, S24. Типы: Primary(bg 0089FF, hover bg 0F62FE+border 0089FF, active bg 0089FF@.2+border 0089FF, disabled bg 303549 text D7E2F2 α.5,
focus: рамка 0089FF вокруг hover-вида с зазором 1C1F2B), Secondary(bg 303549 текст D7E2F2; hover bg 4B5169; active/focus по аналогии), Tertiary(прозрачная, border 4B5169, текст FFFFFF), Ghost, Danger(bg DA181E), Success(bg 118F3F).
Содержимое: Text / Text+Icon / Icon / Complex; «Выпадающий список» и «Доп. меню» (split).
Text Input: ширина 260, поле h24/32, bg 12151E border 4B5169 r2, текст 14/20 D7E2F2 padding 8; подпись сверху 12/16 8C99B2 (gap 8); подсказка 10/12 Medium 606580.
Состояния: Enabled · Hover(тень) · Focus и Active (border 0089FF) · Disabled(α.5); статусы: Error border+подсказка FF1D25 +иконка 16 справа, Warning F7931E, Success 00A73D.
Checkbox 16×16 r2: off bg 12151E border 4B5169; on bg 0089FF border 0F62FE + галочка 12 белая; Indeterminate; Focus: внешняя рамка 0089FF; Disabled; (hover нет). Radio 16 (on/off), подпись Left/Right.
Tabs Horizontal: высоты 60/40/32, padding 24, текст 14 SemiBold; Selected: белый + линия 2px 0089FF; Unselected: 8C99B2 + линия 2px 303549; Disabled; содержимое Text / Text+Icon / Text+Counter. Tab-Vertical 200×40.
Switcher (сегмент «Swch», 40/32/24/16): Selected bg 0089FF@.2 + border 0089FF, текст FFFFFF 14 SemiBold padding 12; Unselected текст 8C99B2; Disabled; содержимое Text/Text+Counter/Text+Icon/Text+DropD/Text+Icon+DD/Text+Count+DD.
Tag h20 px8 py2 r2 текст 12/16 Regular: Basic-grey bg 303549 текст D7E2F2; Index-* — сплошной цвет, текст FFFFFF; Tag-Info/Error/Warning/Success и Data-C1..C11 — цвет@.2 и текст цветом; содержимое Text/Icon/Text+Icon/Text+Cross.
Slider: трек 3px 4B5169, заливка 0089FF, ползунок 12px; 1 или 2 ползунка; состояния Enabled/Disabled/Focused/Active; с полем ввода (24/32).
Не сверено по узлам (палитра и правила системы применены): Toggle, Select/Dropdown, Number/Search/Date/Carousel, Breadcrumbs, Pagination, Accordion, Notification, Progress, Indicators, Tooltip, Uploading, Calendar, Pop-up, Table, Side menu, Header, Cards, Errors, charts.
