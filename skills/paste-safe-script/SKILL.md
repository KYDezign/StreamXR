# paste-safe-script
Когда применять: скрипт после копирования падает с IndentationError или SyntaxError на первой строке.
Шаги: передавать код одним блоком PowerShell here-string; писать файл через WriteAllText в UTF8 без BOM; запускать сразу.
Правило: не просить вставлять код через редактор.
