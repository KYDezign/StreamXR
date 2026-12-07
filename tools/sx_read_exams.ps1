$ErrorActionPreference='Continue'
[Console]::OutputEncoding=[System.Text.Encoding]::UTF8
$repo='D:\XR\StreamXR'
$log="$env:USERPROFILE\Desktop\sx_read_exams.txt"
function Say($s){ $t=[string]$s; Write-Host $t; Add-Content -Path $log -Value $t -Encoding UTF8 }
Set-Content -Path $log -Value ("=== READ EXAMS " + (Get-Date -f 'dd.MM HH:mm:ss') + " ===") -Encoding UTF8

Say "--- 1 ГДЕ ЖИВЁТ ПЛАГИН ---"
$files=@(Get-ChildItem $repo -Recurse -File -Include '*.js','*.ts','*.json' -EA SilentlyContinue | Where-Object {
  $_.FullName -notmatch '\\target\\|\\node_modules\\|\\.git\\|\\dist\\|\\.venv\\' -and $_.Length -lt 4MB
})
Say ("  файлов просмотрено: " + $files.Count)
$hits=@()
foreach($x in $files){
  $m=@(Select-String -LiteralPath $x.FullName -Pattern 'figma_exam_apply|figma_exam_capabilities' -Encoding UTF8 -EA SilentlyContinue)
  if($m.Count -gt 0){ $hits+=$x.FullName; Say ("  " + $x.FullName.Replace($repo,'') + "  вхождений=" + $m.Count + "  строк=" + @(Get-Content -LiteralPath $x.FullName).Count) }
}

Say ""
Say "--- 2 МАНИФЕСТ ПЛАГИНА ---"
$mf=@(Get-ChildItem $repo -Recurse -File -Filter 'manifest.json' -EA SilentlyContinue | Where-Object { $_.FullName -notmatch '\\target\\|\\node_modules\\|\\.git\\' })
foreach($x in $mf){
  $t=[System.IO.File]::ReadAllText($x.FullName)
  if($t -match 'figma' -and $t -match 'editorType'){ Say ("  " + $x.FullName.Replace($repo,'')); Say $t }
}

Say ""
Say "--- 3 РЕЕСТР ВИДОВ ЭКЗАМЕНА ---"
foreach($p in $hits){
  $l=Get-Content -LiteralPath $p -Encoding UTF8
  Say ("  === " + (Split-Path $p -Leaf) + " ===")
  $m=@(Select-String -LiteralPath $p -Pattern 'auto-layout\.padding|grid-resize|text\.reflow|shared-color|shared-variable|examKind|kind ===|case ''figma\.|capabilities' -Encoding UTF8 -EA SilentlyContinue)
  Say ("  совпадений: " + $m.Count)
  $m | Select-Object -First 40 | ForEach-Object {
    $s=$_.Line.Trim(); if($s.Length -gt 165){$s=$s.Substring(0,165)}
    Say ("  " + $_.LineNumber + ": " + $s)
  }
}

Say ""
Say "--- 4 ОБРАБОТЧИКИ apply / observe ---"
foreach($p in $hits){
  $m=@(Select-String -LiteralPath $p -Pattern 'function .*[Ee]xam|examApply|examObserve|examResize|examCapabilities|examUpdateVariable' -Encoding UTF8 -EA SilentlyContinue)
  Say ("  " + (Split-Path $p -Leaf) + " : " + $m.Count)
  $m | Select-Object -First 20 | ForEach-Object {
    $s=$_.Line.Trim(); if($s.Length -gt 165){$s=$s.Substring(0,165)}
    Say ("  " + $_.LineNumber + ": " + $s)
  }
}

Say ""
Say "--- 5 КАК ПЛАГИН СОБИРАЕТСЯ И СТАВИТСЯ ---"
$pk=@(Get-ChildItem $repo -Recurse -File -Filter 'package.json' -EA SilentlyContinue | Where-Object { $_.FullName -notmatch '\\target\\|\\node_modules\\|\\.git\\' })
foreach($x in $pk){
  $t=[System.IO.File]::ReadAllText($x.FullName)
  if($t -match 'figma|plugin|bridge'){ Say ("  " + $x.FullName.Replace($repo,'')); $m=@(Select-String -LiteralPath $x.FullName -Pattern '"(build|dev|watch|scripts)"' -Encoding UTF8); $m | ForEach-Object { Say ("    " + $_.Line.Trim()) } }
}
Say ("Лог: " + $log)
Say "=== END ==="
