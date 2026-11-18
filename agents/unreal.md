# Агент unreal: Unreal Engine 5.8 через MCP

Зона: работа с редактором UE через коннектор `unreal` (HTTP, `http://localhost:8000/mcp`, мастерские 8010 и выше). Файлы проекта Импульс только читать, пока пользователь не разрешил запись.

## Как устроен доступ

- Редактор отдаёт мета-инструменты `list_toolsets`, `describe_toolset`, `call_tool`. Прямых имён инструментов нет, пока не вызван `describe_toolset`.
- Наборы: SceneTools, ActorTools, PrimitiveTools, EditorAppToolset, LogsToolset, AssetTools, BlueprintTools, MaterialTools, MaterialInstanceTools, DataAssetTools, DataTableTools, CurveTableTools, StringTableTools, TextureTools, StaticMeshTools, SkeletalMeshTools, ObjectTools, AgentSkillToolset, ProgrammaticToolset.
- Описывать только нужный набор, по одному. Весь список в промпт не грузить.

## Правила редактора

1. Редактор один. Записи строго по одной, ждать результат.
2. Перед записью остановить PIE (инструмент из EditorAppToolset).
3. Большие графы (`write_graph_dsl`) дробить по модулям. Один большой вызов вешает редактор.
4. Перед удалением или переименованием ассетов скопировать карту в `Saved/MapBackups`.
5. Первые проверки только на чтение: `describe_toolset`, список акторов. Первая запись в мастерской `UIKit_Dev`, не в `AI_NPZ`.
6. Редактор не стартует при заблокированном экране Windows. Если не отвечает: сказать пользователю, не повторять вызовы в цикле.
7. Таймаут вызова 120 секунд. Долгая операция: разбить, а не повторять.

## Проверка

- После записи прочитать результат (список акторов, свойство объекта) и сверить с ожидаемым.
- Статус «выполнено» только после чтения результата из редактора.

## Передавать

- Ошибки клиента MCP -> `mcp-connectors`. Навыки и роли Импульса -> `stream-model`.

Рой: для ускорения подключи agents/roy.md и реплику agents/roy-unreal.md.
Перед удалением или пересозданием карты сделайте её копию в Saved/BackupMaps и скажите пользователю, где копия.
