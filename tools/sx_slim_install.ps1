$ErrorActionPreference='Continue'
[Console]::OutputEncoding=[System.Text.Encoding]::UTF8
$inst="$env:LOCALAPPDATA\Programs\StreamXR"
$data=Join-Path $inst 'data'
$arch="D:\XR\_sx_install_archive_" + (Get-Date -f yyyyMMdd_HHmmss)
$log="$env:USERPROFILE\Desktop\sx_slim_install.txt"
function Say($s){ $t=[string]$s; Write-Host $t; Add-Content -Path $log -Value $t -Encoding UTF8 }
Set-Content -Path $log -Value ("=== SX SLIM " + (Get-Date -f 'dd.MM HH:mm:ss') + " ===") -Encoding UTF8
function MB($b){ [math]::Round($b/1MB,1) }
Say "--- 1 КТО СЪЕЛ 16 ГБ ---"
$all=@(Get-ChildItem -LiteralPath $data -Recurse -File -Force -EA SilentlyContinue)
$g=@{}
foreach($x in $all){
  $rel=$x.FullName.Substring($data.Length+1)
  $p=$rel -split '\\'
  $key=if($p.Count -ge 2){ $p[0]+'\'+$p[1] } else { $p[0] }
  if(-not $g.ContainsKey($key)){ $g[$key]=@{n=0;b=0} }
  $g[$key].n++
  $g[$key].b+=$x.Length
}
$g.GetEnumerator() | Sort-Object { $_.Value.b } -Descending | Select-Object -First 14 | ForEach-Object {
  Say ("  " + $_.Key + "   " + $_.Value.n + " ф   " + (MB $_.Value.b) + " MB")
}
Say ""
Say "--- 2 САМЫЕ КРУПНЫЕ ФАЙЛЫ ---"
$all | Sort-Object Length -Descending | Select-Object -First 10 | ForEach-Object {
  Say ("  " + (MB $_.Length) + " MB   " + $_.FullName.Substring($data.Length+1))
}
Say ""
Say "--- 3 ГЕНЕРАЦИИ КУРСА ---"
$rt=Join-Path $data 'profile\runtime\figma-course'
$cm=Join-Path $inst 'resources\figma-course\course-files.json'
$cur=if(Test-Path -LiteralPath $cm){ (Get-FileHash -LiteralPath $cm -Algorithm SHA256).Hash.ToLower() } else { '' }
Say ("  актуальная: " + $cur)
$gens=@(Get-ChildItem -LiteralPath $rt -Directory -EA SilentlyContinue)
foreach($d in $gens){
  $sz=0; foreach($x in @(Get-ChildItem -LiteralPath $d.FullName -Recurse -File -Force -EA SilentlyContinue)){ $sz+=$x.Length }
  $mark=if($d.Name -eq $cur){'ТЕКУЩАЯ'}else{'старая'}
  Say ("  " + $d.Name.Substring(0,12) + "…  " + (MB $sz) + " MB  " + $mark)
}
Say ""
Say "--- 4 ЗАКРЫВАЮ ПРИЛОЖЕНИЕ ---"
Get-Process -Name @('streamxr','streamxr-figma-startup','streamxr-watch') -EA SilentlyContinue | Stop-Process -Force -EA SilentlyContinue
Start-Sleep 3
New-Item -ItemType Directory -Path $arch -Force | Out-Null
Say ("  архив: " + $arch)
Say ""
Say "--- 5 ПЕРЕНОС МОЕГО МУСОРА ---"
$moved=0; $freed=0
$baks=@(Get-ChildItem -LiteralPath $inst -File -Filter 'streamxr.exe.bak_*' -EA SilentlyContinue | Sort-Object LastWriteTime -Descending)
Say ("  exe-бэкапов: " + $baks.Count + " (новейший оставляю)")
foreach($x in @($baks | Select-Object -Skip 1)){
  $sz=$x.Length
  Move-Item -LiteralPath $x.FullName (Join-Path $arch $x.Name) -Force -EA SilentlyContinue
  if(-not(Test-Path -LiteralPath $x.FullName)){ $moved++; $freed+=$sz; Say ("  перенесён: " + $x.Name) }
}
foreach($n in @('_nested_20261204_150013','course-files.json.bak_20261204_150013')){
  $p=Join-Path $inst $n
  if(Test-Path -LiteralPath $p){
    $sz=0; if((Get-Item -LiteralPath $p).PSIsContainer){ foreach($x in @(Get-ChildItem -LiteralPath $p -Recurse -File -Force -EA SilentlyContinue)){ $sz+=$x.Length } } else { $sz=(Get-Item -LiteralPath $p).Length }
    Move-Item -LiteralPath $p (Join-Path $arch $n) -Force -EA SilentlyContinue
    if(-not(Test-Path -LiteralPath $p)){ $moved++; $freed+=$sz; Say ("  перенесён: " + $n) }
  }
}
Say ""
Say "--- 6 СТАРЫЕ ГЕНЕРАЦИИ КУРСА ---"
foreach($d in $gens){
  if($d.Name -ne $cur){
    $sz=0; foreach($x in @(Get-ChildItem -LiteralPath $d.FullName -Recurse -File -Force -EA SilentlyContinue)){ $sz+=$x.Length }
    Move-Item -LiteralPath $d.FullName (Join-Path $arch ('gen_'+$d.Name)) -Force -EA SilentlyContinue
    if(-not(Test-Path -LiteralPath $d.FullName)){ $moved++; $freed+=$sz; Say ("  перенесена: " + $d.Name.Substring(0,12) + "…") }
  }
}
Say ("  ИТОГО перенесено: " + $moved + " объектов, " + (MB $freed) + " MB")
Say ""
Say "--- 7 РАЗМЕР ПОСЛЕ ---"
$sum=0; foreach($x in @(Get-ChildItem -LiteralPath $inst -Recurse -File -Force -EA SilentlyContinue)){ $sum+=$x.Length }
Say ("  установка: " + (MB $sum) + " MB")
Say ""
Say "--- 8 ЗАПУСК ---"
Start-Process (Join-Path $inst 'streamxr.exe')
Start-Sleep 14
Say ("  port 8766: " + (Test-NetConnection 127.0.0.1 -Port 8766 -WarningAction SilentlyContinue).TcpTestSucceeded)
Say ("  генераций осталось: " + @(Get-ChildItem -LiteralPath $rt -Directory -EA SilentlyContinue).Count)
Say ("Лог: " + $log)
Say "=== END ==="
