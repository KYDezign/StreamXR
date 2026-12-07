$ErrorActionPreference='Continue'
[Console]::OutputEncoding=[System.Text.Encoding]::UTF8
$repo='D:\XR\StreamXR'; Set-Location $repo
$log="$env:USERPROFILE\Desktop\sx_adapter_contract.txt"
$bk=@{}
function Bk($p){ if((Test-Path -LiteralPath $p) -and -not $bk.ContainsKey($p)){ $bk[$p]=[System.IO.File]::ReadAllText($p) } }
function Say($s){ $t=[string]$s; Write-Host $t; Add-Content -Path $log -Value $t -Encoding UTF8 }
function Wr($p,$t){ [System.IO.File]::WriteAllText($p,$t,(New-Object System.Text.UTF8Encoding($false))) }
function Range($path,$from,$to,$title){
  Say ("--- " + $title + " ---")
  if(-not (Test-Path -LiteralPath $path)){ Say "  файла нет"; return }
  $l=Get-Content -LiteralPath $path -Encoding UTF8
  Say ("  всего строк: " + $l.Count)
  $a=[Math]::Max(0,$from-1); $b=[Math]::Min($to-1,$l.Count-1)
  for($i=$a;$i -le $b;$i++){ "{0,5}: {1}" -f ($i+1), $l[$i] | ForEach-Object { Say $_ } }
}
Set-Content -Path $log -Value ("=== SX ADAPTER CONTRACT " + (Get-Date -f 'dd.MM HH:mm:ss') + " ===") -Encoding UTF8
$rt="$repo\streamxr\runtime"
$pr="$rt\figma_course_practice.py"
$ik="$rt\figma_course_intake.py"
$ls="$repo\frontend\src-tauri\src\lesson_score.rs"

Say "--- 1 КАКИЕ АДАПТЕРЫ ЕСТЬ ---"
foreach($x in @(Get-ChildItem $rt -File -Filter '*.py' -EA SilentlyContinue | Sort-Object Name)){
  $n=@(Get-Content -LiteralPath $x.FullName -EA SilentlyContinue).Count
  Say ("  " + $x.Name + " : " + $n)
}

Say ""
$vp="$rt\figma_course_variables.py"
if(-not (Test-Path -LiteralPath $vp)){
  $cand=@(Get-ChildItem $rt -File -Filter '*variable*.py' -EA SilentlyContinue)
  if($cand.Count -gt 0){ $vp=$cand[0].FullName }
}
Range $vp 1 200 "2 ЭТАЛОННЫЙ АДАПТЕР variables"
Say ""
Range $pr 445 478 "3 ensure_capability: СЕМЬЯ И ШЛЮЗ"
Say ""
Range $pr 545 605 "4 step: КАК СОБИРАЕТСЯ spec"
Say ""
Range $ik 87 134 "5 route_source и source_note"
Say ""
Range $ls 101 123 "6 score_variable: КРИТЕРИИ"

Say ""
Say "--- 7 ЧИНЮ КРОКОЗЯБРЫ В ПАЙПЛАЙНЕ ---"
$pp="$repo\tools\sx_pipeline.ps1"; Bk $pp
$t=[System.IO.File]::ReadAllText($pp)
Say ("  PYTHONIOENCODING уже задан: " + ($t -match 'PYTHONIOENCODING'))
Say ("  PYTHONUTF8 уже задан: " + ($t -match 'PYTHONUTF8'))
if($t -notmatch 'PYTHONIOENCODING'){
  $m=[regex]::Match($t,'(?m)^\$ErrorActionPreference[^\r\n]*\r?\n')
  if($m.Success){
    $ins="`$env:PYTHONIOENCODING='utf-8'`n`$env:PYTHONUTF8='1'`n"
    Wr $pp ($t.Substring(0,$m.Index+$m.Length)+$ins+$t.Substring($m.Index+$m.Length))
    Say "  кодировка вывода Python задана"
  } else {
    Wr $pp ("`$env:PYTHONIOENCODING='utf-8'`n`$env:PYTHONUTF8='1'`n"+$t)
    Say "  кодировка добавлена в начало"
  }
} else { Say "  уже есть" }
$chk=[System.IO.File]::ReadAllText($pp)
Say ("  проверка: " + ($chk -match 'PYTHONIOENCODING'))

Say ""
Say "--- 8 ПРОБА КОДИРОВКИ ---"
$py=@('import sys','print("проверка вывода: приёмка выполнена")','print("stdout encoding:",sys.stdout.encoding)')
$tmp=Join-Path $env:TEMP 'sx_enc.py'
[System.IO.File]::WriteAllLines($tmp,$py,(New-Object System.Text.UTF8Encoding($false)))
$env:PYTHONIOENCODING='utf-8'; $env:PYTHONUTF8='1'
& python $tmp 2>&1 | ForEach-Object { Say ("  " + $_) }
Say ("Лог: " + $log)
Say "=== END ==="
