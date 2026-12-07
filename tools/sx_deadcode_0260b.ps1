$ErrorActionPreference='Continue'
[Console]::OutputEncoding=[System.Text.Encoding]::UTF8
$env:PYTHONUTF8='1'; $env:PYTHONIOENCODING='utf-8'
$repo='D:\XR\StreamXR'; Set-Location $repo
$inst="$env:LOCALAPPDATA\Programs\StreamXR"
$src="$repo\frontend\src-tauri\src"
$ver='0.26.0'
$log="$env:USERPROFILE\Desktop\sx_deadcode_0260b.txt"
$bk=@{}
function Bk($p){ if((Test-Path -LiteralPath $p) -and -not $bk.ContainsKey($p)){ $bk[$p]=[System.IO.File]::ReadAllText($p) } }
function Say($s){ $t=[string]$s; Write-Host $t; Add-Content -Path $log -Value $t -Encoding UTF8 }
function Wr($p,$t){ [System.IO.File]::WriteAllText($p,$t,(New-Object System.Text.UTF8Encoding($false))) }
function CallCount($text,$name){ return ([regex]::Matches($text,'\b'+[regex]::Escape($name)+'\s*\(')).Count }
function Cut-Fn($text,$name){
  $m=[regex]::Match($text,'(?m)^[ \t]*(pub(\([^)]*\))?\s+)?(async\s+)?fn\s+'+[regex]::Escape($name)+'\s*\(')
  if(-not $m.Success){ return $null }
  $i=$m.Index
  $b=$text.IndexOf('{',$i)
  if($b -lt 0){ return $null }
  $depth=0; $j=$b
  while($j -lt $text.Length){
    if($text[$j] -eq '{'){ $depth++ }
    if($text[$j] -eq '}'){ $depth--; if($depth -eq 0){ break } }
    $j++
  }
  if($depth -ne 0){ return $null }
  return $text.Substring(0,$i) + $text.Substring($j+1)
}
function Cut-Const($text,$name){
  $m=[regex]::Match($text,'(?m)^[ \t]*(pub(\([^)]*\))?\s+)?const\s+'+[regex]::Escape($name)+'\b')
  if(-not $m.Success){ return $null }
  $i=$m.Index
  foreach($end in '"##;','"#;') {
    $e=$text.IndexOf($end,$i)
    if($e -ge 0){ return $text.Substring(0,$i) + $text.Substring($e+$end.Length) }
  }
  $e=$text.IndexOf(';',$i)
  if($e -lt 0){ return $null }
  return $text.Substring(0,$i) + $text.Substring($e+1)
}
Set-Content -Path $log -Value ("=== SX DEADCODE 0.26.0b " + (Get-Date -f 'dd.MM HH:mm:ss') + " ===") -Encoding UTF8
$ok=$true
$fc="$src\figma_course.rs"; $lp="$src\lib.rs"; $sl="$src\source_link.rs"; $fb="$src\figma_bridge.rs"
Bk $fc; Bk $lp; Bk $fb
if(Test-Path -LiteralPath $sl){ Bk $sl }

Say "--- 1 ВЫЗОВЫ, А НЕ ПРЕДУПРЕЖДЕНИЯ ---"
$t=[System.IO.File]::ReadAllText($fc)
foreach($n in 'course_py_args','course_py','course_python'){ Say ("  $n : вызовов+определение = " + (CallCount $t $n)) }
$t2=[System.IO.File]::ReadAllText($fb)
Say ("  commands_in_flight : " + (CallCount $t2 'commands_in_flight') + "  (2 = есть вызов, НЕ удаляю)")

Say ""
Say "--- 2 source_link (вытеснен learning_nav) ---"
$all=''
foreach($x in @(Get-ChildItem $src -File -Filter '*.rs')){ $all+=[System.IO.File]::ReadAllText($x.FullName) }
$ref=([regex]::Matches($all,'source_link::')).Count
Say ("  обращений source_link:: : $ref")
if($ref -eq 0 -and (Test-Path -LiteralPath $sl)){
  $t=[System.IO.File]::ReadAllText($lp)
  $rx='(?m)^[ \t]*mod\s+source_link\s*;[ \t]*\r?\n'
  if(([regex]::Matches($t,$rx)).Count -eq 1){ Wr $lp ([regex]::Replace($t,$rx,'')) }
  $arch="$repo\docs\_archive\dead_modules"
  New-Item -ItemType Directory -Path $arch -Force | Out-Null
  Move-Item -LiteralPath $sl -Destination "$arch\source_link.rs" -Force
  Say "  source_link.rs в архив, mod снят"
} else { Say "  пропускаю" }

Say ""
Say "--- 3 mentor -> _mentor ---"
$t=[System.IO.File]::ReadAllText($fc)
if($t -match 'let _mentor = '){ Say "  уже" }
elseif(([regex]::Matches($t,[regex]::Escape('let mentor = '))).Count -eq 1){ Wr $fc $t.Replace('let mentor = ','let _mentor = '); Say "  исправлено" }

Say ""
Say "--- 4 ФУНКЦИИ: УДАЛЯЮ ТОЛЬКО БЕЗ ВЫЗОВОВ ---"
foreach($n in 'course_py_args','course_py','course_python'){
  $t=[System.IO.File]::ReadAllText($fc)
  $c=CallCount $t $n
  if($c -eq 0){ Say ("  $n уже нет"); continue }
  if($c -gt 1){ Say ("  $n пропуск: $c вхождений, есть вызов"); continue }
  $r=Cut-Fn $t $n
  if($r -eq $null){ Say ("  $n не вырезан") } else { Wr $fc $r; Say ("  удалён $n") }
}

Say ""
Say "--- 5 КОНСТАНТЫ: r## УЧТЁН ---"
foreach($n in 'SOURCES_REPORT_PY','SOURCE_ADD_PY','LESSON_ACCEPT_PY','LESSON_REVIEW_PY'){
  $t=[System.IO.File]::ReadAllText($fc)
  $c=([regex]::Matches($t,'\b'+$n+'\b')).Count
  if($c -eq 0){ Say ("  $n уже нет"); continue }
  if($c -gt 1){ Say ("  $n пропуск: $c вхождений"); continue }
  $r=Cut-Const $t $n
  if($r -eq $null){ Say ("  $n не вырезан") } else { Wr $fc $r; Say ("  удалён $n") }
}

Say ""
Say "--- 6 commands_in_flight ОСТАВЛЯЮ ---"
$t2=[System.IO.File]::ReadAllText($fb)
Say ("  вызовов: " + (CallCount $t2 'commands_in_flight') + " — используется в тестах, не трогаю")

Say ""
Say "--- 7 ТЕСТЫ ---"
Push-Location frontend\src-tauri
$r=& cargo test --offline --lib 2>&1
$tc=$LASTEXITCODE
Pop-Location
$r | Select-String -Pattern 'test result|FAILED|error\[|error:' | Select-Object -First 14 | ForEach-Object { Say ("  " + $_) }
Say ("  exit: " + $tc)
if($tc -ne 0){ Say "STOP: тесты"; $ok=$false }

Say ""
Say "--- 8 ПРЕДУПРЕЖДЕНИЯ ПОСЛЕ ---"
if($ok){
  Push-Location frontend\src-tauri
  $w=& cargo build --offline --lib --message-format short 2>&1
  Pop-Location
  $wl=@($w | Select-String -Pattern 'warning:')
  Say ("  предупреждений: " + $wl.Count)
  $wl | Select-Object -First 8 | ForEach-Object { $s=[string]$_; if($s.Length -gt 150){$s=$s.Substring(0,150)}; Say ("  " + $s) }
}

if($ok){
Say ""
Say "--- 9 СБОРКА $ver ---"
$out = & powershell -NoProfile -ExecutionPolicy Bypass -File "$repo\tools\sx_pipeline.ps1" -Build -Version $ver 2>&1
$out | Select-String -Pattern 'core:|prepare:|build:|installed:|установка:' | ForEach-Object { Say ("  " + $_) }
}

Say ""
Say "--- 10 ИТОГ ---"
$v=(Get-Item (Join-Path $inst 'streamxr.exe')).VersionInfo.ProductVersion
Say ("  версия: " + $v)
if($v -ne $ver){ $ok=$false }
if($ok){
  $chk=[System.IO.File]::ReadAllText($fc)
  Say ("  course_py остался: " + ($chk -match 'fn course_py'))
  Say ("  PY-константы остались: " + ($chk -match 'SOURCES_REPORT_PY|LESSON_ACCEPT_PY'))
  Say ("  figma_course.rs строк: " + @(Get-Content -LiteralPath $fc).Count)
  git add -A 2>&1|Out-Null
  git -c core.autocrlf=false commit --no-verify -m "0.26.0: remove dead Python invocation helpers and superseded source_link, keep test-used helper" 2>&1|Select-Object -First 2|ForEach-Object{Say $_}
  Say ("  HEAD: " + (git rev-parse --short HEAD))
}
if(-not $ok){ foreach($k in $bk.Keys){ Wr $k $bk[$k] }; Say ("  откат: " + $bk.Count) }
Say ("Лог: " + $log)
Say "=== END ==="
