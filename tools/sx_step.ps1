$repo = 'D:\XR\StreamXR'
Set-Location $repo
$log = "$env:USERPROFILE\Desktop\sx_step_log.txt"
function Say($s) {
    $line = [string]$s
    Write-Host $line
    Add-Content -Path $log -Value $line -Encoding UTF8
}
Set-Content -Path $log -Value "=== SX STEP $(Get-Date -Format 'yyyy-MM-dd HH:mm:ss') ===" -Encoding UTF8

Say "--- 1. Git ---"
Say ("branch: " + (git rev-parse --abbrev-ref HEAD 2>&1))
Say ("HEAD:   " + (git rev-parse HEAD 2>&1))
Say ("stash:  " + ((git stash list 2>&1) -join ' | '))

Say "--- 2. Версии в файлах ---"
foreach ($f in @('frontend\src-tauri\tauri.conf.json','frontend\src-tauri\Cargo.toml','frontend\package.json')) {
    $p = Join-Path $repo $f
    if (Test-Path $p) {
        $hit = Select-String -Path $p -Pattern '"version"|^version' -Encoding UTF8 | Select-Object -First 1
        Say ("{0}: {1}" -f $f, $hit.Line.Trim())
    } else { Say ("{0}: НЕТ" -f $f) }
}

Say "--- 3. SHELL_ALLOW ---"
$lib = "$repo\frontend\src-tauri\src\lib.rs"
$raw = Get-Content $lib -Raw -Encoding UTF8
$m = [regex]::Match($raw,'(?s)const\s+SHELL_ALLOW\s*:\s*\[&str;\s*(\d+)\]\s*=\s*\[(.*?)\];')
if ($m.Success) {
    $cmds = [regex]::Matches($m.Groups[2].Value,'"([^"]+)"') | ForEach-Object { $_.Groups[1].Value }
    Say ("declared={0} actual={1}" -f $m.Groups[1].Value, $cmds.Count)
    foreach ($c in $cmds) { Say ("  " + $c) }
} else { Say "SHELL_ALLOW НЕ НАЙДЕН" }

Say "--- 4. Вредный патч в verify_python.py ---"
$v = Get-Content "$repo\verify_python.py" -Raw -Encoding UTF8
if ($v -match '_sx_filtered_glob|SX_SKIP_NON_PRODUCT_PY_DIRS') { Say "ЕСТЬ - надо снять" } else { Say "нет - чисто" }
$sm = [regex]::Match($v,'(?m)^\s*SKIP\s*=.*$')
if ($sm.Success) { Say $sm.Value.Trim() } else { Say "SKIP не найден" }

Say "--- 5. Установщики 0.17.x ---"
$found = Get-ChildItem "$repo\release","$repo\frontend\src-tauri\target\release\bundle" -Recurse -Filter '*-setup.exe' -ErrorAction SilentlyContinue | Sort-Object LastWriteTime -Descending | Select-Object -First 6
if ($found) { foreach ($f in $found) { Say ("{0}  {1}" -f $f.Name, $f.LastWriteTime) } } else { Say "не найдены" }

Say "--- 6. Установлено ---"
foreach ($p in @("$env:LOCALAPPDATA\Programs\StreamXR\StreamXR.exe","C:\Program Files\StreamXR\StreamXR.exe")) {
    if (Test-Path $p) { $i = Get-Item $p; Say ("{0} ver={1} time={2}" -f $p, $i.VersionInfo.ProductVersion, $i.LastWriteTime) }
    else { Say ("НЕТ: " + $p) }
}

Say "--- 7. Контролер ---"
$vo = & python verify_python.py 2>&1
$vc = $LASTEXITCODE
$vo | Select-Object -Last 12 | ForEach-Object { Say $_ }
Say ("verify exit code: " + $vc)

Say "=== КОНЕЦ ==="
