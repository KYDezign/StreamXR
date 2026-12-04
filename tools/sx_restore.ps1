$repo = 'D:\XR\StreamXR'; Set-Location $repo
$log = "$env:USERPROFILE\Desktop\sx_restore.txt"
function Say($s){ $t=[string]$s; Write-Host $t; Add-Content -Path $log -Value $t -Encoding UTF8 }
function GQ($a){ $o = & git -c core.autocrlf=false @a 2>&1; $o | Where-Object { $_ -notmatch 'LF will be replaced|CRLF the next time' } }
Set-Content -Path $log -Value ("=== SX RESTORE " + (Get-Date -f 'dd.MM HH:mm:ss') + " ===") -Encoding UTF8

Say "--- 1. Где мы ---"
Say ("branch: " + (GQ @('rev-parse','--abbrev-ref','HEAD')))
Say ("HEAD:   " + (GQ @('rev-parse','HEAD')))
$cp = "$repo\frontend\src-tauri\tauri.conf.json"
if (Test-Path $cp) { Say ("version: " + ((Get-Content $cp -Raw -Encoding UTF8 | ConvertFrom-Json).version)) } else { Say "tauri.conf.json ОТСУТСТВУЕТ" }

Say ""
Say "--- 2. Stash ---"
$sl = GQ @('stash','list')
if ($sl) { $sl | Select-Object -First 5 | ForEach-Object { Say $_ } } else { Say "stash пуст" }

Say ""
Say "--- 3. Критичные файлы на диске ---"
$crit = @('frontend\src-tauri\src\core_store.rs','frontend\src-tauri\src\lib.rs','tools\streamxr_mcp_http.cjs','tools\mcp_keepalive.py','frontend\src-tauri\capabilities\window-controls.json','frontend\src\App.jsx','verify_python.py','auto_builder.py')
$missing = @()
foreach ($c in $crit) {
  if (Test-Path (Join-Path $repo $c)) { Say ("  есть: " + $c) } else { Say ("  ПРОПАЛ: " + $c); $missing += $c }
}
Say ("  всего пропало: " + $missing.Count)

Say ""
Say "--- 4. Возврат из stash, если что-то пропало ---"
if ($missing.Count -gt 0 -and $sl) {
  Say "пробую git stash apply (запись в stash сохраняется)"
  $out = GQ @('stash','apply')
  $out | Select-Object -First 15 | ForEach-Object { Say $_ }
  $still = @()
  foreach ($c in $crit) { if (-not (Test-Path (Join-Path $repo $c))) { $still += $c } }
  Say ("  после apply пропавших: " + $still.Count)
  foreach ($s in $still) { Say ("  всё ещё нет: " + $s) }
} else { Say "возврат не требуется" }

Say ""
Say "--- 5. Защита: .gitignore для мусора ---"
$gi = "$repo\.gitignore"
$need = @('work/','logs/','.quarantine/','audit/','diag/','sessions/','patches/','release/','node_modules/','target/','dist/','.venv/','venv/','__pycache__/','*.bak','*.bak_*','*.old_*')
$cur = ''
if (Test-Path $gi) { $cur = Get-Content $gi -Raw -Encoding UTF8 } else { Copy-Item $gi "$gi.bak" -EA SilentlyContinue }
$add = @()
foreach ($n in $need) { if ($cur -notmatch [regex]::Escape($n)) { $add += $n } }
if ($add.Count -gt 0) {
  if (Test-Path $gi) { Copy-Item $gi ($gi + '.bak_' + (Get-Date -f yyyyMMdd_HHmmss)) }
  $txt = $cur.TrimEnd() + "`r`n`r`n# SX: служебные каталоги вне контроля версий`r`n" + (($add) -join "`r`n") + "`r`n"
  [System.IO.File]::WriteAllText($gi, $txt, (New-Object System.Text.UTF8Encoding($false)))
  Say ("  добавлено правил: " + $add.Count + " -> " + ($add -join ', '))
} else { Say "  .gitignore уже полный" }

Say ""
Say "--- 6. Белый список сейчас ---"
$lib = "$repo\frontend\src-tauri\src\lib.rs"
if (Test-Path $lib) {
  $raw = Get-Content $lib -Raw -Encoding UTF8
  $m = [regex]::Match($raw, '(?s)const\s+SHELL_ALLOW\s*:\s*\[&str;\s*(\d+)\]\s*=\s*\[(.*?)\];')
  if ($m.Success) {
    $cmds = [regex]::Matches($m.Groups[2].Value, '"([^"]+)"') | ForEach-Object { $_.Groups[1].Value }
    Say ("  объявлено: " + $m.Groups[1].Value + ", фактически: " + $cmds.Count)
    Say ("  python -V: " + $(if ($cmds -contains 'python -V') {'ЕСТЬ'} else {'НЕТ'}))
  } else { Say "  SHELL_ALLOW не найден" }
} else { Say "  lib.rs ОТСУТСТВУЕТ" }

Say ""
Say "--- 7. Мусор на диске ---"
foreach ($d in @('work','logs','.quarantine')) {
  $p = Join-Path $repo $d
  if (Test-Path $p) { Say ("  есть: " + $d) } else { Say ("  нет (возможно, ушёл в stash): " + $d) }
}
Say ""
Say "=== КОНЕЦ. Пришли этот лог ==="
