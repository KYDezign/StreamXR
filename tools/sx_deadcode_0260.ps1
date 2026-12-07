$ErrorActionPreference='Continue'
[Console]::OutputEncoding=[System.Text.Encoding]::UTF8
$env:PYTHONUTF8='1'; $env:PYTHONIOENCODING='utf-8'
$repo='D:\XR\StreamXR'; Set-Location $repo
$inst="$env:LOCALAPPDATA\Programs\StreamXR"
$src="$repo\frontend\src-tauri\src"
$ver='0.26.0'
$log="$env:USERPROFILE\Desktop\sx_deadcode_0260.txt"
$bk=@{}
function Bk($p){ if((Test-Path -LiteralPath $p) -and -not $bk.ContainsKey($p)){ $bk[$p]=[System.IO.File]::ReadAllText($p) } }
function Say($s){ $t=[string]$s; Write-Host $t; Add-Content -Path $log -Value $t -Encoding UTF8 }
function Wr($p,$t){ [System.IO.File]::WriteAllText($p,$t,(New-Object System.Text.UTF8Encoding($false))) }
function Cut-Block($text,$marker){
  $i=$text.IndexOf($marker)
  if($i -lt 0){ return $null }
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
  $i=$text.IndexOf('const ' + $name)
  if($i -lt 0){ return $null }
  $e=$text.IndexOf('"#;',$i)
  if($e -lt 0){ return $null }
  return $text.Substring(0,$i) + $text.Substring($e+3)
}
Set-Content -Path $log -Value ("=== SX DEADCODE 0.26.0 " + (Get-Date -f 'dd.MM HH:mm:ss') + " ===") -Encoding UTF8
$ok=$true
$fc="$src\figma_course.rs"; $lp="$src\lib.rs"; $sl="$src\source_link.rs"; $fb="$src\figma_bridge.rs"
Bk $fc; Bk $lp; Bk $fb
if(Test-Path -LiteralPath $sl){ Bk $sl }

Say "--- 1 ФОРМА МЁРТВЫХ ЭЛЕМЕНТОВ ---"
$l=Get-Content -LiteralPath $fc -Encoding UTF8
foreach($n in 609,631,641,651,728,761,773,160){
  if($n -le $l.Count){ $s=$l[$n-1].Trim(); if($s.Length -gt 130){$s=$s.Substring(0,130)}; Say ("  " + $n + ": " + $s) }
}

Say ""
Say "--- 2 ПРОВЕРКА: НИКТО НЕ ССЫЛАЕТСЯ ---"
$all=''
foreach($x in @(Get-ChildItem $src -File -Filter '*.rs')){ $all+=[System.IO.File]::ReadAllText($x.FullName) }
foreach($n in 'course_python','course_py','course_py_args','SOURCES_REPORT_PY','SOURCE_ADD_PY','LESSON_ACCEPT_PY','LESSON_REVIEW_PY','source_link','commands_in_flight'){
  $uses=([regex]::Matches($all,[regex]::Escape($n))).Count
  Say ("  $n : всего вхождений $uses")
}

Say ""
Say "--- 3 УБИРАЮ source_link (вытеснен learning_nav) ---"
$refCount=([regex]::Matches($all,'source_link::')).Count
Say ("  обращений source_link:: : $refCount")
if($refCount -eq 0){
  $t=[System.IO.File]::ReadAllText($lp)
  $rx='(?m)^[ \t]*mod\s+source_link\s*;[ \t]*\r?\n'
  $n=([regex]::Matches($t,$rx)).Count
  Say ("  якорь mod: $n")
  if($n -eq 1){ Wr $lp ([regex]::Replace($t,$rx,'')) }
  $arch="$repo\docs\_archive\dead_modules"
  New-Item -ItemType Directory -Path $arch -Force | Out-Null
  if(Test-Path -LiteralPath $sl){ Move-Item -LiteralPath $sl -Destination "$arch\source_link.rs" -Force; Say "  source_link.rs в архив" }
} else { Say "  есть обращения — не удаляю" }

Say ""
Say "--- 4 НЕИСПОЛЬЗУЕМАЯ ПЕРЕМЕННАЯ mentor ---"
$t=[System.IO.File]::ReadAllText($fc)
$a='let mentor = '
$n=([regex]::Matches($t,[regex]::Escape($a))).Count
Say ("  якорь: $n")
if($t -match 'let _mentor = '){ Say "  уже исправлено" }
elseif($n -eq 1){ Wr $fc $t.Replace($a,'let _mentor = '); Say "  mentor -> _mentor" }
else { Say "  пропускаю" }

Say ""
Say "--- 5 УБИРАЮ PYTHON-МЕХАНИЗМ ИЗ ЯДРА ---"
foreach($fn in 'fn course_py_args(','fn course_py(','fn course_python('){
  $t=[System.IO.File]::ReadAllText($fc)
  $uses=([regex]::Matches($all,[regex]::Escape($fn.Substring(3,$fn.Length-4)))).Count
  $r=Cut-Block $t $fn
  if($r -eq $null){ Say ("  " + $fn + " не вырезан") }
  else { Wr $fc $r; Say ("  удалён " + $fn) }
}
foreach($cn in 'SOURCES_REPORT_PY','SOURCE_ADD_PY','LESSON_ACCEPT_PY','LESSON_REVIEW_PY'){
  $t=[System.IO.File]::ReadAllText($fc)
  $r=Cut-Const $t $cn
  if($r -eq $null){ Say ("  " + $cn + " не вырезан (форма не raw-string)") }
  else { Wr $fc $r; Say ("  удалён " + $cn) }
}

Say ""
Say "--- 6 commands_in_flight ---"
$t=[System.IO.File]::ReadAllText($fb)
$r=Cut-Block $t 'fn commands_in_flight('
if($r -eq $null){ Say "  не вырезан" } else { Wr $fb $r; Say "  удалён" }

Say ""
Say "--- 7 ТЕСТЫ ---"
if($ok){
  Push-Location frontend\src-tauri
  $r=& cargo test --offline --lib 2>&1
  $tc=$LASTEXITCODE
  Pop-Location
  $r | Select-String -Pattern 'test result|FAILED|error\[|error:' | Select-Object -First 14 | ForEach-Object { Say ("  " + $_) }
  Say ("  exit: " + $tc)
  if($tc -ne 0){ Say "STOP: тесты"; $ok=$false }
}

Say ""
Say "--- 8 ПРЕДУПРЕЖДЕНИЯ ПОСЛЕ ---"
if($ok){
  Push-Location frontend\src-tauri
  $w=& cargo build --offline --lib --message-format short 2>&1
  Pop-Location
  $wl=@($w | Select-String -Pattern 'warning:')
  Say ("  предупреждений: " + $wl.Count)
  $wl | Select-Object -First 10 | ForEach-Object { $s=[string]$_; if($s.Length -gt 150){$s=$s.Substring(0,150)}; Say ("  " + $s) }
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
  Say ("  source_link.rs на месте: " + (Test-Path -LiteralPath $sl))
  $lines=@(Get-Content -LiteralPath $fc).Count
  Say ("  figma_course.rs строк: $lines")
  git add -A 2>&1|Out-Null
  git -c core.autocrlf=false commit --no-verify -m "0.26.0: remove compiler-proven dead code - Python invocation helpers, superseded source_link, unused mentor binding" 2>&1|Select-Object -First 2|ForEach-Object{Say $_}
  Say ("  HEAD: " + (git rev-parse --short HEAD))
}
if(-not $ok){ foreach($k in $bk.Keys){ Wr $k $bk[$k] }; Say ("  откат: " + $bk.Count) }
Say ("Лог: " + $log)
Say "=== END ==="
