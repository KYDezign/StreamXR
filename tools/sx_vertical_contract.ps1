$ErrorActionPreference='Continue'
[Console]::OutputEncoding=[System.Text.Encoding]::UTF8
$repo='D:\XR\StreamXR'
$log="$env:USERPROFILE\Desktop\sx_vertical_contract.txt"
function Say($s){ $t=[string]$s; Write-Host $t; Add-Content -Path $log -Value $t -Encoding UTF8 }
function Range($path,$from,$to,$title){
  Say ("--- " + $title + " ---")
  if(-not (Test-Path -LiteralPath $path)){ Say "  файла нет"; return }
  $l=Get-Content -LiteralPath $path -Encoding UTF8
  Say ("  всего строк: " + $l.Count)
  $a=[Math]::Max(0,$from-1); $b=[Math]::Min($to-1,$l.Count-1)
  for($i=$a;$i -le $b;$i++){ "{0,5}: {1}" -f ($i+1), $l[$i] | ForEach-Object { Say $_ } }
}
Set-Content -Path $log -Value ("=== SX VERTICAL CONTRACT " + (Get-Date -f 'dd.MM HH:mm:ss') + " ===") -Encoding UTF8
$code="$repo\figma-bridge\code.js"
$pr="$repo\streamxr\runtime\figma_course_practice.py"
$ik="$repo\streamxr\runtime\figma_course_intake.py"
$ls="$repo\frontend\src-tauri\src\lesson_score.rs"

Range $code 1200 1258 "1 applyExam: СОЗДАНИЕ ДЕТЕЙ И МЕТОК"
Say ""
Range $ik 11 40 "2 intake: CAPACITY, MATCHES, LESSONS"
Say ""
Range $pr 65 150 "3 practice: check_spec, mcp, submit, receipt, geometry"
Say ""
Range $pr 266 336 "4 practice: valid_nodes, measurements, complete_exam"

Say ""
Say "--- 5 lesson_score: КАК ВЫБИРАЮТСЯ КРИТЕРИИ ---"
if(Test-Path -LiteralPath $ls){
  $l=Get-Content -LiteralPath $ls -Encoding UTF8
  Say ("  всего строк: " + $l.Count)
  $m=@(Select-String -LiteralPath $ls -Pattern 'fn |auto-layout|text\.reflow|shared-color|grid-resize|shared_variable|text_reflow|grid_resize|technique|kind' -Encoding UTF8 -EA SilentlyContinue)
  Say ("  совпадений: " + $m.Count)
  $m | Select-Object -First 45 | ForEach-Object {
    $s=$_.Line.Trim(); if($s.Length -gt 160){$s=$s.Substring(0,160)}
    Say ("  " + $_.LineNumber + ": " + $s)
  }
}

Say ""
Say "--- 6 ГДЕ ПЛАГИН ЛЕЖИТ ДЛЯ ФИГМЫ ---"
$mf="$repo\figma-bridge\manifest.json"
Say ("  манифест: " + (Test-Path -LiteralPath $mf))
$dir=Split-Path $mf
foreach($x in @(Get-ChildItem -LiteralPath $dir -File -EA SilentlyContinue)){
  Say ("  " + $x.Name + " : " + [math]::Round($x.Length/1KB,1) + " KB , " + $x.LastWriteTime.ToString('dd.MM HH:mm'))
}
Say ("Лог: " + $log)
Say "=== END ==="
