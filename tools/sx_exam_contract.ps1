$ErrorActionPreference='Continue'
[Console]::OutputEncoding=[System.Text.Encoding]::UTF8
$repo='D:\XR\StreamXR'; Set-Location $repo
$inst="$env:LOCALAPPDATA\Programs\StreamXR"
$quar='D:\XR\_StreamXR_quarantine'
$log="$env:USERPROFILE\Desktop\sx_exam_contract.txt"
function Say($s){ $t=[string]$s; Write-Host $t; Add-Content -Path $log -Value $t -Encoding UTF8 }
function Range($path,$from,$to,$title){
  Say ("--- " + $title + " ---")
  if(-not (Test-Path -LiteralPath $path)){ Say "  файла нет"; return }
  $l=Get-Content -LiteralPath $path -Encoding UTF8
  $a=[Math]::Max(0,$from-1); $b=[Math]::Min($to-1,$l.Count-1)
  for($i=$a;$i -le $b;$i++){ "{0,5}: {1}" -f ($i+1), $l[$i] | ForEach-Object { Say $_ } }
}
Set-Content -Path $log -Value ("=== SX EXAM CONTRACT " + (Get-Date -f 'dd.MM HH:mm:ss') + " ===") -Encoding UTF8
$code="$repo\figma-bridge\code.js"
$pipe="$repo\frontend\src\pipeline.js"

Range $code 1006 1111 "1 СПИСОК ВИДОВ, СПЕЦИФИКАЦИЯ, КВИТАНЦИЯ"
Say ""
Range $code 1112 1163 "2 ПЕРЕМЕННЫЕ: changeExamVariable"
Say ""
Range $code 1164 1200 "3 applyExam: НАЧАЛО"
Say ""
Range $code 1258 1300 "4 ownedExamFrame, resizeExam, observeExam"
Say ""
Range $code 1301 1340 "5 ДИСПЕТЧЕР ИНСТРУМЕНТОВ"
Say ""
Range $pipe 1160 1215 "6 РЕЕСТР ИНСТРУМЕНТОВ ВО ФРОНТЕ"

Say ""
Say "--- 7 РАЗМЕР УСТАНОВКИ ---"
if(Test-Path -LiteralPath $inst){
  foreach($d in @(Get-ChildItem -LiteralPath $inst -Directory -EA SilentlyContinue)){
    $sz=(Get-ChildItem -LiteralPath $d.FullName -Recurse -File -EA SilentlyContinue | Measure-Object -Property Length -Sum).Sum
    Say ("  " + $d.Name + " : " + [math]::Round($sz/1MB,1) + " MB")
  }
  $prof="$inst\data\profile"
  if(Test-Path -LiteralPath $prof){
    foreach($d in @(Get-ChildItem -LiteralPath $prof -Directory -EA SilentlyContinue)){
      $sz=(Get-ChildItem -LiteralPath $d.FullName -Recurse -File -EA SilentlyContinue | Measure-Object -Property Length -Sum).Sum
      if($sz -gt 50MB){ Say ("    profile\" + $d.Name + " : " + [math]::Round($sz/1MB,1) + " MB") }
    }
  }
  $baks=@(Get-ChildItem -LiteralPath $inst -File -Filter 'streamxr.exe.bak_*' -EA SilentlyContinue)
  Say ("  резервных exe: " + $baks.Count + " , " + [math]::Round((($baks|Measure-Object -Property Length -Sum).Sum)/1MB,1) + " MB")
}

Say ""
Say "--- 8 СМОУК-ВОРКСПЕЙСЫ В РЕПОЗИТОРИИ ---"
$work="$repo\work"
if(Test-Path -LiteralPath $work){
  $ws=@(Get-ChildItem -LiteralPath $work -Directory -EA SilentlyContinue)
  Say ("  воркспейсов: " + $ws.Count)
  $tot=0
  foreach($d in $ws){
    $sz=(Get-ChildItem -LiteralPath $d.FullName -Recurse -File -EA SilentlyContinue | Measure-Object -Property Length -Sum).Sum
    $tot+=$sz
    Say ("  " + $d.Name + " : " + [math]::Round($sz/1MB,1) + " MB , " + $d.LastWriteTime.ToString('dd.MM HH:mm'))
  }
  Say ("  всего work: " + [math]::Round($tot/1MB,1) + " MB")
}

Say ""
Say "--- 9 ЧИСТКА: ТОЛЬКО ДОКАЗАННОЕ ---"
$freed=0
$baks=@(Get-ChildItem -LiteralPath $inst -File -Filter 'streamxr.exe.bak_*' -EA SilentlyContinue | Sort-Object LastWriteTime -Descending | Select-Object -Skip 1)
foreach($b in $baks){ $freed+=$b.Length; Remove-Item -LiteralPath $b.FullName -Force -EA SilentlyContinue }
Say ("  удалено старых копий exe: " + $baks.Count + " , " + [math]::Round($freed/1MB,1) + " MB")
if(Test-Path -LiteralPath $work){
  $stamp=Get-Date -f 'yyyyMMdd_HHmmss'
  $dest="$quar\work_$stamp"
  $stale=@(Get-ChildItem -LiteralPath $work -Directory -EA SilentlyContinue | Where-Object { $_.LastWriteTime -lt (Get-Date).AddHours(-6) })
  if($stale.Count -gt 0){
    New-Item -ItemType Directory -Path $dest -Force | Out-Null
    foreach($d in $stale){ Move-Item -LiteralPath $d.FullName -Destination "$dest\$($d.Name)" -Force -EA SilentlyContinue }
    Say ("  смоук-воркспейсов в карантин: " + $stale.Count + " -> " + $dest)
  }
  if($stale.Count -eq 0){ Say "  свежих смоук-воркспейсов нет, ничего не переношу" }
}
$after=[math]::Round(((Get-ChildItem -LiteralPath $inst -Recurse -File -EA SilentlyContinue | Measure-Object -Property Length -Sum).Sum)/1MB,1)
Say ("  установка после чистки: $after MB")

Say ""
Say "--- 10 ПРЕДУПРЕЖДЕНИЯ КОМПИЛЯТОРА ---"
Push-Location frontend\src-tauri
$w=& cargo build --offline --lib --message-format short 2>&1
Pop-Location
$wl=@($w | Select-String -Pattern 'warning:' | Select-Object -First 14)
Say ("  предупреждений: " + $wl.Count)
$wl | ForEach-Object { $s=[string]$_; if($s.Length -gt 160){$s=$s.Substring(0,160)}; Say ("  " + $s) }
Say ("Лог: " + $log)
Say "=== END ==="
