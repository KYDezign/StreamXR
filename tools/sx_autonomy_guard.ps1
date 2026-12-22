$ErrorActionPreference="Continue"
[Console]::OutputEncoding=[System.Text.Encoding]::UTF8
$repo=Split-Path $PSScriptRoot -Parent
$bad=0
Write-Host "== Страж автономности StreamXR =="
$tracked=@(& git -C $repo ls-files -- 'CLAUDE.md' 'QWEN.md' 'GEMINI.md' 'AGENTS.md' '.cursorrules' ':(glob)**/CLAUDE.md' ':(glob)**/QWEN.md' ':(glob)**/GEMINI.md')
if($LASTEXITCODE -ne 0){ throw 'Cannot read tracked sources' }
$bad+=$tracked.Count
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
try {
  if (!(Test-Path -LiteralPath $pp)) {throw 'No pipeline'}
  $plan=(& $pp -NoAI -Build -PlanOnly | ConvertFrom-Json)
  if ($plan.models -ne $false -or $plan.install -ne $false -or $plan.publish -ne $false -or
      $plan.mode -ne 'local-build' -or ($plan.stages -join ',') -ne 'manifest,knowledge,test-ui,test-core,build-local') {throw 'Invalid local plan'}
} catch {Write-Error $_; $bad++}
Write-Host ("Нарушений — "+$bad)
if($bad){exit 1}
exit 0
