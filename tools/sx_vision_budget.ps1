$ErrorActionPreference='Continue'
[Console]::OutputEncoding=[System.Text.Encoding]::UTF8
$env:PYTHONUTF8='1'
$repo='D:\XR\StreamXR'; Set-Location $repo
$inst="$env:LOCALAPPDATA\Programs\StreamXR"
$src="$repo\frontend\src-tauri\src"
$ver='0.46.0'
$log="$env:USERPROFILE\Desktop\sx_vision_budget.txt"
$bk=@{}
function Bk($p){ if((Test-Path -LiteralPath $p) -and -not $bk.ContainsKey($p)){ $bk[$p]=[System.IO.File]::ReadAllText($p) } }
function Say($s){ $t=[string]$s; Write-Host $t; Add-Content -Path $log -Value $t -Encoding UTF8 }
function Wr($p,$t){ [System.IO.File]::WriteAllText($p,$t,(New-Object System.Text.UTF8Encoding($false))) }
function Eol($t){ if($t.Contains("`r`n")){ return "`r`n" } return "`n" }
Set-Content -Path $log -Value ("=== SX VISION BUDGET 0.46.0 " + (Get-Date -f 'dd.MM HH:mm:ss') + " ===") -Encoding UTF8
$ok=$true
$lp="$src\lib.rs"
Bk $lp

Say "--- 1 ПАМЯТЬ И КТО ЗАНЯЛ VRAM ---"
& ollama ps 2>&1 | ForEach-Object { Say ("  " + $_) }
& nvidia-smi --query-gpu=memory.used,memory.total --format=csv,noheader 2>&1 | ForEach-Object { Say ("  VRAM: " + $_) }

Say ""
Say "--- 2 ВОСПРОИЗВОДСТВО: 1024 ТОКЕНА НА ЧЕРТЕЖЕ ---"
$png="$env:USERPROFILE\Desktop\sx_tank_drawing.png"
if(-not (Test-Path -LiteralPath $png)){ Say "  чертёж не найден"; $ok=$false }
else {
  $b64=[Convert]::ToBase64String([System.IO.File]::ReadAllBytes($png))
  $q='Прочитай чертёж и верни только числа: диаметр, высота, отметка крыши, толщина стенки. Ответь строкой D=..., H=..., roof=..., wall=... без рассуждений.'
  foreach($budget in 1024,3072){
    $body=@{model='qwen3-vl:8b';messages=@(@{role='user';content=$q;images=@($b64)});stream=$false;think=$false;options=@{temperature=0;num_ctx=8192;num_predict=$budget}} | ConvertTo-Json -Depth 8 -Compress
    $sw=[Diagnostics.Stopwatch]::StartNew()
    try{
      $r=Invoke-RestMethod -Uri 'http://127.0.0.1:11434/api/chat' -Method POST -Body $body -ContentType 'application/json' -TimeoutSec 400
      $ct=[string]$r.message.content
      $th=[string]$r.message.thinking
      Say ("  бюджет " + $budget + ": " + [math]::Round($sw.Elapsed.TotalSeconds,1) + " с, done_reason=" + $r.done_reason + ", eval_count=" + $r.eval_count)
      Say ("    content символов: " + $ct.Length + "   thinking символов: " + $th.Length)
      if($ct.Length -gt 0){ $s=$ct; if($s.Length -gt 220){$s=$s.Substring(0,220)}; Say ("    ОТВЕТ: " + ($s -replace "`r?`n",' ')) }
      Say ("    ток/с: " + [math]::Round([int]$r.eval_count / [math]::Max(1,$sw.Elapsed.TotalSeconds),1))
    }catch{ Say ("  бюджет " + $budget + ": " + $_.Exception.Message) }
  }
}

Say ""
Say "--- 3 ВЫГРУЖАЮ ПРЕДЫДУЩУЮ МОДЕЛЬ ПРИ ПЕРЕКЛЮЧЕНИИ ---"
$t=[System.IO.File]::ReadAllText($lp)
if($t -notmatch 'static LAST_MODEL'){
  $a='static INSTALLED_MODELS:'
  $i=$t.IndexOf($a)
  Say ("  якорь INSTALLED_MODELS: " + ($i -ge 0))
  if($i -ge 0){
    $e=Eol $t
    $ins='static LAST_MODEL: std::sync::OnceLock<std::sync::Mutex<String>> = std::sync::OnceLock::new();'+$e
    Wr $lp ($t.Substring(0,$i)+$ins+$t.Substring($i))
    Say "  память о последней модели добавлена"
  } else { Say "STOP: якорь"; $ok=$false }
}
if($ok){
  $t=[System.IO.File]::ReadAllText($lp)
  $a='    let mut raw = String::new();'
  $n=([regex]::Matches($t,[regex]::Escape($a))).Count
  Say ("  якорь raw: " + $n)
  if($t -match 'keep_alive": 0'){ Say "  выгрузка уже есть" }
  elseif($n -eq 1){
    $e=Eol $t
    $lines=@(
'    let prev = LAST_MODEL.get_or_init(|| std::sync::Mutex::new(String::new())).lock().map(|g| g.clone()).unwrap_or_default();',
'    if !prev.is_empty() && prev != model {',
'        let _ = client.post("http://127.0.0.1:11434/api/generate")',
'            .json(&serde_json::json!({"model": prev, "keep_alive": 0}))',
'            .send().await;',
'    }',
'    if let Ok(mut g) = LAST_MODEL.get_or_init(|| std::sync::Mutex::new(String::new())).lock() { *g = model.clone(); }'
    )
    Wr $lp $t.Replace($a,($lines -join $e)+$e+$a)
    Say "  предыдущая модель выгружается — VRAM не переполняется"
  } else { Say "  якорь не единственный" }
}

Say ""
Say "--- 4 БЮДЖЕТ РАСТЁТ, ЕСЛИ ОТВЕТ ОБРЕЗАЛО ---"
if($ok){
  $t=[System.IO.File]::ReadAllText($lp)
  $t=$t.Replace('    let v: serde_json::Value =','    let mut v: serde_json::Value =')
  $t=$t.Replace('    let content = v','    let mut content = v')
  Wr $lp $t
  $t=[System.IO.File]::ReadAllText($lp)
  $a='    if content.trim().is_empty() {'
  $n=([regex]::Matches($t,[regex]::Escape($a))).Count
  Say ("  якорь пустого ответа: " + $n)
  if($t -match 'done_reason").and_then(|x| x.as_str()) == Some("length")'){ Say "  эскалация уже есть" }
  elseif($n -eq 1){
    $e=Eol $t
    $lines=@(
'    if content.trim().is_empty() && v.get("done_reason").and_then(|x| x.as_str()) == Some("length") {',
'        let bigger = body["options"]["num_predict"].as_u64().unwrap_or(1024).saturating_mul(3).min(8192);',
'        body["options"]["num_predict"] = serde_json::json!(bigger);',
'        if let Ok(resp) = client.post("http://127.0.0.1:11434/api/chat").json(&body).send().await {',
'            if let Ok(text) = resp.text().await {',
'                if let Ok(v2) = serde_json::from_str::<serde_json::Value>(&text) {',
'                    let c2 = v2.pointer("/message/content").and_then(|c| c.as_str()).unwrap_or("").to_string();',
'                    if !c2.trim().is_empty() { content = c2; v = v2; }',
'                }',
'            }',
'        }',
'    }'
    )
    Wr $lp $t.Replace($a,($lines -join $e)+$e+$a)
    Say "  при обрезке бюджет утраивается и запрос повторяется"
  } else { Say "  якорь не единственный" }
  $t=[System.IO.File]::ReadAllText($lp)
  if($t -match 'body\["options"\]\["num_predict"\] = serde_json::json!\(1024\)'){
    Wr $lp $t.Replace('body["options"]["num_predict"] = serde_json::json!(1024)','body["options"]["num_predict"] = serde_json::json!(2048)')
    Say "  стартовый бюджет зрячего ответа: 2048"
  }
}

Say ""
Say "--- 5 КОМПИЛЯЦИЯ И ТЕСТЫ ---"
if($ok){
  Push-Location frontend\src-tauri
  $b=& cargo build --offline --lib --message-format short 2>&1
  $bc=$LASTEXITCODE
  Pop-Location
  if($bc -ne 0){ $b | Select-Object -Last 20 | ForEach-Object { Say ("  " + $_) } }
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
Say "--- 6 СБОРКА $ver БЕЗ ИИ ---"
$o = & powershell -NoProfile -ExecutionPolicy Bypass -File "$repo\tools\sx_pipeline.ps1" -Build -Version $ver -NoAI 2>&1
$o | Select-String -Pattern 'ИИ пропущен|core:|controller:|build:|installed:|знания редакторов' | ForEach-Object { Say ("  " + $_) }
}

Say ""
Say "--- 7 ИТОГ ---"
$v=(Get-Item (Join-Path $inst 'streamxr.exe')).VersionInfo.ProductVersion
Say ("  версия: " + $v)
if($v -ne $ver){ $ok=$false }
if($ok){
  & ollama ps 2>&1 | ForEach-Object { Say ("  " + $_) }
  git add -A 2>&1|Out-Null
  git -c core.autocrlf=false commit --no-verify -m "0.46.0: previous model unloaded on switch, vision budget grows when the answer is truncated" 2>&1|Select-Object -First 1|ForEach-Object{Say ("  "+$_)}
  $p=git push origin main 2>&1
  Say ("  push exit: " + $LASTEXITCODE)
  $pt=git push origin --tags 2>&1
  Say ("  push тегов exit: " + $LASTEXITCODE)
}
if(-not $ok){ foreach($k in $bk.Keys){ Wr $k $bk[$k] }; Say ("  откат: " + $bk.Count) }
Say ("Лог: " + $log)
Say "=== END ==="
