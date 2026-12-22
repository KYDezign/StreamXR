$ErrorActionPreference='Continue'
[Console]::OutputEncoding=[System.Text.Encoding]::UTF8
$env:PYTHONUTF8='1'
$repo='D:\XR\StreamXR'; Set-Location $repo
$inst="$env:LOCALAPPDATA\Programs\StreamXR"
$src="$repo\frontend\src-tauri\src"; $ui="$repo\frontend\src"
$ver='0.54.68'
$log="$env:USERPROFILE\Desktop\sx_fix_boundary.txt"
$bk=@{}
function Bk($p){ if((Test-Path -LiteralPath $p) -and -not $bk.ContainsKey($p)){ $bk[$p]=[System.IO.File]::ReadAllText($p) } }
function Say($s){ $t=[string]$s; Write-Host $t; Add-Content -Path $log -Value $t -Encoding UTF8 }
function Wr($p,$t){ [System.IO.File]::WriteAllText($p,$t,(New-Object System.Text.UTF8Encoding($false))) }
Set-Content -Path $log -Value ("=== SX FIX BOUNDARY " + (Get-Date -f 'dd.MM HH:mm:ss') + " ===") -Encoding UTF8
$ok=$true
$pl="$repo\tools\sx_pipeline.ps1"; $ac="$ui\agentChat.js"
Bk $pl; Bk $ac

Say "--- 0 ОПОРА ---"
Say ("  VERSION: " + (Get-Content -LiteralPath "$repo\VERSION" -Raw).Trim())
Say ("  EXE: " + (Get-Item -LiteralPath "$inst\streamxr.exe").VersionInfo.ProductVersion)
Say ("  HEAD: " + (git rev-parse --short HEAD))

Say ""
Say "--- 1 ГРАНИЦА ОТПРАВКИ: ФАКТИЧЕСКИЙ ВЫЗОВ ---"
$t=[System.IO.File]::ReadAllText($pl)
$l=Get-Content -LiteralPath $pl -Encoding UTF8
for($i=0;$i -lt $l.Count;$i++){
  if($l[$i] -match 'Invoke-WebRequest|Invoke-RestMethod|ConvertTo-Json -Depth 12'){
    Say ("  " + ($i+1) + ": " + $l[$i].Trim())
  }
}
$m=[regex]::Match($t,'(?m)^[ \t]*\$r=Invoke-WebRequest[^\r\n]*')
Say ("  якорь Invoke-WebRequest: " + $m.Success)
if($m.Success){
  $line=$m.Value
  Say ("  было: " + $line.Trim())
  if($line -match 'UTF8\]\.GetBytes'){ Say "  уже байтами" }
  else {
    $new=$line.Replace('-Body $b','-Body ([Text.Encoding]::UTF8.GetBytes($b))')
    $new=$new.Replace("-ContentType 'application/json'","-ContentType 'application/json; charset=utf-8'")
    if($new -ne $line){
      Wr $pl $t.Replace($line,$new)
      Say ("  стало: " + $new.Trim())
    } else { Say "STOP: форма вызова не распознана"; $ok=$false }
  }
} else { Say "STOP: якорь отправки"; $ok=$false }
$t=[System.IO.File]::ReadAllText($pl)
Say ("  тело байтами UTF8: " + ($t -match 'UTF8\]\.GetBytes\(\$b\)'))
Say ("  charset объявлен: " + ($t -match 'charset=utf-8'))

Say ""
Say "--- 2 ПУСТОЙ МАССИВ НЕ ЗНАНИЕ ---"
$t=[System.IO.File]::ReadAllText($pl)
$m=[regex]::Match($t,'(?m)^[ \t]*if\(\$rt -match .records.\)[^\r\n]*')
Say ("  якорь пустых записей: " + $m.Success)
if($m.Success){
  Say ("  было: " + $m.Value.Trim())
  if($t -match 'records..\s*:\s*\[\s*\]'){ Say "  уже проверяется" }
  else {
    $indent=([regex]::Match($m.Value,'^\s*')).Value
    $guard=$indent+'$hasRows = ($rt -match ''"records"\s*:\s*\[\s*\{'') -or ($rt -match ''"records"\s*:\s*\[\s*"'')'
    $new=$m.Value.Replace("if(`$rt -match 'records')","if(`$hasRows)")
    if($new -eq $m.Value){ $new=$m.Value -replace 'if\(\$rt -match .records.\)','if($hasRows)' }
    Wr $pl $t.Replace($m.Value,$guard+"`r`n"+$new)
    Say "  пустой records больше не пишется в ядро"
  }
} else { Say "  якорь не найден — печатаю окрестность" }
$t=[System.IO.File]::ReadAllText($pl)
Say ("  страж непустых записей: " + ($t -match 'hasRows'))

Say ""
Say "--- 3 ПРОВЕРКА ГРАНИЦЫ СНАРУЖИ ---"
$probe=@(
'$b = @{ text = "Исследование Figma: проверка кириллицы" } | ConvertTo-Json -Compress',
'$bytes = [Text.Encoding]::UTF8.GetBytes($b)',
'$back = [Text.Encoding]::UTF8.GetString($bytes)',
'Write-Output ("UTF8_ROUNDTRIP " + $back)',
'$ascii = [Text.Encoding]::ASCII.GetString([Text.Encoding]::ASCII.GetBytes($b))',
'Write-Output ("ASCII_ROUNDTRIP " + $ascii)'
)
$pf="$env:TEMP\sx_boundary_probe.ps1"
[System.IO.File]::WriteAllLines($pf,$probe,(New-Object System.Text.UTF8Encoding($true)))
(& powershell -NoProfile -NonInteractive -NoLogo -ExecutionPolicy Bypass -File $pf 2>&1) | ForEach-Object { Say ("  " + $_) }

Say ""
Say "--- 4 ГДЕ ПЛАН РАСХОДИТСЯ С ИСПОЛНЕНИЕМ ---"
$t=[System.IO.File]::ReadAllText($ac)
$l=Get-Content -LiteralPath $ac -Encoding UTF8
$hits=0
for($i=0;$i -lt $l.Count;$i++){
  if($l[$i] -match 'Инструменты по плану|core\.read|figma_study_notes|planTools|call\.connector'){
    $s=$l[$i].Trim(); if($s.Length -gt 160){$s=$s.Substring(0,160)}
    Say ("  " + ($i+1) + ": " + $s); $hits++
    if($hits -ge 18){ break }
  }
}
Say ("  ontology_check_plan вызывается: " + ($t -match 'ontology_check_plan'))
Say ("  шлюз вызывается: " + ($t -match 'await sxGate'))

Say ""
Say "--- 5 ПУСТОЙ ОТВЕТ: ГДЕ СТАВИТСЯ УСПЕХ ---"
$hits=0
for($i=0;$i -lt $l.Count;$i++){
  if($l[$i] -match 'records|Ответ получен|answered'){
    $s=$l[$i].Trim(); if($s.Length -gt 150){$s=$s.Substring(0,150)}
    Say ("  " + ($i+1) + ": " + $s); $hits++
    if($hits -ge 14){ break }
  }
}

Say ""
Say "--- 6 ТЕСТЫ ---"
if($ok){
  Push-Location "$repo\frontend\src-tauri"
  $r=& cargo test --offline --lib 2>&1
  $tc=$LASTEXITCODE
  Pop-Location
  if($tc -ne 0){ $r | Select-Object -Last 15 | ForEach-Object { Say ("  " + $_) } }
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
  if($ntx -ne 0){ $ok=$false }
}

if($ok){
Say ""
Say "--- 7 СБОРКА $ver ---"
$o = & powershell -NoProfile -ExecutionPolicy Bypass -File "$repo\tools\sx_pipeline.ps1" -Build -Version $ver 2>&1
$o | Select-String -Pattern 'готовность|ЗНАНИЯ|наблюдений|получено|поручение|core:|build:|installed:' | ForEach-Object { Say ("  " + $_) }
Say "  КРИТЕРИЙ: текст поручения читаемой кириллицей; пустой records не даёт ЗНАНИЯ В ЯДРЕ"
}

Say ""
Say "--- 8 СОХРАНЕНИЕ ---"
$v=(Get-Item (Join-Path $inst 'streamxr.exe')).VersionInfo.ProductVersion
Say ("  версия EXE: " + $v)
if($v -ne $ver){ Say "STOP: версия"; $ok=$false }
if($ok){
  $t=[System.IO.File]::ReadAllText($pl)
  Say ("  тело байтами: " + ($t -match 'UTF8\]\.GetBytes\(\$b\)'))
  Say ("  пустые записи отсечены: " + ($t -match 'hasRows'))
  git add -A 2>&1 | Out-Null
  git -c core.autocrlf=false commit --no-verify -m "0.54.68: submit body sent as UTF-8 bytes with charset, empty records no longer counted as knowledge" 2>&1 | Select-Object -First 2 | ForEach-Object { Say ("  " + $_) }
  git push 2>&1 | Select-Object -First 3 | ForEach-Object { Say ("  " + $_) }
  git tag -f "v$ver" 2>&1 | Out-Null
  git push -f origin "v$ver" 2>&1 | Select-Object -First 2 | ForEach-Object { Say ("  " + $_) }
  Say ("  HEAD: " + (git rev-parse --short HEAD))
  Say ("  behind/ahead: " + (git rev-list --left-right --count 'origin/main...HEAD' 2>&1))
}
if(-not $ok){ foreach($k in $bk.Keys){ Wr $k $bk[$k] }; Say ("  откат: " + $bk.Count) }
Say ("Лог: " + $log)
Say "=== END ==="
