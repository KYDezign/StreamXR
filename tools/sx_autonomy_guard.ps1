$ErrorActionPreference="Continue"
[Console]::OutputEncoding=[System.Text.Encoding]::UTF8
$repo=Split-Path $PSScriptRoot -Parent
$bad=0
Write-Host "== Страж автономности StreamXR =="
foreach($n in @("CLAUDE.md","QWEN.md","GEMINI.md",".cursorrules",".clinerules")){
  $f=@(Get-ChildItem -LiteralPath $repo -Recurse -File -Filter $n -EA SilentlyContinue | Where-Object { $_.FullName -notmatch "node_modules" })
  if($f.Count){ Write-Host ("  инструкции чужого агента: "+$n+" x"+$f.Count); $bad+=$f.Count }
}
$code=@(Get-ChildItem -LiteralPath (Join-Path $repo "frontend\src-tauri\src") -Recurse -File -Filter "*.rs")
foreach($x in $code){
  $t=[System.IO.File]::ReadAllText($x.FullName)
  foreach($m in @("qwen","devstral","bge-m3","gpt-4","claude-","gemini-")){ if($t -match $m){ Write-Host ("  имя модели в ядре: "+$x.Name); $bad++; break } }
}
$pp=Join-Path $PSScriptRoot "sx_pipeline.ps1"
if((Test-Path -LiteralPath $pp) -and ((Get-Content -LiteralPath $pp -Raw) -notmatch "switch..NoAI")){ Write-Host "  сборка не умеет без ИИ"; $bad++ }
Write-Host ("Нарушений: "+$bad)
exit 0
