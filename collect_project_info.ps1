$projectRoot = "D:\XR\StreamXR"
$outputFile = "D:\XR\StreamXR\project_report.txt"

function Write-Log($msg) {
    Add-Content -Path $outputFile -Value $msg -Encoding UTF8
    Write-Host $msg
}

if (Test-Path $outputFile) { Remove-Item $outputFile }

Write-Log "=== STREAM PROJECT REPORT ==="
Write-Log "Date: $(Get-Date)"
Write-Log ""

Write-Log "--- 1. FOLDER STRUCTURE ---"
Get-ChildItem -Path $projectRoot -Directory | ForEach-Object {
    $size = (Get-ChildItem -Path $_.FullName -Recurse -File -ErrorAction SilentlyContinue | Measure-Object -Property Length -Sum).Sum / 1MB
    Write-Log "$($_.Name) - $([math]::Round($size, 2)) MB"
}
Write-Log ""

Write-Log "--- 2. KEY FILES ---"
$configFiles = @("README.md", "package.json", "requirements.txt", "Cargo.toml", "tauri.conf.json", ".gitignore", "update.json", "channel.json", "RELEASE.md")
foreach ($file in $configFiles) {
    $filePath = Join-Path $projectRoot $file
    if (Test-Path $filePath) {
        $size = (Get-Item $filePath).Length / 1KB
        Write-Log "[OK] $file - $([math]::Round($size, 2)) KB"
    } else {
        Write-Log "[--] $file - not found"
    }
}
Write-Log ""

Write-Log "--- 3. GIT STATUS ---"
$gitDir = Join-Path $projectRoot "code\.git"
if (Test-Path $gitDir) {
    Push-Location (Join-Path $projectRoot "code")
    Write-Log "Branch: $(git branch --show-current)"
    git log -1 --format="Last commit: %s (%ad)" | ForEach-Object { Write-Log $_ }
    Pop-Location
} else {
    Write-Log "Git not found in code\"
}
Write-Log ""

Write-Log "--- 4. PYTHON FILES ---"
$pyFiles = Get-ChildItem -Path $projectRoot -Filter "*.py" -Recurse -ErrorAction SilentlyContinue
Write-Log "Total .py files: $($pyFiles.Count)"
$pyFiles | Select-Object -First 30 | ForEach-Object {
    Write-Log "  $($_.FullName.Replace($projectRoot, ''))"
}
Write-Log ""

Write-Log "--- 5. RUST FILES ---"
$rsFiles = Get-ChildItem -Path $projectRoot -Filter "*.rs" -Recurse -ErrorAction SilentlyContinue
Write-Log "Total .rs files: $($rsFiles.Count)"
$rsFiles | Select-Object -First 30 | ForEach-Object {
    Write-Log "  $($_.FullName.Replace($projectRoot, ''))"
}
Write-Log ""

Write-Log "--- 6. JS/TS/QML FILES ---"
$jsFiles = Get-ChildItem -Path $projectRoot -Include "*.js","*.jsx","*.ts","*.tsx","*.qml" -Recurse -ErrorAction SilentlyContinue
Write-Log "Total JS/TS/QML files: $($jsFiles.Count)"
$jsFiles | Select-Object -First 30 | ForEach-Object {
    Write-Log "  $($_.FullName.Replace($projectRoot, ''))"
}
Write-Log ""

Write-Log "--- 7. KNOWLEDGE BASE (data\kb) ---"
$kbDir = Join-Path $projectRoot "data\kb"
if (Test-Path $kbDir) {
    Get-ChildItem -Path $kbDir -Directory | ForEach-Object {
        $count = (Get-ChildItem -Path $_.FullName -File -Recurse -ErrorAction SilentlyContinue).Count
        Write-Log "$($_.Name) - $count files"
    }
} else {
    Write-Log "data\kb not found"
}
Write-Log ""

Write-Log "--- 8. AGENTS ---"
$agentsDir = Join-Path $projectRoot "data\state"
if (Test-Path $agentsDir) {
    Get-ChildItem -Path $agentsDir -Directory | ForEach-Object {
        Write-Log "$($_.Name)"
    }
}
Write-Log ""

Write-Log "--- 9. LAST 15 MODIFIED FILES ---"
Get-ChildItem -Path $projectRoot -File -Recurse -ErrorAction SilentlyContinue |
    Sort-Object LastWriteTime -Descending |
    Select-Object -First 15 |
    ForEach-Object {
        Write-Log "$($_.LastWriteTime.ToString('yyyy-MM-dd HH:mm')) - $($_.FullName.Replace($projectRoot, ''))"
    }
Write-Log ""

Write-Log "--- 10. TOTALS ---"
$totalFiles = (Get-ChildItem -Path $projectRoot -File -Recurse -ErrorAction SilentlyContinue).Count
$totalSize = (Get-ChildItem -Path $projectRoot -File -Recurse -ErrorAction SilentlyContinue | Measure-Object -Property Length -Sum).Sum / 1MB
Write-Log "Total files: $totalFiles"
Write-Log "Total size: $([math]::Round($totalSize, 2)) MB"
Write-Log ""
Write-Log "=== REPORT COMPLETE ==="
