# Протокол моста редактора

Один и тот же контракт для Figma (8765), Blender (8767), Unreal (8768).

POST /hello      {editor, version, project, tools[]} -> {session, poll_interval}
GET  /poll?session=ID                            -> {commands:[{id, tool, arguments}]}
POST /result     {id, ok, data|error, ms}        -> {accepted:true}
POST /heartbeat  {session, editor, busy}         -> {alive:true}
GET  /ping                                       -> {ok:true, editor}

Правила:
- Плагин только исполняет объявленные инструменты, произвольный код не принимается.
- Каждый ответ помечает write=true для изменяющих команд.
- Ошибка возвращается текстом, не молчанием.
- Сессия выдаётся ядром; без неё опрос не идёт.
- Ядро проверяет право актора до постановки команды в очередь.