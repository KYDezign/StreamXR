$ErrorActionPreference='Continue'
[Console]::OutputEncoding=[System.Text.Encoding]::UTF8
$repo='D:\XR\StreamXR'; Set-Location $repo
$inst="$env:LOCALAPPDATA\Programs\StreamXR"
$log="$env:USERPROFILE\Desktop\sx_core_standards.txt"
function Say($s){ $t=[string]$s; Write-Host $t; Add-Content -Path $log -Value $t -Encoding UTF8 }
function Wr($p,$t){ [System.IO.File]::WriteAllText($p,$t,(New-Object System.Text.UTF8Encoding($false))) }
Set-Content -Path $log -Value ("=== SX CORE STANDARDS " + (Get-Date -f 'dd.MM HH:mm:ss') + " ===") -Encoding UTF8

Say "--- 1 МОЖНО ЛИ УБРАТЬ PYTHON: SQLITE ДЛЯ RUST ---"
$cache="$env:USERPROFILE\.cargo\registry"
Say ("  registry: " + (Test-Path -LiteralPath $cache))
foreach($n in 'rusqlite','libsqlite3-sys'){
  $h=@(Get-ChildItem -LiteralPath $cache -Recurse -File -Filter ($n+'*') -EA SilentlyContinue)
  Say ("  $n : " + $h.Count)
  $h | Select-Object -First 2 | ForEach-Object { Say ("    " + $_.Name) }
}
Say ("  vendor: " + (Test-Path -LiteralPath (Join-Path $repo 'vendor')))
foreach($p in '.cargo\config.toml','frontend\src-tauri\.cargo\config.toml'){
  $x=Join-Path $repo $p
  if(Test-Path -LiteralPath $x){ Say ("  " + $p); Get-Content -LiteralPath $x | ForEach-Object { Say ("    " + $_) } }
}

Say ""
Say "--- 2 ГДЕ СЕЙЧАС ПРАВА (4 МЕСТА) ---"
$cap=Join-Path $repo 'frontend\src-tauri\capabilities'
Say ("  capabilities: " + (Test-Path -LiteralPath $cap))
Get-ChildItem -LiteralPath $cap -File -EA SilentlyContinue | ForEach-Object { Say ("    " + $_.Name + "  " + $_.Length + " b") }
foreach($pat in 'SHELL_ALLOW','toolsBy','figma_eval'){
  $n=0
  Get-ChildItem (Join-Path $repo 'frontend') -Recurse -File -Include *.rs,*.js,*.jsx -EA SilentlyContinue | ForEach-Object {
    $m=@(Select-String -LiteralPath $_.FullName -Pattern $pat -Encoding UTF8 -EA SilentlyContinue)
    $n+=$m.Count
  }
  Say ("  $pat : $n вхождений")
}

Say ""
Say "--- 3 ОБЪЁМ ДАННЫХ ДЛЯ ПЕРЕНОСА В ЯДРО ---"
$code=@(
'import os,sqlite3,json',
'p=os.path.join(os.environ["LOCALAPPDATA"],"Programs","StreamXR","data","profile","stream-core","learning","figma-community","catalog.sqlite3")',
'db=sqlite3.connect("file:"+p.replace("\\","/")+"?mode=ro",uri=True)',
'names=[r[0] for r in db.execute("select name from sqlite_master where type=''table''")]',
'total=0',
'for t in names:',
'    c=db.execute("select count(*) from "+t).fetchone()[0]',
'    total+=c',
'    print(t,c)',
'print("TOTAL_ROWS",total)',
'print("DB_BYTES",os.path.getsize(p))'
)
$tmp=Join-Path $env:TEMP 'sx_volume.py'
[System.IO.File]::WriteAllLines($tmp,$code,(New-Object System.Text.UTF8Encoding($false)))
& python $tmp 2>&1 | ForEach-Object { Say ("  " + $_) }

Say ""
Say "--- 4 ВНЕШНИЕ ЗАВИСИМОСТИ ---"
Get-ChildItem (Join-Path $repo 'streamxr') -Recurse -File -Filter '*.py' -EA SilentlyContinue | ForEach-Object {
  $m=@(Select-String -LiteralPath $_.FullName -Pattern 'codex|subprocess|desktop\.json|8766' -Encoding UTF8 -EA SilentlyContinue)
  foreach($x in $m){ Say ("  " + $_.Name + ":" + $x.LineNumber + "  " + $x.Line.Trim()) }
}

Say ""
Say "--- 5 СТАНДАРТЫ КАК МОДЕЛИ В ЯДРО ---"
$std=Join-Path $repo 'standards'
New-Item -ItemType Directory -Path $std -Force | Out-Null
$gost=@{
  id='gost-r-59799-2021'; title='RAMI 4.0'; kind='reference-architecture'
  rules=@(
    @{clause='5.2.1'; rule='adjacent-layers-only'; must=$true; check='нет вызова через два и более уровня'; probe='no-http-roundtrip'},
    @{clause='6.1.9'; rule='encapsulation'; must=$true; check='ядро работает без внешней сети и без внешнего ИИ'; probe='offline-capable'},
    @{clause='6.1.3'; rule='unique-asset-id'; must=$true; check='один ID связывает актив и оболочку'; probe='single-id'},
    @{clause='6.1.10'; rule='state-model'; must=$true; check='состояние читается по единой модели'; probe='state-readable'},
    @{clause='6.2.7'; rule='single-admin-shell'; must=$true; check='один манифест и один диспетчер'; probe='one-manifest'},
    @{clause='6.1.6'; rule='security-by-design'; must=$true; check='нет произвольного исполнения кода'; probe='no-eval'},
    @{clause='6.2.4'; rule='submodels'; must=$true; check='знания в частных моделях с заголовком и телом'; probe='submodels-present'},
    @{clause='6.1.5'; rule='least-privilege'; must=$true; check='права выдаёт ядро, deny-by-default'; probe='single-gateway'}
  )
}
$req=@{
  id='hull-jackson-dick'; title='Инженерия требований'; kind='process'
  rules=@(
    @{clause='1.9'; rule='problem-before-solution'; must=$true; check='требование ЗС записано до правки'; probe='stakeholder-req-exists'},
    @{clause='4.11'; rule='atomic-verifiable'; must=$true; check='одно требование = один проверяемый элемент'; probe='req-atomic'},
    @{clause='2.6.1'; rule='agree-acceptance-first'; must=$true; check='критерий приёмки согласован до работы'; probe='acceptance-defined'},
    @{clause='7.3'; rule='satisfaction-argument'; must=$true; check='есть доказательство выполнения'; probe='argument-present'},
    @{clause='7.5'; rule='traceability'; must=$true; check='связь требование-решение-проверка'; probe='trace-links'}
  )
}
$tauri=@{
  id='tauri-v2'; title='Tauri v2 capabilities'; kind='platform'
  rules=@(
    @{clause='capabilities'; rule='single-permission-source'; must=$true; check='разрешения только в capabilities ядра'; probe='one-permission-source'},
    @{clause='shell'; rule='no-policy-bypass'; must=$true; check='нет -ExecutionPolicy Bypass с inline-кодом'; probe='no-inline-bypass'}
  )
}
Wr (Join-Path $std 'gost-r-59799-2021.json') ($gost|ConvertTo-Json -Depth 8)
Wr (Join-Path $std 'requirements-engineering.json') ($req|ConvertTo-Json -Depth 8)
Wr (Join-Path $std 'tauri-v2.json') ($tauri|ConvertTo-Json -Depth 8)
Say ("  записано моделей: 3, правил: " + ($gost.rules.Count + $req.rules.Count + $tauri.rules.Count))

Say ""
Say "--- 6 ПЕРВЫЙ САМОАУДИТ ---"
$viol=@()
$prac=Join-Path $repo 'streamxr\runtime\figma_course_practice.py'
if(Test-Path -LiteralPath $prac){
  $pt=[System.IO.File]::ReadAllText($prac)
  if($pt -match '8766'){ $viol+='5.2.1 adjacent-layers-only: HTTP-круг через MCP' }
  if($pt -match 'desktop\.json'){ $viol+='6.1.9 encapsulation: рукопожатие через файл версии' }
}
$md=Join-Path $repo 'streamxr\runtime\course_mentor_dispatch.py'
if((Test-Path -LiteralPath $md) -and ([System.IO.File]::ReadAllText($md) -match 'codex')){ $viol+='6.1.9 encapsulation: наставник требует внешний Codex CLI' }
$cj=Join-Path $repo 'figma-bridge\code.js'
if((Test-Path -LiteralPath $cj) -and ([System.IO.File]::ReadAllText($cj) -match 'AsyncFunction')){ $viol+='6.1.6 security-by-design: figma_eval исполняет произвольный код' }
$sx=Join-Path $repo 'frontend\src-tauri\src\sx_system.rs'
if((Test-Path -LiteralPath $sx) -and ([System.IO.File]::ReadAllText($sx) -match 'Bypass')){ $viol+='tauri shell: -ExecutionPolicy Bypass с inline-командой' }
$manifests=@('frontend\src-tauri\target\figma-course\course-files.json','figma-bridge\manifest.json','figma-bridge\versions.json')
$mc=0; foreach($m in $manifests){ if(Test-Path -LiteralPath (Join-Path $repo $m)){ $mc++ } }
if($mc -gt 1){ $viol+="6.2.7 single-admin-shell: $mc несвязанных манифеста" }
if(-not (Test-Path -LiteralPath (Join-Path $repo 'requirements'))){ $viol+='1.9 problem-before-solution: нет документа требований ЗС' }
foreach($v in $viol){ Say ("  НАРУШЕНО " + $v) }
Say ("  всего нарушений: " + $viol.Count)
Wr (Join-Path $std 'audit.json') (@{at=(Get-Date -f 's');violations=$viol}|ConvertTo-Json -Depth 6)
Say ("Лог: " + $log)
Say "=== END ==="
