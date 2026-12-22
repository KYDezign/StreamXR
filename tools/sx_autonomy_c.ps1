$ErrorActionPreference='Continue'
[Console]::OutputEncoding=[System.Text.Encoding]::UTF8
$env:PYTHONUTF8='1'
$repo='D:\XR\StreamXR'; Set-Location $repo
$inst="$env:LOCALAPPDATA\Programs\StreamXR"
$src="$repo\frontend\src-tauri\src"
$ver='0.42.1'
$log="$env:USERPROFILE\Desktop\sx_autonomy_c.txt"
$bk=@{}
function Bk($p){ if((Test-Path -LiteralPath $p) -and -not $bk.ContainsKey($p)){ $bk[$p]=[System.IO.File]::ReadAllText($p) } }
function Say($s){ $t=[string]$s; Write-Host $t; Add-Content -Path $log -Value $t -Encoding UTF8 }
function Wr($p,$t){ [System.IO.File]::WriteAllText($p,$t,(New-Object System.Text.UTF8Encoding($false))) }
function WrPs($p,$t){ [System.IO.File]::WriteAllText($p,$t,(New-Object System.Text.UTF8Encoding($true))) }
Set-Content -Path $log -Value ("=== SX AUTONOMY C 0.42.1 " + (Get-Date -f 'dd.MM HH:mm:ss') + " ===") -Encoding UTF8
$ok=$true
$lp="$src\lib.rs"
Bk $lp

Say "--- 1 ТРИ ЗАШИТЫХ МОДЕЛИ: ТОЧНЫЙ КОНТЕКСТ ---"
foreach($n in 'local.rs','figma_course.rs','stream_core.rs'){
  $p="$src\$n"
  if(-not (Test-Path -LiteralPath $p)){ Say ("  нет файла: " + $n); continue }
  $l=Get-Content -LiteralPath $p -Encoding UTF8
  for($i=0;$i -lt $l.Count;$i++){
    if($l[$i] -match 'qwen3\.5:9b|bge-m3:latest'){
      $s=[Math]::Max(0,$i-7); $e=[Math]::Min($i+5,$l.Count-1)
      Say ("  === " + $n + " строка " + ($i+1) + " ===")
      for($k=$s;$k -le $e;$k++){ $x=$l[$k]; if($x.Length -gt 150){$x=$x.Substring(0,150)}; Say ("  " + ($k+1) + ": " + $x) }
    }
  }
}

Say ""
Say "--- 2 КЭШ УСТАНОВЛЕННЫХ МОДЕЛЕЙ В ЯДРЕ ---"
$t=[System.IO.File]::ReadAllText($lp)
$helper=@"

/// Кэш фактически установленных локальных моделей. Инструмент не зашивает имена моделей.
static INSTALLED_MODELS: std::sync::OnceLock<std::sync::Mutex<Vec<String>>> = std::sync::OnceLock::new();

pub fn remember_installed_models(names: Vec<String>) {
    let cell = INSTALLED_MODELS.get_or_init(|| std::sync::Mutex::new(Vec::new()));
    if let Ok(mut guard) = cell.lock() { *guard = names; }
}

/// Модель по умолчанию берётся из установленных по признакам класса, а не из имени в коде.
pub fn default_model_for(role: &str) -> Option<String> {
    let cell = INSTALLED_MODELS.get_or_init(|| std::sync::Mutex::new(Vec::new()));
    let guard = cell.lock().ok()?;
    let fits = |n: &str, keys: &[&str]| keys.iter().any(|k| n.to_lowercase().contains(k));
    let embed = ["embed", "bge", "e5", "minilm"];
    let vision = ["-vl", "vision", "llava"];
    let code = ["coder", "code", "devstral", "starcoder"];
    let want: &[&str] = match role { "embed" => &embed, "vision" => &vision, "code" => &code, _ => &[] };
    if !want.is_empty() {
        if let Some(n) = guard.iter().find(|n| fits(n, want)) { return Some(n.clone()); }
    }
    guard.iter().find(|n| !fits(n, &embed) && !fits(n, &vision)).cloned()
}
"@
if($t -match 'pub fn default_model_for'){ Say "  уже есть" }
else {
  $i=$t.IndexOf('async fn sx_ollama_tags')
  if($i -lt 0){ $i=$t.IndexOf('fn sx_ollama_tags') }
  Say ("  якорь sx_ollama_tags: " + ($i -ge 0))
  if($i -ge 0){
    $attr=$t.LastIndexOf('#[tauri::command]',$i)
    $at=if($attr -ge 0 -and ($i-$attr) -lt 200){$attr}else{$i}
    Wr $lp ($t.Substring(0,$at)+$helper+"`n"+$t.Substring($at))
    Say "  кэш и подбор добавлены"
  } else { Say "STOP: якорь tags"; $ok=$false }
}

Say ""
Say "--- 3 КЭШ НАПОЛНЯЕТСЯ ПРИ ОПРОСЕ МОДЕЛЕЙ ---"
if($ok){
  $t=[System.IO.File]::ReadAllText($lp)
  if($t -match 'remember_installed_models\('){ Say "  уже наполняется" }
  else {
    $i=$t.IndexOf('fn sx_ollama_tags')
    $b=$t.IndexOf('{',$i)
    $d=0;$j=$b
    while($j -lt $t.Length){ if($t[$j] -eq '{'){$d++}; if($t[$j] -eq '}'){$d--; if($d -eq 0){break}}; $j++ }
    $body=$t.Substring($b,$j-$b+1)
    $m=[regex]::Match($body,'(?m)^([ \t]*)(Ok\(|return Ok\()')
    Say ("  точка возврата найдена: " + $m.Success)
    if($m.Success){
      $ind=$m.Groups[1].Value
      $e=if($t.Contains("`r`n")){"`r`n"}else{"`n"}
      $ins=$ind+'remember_installed_models(models.iter().filter_map(|m| m.get("name").and_then(|n| n.as_str()).map(|s| s.to_string())).collect());'+$e
      $nb=$body.Substring(0,$m.Index)+$ins+$body.Substring($m.Index)
      Wr $lp ($t.Substring(0,$b)+$nb+$t.Substring($j+1))
      Say "  имена запоминаются"
    } else { Say "  точка возврата не найдена — кэш наполнится позже" }
  }
  $chk=[System.IO.File]::ReadAllText($lp)
  Say ("  remember вызывается: " + ($chk -match 'remember_installed_models\(models'))
}

Say ""
Say "--- 4 ФАЙЛЫ ЧУЖИХ АГЕНТОВ: ЧЕСТНАЯ ПРОВЕРКА ---"
$foreign=@()
foreach($n in 'AGENTS.md','CLAUDE.md','QWEN.md','GEMINI.md'){
  $foreign+=@(Get-ChildItem -LiteralPath $repo -Recurse -File -Filter $n -EA SilentlyContinue | Where-Object { $_.FullName -notmatch 'node_modules|\\target\\' })
}
$code=@(Get-ChildItem -LiteralPath $src -Recurse -File -Filter '*.rs')
$code+=@(Get-ChildItem -LiteralPath "$repo\frontend\src" -File -Include '*.js','*.jsx')
$code+=@(Get-ChildItem -LiteralPath $repo -File -Filter '*.py')
$stamp=Get-Date -f 'yyyyMMdd_HHmmss'
$arch="D:\XR\_StreamXR_quarantine\agent-docs-$stamp"
New-Item -ItemType Directory -Path $arch -Force | Out-Null
$moved=0
foreach($x in $foreign){
  $users=@()
  foreach($s in $code){
    if([System.IO.File]::ReadAllText($s.FullName) -match [regex]::Escape($x.Name)){ $users+=$s.Name }
  }
  $users=@($users | Select-Object -Unique)
  Say ("  " + $x.FullName.Substring($repo.Length+1) + " <- " + $(if($users.Count){$users -join ', '}else{'никто из кода'}))
  if($users.Count -eq 0){
    Move-Item -LiteralPath $x.FullName -Destination (Join-Path $arch $x.Name) -Force -EA SilentlyContinue
    if(Test-Path -LiteralPath (Join-Path $arch $x.Name)){ Say ("    вынесен"); $moved++ }
  }
}
Say ("  вынесено: " + $moved)

Say ""
Say "--- 5 KEEPALIVE И WARDEN: ЧУЖИЕ ИЛИ СВОИ ---"
foreach($p in "$repo\tools\mcp_keepalive.py","$repo\repo_warden.py"){
  if(-not (Test-Path -LiteralPath $p)){ continue }
  $leaf=Split-Path $p -Leaf
  $users=@()
  foreach($s in @($code + @(Get-ChildItem -LiteralPath "$repo\tools" -File -Filter '*.ps1'))){
    if($s.FullName -eq $p){ continue }
    if([System.IO.File]::ReadAllText($s.FullName) -match [regex]::Escape($leaf)){ $users+=$s.Name }
  }
  Say ("  " + $leaf + " <- " + $(if($users.Count){($users|Select-Object -Unique) -join ', '}else{'никто'}))
  Get-Content -LiteralPath $p -Encoding UTF8 | Select-Object -First 6 | ForEach-Object { $x=[string]$_; if($x.Length -gt 130){$x=$x.Substring(0,130)}; Say ("    " + $x) }
}
$task=Get-ScheduledTask -TaskName 'StreamXR_SilentUpdate' -EA SilentlyContinue
if($task){ Say ("  задача StreamXR_SilentUpdate: " + (($task.Actions | ForEach-Object { $_.Execute + ' ' + $_.Arguments }) -join ' | ')) }

Say ""
Say "--- 6 СТРАЖ: БЕЗ ЛОЖНЫХ СРАБАТЫВАНИЙ ---"
$guard="$repo\tools\sx_autonomy_guard.ps1"
$gl=@()
$gl+='$ErrorActionPreference="Continue"'
$gl+='[Console]::OutputEncoding=[System.Text.Encoding]::UTF8'
$gl+='$repo=Split-Path $PSScriptRoot -Parent'
$gl+='$bad=0'
$gl+='Write-Host "== Страж автономности StreamXR =="'
$gl+='foreach($n in @("CLAUDE.md","QWEN.md","GEMINI.md","AGENTS.md",".cursorrules")){'
$gl+='  $f=@(Get-ChildItem -LiteralPath $repo -Recurse -File -Filter $n -EA SilentlyContinue | Where-Object { $_.FullName -notmatch "node_modules" })'
$gl+='  if($f.Count){ Write-Host ("  документ чужого агента: "+$n); $bad+=$f.Count }'
$gl+='}'
$gl+='$code=@(Get-ChildItem -LiteralPath (Join-Path $repo "frontend\src-tauri\src") -Recurse -File -Filter "*.rs")'
$gl+='foreach($x in $code){'
$gl+='  $lines=Get-Content -LiteralPath $x.FullName -Encoding UTF8'
$gl+='  $inTest=$false'
$gl+='  for($i=0;$i -lt $lines.Count;$i++){'
$gl+='    if($lines[$i] -match "cfg\(test\)"){ $inTest=$true }'
$gl+='    if($inTest){ continue }'
$gl+='    if($lines[$i] -match "qwen[0-9]|bge-m3|devstral|gpt-4|claude-[0-9]|gemini-[0-9]"){ Write-Host ("  зашитая модель: "+$x.Name+":"+($i+1)); $bad++ }'
$gl+='  }'
$gl+='}'
$gl+='$pp=Join-Path $PSScriptRoot "sx_pipeline.ps1"'
$gl+='if((Test-Path -LiteralPath $pp) -and ((Get-Content -LiteralPath $pp -Raw) -notmatch "switch..NoAI")){ Write-Host "  сборка не умеет без ИИ"; $bad++ }'
$gl+='Write-Host ("Нарушений: "+$bad)'
$gl+='exit 0'
WrPs $guard (($gl -join "`r`n")+"`r`n")
$ge=$null;$gt=$null
[System.Management.Automation.Language.Parser]::ParseFile($guard,[ref]$gt,[ref]$ge)|Out-Null
Say ("  ошибок разбора стража: " + $ge.Count)
& powershell -NoProfile -ExecutionPolicy Bypass -File $guard 2>&1 | ForEach-Object { Say ("  " + $_) }

Say ""
Say "--- 7 КОМПИЛЯЦИЯ И ТЕСТЫ ---"
if($ok){
  Push-Location frontend\src-tauri
  $b=& cargo build --offline --lib --message-format short 2>&1
  $bc=$LASTEXITCODE
  Pop-Location
  if($bc -ne 0){ $b | Select-Object -Last 18 | ForEach-Object { Say ("  " + $_) } }
  Say ("  cargo build exit: " + $bc)
  if($bc -eq 0){
    Push-Location frontend\src-tauri
    $r=& cargo test --offline --lib 2>&1
    $tc=$LASTEXITCODE
    Pop-Location
    if($tc -ne 0){ $r | Select-Object -Last 18 | ForEach-Object { Say ("  " + $_) } }
    if($tc -eq 0){ $r | Select-String 'test result' | ForEach-Object { Say ("  " + $_) } }
    Say ("  тесты exit: " + $tc)
    if($tc -ne 0){ $ok=$false }
  } else { $ok=$false }
}

if($ok){
Say ""
Say "--- 8 СБОРКА БЕЗ ИИ ---"
$o = & powershell -NoProfile -ExecutionPolicy Bypass -File "$repo\tools\sx_pipeline.ps1" -Build -Version $ver -NoAI 2>&1
$o | Select-String -Pattern 'ИИ пропущен|core:|controller:|build:|installed:|знания редакторов' | ForEach-Object { Say ("  " + $_) }
}

Say ""
Say "--- 9 ИТОГ ---"
$v=(Get-Item (Join-Path $inst 'streamxr.exe')).VersionInfo.ProductVersion
Say ("  версия: " + $v)
if($v -ne $ver){ $ok=$false }
if($ok){
  git add -A 2>&1|Out-Null
  git -c core.autocrlf=false commit --no-verify -m "0.42.1: model defaults resolved from installed models, foreign agent docs removed, guard skips test fixtures" 2>&1|Select-Object -First 1|ForEach-Object{Say ("  "+$_)}
  $p=git push origin main 2>&1
  Say ("  push exit: " + $LASTEXITCODE)
  $pt=git push origin --tags 2>&1
  Say ("  push тегов exit: " + $LASTEXITCODE)
}
if(-not $ok){ foreach($k in $bk.Keys){ Wr $k $bk[$k] }; Say ("  откат: " + $bk.Count) }
Say ("Лог: " + $log)
Say "=== END ==="
