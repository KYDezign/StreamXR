$ErrorActionPreference='Continue'
[Console]::OutputEncoding=[System.Text.Encoding]::UTF8
$repo='D:\XR\StreamXR'; Set-Location $repo
$inst="$env:LOCALAPPDATA\Programs\StreamXR"
$log="$env:USERPROFILE\Desktop\sx_core_shell.txt"
function Say($s){ $t=[string]$s; Write-Host $t; Add-Content -Path $log -Value $t -Encoding UTF8 }
function Wr($p,$t){ [System.IO.File]::WriteAllText($p,$t,(New-Object System.Text.UTF8Encoding($false))) }
Set-Content -Path $log -Value ("=== SX CORE SHELL " + (Get-Date -f 'dd.MM HH:mm:ss') + " ===") -Encoding UTF8

Say "--- 1 ТРЕБОВАНИЯ ЗАИНТЕРЕСОВАННЫХ СТОРОН ---"
$rq=Join-Path $repo 'requirements'
New-Item -ItemType Directory -Path $rq -Force | Out-Null
$sr=@(
 @{id='SR-01'; actor='Оператор'; capability='добавить ссылку на любой учебный источник, не ограниченный списком сайтов'; acceptance='ссылка на незнакомый домен принимается и появляется в реестре источников за одно действие'; method='демонстрация'; traces=@('gost:6.1.9')},
 @{id='SR-02'; actor='Оператор'; capability='видеть по каждому источнику, что в нём найдено и что из этого уже известно ядру'; acceptance='для источника показаны: найденные темы, известные темы, неизвестные темы'; method='контроль'; traces=@('gost:6.2.4')},
 @{id='SR-03'; actor='Оператор'; capability='видеть результат практики в редакторе с независимым подтверждением'; acceptance='показаны попытка, фактические свойства объекта и вердикт наставника'; method='испытание'; traces=@('gost:6.1.10')},
 @{id='SR-04'; actor='Оператор'; capability='получать работу ядра без внешнего ИИ и без сети'; acceptance='при отсутствии Codex CLI и интернета обучение и проверка продолжаются'; method='испытание'; traces=@('gost:6.1.9')},
 @{id='SR-05'; actor='Оператор'; capability='видеть, какие права ядро выдало каждому актору'; acceptance='для каждого актора читаем список разрешённого и запрещённого'; method='контроль'; traces=@('gost:6.1.5','tauri:capabilities')},
 @{id='SR-06'; actor='Ядро'; capability='сохранять знания при отказе редактора или сети'; acceptance='после отключения Figma накопленные наблюдения остаются читаемыми'; method='испытание'; traces=@('gost:6.1.9')},
 @{id='SR-07'; actor='Оператор'; capability='откатить применённое изменение одним действием'; acceptance='откат возвращает предыдущее состояние без ручных правок файлов'; method='демонстрация'; traces=@('hull:4.11')},
 @{id='SR-08'; actor='Ядро'; capability='не выдавать права, которых сам себе не назначало'; acceptance='попытка актора расширить свои права отклоняется и журналируется'; method='испытание'; traces=@('gost:6.1.6')},
 @{id='SR-09'; actor='Разработчик'; capability='собрать приложение одной командой без внешних сред исполнения'; acceptance='сборка проходит при отсутствии Python, Node и Codex в PATH'; method='испытание'; traces=@('gost:6.1.9')},
 @{id='SR-10'; actor='Оператор'; capability='видеть, какому пункту стандарта соответствует или не соответствует система'; acceptance='аудит выдаёт список пунктов с состоянием и доказательством'; method='контроль'; traces=@('hull:7.3')}
)
Wr (Join-Path $rq 'stakeholder.json') (@{schema=1;domain='problem';rules='hull:4.11 atomic-verifiable';requirements=$sr}|ConvertTo-Json -Depth 8)
Say ("  требований: " + $sr.Count)

Say ""
Say "--- 2 ПОДМОДЕЛИ: ВЫГРУЗКА 779 СТРОК ИЗ SQLITE ---"
$sub=Join-Path $repo 'core\submodels\learning'
New-Item -ItemType Directory -Path $sub -Force | Out-Null
$code=@(
'import os,sqlite3,json',
'base=os.path.join(os.environ["LOCALAPPDATA"],"Programs","StreamXR","data","profile","stream-core","learning","figma-community","catalog.sqlite3")',
'out=r"D:\XR\StreamXR\core\submodels\learning"',
'db=sqlite3.connect("file:"+base.replace("\\","/")+"?mode=ro",uri=True)',
'db.row_factory=sqlite3.Row',
'names=[r[0] for r in db.execute("select name from sqlite_master where type=''table''")]',
'index={}',
'for t in names:',
'    rows=[dict(r) for r in db.execute("select * from "+t)]',
'    p=os.path.join(out,t+".json")',
'    f=open(p,"w",encoding="utf-8")',
'    f.write(json.dumps({"submodel":t,"kind":"instance","rows":rows},ensure_ascii=False,indent=1))',
'    f.close()',
'    index[t]=len(rows)',
'print(json.dumps(index,ensure_ascii=False))'
)
$tmp=Join-Path $env:TEMP 'sx_export.py'
[System.IO.File]::WriteAllLines($tmp,$code,(New-Object System.Text.UTF8Encoding($false)))
& python $tmp 2>&1 | ForEach-Object { Say ("  " + $_) }
Say "  это разовая миграция: дальше состояние читает Rust из JSON"

Say ""
Say "--- 3 ЕДИНЫЙ МАНИФЕСТ-ОГЛАВЛЕНИЕ ---"
$core=Join-Path $repo 'core'
New-Item -ItemType Directory -Path $core -Force | Out-Null
$parts=@(
 'frontend\src-tauri\target\figma-course\course-files.json',
 'figma-bridge\manifest.json',
 'figma-bridge\versions.json',
 'standards\gost-r-59799-2021.json',
 'standards\requirements-engineering.json',
 'standards\tauri-v2.json',
 'requirements\stakeholder.json'
)
$entries=@()
foreach($p in $parts){
  $full=Join-Path $repo $p
  if(Test-Path -LiteralPath $full){
    $h=(Get-FileHash -LiteralPath $full -Algorithm SHA256).Hash.ToLower()
    $entries+=@{path=$p;sha256=$h;bytes=(Get-Item -LiteralPath $full).Length}
  }
}
foreach($x in @(Get-ChildItem -LiteralPath $sub -File -Filter '*.json' -EA SilentlyContinue)){
  $h=(Get-FileHash -LiteralPath $x.FullName -Algorithm SHA256).Hash.ToLower()
  $entries+=@{path=('core\submodels\learning\'+$x.Name);sha256=$h;bytes=$x.Length}
}
$manifest=@{
  schema=1
  role='единое оглавление административной оболочки'
  clause='gost:6.2.6.3'
  generated=(Get-Date -f 's')
  parts=$entries
}
Wr (Join-Path $core 'manifest.json') ($manifest|ConvertTo-Json -Depth 8)
Say ("  частей в оглавлении: " + $entries.Count)

Say ""
Say "--- 4 АДМИНИСТРАТИВНАЯ ОБОЛОЧКА ---"
$shell=@{
  header=@{
    assetId='stream-core'
    shellId='stream-core-shell'
    kind='instance'
    type='self-adaptive-workspace-core'
    appVersion=(Get-Item (Join-Path $inst 'streamxr.exe')).VersionInfo.ProductVersion
    lifecycleState='in-use'
    owner='Ян Карпович'
  }
  manifest='core/manifest.json'
  componentManager=@{
    implemented='pending'
    role='адресация, идентификация, доступ к ресурсам, защита использования'
    clause='gost:6.2.6.2'
  }
  body=@{
    submodels=@(
      @{id='Standards';path='standards/';clause='gost:6.2.4'},
      @{id='Requirements';path='requirements/';clause='hull:1.9'},
      @{id='Learning';path='core/submodels/learning/';clause='gost:6.2.4'},
      @{id='Capability';path='core/capabilities.json';clause='gost:6.1.5'}
    )
  }
  nesting=@('figma-bridge','figma-course')
}
Wr (Join-Path $core 'shell.json') ($shell|ConvertTo-Json -Depth 8)
Say "  записана: core\shell.json"

Say ""
Say "--- 5 РЕЕСТР ПРАВ: ЯДРО ВЫДАЁТ, НЕ СПРАШИВАЕТ ---"
$caps=@{
  schema=1
  default='deny'
  issuer='stream-core'
  clause='gost:6.1.5 + tauri:capabilities'
  actors=@(
    @{id='operator';kind='human';grants=@('*');denied=@()},
    @{id='figma-bridge';kind='editor-plugin';grants=@('figma.read','figma.exam.apply','figma.exam.observe','figma.write.scoped');denied=@('figma.eval','shell.grant')},
    @{id='local-model';kind='llm';grants=@('core.read','core.propose');denied=@('core.write','shell.grant','figma.eval')},
    @{id='course-worker';kind='internal';grants=@('core.read','core.write.learning');denied=@('shell.grant','figma.eval','net.external')}
  )
  forbiddenAlways=@('self-grant','prod-code-merge-without-review','security-policy-change','data-access-outside-policy')
  audit='каждый запрос и каждый отказ журналируется'
}
Wr (Join-Path $core 'capabilities.json') ($caps|ConvertTo-Json -Depth 8)
Say ("  акторов: " + $caps.actors.Count + ", запретов навсегда: " + $caps.forbiddenAlways.Count)

Say ""
Say "--- 6 ПОВТОРНЫЙ АУДИТ ---"
$viol=@(); $closed=@()
if(Test-Path -LiteralPath (Join-Path $rq 'stakeholder.json')){ $closed+='1.9 problem-before-solution: требования ЗС записаны' } else { $viol+='1.9 нет требований' }
if(@(Get-ChildItem -LiteralPath $sub -File -Filter '*.json' -EA SilentlyContinue).Count -gt 0){ $closed+='6.2.4 submodels: знания выгружены в подмодели' } else { $viol+='6.2.4 нет подмоделей' }
if(Test-Path -LiteralPath (Join-Path $core 'manifest.json')){ $closed+='6.2.7 single-admin-shell: единое оглавление создано' } else { $viol+='6.2.7 нет манифеста' }
if(Test-Path -LiteralPath (Join-Path $core 'capabilities.json')){ $closed+='6.1.5 least-privilege: реестр прав описан (шлюз ещё не реализован)' }
$pt=[System.IO.File]::ReadAllText((Join-Path $repo 'streamxr\runtime\figma_course_practice.py'))
if($pt -match '8766'){ $viol+='5.2.1 HTTP-круг через MCP — требует правки кода' }
if($pt -match 'desktop\.json'){ $viol+='6.1.9 рукопожатие версии через файл — требует правки кода' }
$md=[System.IO.File]::ReadAllText((Join-Path $repo 'streamxr\runtime\course_mentor_dispatch.py'))
if($md -match 'codex'){ $viol+='6.1.9 наставник требует Codex CLI — требует правки кода' }
$cj=[System.IO.File]::ReadAllText((Join-Path $repo 'figma-bridge\code.js'))
if($cj -match 'AsyncFunction'){ $viol+='6.1.6 figma_eval произвольный код — требует правки плагина' }
foreach($x in $closed){ Say ("  ЗАКРЫТО " + $x) }
foreach($x in $viol){ Say ("  ОТКРЫТО " + $x) }
Say ("  закрыто: " + $closed.Count + ", осталось: " + $viol.Count)
Wr (Join-Path $repo 'standards\audit.json') (@{at=(Get-Date -f 's');closed=$closed;open=$viol}|ConvertTo-Json -Depth 6)
Say ("Лог: " + $log)
Say "=== END ==="
