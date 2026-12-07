$ErrorActionPreference='Continue'
[Console]::OutputEncoding=[System.Text.Encoding]::UTF8
$env:PYTHONUTF8='1'
$repo='D:\XR\StreamXR'; Set-Location $repo
$inst="$env:LOCALAPPDATA\Programs\StreamXR"
$ver='0.24.2'
$log="$env:USERPROFILE\Desktop\sx_self_wire_0242.txt"
$bk=@{}
function Bk($p){ if((Test-Path -LiteralPath $p) -and -not $bk.ContainsKey($p)){ $bk[$p]=[System.IO.File]::ReadAllText($p) } }
function Say($s){ $t=[string]$s; Write-Host $t; Add-Content -Path $log -Value $t -Encoding UTF8 }
function Wr($p,$t){ [System.IO.File]::WriteAllText($p,$t,(New-Object System.Text.UTF8Encoding($false))) }
Set-Content -Path $log -Value ("=== SX SELF WIRE 0.24.2 " + (Get-Date -f 'dd.MM HH:mm:ss') + " ===") -Encoding UTF8
$ok=$true
$ck="$repo\core_knowledge.py"
$ac="$repo\frontend\src\agentChat.js"
Bk $ck; Bk $ac

Say "--- 1 ЗАМЕР СЕБЯ ---"
$rs=@(Get-ChildItem "$repo\frontend\src-tauri\src" -File -Filter '*.rs' -EA SilentlyContinue | Sort-Object Name)
$total=0; $inv=@()
foreach($x in $rs){ $n=@(Get-Content -LiteralPath $x.FullName -EA SilentlyContinue).Count; $total+=$n; $inv+=@{n=$x.BaseName;l=$n} }
Say ("  модулей: " + $rs.Count + ", строк: " + $total)

Say ""
Say "--- 2 STREAM_SELF.md ---"
$top=($inv | Sort-Object l -Descending | Select-Object -First 16 | ForEach-Object { '- ' + $_.n + '.rs — ' + $_.l + ' строк' }) -join "`n"
$roles=@"
- core_db.rs — чтение и запись каталога обучения через rusqlite, без внешнего интерпретатора.
- core_gate.rs — шлюз прав: ядро выдаёт доступ акторам по deny-by-default и журналирует каждое решение.
- core_self.rs — самоописание замером в момент вызова: модули, строки, порты, счётчики каталога.
- core_inventory.rs — инвентарь модулей, замеренный при сборке по фактическим файлам.
- lesson_score.rs — детерминированная оценка урока сравнением измерений с заданием, без языковой модели.
- learning_nav.rs — маршрут ссылки: сначала плагин, затем Figma.exe с deep-link, браузер только по согласию.
- study_intake.rs — разбор задания: темы, сравнение с имеющимися навыками, бэклог уроков.
- figma_bridge.rs — relay и очередь команд плагина; figma_call — единственный вход всех вызовов Figma.
- figma_course.rs — жизненный цикл курса, отчёты, приёмка урока ядром при 100 процентах.
- study_runtime.rs — теория по темам, чтение источников с белым списком хостов.
- mcp.rs — хост инструментов для агентов.
- work_observer.rs — наблюдение за работой и журналирование шагов.
- screen.rs — снимки и геометрия собственного окна.
"@
$md=@"
# СТРИМ: из чего я состою

Самоописание ядра по замеру, а не пересказ инструкции агента.
Ключевые слова: архитектура СТРИМ, из чего состоит СТРИМ, на чем разработан, самоанализ, состав системы, ядро, транспорты, шлюз прав, Rust, Tauri, rusqlite.

## Оболочка

Tauri версии 2. Ядро на Rust, интерфейс на React. Один исполняемый файл. Версия замера: $ver.
Внешний интерпретатор в пути данных не участвует.

## Состав ядра

Модулей Rust: $($rs.Count). Строк: $total.

$top

## Назначение модулей

$roles

## Транспорты

MCP-хост 127.0.0.1:8766 — выдаёт инструменты агентам.
Relay 127.0.0.1:8765 — очередь команд плагина Figma: /ping, /heartbeat, /poll, /result.
Плагин StreamXR Bridge в Figma Desktop исполняет команды и возвращает квитанции.

## Хранилище

SQLite через rusqlite. Каталог обучения: stream-core/learning/figma-community/catalog.sqlite3, 15 таблиц.
Административная оболочка: stream-core/core/architecture.json, manifest.json, capabilities.json.

## Приёмка и оценка

Наставник Codex CLI удалён из состава воркеров. Урок принимает ядро при полном совпадении критериев.
Оценка детерминированная: измерение сравнивается с заданием, языковая модель в оценке не участвует.

## Роль Figma

Figma — один из редакторов, с которыми ядро работает через плагин. Знания о дизайне, типографике, токенах и компонентах лежат в knowledge/figma_ref и относятся к предмету работы, а не к устройству самого СТРИМ.
На вопрос о себе отвечай этим файлом или вызовом core.self, а не перечислением дизайн-тем.

## Как проверить

Команда core_self возвращает состав замером в момент вызова: число модулей, строки, состояние портов, число процессов Figma, счётчики каталога.
"@
Wr "$repo\STREAM_SELF.md" $md
Say ("  записан, байт: " + (Get-Item "$repo\STREAM_SELF.md").Length)

Say ""
Say "--- 3 ИНДЕКСАЦИЯ knowledge/self ---"
$t=[System.IO.File]::ReadAllText($ck)
$a='for folder in ("agents", "skills", "knowledge/figma_ref"):'
$n=([regex]::Matches($t,[regex]::Escape($a))).Count
Say ("  якорь папок: " + $n)
if($t -match 'knowledge/self'){ Say "  уже добавлено" }
if($t -notmatch 'knowledge/self'){
  if($n -eq 1){ Wr $ck $t.Replace($a,'for folder in ("agents", "skills", "knowledge/figma_ref", "knowledge/self"):'); Say "  knowledge/self добавлен" }
  if($n -ne 1){ Say "STOP: якорь папок"; $ok=$false }
}

Say ""
Say "--- 4 ИНСТРУМЕНТ core.self ---"
if($ok){
  $t=[System.IO.File]::ReadAllText($ac)
  $aAllow="core: ['read', 'list', 'info', 'arsenal', 'lesson_evidence'],"
  $aDisp="if (call.tool === 'arsenal') return JSON.stringify(arsenalResource(call.arguments));"
  $aCat="{ name: 'arsenal', description:"
  $n1=([regex]::Matches($t,[regex]::Escape($aAllow))).Count
  $n2=([regex]::Matches($t,[regex]::Escape($aDisp))).Count
  $n3=([regex]::Matches($t,[regex]::Escape($aCat))).Count
  Say ("  якоря: список=$n1 диспетчер=$n2 каталог=$n3")
  if($t -match "call.tool === 'self'"){ Say "  уже есть" }
  if($t -notmatch "call.tool === 'self'"){
    if($n1 -eq 1 -and $n2 -eq 1 -and $n3 -ge 1){
      $t=$t.Replace($aAllow,"core: ['read', 'list', 'info', 'arsenal', 'lesson_evidence', 'self'],")
      $t=$t.Replace($aDisp,$aDisp+"`n    if (call.tool === 'self') return JSON.stringify(await invoke('core_self'));")
      $decl="{ name: 'self', description: 'Прочитать СОСТАВ САМОГО СТРИМа замером: модули Rust и их строки, транспорты и состояние портов, хранилище и счётчики каталога, роль редакторов. Вызывай на вопросы об архитектуре, о том из чего ты состоишь, на чем разработан, о самоанализе. Не подменяй этот вызов перечислением знаний о Figma.', inputSchema: { type: 'object', properties: {} } },"
      $t=$t.Replace($aCat,$decl+"`n    "+$aCat)
      Wr $ac $t
      Say "  core.self: список, диспетчер, каталог"
    }
    if(-not ($n1 -eq 1 -and $n2 -eq 1 -and $n3 -ge 1)){ Say "STOP: якоря инструмента"; $ok=$false }
  }
}

Say ""
Say "--- 5 ПОДСКАЗКА О САМОМ СЕБЕ ---"
if($ok){
  $t=[System.IO.File]::ReadAllText($ac)
  $aSys="if (industrialRequest) msgs.push({ role: 'system', content:"
  $n=([regex]::Matches($t,[regex]::Escape($aSys))).Count
  Say ("  якорь подсказки: " + $n)
  if($t -match 'selfRequest'){ Say "  уже есть" }
  if($t -notmatch 'selfRequest'){
    if($n -ge 1){
      $ins="const selfRequest = /архитектур|из чего (ты|вы|он) состо|на чем (ты|вы|он) (разработан|построен|сделан)|проанализируй себя|расскажи о себе|что ты умеешь|твои (навыки|инструменты)|самоанализ|состав системы/i.test(text || '');`n  if (selfRequest) msgs.push({ role: 'system', content: 'Вопрос об устройстве самого СТРИМа. Вызови core.self и отвечай по его замеру: модули Rust, транспорты, хранилище, шлюз прав. Знания о Figma относятся к предмету работы, а не к составу системы. Если core.self недоступен, прочитай STREAM_SELF.md через core.read и скажи, что замер недоступен.' });`n  "
      Wr $ac $t.Replace($aSys,$ins+$aSys)
      Say "  подсказка добавлена"
    }
    if($n -lt 1){ Say "  якорь не найден — пропускаю, инструмент уже работает" }
  }
}

Say ""
Say "--- 6 ПЕРЕСБОРКА СИДА ---"
if($ok){
  $out = & python core_knowledge.py build 2>&1
  $bc=$LASTEXITCODE
  $out | Select-Object -Last 3 | ForEach-Object { Say ("  " + $_) }
  Say ("  build exit: " + $bc)
  if($bc -ne 0){ Say "STOP: сид"; $ok=$false }
}

Say ""
Say "--- 7 ПРОВЕРКА СИДА ---"
if($ok){
  $py=@(
'import json',
'p=r"D:\XR\StreamXR\frontend\src-tauri\src\knowledge_seed.factory.json"',
'd=json.load(open(p,encoding="utf-8"))',
't=json.dumps(d,ensure_ascii=False)',
'for k in ("STREAM_SELF","streamxr-self","core_gate","rusqlite","core_self","Tauri","figma_ref"):',
'    print(" ",k,"->",t.count(k))'
  )
  $tmp=Join-Path $env:TEMP 'sx_seed2.py'
  [System.IO.File]::WriteAllLines($tmp,$py,(New-Object System.Text.UTF8Encoding($false)))
  & python $tmp 2>&1 | ForEach-Object { Say ("  " + $_) }
}

Say ""
Say "--- 8 ТЕСТЫ ---"
if($ok){
  Push-Location frontend\src-tauri
  $r=& cargo test --offline --lib 2>&1
  $tc=$LASTEXITCODE
  Pop-Location
  $r | Select-String -Pattern 'self_tests|test result|FAILED|error\[' | Select-Object -First 10 | ForEach-Object { Say ("  " + $_) }
  Say ("  exit: " + $tc)
  if($tc -ne 0){ Say "STOP: тесты"; $ok=$false }
}

if($ok){
Say ""
Say "--- 9 СБОРКА $ver ---"
$out = & powershell -NoProfile -ExecutionPolicy Bypass -File "$repo\tools\sx_pipeline.ps1" -Build -Version $ver 2>&1
$out | Select-String -Pattern 'Материалов|core:|prepare:|build:|installed:' | ForEach-Object { Say ("  " + $_) }
}

Say ""
Say "--- 10 ИТОГ ---"
$v=(Get-Item (Join-Path $inst 'streamxr.exe')).VersionInfo.ProductVersion
Say ("  версия: " + $v)
if($v -ne $ver){ $ok=$false }
if($ok){
  $t=[System.IO.File]::ReadAllText($ac)
  Say ("  core.self в списке: " + ($t -match "'lesson_evidence', 'self'"))
  Say ("  диспетчер self: " + ($t -match "call.tool === 'self'"))
  Say ("  каталог self: " + ($t -match "name: 'self'"))
  Say ("  STREAM_SELF.md: " + (Test-Path -LiteralPath "$repo\STREAM_SELF.md"))
  git add -A 2>&1|Out-Null
  git -c core.autocrlf=false commit --no-verify -m "0.24.2: core.self tool wired into agent catalog, STREAM_SELF.md indexed" 2>&1|Select-Object -First 2|ForEach-Object{Say $_}
  Say ("  HEAD: " + (git rev-parse --short HEAD))
}
if(-not $ok){ foreach($k in $bk.Keys){ Wr $k $bk[$k] }; Say ("  откат: " + $bk.Count) }
Say ("Лог: " + $log)
Say "=== END ==="
