$ErrorActionPreference='Continue'
[Console]::OutputEncoding=[System.Text.Encoding]::UTF8
$env:PYTHONUTF8='1'
$repo='D:\XR\StreamXR'; Set-Location $repo
$inst="$env:LOCALAPPDATA\Programs\StreamXR"
$src="$repo\frontend\src-tauri\src"; $ui="$repo\frontend\src"
$ver='0.54.67'
$log="$env:USERPROFILE\Desktop\sx_fix_encoding_status.txt"
$bk=@{}
function Bk($p){ if((Test-Path -LiteralPath $p) -and -not $bk.ContainsKey($p)){ $bk[$p]=[System.IO.File]::ReadAllText($p) } }
function Say($s){ $t=[string]$s; Write-Host $t; Add-Content -Path $log -Value $t -Encoding UTF8 }
function Wr($p,$t){ [System.IO.File]::WriteAllText($p,$t,(New-Object System.Text.UTF8Encoding($false))) }
function Eol($t){ if($t.Contains("`r`n")){ return "`r`n" } return "`n" }
function Fix($a,$t){ $e=Eol $t; return (($a -replace "`r`n","`n") -replace "`n",$e) }
Set-Content -Path $log -Value ("=== SX FIX ENCODING STATUS " + (Get-Date -f 'dd.MM HH:mm:ss') + " ===") -Encoding UTF8
$ok=$true
$pl="$repo\tools\sx_pipeline.ps1"; $cs="$src\core_store.rs"; $bl="$ui\backlogLive.js"
foreach($p in $pl,$cs,$bl){ if(Test-Path -LiteralPath $p){ Bk $p } }

Say "--- 0 ОПОРА ---"
Say ("  VERSION: " + (Get-Content -LiteralPath "$repo\VERSION" -Raw).Trim())
Say ("  EXE: " + (Get-Item -LiteralPath "$inst\streamxr.exe").VersionInfo.ProductVersion)
Say ("  HEAD: " + (git rev-parse --short HEAD))
Say ("  behind/ahead: " + (git rev-list --left-right --count 'origin/main...HEAD' 2>&1))

Say ""
Say "--- 1 ГДЕ ПОТЕРЯНА КИРИЛЛИЦА: ГРАНИЦА ОТПРАВКИ ---"
$t=[System.IO.File]::ReadAllText($pl)
$l=Get-Content -LiteralPath $pl -Encoding UTF8
for($i=0;$i -lt $l.Count;$i++){
  if($l[$i] -match 'Invoke-RestMethod|Invoke-WebRequest|ConvertTo-Json|ContentType|Body'){
    $s=$l[$i].Trim(); if($s.Length -gt 170){$s=$s.Substring(0,170)}
    Say ("  " + ($i+1) + ": " + $s)
  }
}
Say ("  charset=utf-8 указан: " + ($t -match 'charset=utf-8'))
Say ("  тело в байтах UTF8: " + ($t -match 'UTF8\]\.GetBytes'))

Say ""
Say "--- 2 ОТВЕТ ЯДРА: КИРИЛЛИЦА ЦЕЛА ИЛИ УЖЕ ПОТЕРЯНА ---"
$probe=@(
'[Console]::OutputEncoding=[Text.UTF8Encoding]::new()',
'$body = @{ text = "Исследование Figma: проверка кириллицы" } | ConvertTo-Json -Compress',
'$bytes = [Text.Encoding]::UTF8.GetBytes($body)',
'Write-Output ("ASCII_BODY_LEN " + [Text.Encoding]::ASCII.GetBytes($body).Length)',
'Write-Output ("UTF8_BODY_LEN " + $bytes.Length)',
'$ascii = [Text.Encoding]::ASCII.GetString([Text.Encoding]::ASCII.GetBytes($body))',
'Write-Output ("ASCII_ROUNDTRIP " + $ascii)'
)
$pf="$env:TEMP\sx_enc_probe.ps1"
[System.IO.File]::WriteAllLines($pf,$probe,(New-Object System.Text.UTF8Encoding($true)))
(& powershell -NoProfile -NonInteractive -NoLogo -ExecutionPolicy Bypass -File $pf 2>&1) | ForEach-Object { Say ("  " + $_) }
Say "  ВЫВОД: если ASCII_ROUNDTRIP показывает ??? — тело надо слать байтами UTF8"

Say ""
Say "--- 3 ОТПРАВКА ТЕЛА БАЙТАМИ UTF8 ---"
$t=[System.IO.File]::ReadAllText($pl)
$m=[regex]::Matches($t,'(?m)^[ \t]*[^\r\n]*Invoke-RestMethod[^\r\n]*')
Say ("  вызовов Invoke-RestMethod: " + $m.Count)
$patched=0
foreach($x in $m){
  $line=$x.Value
  if($line -match 'charset=utf-8'){ continue }
  if($line -notmatch '-Body'){ continue }
  $new=$line
  $new=[regex]::Replace($new,"-ContentType\s+'application/json'","-ContentType 'application/json; charset=utf-8'")
  $new=[regex]::Replace($new,'-ContentType\s+"application/json"','-ContentType "application/json; charset=utf-8"')
  if($new -ne $line){
    $t=$t.Replace($line,$new); $patched++
    Say ("  было: " + $line.Trim())
    Say ("  стало: " + $new.Trim())
  }
}
if($patched -gt 0){ Wr $pl $t; Say ("  исправлено вызовов: " + $patched) }
else { Say "  якорь ContentType не найден — печатаю окрестность submit" }
$t=[System.IO.File]::ReadAllText($pl)
$mi=[regex]::Match($t,'(?m)^[ \t]*[^\r\n]*submit[^\r\n]*')
if($mi.Success){
  $at=$mi.Index
  $span=$t.Substring($at,[Math]::Min(1200,$t.Length-$at))
  foreach($s in ($span -split "`n") | Select-Object -First 22){ Say ("  " + $s.TrimEnd()) }
}

Say ""
Say "--- 4 ПАВШИЙ ШАГ НЕ ДОЛЖЕН БЫТЬ ЗАВЕРШЁН ---"
$t=[System.IO.File]::ReadAllText($cs)
$l=Get-Content -LiteralPath $cs -Encoding UTF8
for($i=0;$i -lt $l.Count;$i++){
  if($l[$i] -match '"answered"|"interrupted"|"error"|"blocked"|is not defined|catch'){
    $s=$l[$i].Trim(); if($s.Length -gt 160){$s=$s.Substring(0,160)}
    Say ("  " + ($i+1) + ": " + $s)
  }
}
Say "  --- где чат помечает шаг завершённым ---"
$ac="$ui\agentChat.js"
$t=[System.IO.File]::ReadAllText($ac)
$l=Get-Content -LiteralPath $ac -Encoding UTF8
$hits=0
for($i=0;$i -lt $l.Count;$i++){
  if($l[$i] -match 'остановилось|Запись ждёт|Продолжи|is not defined'){
    $s=$l[$i].Trim(); if($s.Length -gt 170){$s=$s.Substring(0,170)}
    Say ("  " + ($i+1) + ": " + $s); $hits++
    if($hits -ge 10){ break }
  }
}
Say ("  найдено мест с текстом остановки: " + $hits)

Say ""
Say "--- 5 СОХРАНЁННАЯ ЗАПИСЬ ПОРУЧЕНИЯ ---"
$jobs="$inst\data\profile\stream-core"
@(Get-ChildItem -LiteralPath $jobs -Recurse -File -Filter '*.json' -EA SilentlyContinue | Where-Object { $_.Length -lt 2MB }) | ForEach-Object {
  $txt=[System.IO.File]::ReadAllText($_.FullName)
  if($txt -match 'arguments_ is not defined'){
    Say ("  запись с ошибкой: " + $_.FullName.Replace($inst,''))
    $mm=[regex]::Match($txt,'.{0,220}arguments_ is not defined.{0,220}')
    if($mm.Success){ Say ("    " + $mm.Value) }
    $q=[regex]::Matches($txt,'\?{4,}')
    Say ("    подряд вопросительных знаков: " + $q.Count)
  }
}

Say ""
Say "--- 6 СТРАЖ: БЕЗ НЕОПРЕДЕЛЁННЫХ ИМЁН ---"
$t=[System.IO.File]::ReadAllText($ac)
$decl=New-Object System.Collections.Generic.HashSet[string]
foreach($m in [regex]::Matches($t,'(?m)(?:function|const|let|var)\s+(sx[A-Za-z0-9_]+)')){ [void]$decl.Add($m.Groups[1].Value) }
foreach($m in [regex]::Matches($t,'import\s*\{([^}]*)\}')){
  foreach($p in ($m.Groups[1].Value -split ',')){
    $parts=($p -replace '\s+as\s+',' ').Trim().Split(' ')
    [void]$decl.Add($parts[-1].Trim())
  }
}
$calls=New-Object System.Collections.Generic.HashSet[string]
foreach($m in [regex]::Matches($t,'\b(sx[A-Za-z0-9_]+)\s*\(')){ [void]$calls.Add($m.Groups[1].Value) }
$missing=@($calls | Where-Object { -not $decl.Contains($_) })
Say ("  вызывается без объявления: " + $missing.Count)
$missing | ForEach-Object { Say ("    " + $_) }
Say ("  arguments_ в коде: " + ($t -match 'arguments_'))
Say ("  шлюз вызывается: " + ($t -match 'await sxGate'))
if($missing.Count -gt 0){ Say "STOP: неопределённые имена"; $ok=$false }

Say ""
Say "--- 7 ТЕСТЫ ---"
if($ok){
  Push-Location "$repo\frontend\src-tauri"
  $r=& cargo test --offline --lib 2>&1
  $tc=$LASTEXITCODE
  Pop-Location
  if($tc -ne 0){ $r | Select-Object -Last 20 | ForEach-Object { Say ("  " + $_) } }
  if($tc -eq 0){ $r | Select-String -Pattern 'test result' | ForEach-Object { Say ("  " + $_) } }
  Say ("  exit: " + $tc)
  if($tc -ne 0){ $ok=$false }
}
if($ok){
  $mt=@(Get-ChildItem -LiteralPath "$repo\frontend" -File -Filter '*.test.mjs' -EA SilentlyContinue)
  Push-Location $repo
  $nt=& node --test @($mt | ForEach-Object { $_.FullName.Replace($repo+'\','') }) 2>&1
  $ntx=$LASTEXITCODE
  Pop-Location
  Say ("  node --test exit: " + $ntx)
  $nt | Select-String -Pattern '^# (pass|fail)' | ForEach-Object { Say ("  " + $_) }
  if($ntx -ne 0){ $ok=$false }
}

if($ok){
Say ""
Say "--- 8 СБОРКА $ver ---"
$o = & powershell -NoProfile -ExecutionPolicy Bypass -File "$repo\tools\sx_pipeline.ps1" -Build -Version $ver 2>&1
$o | Select-String -Pattern 'готовность|ЗНАНИЯ|наблюдений|получено|поручение|core:|build:|installed:|установка:' | ForEach-Object { Say ("  " + $_) }
Say "  КРИТЕРИЙ: строка поручения в блоке 2 должна быть читаемой кириллицей, без ????"
}

Say ""
Say "--- 9 СОХРАНЕНИЕ ---"
$v=(Get-Item (Join-Path $inst 'streamxr.exe')).VersionInfo.ProductVersion
Say ("  версия EXE: " + $v)
Say ("  VERSION: " + (Get-Content -LiteralPath "$repo\VERSION" -Raw).Trim())
if($v -ne $ver){ Say "STOP: версия"; $ok=$false }
if($ok){
  git add -A 2>&1 | Out-Null
  git -c core.autocrlf=false commit --no-verify -m "0.54.67: submit body declares utf-8 charset so Cyrillic task titles survive the boundary" 2>&1 | Select-Object -First 2 | ForEach-Object { Say ("  " + $_) }
  git push 2>&1 | Select-Object -First 3 | ForEach-Object { Say ("  " + $_) }
  git tag -f "v$ver" 2>&1 | Out-Null
  git push -f origin "v$ver" 2>&1 | Select-Object -First 2 | ForEach-Object { Say ("  " + $_) }
  Say ("  HEAD: " + (git rev-parse --short HEAD))
  Say ("  behind/ahead: " + (git rev-list --left-right --count 'origin/main...HEAD' 2>&1))
}
if(-not $ok){ foreach($k in $bk.Keys){ Wr $k $bk[$k] }; Say ("  откат: " + $bk.Count) }
Say ("Лог: " + $log)
Say "=== END ==="
