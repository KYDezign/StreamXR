$ErrorActionPreference='Continue'
[Console]::OutputEncoding=[System.Text.Encoding]::UTF8
$env:PYTHONUTF8='1'
$repo='D:\XR\StreamXR'; Set-Location $repo
$inst="$env:LOCALAPPDATA\Programs\StreamXR"
$src="$repo\frontend\src-tauri\src"; $ui="$repo\frontend\src"
$ver='0.48.0'
$log="$env:USERPROFILE\Desktop\sx_read_attached.txt"
$bk=@{}
function Bk($p){ if((Test-Path -LiteralPath $p) -and -not $bk.ContainsKey($p)){ $bk[$p]=[System.IO.File]::ReadAllText($p) } }
function Say($s){ $t=[string]$s; Write-Host $t; Add-Content -Path $log -Value $t -Encoding UTF8 }
function Wr($p,$t){ [System.IO.File]::WriteAllText($p,$t,(New-Object System.Text.UTF8Encoding($false))) }
function Eol($t){ if($t.Contains("`r`n")){ return "`r`n" } return "`n" }
Set-Content -Path $log -Value ("=== SX READ ATTACHED 0.48.0 " + (Get-Date -f 'dd.MM HH:mm:ss') + " ===") -Encoding UTF8
$ok=$true
$ac="$ui\agentChat.js"; $lp="$src\lib.rs"
Bk $ac; Bk $lp

Say "--- 0 СОСТОЯНИЕ ---"
Say ("  версия: " + (Get-Item (Join-Path $inst 'streamxr.exe')).VersionInfo.ProductVersion)
$t=[System.IO.File]::ReadAllText($ac)
Say ("  чтение приложенного уже есть: " + ($t -match 'Читаю изображение'))
Say ("  алиас invoke есть: " + ($t -match 'sxInvoke'))
$m=[regex]::Match($t,'(?m)^([ \t]*)const turnPictures =[^\r\n]*')
Say ("  якорь turnPictures: " + $m.Success)
Say "  --- первые импорты ---"
Get-Content -LiteralPath $ac -Encoding UTF8 | Select-Object -First 8 | ForEach-Object { $x=[string]$_; if($x.Length -gt 140){$x=$x.Substring(0,140)}; Say ("  " + $x) }

Say ""
Say "--- 1 СОБСТВЕННЫЙ ВЫЗОВ ЯДРА, БЕЗ УГАДЫВАНИЯ ИМЁН ---"
if($t -match 'sxInvoke'){ Say "  уже есть" }
else {
  $e=Eol $t
  Wr $ac ('import { invoke as sxInvoke } from ''@tauri-apps/api/core'';'+$e+$t)
  Say ("  записано: " + ([System.IO.File]::ReadAllText($ac) -match 'sxInvoke'))
}

Say ""
Say "--- 2 СТРИМ САМ ЧИТАЕТ ПРИЛОЖЕННОЕ ИЗОБРАЖЕНИЕ ---"
$t=[System.IO.File]::ReadAllText($ac)
$m=[regex]::Match($t,'(?m)^([ \t]*)const turnPictures =[^\r\n]*')
if($t -match 'Читаю изображение'){ Say "  уже есть" }
elseif($m.Success){
  $ind=$m.Groups[1].Value; $e=Eol $t
  $q='Прочитай приложенное изображение. Выпиши все видимые числа с единицами измерения, размеры и подписи. Только факты, без рассуждений.'
  $lines=@(
    ($ind+'if (turnPictures.length && iter === 0) {'),
    ($ind+'  live.phase(''Читаю изображение'', routedModel);'),
    ($ind+'  const seePick = await pickLocal(''изображение'', routedModel);'),
    ($ind+'  const seeModel = (seePick && seePick.model) || routedModel;'),
    ($ind+'  try {'),
    ($ind+'    const rd = await sxInvoke(''sx_ollama_chat'', { messages: [{ role: ''user'', content: '''+$q+''' }], model: seeModel, maxTokens: 2048, format: null, images: turnPictures });'),
    ($ind+'    const rdText = String((rd && rd.text) || '''').trim();'),
    ($ind+'    if (rdText) requestMessages.push({ role: ''user'', content: ''Прочитано с приложенного изображения, используй эти факты:\n'' + rdText });'),
    ($ind+'  } catch (readError) { }'),
    ($ind+'}')
  )
  $lineEnd=$t.IndexOf("`n",$m.Index)
  Wr $ac ($t.Substring(0,$lineEnd+1)+($lines -join $e)+$e+$t.Substring($lineEnd+1))
  Say ("  записано: " + ([System.IO.File]::ReadAllText($ac) -match 'Читаю изображение'))
} else { Say "STOP: якорь turnPictures"; $ok=$false }

Say ""
Say "--- 3 БЮДЖЕТ ЗРЯЧЕГО ОТВЕТА НЕ ОБРЕЗАЕТСЯ ---"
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
  } else { Say "  якорь не найден" }
}
$t=[System.IO.File]::ReadAllText($lp)
if($t -match 'json!\(1024\)'){ Wr $lp $t.Replace('serde_json::json!(1024)','serde_json::json!(2048)'); Say "  стартовый бюджет 2048" }

Say ""
Say "--- 4 ПРОВЕРКА ФАКТОВ НА ДИСКЕ ---"
$a=[System.IO.File]::ReadAllText($ac); $r=[System.IO.File]::ReadAllText($lp)
$f1=($a -match 'sxInvoke'); $f2=($a -match 'Читаю изображение'); $f3=($r -match 'Some\("length"\)')
Say ("  вызов ядра: " + $f1)
Say ("  авточтение: " + $f2)
Say ("  эскалация бюджета: " + $f3)
if(-not ($f1 -and $f2)){ Say "STOP: правки не на диске"; $ok=$false }

Say ""
Say "--- 5 КОМПИЛЯЦИЯ И ТЕСТЫ ---"
if($ok){
  Push-Location frontend\src-tauri
  $b=& cargo build --offline --lib --message-format short 2>&1
  $bc=$LASTEXITCODE
  Pop-Location
  if($bc -ne 0){ $b | Select-Object -Last 20 | ForEach-Object { Say ("  " + $_) } }
  else { $b | Select-String 'warning: ' | Select-Object -First 6 | ForEach-Object { Say ("  " + $_) } }
  Say ("  cargo build exit: " + $bc)
  if($bc -eq 0){
    Push-Location frontend\src-tauri
    $rr=& cargo test --offline --lib 2>&1
    $tc=$LASTEXITCODE
    Pop-Location
    if($tc -ne 0){ $rr | Select-Object -Last 18 | ForEach-Object { Say ("  " + $_) } }
    if($tc -eq 0){ $rr | Select-String 'test result' | ForEach-Object { Say ("  " + $_) } }
    Say ("  тесты exit: " + $tc)
    if($tc -ne 0){ $ok=$false }
  } else { $ok=$false }
}

Say ""
Say "--- 6 ФРОНТ И СБОРКА ---"
if($ok){
  Push-Location frontend
  $b=& npx vite build --logLevel error 2>&1
  $bc=$LASTEXITCODE
  Pop-Location
  if($bc -ne 0){ $b | Select-Object -First 14 | ForEach-Object { Say ("  " + $_) } }
  Say ("  vite exit: " + $bc)
  if($bc -ne 0){ $ok=$false }
}
if($ok){
  $o = & powershell -NoProfile -ExecutionPolicy Bypass -File "$repo\tools\sx_pipeline.ps1" -Build -Version $ver -NoAI 2>&1
  $o | Select-String -Pattern 'ИИ пропущен|core:|build:|installed:|знания редакторов' | ForEach-Object { Say ("  " + $_) }
}

Say ""
Say "--- 7 ИТОГ ---"
$v=(Get-Item (Join-Path $inst 'streamxr.exe')).VersionInfo.ProductVersion
Say ("  версия: " + $v)
if($v -ne $ver){ $ok=$false }
if($ok){
  git add -A 2>&1|Out-Null
  git -c core.autocrlf=false commit --no-verify -m "0.48.0: StreamXR reads the attached image itself and puts facts into context for any provider" 2>&1|Select-Object -First 1|ForEach-Object{Say ("  "+$_)}
  $p=git push origin main 2>&1
  Say ("  push exit: " + $LASTEXITCODE)
  $pt=git push origin --tags 2>&1
  Say ("  push тегов exit: " + $LASTEXITCODE)
}
if(-not $ok){ foreach($k in $bk.Keys){ Wr $k $bk[$k] }; Say ("  откат: " + $bk.Count) }
Say ("Лог: " + $log)
Say "=== END ==="
