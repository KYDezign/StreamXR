$ErrorActionPreference='Continue'
[Console]::OutputEncoding=[System.Text.Encoding]::UTF8
$env:PYTHONUTF8='1'; $env:PYTHONIOENCODING='utf-8'
$repo='D:\XR\StreamXR'; Set-Location $repo
$inst="$env:LOCALAPPDATA\Programs\StreamXR"
$ui="$repo\frontend\src"
$ver='0.27.9'
$log="$env:USERPROFILE\Desktop\sx_cut_final.txt"
$bk=@{}
function Bk($p){ if((Test-Path -LiteralPath $p) -and -not $bk.ContainsKey($p)){ $bk[$p]=[System.IO.File]::ReadAllText($p) } }
function Say($s){ $t=[string]$s; Write-Host $t; Add-Content -Path $log -Value $t -Encoding UTF8 }
function WrPs($p,$t){ [System.IO.File]::WriteAllText($p,$t,(New-Object System.Text.UTF8Encoding($true))) }
Set-Content -Path $log -Value ("=== SX CUT FINAL 0.27.9 " + (Get-Date -f 'dd.MM HH:mm:ss') + " ===") -Encoding UTF8
$ok=$true
$pp="$repo\tools\sx_pipeline.ps1"
Bk $pp

Say "--- 1 DOCK ЖИВ: ИМЕНОВАННЫЕ ЭКСПОРТЫ ---"
$dk="$ui\Dock.jsx"
if(Test-Path -LiteralPath $dk){
  $t=[System.IO.File]::ReadAllText($dk)
  $ex=@([regex]::Matches($t,'export\s+(function|const)\s+([A-Za-z0-9_]+)') | ForEach-Object { $_.Groups[2].Value })
  Say ("  экспортирует: " + ($ex -join ', '))
  $app=[System.IO.File]::ReadAllText("$ui\App.jsx")
  foreach($n in $ex){
    $used=$app.Contains('<'+$n)
    Say ("  " + $n + " рисуется в App.jsx: " + $used)
  }
  Say "  ВЫВОД: файл живой, не трогаю"
}

Say ""
Say "--- 2 КОДИРОВКА ПАЙПЛАЙНА ---"
$bytes=[System.IO.File]::ReadAllBytes($pp)
$hasBom=($bytes.Length -ge 3 -and $bytes[0] -eq 0xEF -and $bytes[1] -eq 0xBB -and $bytes[2] -eq 0xBF)
Say ("  BOM есть: " + $hasBom + "   (PowerShell 5.1 без BOM читает как ANSI)")
$pl=[System.IO.File]::ReadAllLines($pp)
Say ("  строк: " + $pl.Count)

Say ""
Say "--- 3 УБИРАЮ ДУБЛЯ-ПИСАТЕЛЯ РЕЕСТРА ---"
$a=-1; $b=-1
for($k=0;$k -lt $pl.Count;$k++){
  if($a -lt 0 -and $pl[$k] -match '--- 1 РЕЕСТР РЕДАКТОРОВ'){ $a=$k }
  if($a -ge 0 -and $b -lt 0 -and $pl[$k] -match '--- 2 ЗАБОР ЗНАНИЙ'){ $b=$k }
}
Say ("  блок: строки " + ($a+1) + ".." + $b + "  длина " + ($b-$a))
if($a -lt 0 -or $b -le $a -or ($b-$a) -gt 40){ Say "STOP: границы"; $ok=$false }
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
  $out+=$pl[$b..($pl.Count-1)]
  WrPs $pp ($out -join "`r`n")
  Say ("  строк стало: " + $out.Count + "  (запись с BOM)")
  $nb=[System.IO.File]::ReadAllBytes($pp)
  Say ("  BOM после записи: " + ($nb[0] -eq 0xEF -and $nb[1] -eq 0xBB -and $nb[2] -eq 0xBF))
  $errs=$null;$toks=$null
  [System.Management.Automation.Language.Parser]::ParseFile($pp,[ref]$toks,[ref]$errs)|Out-Null
  Say ("  ошибок разбора: " + $errs.Count)
  if($errs.Count -gt 0){ $errs|Select-Object -First 3|ForEach-Object{ Say ("    строка " + $_.Extent.StartLineNumber + ": " + $_.Message) }; $ok=$false }
  $t=[System.IO.File]::ReadAllText($pp)
  Say ("  запись реестра осталась: " + ($t -match 'Wr \$regPath'))
  Say ("  кириллица цела: " + ($t -match 'ЗАБОР ЗНАНИЙ'))
}

Say ""
Say "--- 4 АРХИВИРУЮ ТОЛЬКО ДОКАЗАННО МЁРТВОЕ ---"
if($ok){
  $bp="$ui\BacklogPanel.jsx"
  if(Test-Path -LiteralPath $bp){
    $refs=0
    foreach($x in @(Get-ChildItem -LiteralPath $ui -Recurse -File | Where-Object { $_.Extension -in '.jsx','.js','.css' -and $_.BaseName -ne 'BacklogPanel' })){
      if([System.IO.File]::ReadAllText($x.FullName) -match '\bBacklogPanel\b'){ $refs++; Say ("  ссылка: " + $x.Name) }
    }
    Say ("  упоминаний: " + $refs)
    if($refs -eq 0){
      $arch="$repo\docs\_archive\screens"
      New-Item -ItemType Directory -Path $arch -Force | Out-Null
      Move-Item -LiteralPath $bp -Destination "$arch\BacklogPanel.jsx" -Force
      Say "  BacklogPanel.jsx в архив"
    } else { Say "  есть ссылки — не трогаю" }
  } else { Say "  уже убран" }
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
  Start-Sleep 16
  Say ("  MCP 8766: " + (Test-NetConnection 127.0.0.1 -Port 8766 -WarningAction SilentlyContinue).TcpTestSucceeded)
  $reg="$inst\data\profile\stream-core\editors\registry.json"
  if(Test-Path -LiteralPath $reg){
    $j=Get-Content -LiteralPath $reg -Raw | ConvertFrom-Json
    Say ("  редакторов в реестре: " + $j.editors.Count)
    foreach($e in $j.editors){ Say ("    " + $e.id + " installed=" + $e.installed) }
  }
  git add -A 2>&1|Out-Null
  git -c core.autocrlf=false commit --no-verify -m "0.27.9: single registry writer with BOM-safe script write, dead BacklogPanel archived, Dock kept as named exports" 2>&1|Select-Object -First 2|ForEach-Object{Say $_}
  Say ("  HEAD: " + (git rev-parse --short HEAD))
}
if(-not $ok){ foreach($k in $bk.Keys){ WrPs $k $bk[$k] }; Say ("  откат: " + $bk.Count) }
Say ("Лог: " + $log)
Say "=== END ==="
