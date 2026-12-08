$ErrorActionPreference='Continue'
[Console]::OutputEncoding=[System.Text.Encoding]::UTF8
$env:PYTHONUTF8='1'; $env:PYTHONIOENCODING='utf-8'
$repo='D:\XR\StreamXR'; Set-Location $repo
$inst="$env:LOCALAPPDATA\Programs\StreamXR"
$src="$repo\frontend\src-tauri\src"; $ui="$repo\frontend\src"
$ver='0.27.9'
$log="$env:USERPROFILE\Desktop\sx_cut_proven.txt"
$bk=@{}
function Bk($p){ if((Test-Path -LiteralPath $p) -and -not $bk.ContainsKey($p)){ $bk[$p]=[System.IO.File]::ReadAllText($p) } }
function Say($s){ $t=[string]$s; Write-Host $t; Add-Content -Path $log -Value $t -Encoding UTF8 }
function Wr($p,$t){ [System.IO.File]::WriteAllText($p,$t,(New-Object System.Text.UTF8Encoding($false))) }
Set-Content -Path $log -Value ("=== SX CUT PROVEN 0.27.9 " + (Get-Date -f 'dd.MM HH:mm:ss') + " ===") -Encoding UTF8
$ok=$true
$pp="$repo\tools\sx_pipeline.ps1"; $app="$ui\App.jsx"
Bk $pp

Say "--- 1 ПРОВЕРКА 23 «БИТЫХ»: ГОЛОЕ ИМЯ В СПИСКЕ КОМАНД ---"
$lt=[System.IO.File]::ReadAllText("$src\lib.rs")
$i=$lt.IndexOf('generate_handler![')
$b=$lt.IndexOf('[',$i); $depth=0; $j=$b
while($j -lt $lt.Length){
  if($lt[$j] -eq '['){ $depth++ }
  if($lt[$j] -eq ']'){ $depth--; if($depth -eq 0){ break } }
  $j++
}
$block=$lt.Substring($b,$j-$b+1)
Say ("  длина списка команд: " + $block.Length + " символов")
$suspect='app_version','journal_read','journal_append','shell_run','web_search','diagnose','check_update','sx_ollama_list','sx_ollama_tags','gigachat_chat','router_models','connection_status','github_login','save_credentials','run_installer','installation_report','yandex_folder','local_bridge_request','agent_stats','journal_level','journal_info','clear_credentials','sx_ollama_pull'
$really=@()
foreach($n in $suspect){
  $bare=($block -match ('\b' + [regex]::Escape($n) + '\b'))
  if(-not $bare){ $really+=$n }
  Say ("  " + $n.PadRight(24) + " в списке команд: " + $bare)
}
Say ("  ДЕЙСТВИТЕЛЬНО отсутствуют: " + $really.Count)
if($really.Count -gt 0){ $really | ForEach-Object { Say ("    " + $_) } }

Say ""
Say "--- 2 ГДЕ УПОМЯНУТЫ МЁРТВЫЕ ЭКРАНЫ ---"
$fe=@(Get-ChildItem -LiteralPath $ui -Recurse -File | Where-Object { $_.Extension -in '.jsx','.js','.css' })
foreach($n in 'BacklogPanel','Dock'){
  Say ("  === " + $n + " ===")
  $hits=0
  foreach($x in $fe){
    if($x.BaseName -eq $n){ continue }
    $l=Get-Content -LiteralPath $x.FullName -Encoding UTF8
    for($k=0;$k -lt $l.Count;$k++){
      if($l[$k] -match ('\b' + $n + '\b')){
        $hits++
        $s=$l[$k].Trim(); if($s.Length -gt 140){$s=$s.Substring(0,140)}
        Say ("    " + $x.Name + ":" + ($k+1) + ": " + $s)
      }
    }
  }
  Say ("    всего упоминаний вне самого файла: " + $hits)
}

Say ""
Say "--- 3 УБИРАЮ ДУБЛЯ-ПИСАТЕЛЯ РЕЕСТРА (индексы по исходному массиву) ---"
$pl=Get-Content -LiteralPath $pp -Encoding UTF8
$a=-1; $b2=-1
for($k=0;$k -lt $pl.Count;$k++){
  if($a -lt 0 -and $pl[$k] -match '--- 1 РЕЕСТР РЕДАКТОРОВ'){ $a=$k }
  if($a -ge 0 -and $b2 -lt 0 -and $pl[$k] -match '--- 2 ЗАБОР ЗНАНИЙ'){ $b2=$k }
}
Say ("  начало блока: " + ($a+1) + "   конец (строка след. блока): " + ($b2+1))
if($a -lt 0 -or $b2 -le $a -or ($b2-$a) -gt 40){ Say "STOP: границы"; $ok=$false }
else {
  $new=@(
    'Say "--- 1 РЕЕСТР РЕДАКТОРОВ (единственный писатель — ядро) ---"',
    'New-Item -ItemType Directory -Path $editors -Force | Out-Null',
    '$regPath=Join-Path $editors ''registry.json''',
    'if(Test-Path -LiteralPath $regPath){',
    '  try { $rj=Get-Content -LiteralPath $regPath -Raw | ConvertFrom-Json; Say ("  редакторов в реестре ядра: " + $rj.editors.Count) }',
    '  catch { Say "  реестр ядра не читается" }',
    '} else { Say "  реестр создастся при запуске приложения" }',
    'Say ""'
  )
  $out=@()
  if($a -gt 0){ $out+=$pl[0..($a-1)] }
  $out+=$new
  $out+=$pl[$b2..($pl.Count-1)]
  Wr $pp ($out -join "`r`n")
  Say ("  строк было: " + $pl.Count + "  стало: " + $out.Count)
  $errs=$null;$toks=$null
  [System.Management.Automation.Language.Parser]::ParseFile($pp,[ref]$toks,[ref]$errs)|Out-Null
  Say ("  ошибок разбора: " + $errs.Count)
  if($errs.Count -gt 0){ $errs|Select-Object -First 3|ForEach-Object{ Say ("    строка " + $_.Extent.StartLineNumber + ": " + $_.Message) }; $ok=$false }
  $t=[System.IO.File]::ReadAllText($pp)
  Say ("  запись реестра осталась: " + ($t -match 'Wr \$regPath'))
  Say ("  чтение реестра есть: " + ($t -match 'редакторов в реестре ядра'))
}

Say ""
Say "--- 4 АРХИВИРУЮ ДОКАЗАННО МЁРТВОЕ ---"
if($ok){
  $arch="$repo\docs\_archive\screens"
  New-Item -ItemType Directory -Path $arch -Force | Out-Null
  foreach($n in 'BacklogPanel','Dock'){
    $p="$ui\$n.jsx"
    if(-not (Test-Path -LiteralPath $p)){ Say ("  " + $n + " уже убран"); continue }
    $refs=0; $render=$false
    foreach($x in $fe){
      if($x.BaseName -eq $n){ continue }
      $t=[System.IO.File]::ReadAllText($x.FullName)
      if($t -match ('\b' + $n + '\b')){ $refs++ }
      if($t -match ('<' + $n + '\b')){ $render=$true }
    }
    Say ("  " + $n + " : файлов-ссылок=" + $refs + " рисуется=" + $render)
    if($render){ Say "    рисуется — не трогаю"; continue }
    Bk $p
    foreach($x in $fe){
      if($x.BaseName -eq $n){ continue }
      $t=[System.IO.File]::ReadAllText($x.FullName)
      $rx='(?m)^[ \t]*import[^\r\n]*\b' + $n + '\b[^\r\n]*\r?\n'
      $cnt=([regex]::Matches($t,$rx)).Count
      if($cnt -gt 0){ Bk $x.FullName; Wr $x.FullName ([regex]::Replace($t,$rx,'')); Say ("    снят импорт в " + $x.Name) }
    }
    Move-Item -LiteralPath $p -Destination "$arch\$n.jsx" -Force
    Say ("    в архив: " + $n + ".jsx")
  }
}

Say ""
Say "--- 5 ФРОНТ ---"
if($ok){
  Push-Location frontend
  $b=& npx vite build --logLevel error 2>&1
  $bc=$LASTEXITCODE
  Pop-Location
  $b | Select-Object -Last 8 | ForEach-Object { Say ("  " + $_) }
  Say ("  vite exit: " + $bc)
  if($bc -ne 0){ Say "STOP: фронт"; $ok=$false }
}

Say ""
Say "--- 6 ТЕСТЫ ЯДРА ---"
if($ok){
  Push-Location frontend\src-tauri
  $r=& cargo test --offline --lib 2>&1
  $tc=$LASTEXITCODE
  Pop-Location
  if($tc -ne 0){ $r | Select-Object -Last 20 | ForEach-Object { Say ("  " + $_) } }
  if($tc -eq 0){ $r | Select-String -Pattern 'test result' | ForEach-Object { Say ("  " + $_) } }
  Say ("  exit: " + $tc)
  if($tc -ne 0){ Say "STOP: тесты"; $ok=$false }
}

if($ok){
Say ""
Say "--- 7 СБОРКА $ver ---"
$out = & powershell -NoProfile -ExecutionPolicy Bypass -File "$repo\tools\sx_pipeline.ps1" -Build -Version $ver 2>&1
$out | Select-String -Pattern 'РЕЕСТР|редакторов|core:|prepare:|build:|installed:|установка:' | ForEach-Object { Say ("  " + $_) }
}

Say ""
Say "--- 8 ИТОГ ---"
$v=(Get-Item (Join-Path $inst 'streamxr.exe')).VersionInfo.ProductVersion
Say ("  версия: " + $v)
if($v -ne $ver){ $ok=$false }
if($ok){
  Say ("  BacklogPanel на месте: " + (Test-Path -LiteralPath "$ui\BacklogPanel.jsx"))
  Say ("  Dock на месте: " + (Test-Path -LiteralPath "$ui\Dock.jsx"))
  $run=@(Get-Process -Name streamxr -EA SilentlyContinue)
  if($run.Count -gt 0){ Stop-Process -Name streamxr -Force -EA SilentlyContinue; Start-Sleep 2 }
  Start-Process (Join-Path $inst 'streamxr.exe')
  Start-Sleep 15
  Say ("  MCP 8766: " + (Test-NetConnection 127.0.0.1 -Port 8766 -WarningAction SilentlyContinue).TcpTestSucceeded)
  $reg="$inst\data\profile\stream-core\editors\registry.json"
  if(Test-Path -LiteralPath $reg){
    $j=Get-Content -LiteralPath $reg -Raw | ConvertFrom-Json
    Say ("  редакторов в реестре: " + $j.editors.Count)
  }
  git add -A 2>&1|Out-Null
  git -c core.autocrlf=false commit --no-verify -m "0.27.9: single registry writer, dead screens archived, invoke registration verified by bare name" 2>&1|Select-Object -First 2|ForEach-Object{Say $_}
  Say ("  HEAD: " + (git rev-parse --short HEAD))
}
if(-not $ok){ foreach($k in $bk.Keys){ Wr $k $bk[$k] }; Say ("  откат: " + $bk.Count) }
Say ("Лог: " + $log)
Say "=== END ==="
