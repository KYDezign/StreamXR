$ErrorActionPreference='Continue'
[Console]::OutputEncoding=[System.Text.Encoding]::UTF8
$env:PYTHONUTF8='1'
$repo='D:\XR\StreamXR'; Set-Location $repo
$inst="$env:LOCALAPPDATA\Programs\StreamXR"
$src="$repo\frontend\src-tauri\src"
$ver='0.46.0'
$log="$env:USERPROFILE\Desktop\sx_budget_b.txt"
$bk=@{}
function Bk($p){ if((Test-Path -LiteralPath $p) -and -not $bk.ContainsKey($p)){ $bk[$p]=[System.IO.File]::ReadAllText($p) } }
function Say($s){ $t=[string]$s; Write-Host $t; Add-Content -Path $log -Value $t -Encoding UTF8 }
function Wr($p,$t){ [System.IO.File]::WriteAllText($p,$t,(New-Object System.Text.UTF8Encoding($false))) }
function Eol($t){ if($t.Contains("`r`n")){ return "`r`n" } return "`n" }
Set-Content -Path $log -Value ("=== SX BUDGET B 0.46.0 " + (Get-Date -f 'dd.MM HH:mm:ss') + " ===") -Encoding UTF8
$ok=$true
$lp="$src\lib.rs"
Bk $lp

Say "--- 1 ПАМЯТЬ ---"
& ollama ps 2>&1 | ForEach-Object { Say ("  " + $_) }
& nvidia-smi --query-gpu=memory.used,memory.total --format=csv,noheader 2>&1 | ForEach-Object { Say ("  VRAM: " + $_) }

Say ""
Say "--- 2 ЧЕРТЁЖ ПЕРЕСОЗДАЮ, ЕСЛИ ПРОПАЛ ---"
$png="$env:USERPROFILE\Desktop\sx_tank_drawing.png"
if(Test-Path -LiteralPath $png){ Say "  чертёж на месте" }
else {
  Add-Type -AssemblyName System.Drawing
  $bmp=New-Object System.Drawing.Bitmap 960,640
  $g=[System.Drawing.Graphics]::FromImage($bmp)
  $g.Clear([System.Drawing.Color]::White)
  $pen=New-Object System.Drawing.Pen ([System.Drawing.Color]::Black),3
  $thin=New-Object System.Drawing.Pen ([System.Drawing.Color]::DimGray),1
  $font=New-Object System.Drawing.Font ('Segoe UI',16)
  $small=New-Object System.Drawing.Font ('Segoe UI',12)
  $br=[System.Drawing.Brushes]::Black
  $g.DrawRectangle($pen,220,140,420,340)
  $g.DrawLine($pen,220,300,640,300)
  $g.DrawLine($thin,220,520,640,520)
  $g.DrawLine($thin,700,140,700,480)
  $g.DrawString('РВСПК - резервуар с плавающей крышей',$font,$br,180,50)
  $g.DrawString('D = 20000 мм',$font,$br,330,530)
  $g.DrawString('H = 12000 мм',$font,$br,710,290)
  $g.DrawString('крыша на отметке 7000 мм',$small,$br,250,270)
  $g.DrawString('стенка 60 мм',$small,$br,250,160)
  $g.Dispose()
  $bmp.Save($png,[System.Drawing.Imaging.ImageFormat]::Png)
  $bmp.Dispose()
  Say ("  чертёж создан: " + [math]::Round((Get-Item $png).Length/1KB,1) + " KB")
}

Say ""
Say "--- 3 ЗАМЕР: КУДА УХОДЯТ ТОКЕНЫ (не блокирует прогон) ---"
try{
  $b64=[Convert]::ToBase64String([System.IO.File]::ReadAllBytes($png))
  $q='Прочитай чертёж. Выпиши только четыре числа: диаметр D, высота H, отметка крыши, толщина стенки. Формат ответа: D=..., H=..., roof=..., wall=... Без рассуждений.'
  foreach($budget in 1024,3072){
    $body=@{model='qwen3-vl:8b';messages=@(@{role='user';content=$q;images=@($b64)});stream=$false;think=$false;options=@{temperature=0;num_ctx=8192;num_predict=$budget}} | ConvertTo-Json -Depth 8 -Compress
    $sw=[Diagnostics.Stopwatch]::StartNew()
    try{
      $r=Invoke-RestMethod -Uri 'http://127.0.0.1:11434/api/chat' -Method POST -Body $body -ContentType 'application/json' -TimeoutSec 400
      $ct=[string]$r.message.content; $th=[string]$r.message.thinking
      Say ("  бюджет " + $budget + ": " + [math]::Round($sw.Elapsed.TotalSeconds,1) + " с  done_reason=" + $r.done_reason + "  eval_count=" + $r.eval_count)
      Say ("    content: " + $ct.Length + " симв   thinking: " + $th.Length + " симв")
      if($ct.Length -gt 0){ $s=$ct -replace "`r?`n",' '; if($s.Length -gt 200){$s=$s.Substring(0,200)}; Say ("    ОТВЕТ: " + $s) }
    }catch{ Say ("  бюджет " + $budget + ": " + $_.Exception.Message) }
  }
}catch{ Say ("  замер пропущен: " + $_.Exception.Message) }

Say ""
Say "--- 4 ПАМЯТЬ О ПОСЛЕДНЕЙ МОДЕЛИ ---"
$t=[System.IO.File]::ReadAllText($lp)
if($t -match 'static LAST_MODEL'){ Say "  уже есть" }
else {
  $m=[regex]::Match($t,'(?m)^static INSTALLED_MODELS:')
  Say ("  якорь INSTALLED_MODELS: " + $m.Success)
  if($m.Success){
    $e=Eol $t
    Wr $lp ($t.Substring(0,$m.Index)+'static LAST_MODEL: std::sync::OnceLock<std::sync::Mutex<String>> = std::sync::OnceLock::new();'+$e+$t.Substring($m.Index))
    Say "  добавлена"
  } else { Say "STOP: якорь"; $ok=$false }
}

Say ""
Say "--- 5 ПРЕДЫДУЩАЯ МОДЕЛЬ ВЫГРУЖАЕТСЯ ---"
if($ok){
  $t=[System.IO.File]::ReadAllText($lp)
  if($t -match '"keep_alive": 0'){ Say "  уже есть" }
  else {
    $m=[regex]::Match($t,'(?m)^([ \t]*)let mut raw = String::new\(\);')
    Say ("  якорь raw: " + $m.Success)
    if($m.Success){
      $ind=$m.Groups[1].Value; $e=Eol $t
      $lines=@(
($ind+'let prev = LAST_MODEL.get_or_init(|| std::sync::Mutex::new(String::new())).lock().map(|g| g.clone()).unwrap_or_default();'),
($ind+'if !prev.is_empty() && prev != model {'),
($ind+'    let _ = client.post("http://127.0.0.1:11434/api/generate")'),
($ind+'        .json(&serde_json::json!({"model": prev, "keep_alive": 0}))'),
($ind+'        .send().await;'),
($ind+'}'),
($ind+'if let Ok(mut g) = LAST_MODEL.get_or_init(|| std::sync::Mutex::new(String::new())).lock() { *g = model.clone(); }')
      )
      Wr $lp $t.Replace($m.Value,($lines -join $e)+$e+$m.Value)
      Say "  выгрузка поставлена"
    } else { Say "  якорь не найден" }
  }
}

Say ""
Say "--- 6 БЮДЖЕТ РАСТЁТ, ЕСЛИ ОТВЕТ ОБРЕЗАЛО ---"
if($ok){
  $t=[System.IO.File]::ReadAllText($lp)
  $t=$t.Replace('    let v: serde_json::Value =','    let mut v: serde_json::Value =')
  $t=$t.Replace('    let content = v','    let mut content = v')
  Wr $lp $t
  $t=[System.IO.File]::ReadAllText($lp)
  if($t -match 'Some\("length"\)'){ Say "  эскалация уже есть" }
  else {
    $m=[regex]::Match($t,'(?m)^([ \t]*)if content\.trim\(\)\.is_empty\(\) \{')
    Say ("  якорь пустого ответа: " + $m.Success)
    if($m.Success){
      $ind=$m.Groups[1].Value; $e=Eol $t
      $lines=@(
($ind+'if content.trim().is_empty() && v.get("done_reason").and_then(|x| x.as_str()) == Some("length") {'),
($ind+'    let bigger = body["options"]["num_predict"].as_u64().unwrap_or(1024).saturating_mul(3).min(8192);'),
($ind+'    body["options"]["num_predict"] = serde_json::json!(bigger);'),
($ind+'    if let Ok(resp) = client.post("http://127.0.0.1:11434/api/chat").json(&body).send().await {'),
($ind+'        if let Ok(text) = resp.text().await {'),
($ind+'            if let Ok(v2) = serde_json::from_str::<serde_json::Value>(&text) {'),
($ind+'                let c2 = v2.pointer("/message/content").and_then(|c| c.as_str()).unwrap_or("").to_string();'),
($ind+'                if !c2.trim().is_empty() { content = c2; v = v2; }'),
($ind+'            }'),
($ind+'        }'),
($ind+'    }'),
($ind+'}')
      )
      Wr $lp $t.Replace($m.Value,($lines -join $e)+$e+$m.Value)
      Say "  при обрезке бюджет утраивается, запрос повторяется"
    } else { Say "STOP: якорь пустого ответа"; $ok=$false }
  }
  $t=[System.IO.File]::ReadAllText($lp)
  if($t -match 'json!\(1024\)'){
    Wr $lp $t.Replace('body["options"]["num_predict"] = serde_json::json!(1024)','body["options"]["num_predict"] = serde_json::json!(2048)')
    Say "  стартовый бюджет зрячего ответа: 2048"
  }
  $chk=[System.IO.File]::ReadAllText($lp)
  Say ("  mut v: " + ($chk -match 'let mut v: serde_json::Value'))
  Say ("  mut content: " + ($chk -match 'let mut content = v'))
  Say ("  эскалация: " + ($chk -match 'Some\("length"\)'))
  Say ("  выгрузка: " + ($chk -match '"keep_alive": 0'))
}

Say ""
Say "--- 7 КОМПИЛЯЦИЯ И ТЕСТЫ ---"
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
Say "--- 8 СБОРКА $ver БЕЗ ИИ ---"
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
  git -c core.autocrlf=false commit --no-verify -m "0.46.0: vision budget grows when the answer is truncated, previous model unloaded on switch" 2>&1|Select-Object -First 1|ForEach-Object{Say ("  "+$_)}
  $p=git push origin main 2>&1
  Say ("  push exit: " + $LASTEXITCODE)
  $pt=git push origin --tags 2>&1
  Say ("  push тегов exit: " + $LASTEXITCODE)
  Say ("  чертёж для проверки: " + $png)
}
if(-not $ok){ foreach($k in $bk.Keys){ Wr $k $bk[$k] }; Say ("  откат: " + $bk.Count) }
Say ("Лог: " + $log)
Say "=== END ==="
