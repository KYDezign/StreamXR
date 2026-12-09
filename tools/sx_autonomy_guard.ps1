$ErrorActionPreference="Continue"
[Console]::OutputEncoding=[System.Text.Encoding]::UTF8
$repo=Split-Path $PSScriptRoot -Parent
$bad=0
Write-Host "== Страж автономности StreamXR =="
foreach($n in @("CLAUDE.md","QWEN.md","GEMINI.md","AGENTS.md",".cursorrules")){
  $f=@(Get-ChildItem -LiteralPath $repo -Recurse -File -Filter $n -EA SilentlyContinue | Where-Object { $_.FullName -notmatch "node_modules" })
  if($f.Count){ Write-Host ("  документ чужого агента: "+$n); $bad+=$f.Count }
}
$code=@(Get-ChildItem -LiteralPath (Join-Path $repo "frontend\src-tauri\src") -Recurse -File -Filter "*.rs")
foreach($x in $code){
  $lines=Get-Content -LiteralPath $x.FullName -Encoding UTF8
  $inTest=$false
  for($i=0;$i -lt $lines.Count;$i++){
    if($lines[$i] -match "cfg\(test\)"){ $inTest=$true }
    if($inTest){ continue }
    $hit=$false
    if($lines[$i] -match "[a-z0-9][a-z0-9.\-]*:[0-9]+[bm]\b"){ $hit=$true }
    if($lines[$i] -match ":latest"){ $hit=$true }
    foreach($m in @("gpt-4","gpt-5","claude-3","claude-5","gemini-1","gemini-2")){ if($lines[$i] -match $m){ $hit=$true } }
    if($hit){ Write-Host ("  зашитая модель: "+$x.Name+":"+($i+1)+"  "+$lines[$i].Trim()); $bad++ }
  }
}
$pp=Join-Path $PSScriptRoot "sx_pipeline.ps1"
if((Test-Path -LiteralPath $pp) -and ((Get-Content -LiteralPath $pp -Raw) -notmatch "switch..NoAI")){ Write-Host "  сборка не умеет без ИИ"; $bad++ }
Write-Host ("Нарушений: "+$bad)
exit 0
