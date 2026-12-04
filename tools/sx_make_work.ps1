$ErrorActionPreference='Continue'
$repo='D:\XR\StreamXR'; Set-Location $repo
$log="$env:USERPROFILE\Desktop\sx_make_work.txt"
function Say($s){ $t=[string]$s; Write-Host $t; Add-Content -Path $log -Value $t -Encoding UTF8 }
Set-Content -Path $log -Value ("=== SX MAKE WORK " + (Get-Date -f 'dd.MM HH:mm:ss') + " ===") -Encoding UTF8
$ok=$true

Say "--- 1. Git: переход на линию 0.17 ---"
git stash push -u -m "sx-before-017-fix" 2>&1 | ForEach-Object { Say $_ }
git fetch --all --prune 2>&1 | ForEach-Object { Say $_ }
$br='streamxr/design-system-20261203'
git switch $br 2>&1 | ForEach-Object { Say $_ }
if($LASTEXITCODE -ne 0){ git switch -c $br --track ("origin/"+$br) 2>&1 | ForEach-Object { Say $_ } }
git pull --ff-only 2>&1 | ForEach-Object { Say $_ }
Say ("branch: " + (git rev-parse --abbrev-ref HEAD))
$confPath="$repo\frontend\src-tauri\tauri.conf.json"
$ver=((Get-Content $confPath -Raw -Encoding UTF8)|ConvertFrom-Json).version
Say ("version: " + $ver)
if($ver -notlike '0.17*'){ Say "STOP: версия не 0.17.x"; $ok=$false }

if($ok){
Say ""
Say "--- 2. Белый список SHELL_ALLOW ---"
$lib="$repo\frontend\src-tauri\src\lib.rs"
$raw=Get-Content $lib -Raw -Encoding UTF8
$rx='(?s)const\s+SHELL_ALLOW\s*:\s*\[&str;\s*(\d+)\]\s*=\s*\[(.*?)\];'
$m=[regex]::Match($raw,$rx)
if(-not $m.Success){ Say "STOP: SHELL_ALLOW не найден"; $ok=$false }
else{
 $have=@([regex]::Matches($m.Groups[2].Value,'"([^"]+)"')|ForEach-Object{$_.Groups[1].Value})
 Say ("было: " + $have.Count)
 $want=@('python verify_python.py','python programs.py','python check_project.py','python backlog.py','python -m py_compile','python dev_release.py','python repo_hygiene.py','python ai_harness.py','python mistakes.py','python stream_self.py','python stream_selfknowledge.py','python auto_builder.py','python stream_status.py','python repo_warden.py','python -m pytest','python -V','python -m pip','git status','git log','git diff','git fetch','git rev-parse','git branch','git show','git add','git commit','cargo check','cargo test','cargo build','npm run')
 $all=@($have); foreach($w in $want){ if($all -notcontains $w){ $all+=$w } }
 Copy-Item $lib ($lib + ".bak_" + (Get-Date -f yyyyMMdd_HHmmss))
 $body=($all|ForEach-Object{ '    "' + $_ + '",' }) -join "`r`n"
 $decl="const SHELL_ALLOW: [&str; " + $all.Count + "] = [`r`n" + $body + "`r`n];"
 $new=$raw.Substring(0,$m.Index)+$decl+$raw.Substring($m.Index+$m.Length)
 [System.IO.File]::WriteAllText($lib,$new,(New-Object System.Text.UTF8Encoding($false)))
 Say ("стало: " + $all.Count)
}}

if($ok){
Say ""
Say "--- 3. Контролёр verify_python.py ---"
$vp="$repo\verify_python.py"
$v=Get-Content $vp -Raw -Encoding UTF8
if($v -match '_sx_filtered_glob|SX_SKIP_NON_PRODUCT_PY_DIRS|SX_SKIP_TREE'){
  Copy-Item $vp ($vp + ".old_" + (Get-Date -f yyyyMMdd_HHmmss))
  $lines=Get-Content $vp -Encoding UTF8
  $keep=New-Object System.Collections.Generic.List[string]
  $skipBlock=$false
  foreach($ln in $lines){
    if($ln -match '^# SX_SKIP_NON_PRODUCT_PY_DIRS|^# SX_SKIP_TREE'){ $skipBlock=$true; continue }
    if($skipBlock){ if($ln -match '^# END SX_SKIP|^def project_files|^SKIP\s*='){ $skipBlock=$false } else { continue } }
    if($ln -match '_sx_bad\(p\)|SX_BAD_PARTS|_sx_filtered|_sx_original'){ continue }
    $keep.Add($ln)
  }
  [System.IO.File]::WriteAllLines($vp,$keep,(New-Object System.Text.UTF8Encoding($false)))
  Say "старые патчи сняты"
  $v=Get-Content $vp -Raw -Encoding UTF8
}
$sm=[regex]::Match($v,'(?m)^\s*SKIP\s*=\s*\{[^}]*\}')
if($sm.Success){
  $need=@('work','logs','.quarantine','audit','diag','sessions','patches','release','node_modules','target','dist','build','.venv','venv','__pycache__','.git','.stream_backup','_snapshot')
  $cur=$sm.Value
  $add=@(); foreach($n in $need){ if($cur -notmatch ("'" + [regex]::Escape($n) + "'")){ $add+=$n } }
  if($add.Count -gt 0){
    Copy-Item $vp ($vp + ".bak_" + (Get-Date -f yyyyMMdd_HHmmss))
    $ins=($add|ForEach-Object{ "'" + $_ + "'," }) -join ' '
    $newSkip=$cur -replace '\{', ('{ ' + $ins + ' ')
    $v=$v.Substring(0,$sm.Index)+$newSkip+$v.Substring($sm.Index+$sm.Length)
    [System.IO.File]::WriteAllText($vp,$v,(New-Object System.Text.UTF8Encoding($false)))
    Say ("в SKIP добавлено: " + ($add -join ', '))
  } else { Say "SKIP уже полный" }
} else { Say "ВНИМАНИЕ: SKIP не найден" }
$env:PYTHONUTF8='1'; $env:PYTHONIOENCODING='utf-8'
$vo=& python verify_python.py 2>&1
$vc=$LASTEXITCODE
$vo | Select-Object -Last 12 | ForEach-Object { Say $_ }
Say ("verify exit: " + $vc)
if($vc -ne 0){
  $vo | Where-Object { $_ -match '^E\s' } | Select-Object -First 20 | ForEach-Object { Say $_ }
  Say "STOP: контролёр не пропустил"; $ok=$false
}}

if($ok){
Say ""
Say "--- 4. Сборка ---"
Get-Process StreamXR -EA SilentlyContinue | Stop-Process -Force -EA SilentlyContinue
Start-Sleep 3
$bo=& python auto_builder.py --yes 2>&1
$bc=$LASTEXITCODE
$bo | Select-Object -Last 35 | ForEach-Object { Say $_ }
Say ("builder exit: " + $bc)
if($bc -ne 0){ Say "STOP: сборка упала"; $ok=$false }}

if($ok){
Say ""
Say "--- 5. Установка ---"
$setup=Get-ChildItem "$repo\release\*-setup.exe","$repo\frontend\src-tauri\target\release\bundle\nsis\*-setup.exe" -EA SilentlyContinue | Sort-Object LastWriteTime -Descending | Select-Object -First 1
if(-not $setup){ Say "STOP: установщик не найден"; $ok=$false }
else{
 Say ("ставлю: " + $setup.Name + "  " + $setup.LastWriteTime)
 Get-Process StreamXR -EA SilentlyContinue | Stop-Process -Force -EA SilentlyContinue
 Start-Sleep 2
 Start-Process $setup.FullName -Wait
 Start-Sleep 3
 foreach($p in @("$env:LOCALAPPDATA\Programs\StreamXR\StreamXR.exe","C:\Program Files\StreamXR\StreamXR.exe")){
   if(Test-Path $p){ $i=Get-Item $p; Say ($p + "  ver=" + $i.VersionInfo.ProductVersion + "  " + $i.LastWriteTime) }
 }
 Say ""
 Say "ГОТОВО. Открой StreamXR и напиши в чат: Выполни shell.shell_run: python -V"
}}

Say ""
Say ("ИТОГ: " + $(if($ok){'УСПЕХ'}else{'ОСТАНОВЛЕНО - пришли лог'}))
Say ("Лог: " + $log)
