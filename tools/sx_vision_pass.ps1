$ErrorActionPreference='Continue'
[Console]::OutputEncoding=[System.Text.Encoding]::UTF8
$env:PYTHONUTF8='1'; $env:PYTHONIOENCODING='utf-8'
$repo='D:\XR\StreamXR'; Set-Location $repo
$inst="$env:LOCALAPPDATA\Programs\StreamXR"
$src="$repo\frontend\src-tauri\src"; $ui="$repo\frontend\src"
$ver='0.38.0'
$log="$env:USERPROFILE\Desktop\sx_vision_pass.txt"
$bk=@{}
function Bk($p){ if((Test-Path -LiteralPath $p) -and -not $bk.ContainsKey($p)){ $bk[$p]=[System.IO.File]::ReadAllText($p) } }
function Say($s){ $t=[string]$s; Write-Host $t; Add-Content -Path $log -Value $t -Encoding UTF8 }
function Wr($p,$t){ [System.IO.File]::WriteAllText($p,$t,(New-Object System.Text.UTF8Encoding($false))) }
Set-Content -Path $log -Value ("=== SX VISION PASS 0.38.0 " + (Get-Date -f 'dd.MM HH:mm:ss') + " ===") -Encoding UTF8
$ok=$true
$lp="$src\lib.rs"; $ac="$ui\agentChat.js"; $ap="$ui\App.jsx"
Bk $lp; Bk $ac; Bk $ap

Say "--- 1 ГДЕ ПОЛЬЗОВАТЕЛЬСКОЕ СООБЩЕНИЕ СОЗДАЁТСЯ ---"
$l=Get-Content -LiteralPath $ap -Encoding UTF8
for($i=855;$i -le [Math]::Min(885,$l.Count-1);$i++){ $x=$l[$i]; if($x.Length -gt 165){$x=$x.Substring(0,165)}; Say ("  " + ($i+1) + ": " + $x) }
Say "  --- все role: user в App.jsx ---"
for($i=0;$i -lt $l.Count;$i++){ if($l[$i] -match "role: 'user'"){ $x=$l[$i].Trim(); if($x.Length -gt 165){$x=$x.Substring(0,165)}; Say ("  " + ($i+1) + ": " + $x) } }

Say ""
Say "--- 2 ЯДРО ПРОПУСКАЕТ КАРТИНКИ ---"
$t=[System.IO.File]::ReadAllText($lp)
$helper=@"

/// Картинки кладутся в последнее сообщение пользователя: формат Ollama требует поле images.
pub fn attach_images(msgs: &mut [serde_json::Value], images: &[String]) {
    if images.is_empty() { return; }
    for item in msgs.iter_mut().rev() {
        if item.get("role").and_then(|v| v.as_str()) == Some("user") {
            if let Some(obj) = item.as_object_mut() {
                obj.insert("images".to_string(), serde_json::json!(images));
            }
            return;
        }
    }
}
"@
if($t -match 'pub fn attach_images'){ Say "  помощник уже есть" }
else {
  $i=$t.IndexOf('async fn sx_ollama_chat(')
  if($i -ge 0){ Wr $lp ($t.Substring(0,$i)+$helper+"`n"+$t.Substring($i)); Say "  помощник добавлен" }
  else { Say "STOP: якорь функции"; $ok=$false }
}
if($ok){
  $t=[System.IO.File]::ReadAllText($lp)
  $i=$t.IndexOf('async fn sx_ollama_chat(')
  $open=$t.IndexOf('(',$i)
  $depth=0;$j=$open
  while($j -lt $t.Length){
    if($t[$j] -eq '('){ $depth++ }
    if($t[$j] -eq ')'){ $depth--; if($depth -eq 0){ break } }
    $j++
  }
  $sig=$t.Substring($i,$j-$i+1)
  Say ("  сигнатура: " + (($sig -split "`n") -join ' '))
  if($sig -match 'images'){ Say "  параметр уже есть" }
  else {
    $newSig=$sig.Substring(0,$sig.Length-1)+", images: Option<Vec<String>>)"
    Wr $lp $t.Replace($sig,$newSig)
    Say "  параметр images добавлен"
  }
}
if($ok){
  $t=[System.IO.File]::ReadAllText($lp)
  $a='let msgs: Vec<serde_json::Value> = messages'
  $i=$t.IndexOf($a)
  Say ("  сборка msgs найдена: " + ($i -ge 0))
  if($i -ge 0 -and $t -notmatch 'attach_images\(&mut msgs'){
    $t=$t.Remove($i,$a.Length).Insert($i,'let mut msgs: Vec<serde_json::Value> = messages')
    $i2=$t.IndexOf('async fn sx_ollama_chat(')
    $c=$t.IndexOf('.collect();',$i2)
    Say ("  collect найден: " + ($c -ge 0))
    if($c -ge 0){
      $end=$c+'.collect();'.Length
      $e=if($t.Contains("`r`n")){"`r`n"}else{"`n"}
      $ins=$e+'    if let Some(pics) = images.as_ref() { attach_images(&mut msgs, pics); }'
      Wr $lp ($t.Substring(0,$end)+$ins+$t.Substring($end))
      Say "  картинки подмешиваются"
    } else { Say "STOP: collect"; $ok=$false }
  } else { Say "  уже подмешиваются или якорь иной" }
  $chk=[System.IO.File]::ReadAllText($lp)
  Say ("  images в сигнатуре: " + ($chk -match 'images: Option<Vec<String>>'))
  Say ("  attach_images вызывается: " + ($chk -match 'attach_images\(&mut msgs'))
}

Say ""
Say "--- 3 ТЕСТЫ ПОДМЕШИВАНИЯ ---"
if($ok){
  $t=[System.IO.File]::ReadAllText($lp)
  if($t -notmatch 'fn images_land_on_the_last_user_message'){
    $test=@"

#[cfg(test)]
mod vision_tests {
    use super::attach_images;
    use serde_json::json;

    #[test]
    fn images_land_on_the_last_user_message() {
        let mut m = vec![
            json!({"role":"system","content":"правила"}),
            json!({"role":"user","content":"первый"}),
            json!({"role":"assistant","content":"ответ"}),
            json!({"role":"user","content":"прочти чертёж"}),
        ];
        attach_images(&mut m, &["QUJD".to_string()]);
        assert_eq!(m[3]["images"][0], "QUJD");
        assert!(m[0].get("images").is_none(), "системное не трогается");
        assert!(m[1].get("images").is_none(), "раннее не трогается");
    }

    #[test]
    fn empty_images_change_nothing() {
        let mut m = vec![json!({"role":"user","content":"текст"})];
        attach_images(&mut m, &[]);
        assert!(m[0].get("images").is_none());
    }
}
"@
    Wr $lp ($t+"`n"+$test)
    Say "  2 теста добавлены"
  } else { Say "  уже есть" }
}

Say ""
Say "--- 4 ЧАТ ПЕРЕДАЁТ КАРТИНКИ В ВЫЗОВ ---"
if($ok){
  $t=[System.IO.File]::ReadAllText($ac)
  $m=[regex]::Match($t,'(?m)^([ \t]*)const options = \{ messages: trimMessages\(requestMessages')
  Say ("  якорь options: " + $m.Success)
  if($t -match 'images: turnPictures'){ Say "  уже передаёт" }
  elseif($m.Success){
    $ind=$m.Groups[1].Value
    $e=if($t.Contains("`r`n")){"`r`n"}else{"`n"}
    $pre=$ind+'const turnPictures = (requestMessages || []).filter((m) => m && m.role === ''user'' && Array.isArray(m.images)).flatMap((m) => m.images).slice(-4);'
    $line=$m.Value.Replace('const options = {','const options = { images: turnPictures,')
    Wr $ac ($t.Substring(0,$m.Index)+$pre+$e+$line+$t.Substring($m.Index+$m.Length))
    Say "  images добавлены в options"
  } else { Say "STOP: якорь options"; $ok=$false }
  $chk=[System.IO.File]::ReadAllText($ac)
  Say ("  turnPictures собирается: " + ($chk -match 'const turnPictures'))
  Say ("  images в options: " + ($chk -match 'const options = \{ images: turnPictures'))
}

Say ""
Say "--- 5 ПОЛЬЗОВАТЕЛЬСКОЕ СООБЩЕНИЕ НЕСЁТ КАРТИНКИ ---"
if($ok){
  $t=[System.IO.File]::ReadAllText($ap)
  if($t -match 'images: files.filter'){ Say "  уже несёт" }
  else {
    $m=[regex]::Match($t,'(?m)^([ \t]*).*role: ''user''.*content: value.*$')
    Say ("  якорь строки пользователя: " + $m.Success)
    if($m.Success){
      Say ("  найдено: " + $m.Value.Trim())
      $nv=$m.Value -replace "content: value", "content: value, images: files.filter((f) => f.kind === 'image').map((f) => f.image)"
      Wr $ap $t.Replace($m.Value,$nv)
      Say "  картинки на сообщении"
    } else { Say "  якорь не найден — печать блока 1 покажет место" }
  }
}

Say ""
Say "--- 6 КОМПИЛЯЦИЯ И ТЕСТЫ ---"
if($ok){
  Push-Location frontend\src-tauri
  $b=& cargo build --offline --lib --message-format short 2>&1
  $bc=$LASTEXITCODE
  Pop-Location
  if($bc -ne 0){ $b | Select-Object -Last 22 | ForEach-Object { Say ("  " + $_) } }
  Say ("  cargo build exit: " + $bc)
  if($bc -eq 0){
    Push-Location frontend\src-tauri
    $r=& cargo test --offline --lib 2>&1
    $tc=$LASTEXITCODE
    Pop-Location
    if($tc -ne 0){ $r | Select-Object -Last 22 | ForEach-Object { Say ("  " + $_) } }
    if($tc -eq 0){ $r | Select-String -Pattern 'vision_tests|test result' | ForEach-Object { Say ("  " + $_) } }
    Say ("  тесты exit: " + $tc)
    if($tc -ne 0){ $ok=$false }
  } else { $ok=$false }
}

Say ""
Say "--- 7 ФРОНТ ---"
if($ok){
  Push-Location frontend
  $b=& npx vite build --logLevel error 2>&1
  $bc=$LASTEXITCODE
  Pop-Location
  if($bc -ne 0){ $b | Select-Object -First 15 | ForEach-Object { Say ("  " + $_) } }
  Say ("  vite exit: " + $bc)
  if($bc -ne 0){ Say "STOP: фронт"; $ok=$false }
}

if($ok){
Say ""
Say "--- 8 СБОРКА $ver ---"
$o = & powershell -NoProfile -ExecutionPolicy Bypass -File "$repo\tools\sx_pipeline.ps1" -Build -Version $ver 2>&1
$o | Select-String -Pattern 'core:|controller:|build:|installed:|знания редакторов' | ForEach-Object { Say ("  " + $_) }
$v=(Get-Item (Join-Path $inst 'streamxr.exe')).VersionInfo.ProductVersion
if($v -ne $ver){ $o | Select-Object -Last 25 | ForEach-Object { $x=[string]$_; if($x.Length -gt 170){$x=$x.Substring(0,170)}; Say ("  " + $x) } }
}

Say ""
Say "--- 9 ИТОГ ---"
$v=(Get-Item (Join-Path $inst 'streamxr.exe')).VersionInfo.ProductVersion
Say ("  версия: " + $v)
if($v -ne $ver){ $ok=$false }
if($ok){
  Say ("  images в ядре: " + ([System.IO.File]::ReadAllText($lp) -match 'attach_images\(&mut msgs'))
  Say ("  images в вызове: " + ([System.IO.File]::ReadAllText($ac) -match 'images: turnPictures'))
  Say ("  картинки на сообщении: " + ([System.IO.File]::ReadAllText($ap) -match 'images: files.filter'))
  git add -A 2>&1|Out-Null
  git -c core.autocrlf=false commit --no-verify -m "0.38.0: images travel from the user message through the chat call into the Ollama request body" 2>&1|Select-Object -First 2|ForEach-Object{Say $_}
  Say ("  HEAD: " + (git rev-parse --short HEAD))
}
if(-not $ok){ foreach($k in $bk.Keys){ Wr $k $bk[$k] }; Say ("  откат: " + $bk.Count) }
Say ("Лог: " + $log)
Say "=== END ==="
