$repo='D:\XR\StreamXR'
$log="$env:USERPROFILE\Desktop\sx_read_practice.txt"
function Say($s){ $t=[string]$s; Write-Host $t; Add-Content -Path $log -Value $t -Encoding UTF8 }
Set-Content -Path $log -Value ("=== READ PRACTICE " + (Get-Date -f 'HH:mm:ss') + " ===") -Encoding UTF8
$rt="$repo\streamxr\runtime"
foreach($n in 'figma_course_practice.py','figma_course_intake.py'){
  $p=Join-Path $rt $n
  Say ("--- " + $n + " : " + (Test-Path -LiteralPath $p) + " ---")
  if(Test-Path -LiteralPath $p){
    $l=Get-Content -LiteralPath $p -Encoding UTF8
    Say ("  строк: " + $l.Count)
    $m=@(Select-String -LiteralPath $p -Pattern '^def |^MATCHES|^LESSONS|^CAPACITY|practice_targets|waiting_for|exam_apply|exam_observe|capability_requests' -Encoding UTF8 -EA SilentlyContinue)
    foreach($h in $m){
      $s=$h.Line.Trim(); if($s.Length -gt 160){$s=$s.Substring(0,160)}
      Say ("  " + $h.LineNumber + ": " + $s)
    }
  }
}
Say ("Лог: " + $log)
