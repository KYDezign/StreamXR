$repo = 'D:\XR\StreamXR'
Set-Location $repo
$log = "$env:USERPROFILE\Desktop\sx_errors.txt"
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
$env:PYTHONIOENCODING = 'utf-8'
$env:PYTHONUTF8 = '1'
function Say($s) { $l=[string]$s; Write-Host $l; Add-Content -Path $log -Value $l -Encoding UTF8 }
Set-Content -Path $log -Value "=== SX ERRORS $(Get-Date -Format 'HH:mm:ss') ===" -Encoding UTF8

Say "--- project_files() в verify_python.py ---"
$lines = Get-Content "$repo\verify_python.py" -Encoding UTF8
for ($i=0; $i -lt $lines.Count; $i++) {
    if ($lines[$i] -match 'def project_files|^\s*SKIP\s*=') {
        $to = [Math]::Min($lines.Count-1, $i+10)
        for ($j=$i; $j -le $to; $j++) { Say ("{0,5}: {1}" -f ($j+1), $lines[$j]) }
        Say ""
    }
}

Say "--- Запуск контролёра, только строки E ---"
$vo = & python verify_python.py 2>&1
$vc = $LASTEXITCODE
$errs = $vo | Where-Object { $_ -match '^E\s|^E\d|Traceback|SyntaxError|IndentationError' }
if ($errs) { foreach ($e in $errs) { Say $e } } else { Say "строк E не найдено по шаблону" }

Say ""
Say "--- Последние 6 строк (вердикт) ---"
$vo | Select-Object -Last 6 | ForEach-Object { Say $_ }
Say ("exit code: " + $vc)

Say ""
Say "--- Полный вывод сохранён отдельно ---"
$vo | Set-Content "$env:USERPROFILE\Desktop\sx_verify_full.txt" -Encoding UTF8
Say "Desktop\sx_verify_full.txt"
Say "=== КОНЕЦ ==="
