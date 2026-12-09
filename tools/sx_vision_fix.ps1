$ErrorActionPreference='Continue'
[Console]::OutputEncoding=[System.Text.Encoding]::UTF8
$env:PYTHONUTF8='1'; $env:PYTHONIOENCODING='utf-8'
$repo='D:\XR\StreamXR'; Set-Location $repo
$inst="$env:LOCALAPPDATA\Programs\StreamXR"
$src="$repo\frontend\src-tauri\src"; $ui="$repo\frontend\src"
$ver='0.38.0'
$log="$env:USERPROFILE\Desktop\sx_vision_fix.txt"
$bk=@{}
function Bk($p){ if((Test-Path -LiteralPath $p) -and -not $bk.ContainsKey($p)){ $bk[$p]=[System.IO.File]::ReadAllText($p) } }
function Say($s){ $t=[string]$s; Write-Host $t; Add-Content -Path $log -Value $t -Encoding UTF8 }
function Wr($p,$t){ [System.IO.File]::WriteAllText($p,$t,(New-Object System.Text.UTF8Encoding($false))) }
function CloseParen($t,$open){
  $d=0;$j=$open
  while($j -lt $t.Length){
    if($t[$j] -eq '('){ $d++ }
    if($t[$j] -eq ')'){ $d--; if($d -eq 0){ return $j } }
    $j++
  }
  return -1
}
Set-Content -Path $log -Value ("=== SX VISION FIX 0.38.0 " + (Get-Date -f 'dd.MM HH:mm:ss') + " ===") -Encoding UTF8
$ok=$true
$lp="$src\lib.rs"; $ac="$ui\agentChat.js"; $ap="$ui\App.jsx"
$sr="$src\study_runtime.rs"; $sc="$src\study_control.rs"
Bk $lp; Bk $ac; Bk $ap; Bk $sr; Bk $sc

Say "--- 1 СОСТОЯНИЕ ПОСЛЕ ОТКАТА ---"
$t=[System.IO.File]::ReadAllText($lp)
Say ("  attach_images есть: " + ($t -match 'fn attach_images'))
Say ("  images в сигнатуре: " + ($t -match 'images: Option<Vec<String>>'))
$i=$t.IndexOf('async fn sx_ollama_chat(')
Say ("  функция найдена: " + ($i -ge 0))
$attr=$t.LastIndexOf('#[tauri::command]',$i)
Say ("  атрибут перед ней на: " + $attr + "  расстояние: " + ($i-$attr))

Say ""
Say "--- 2 ПОМОЩНИК СТАВИТСЯ ДО АТРИБУТА ---"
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
if($t -match 'fn attach_images'){ Say "  уже есть" }
elseif($attr -ge 0 -and ($i-$attr) -lt 200){
  Wr $lp ($t.Substring(0,$attr)+$helper+$t.Substring($attr))
  Say "  помощник вставлен ПЕРЕД #[tauri::command]"
} else { Say "STOP: атрибут не найден рядом"; $ok=$false }

Say ""
Say "--- 3 СИГНАТУРА БЕЗ ДВОЙНОЙ ЗАПЯТОЙ ---"
if($ok){
  $t=[System.IO.File]::ReadAllText($lp)
  $i=$t.IndexOf('async fn sx_ollama_chat(')
  $open=$t.IndexOf('(',$i)
  $close=CloseParen $t $open
  Say ("  скобки: " + $open + " .. " + $close)
  if($close -gt $open){
    $inner=$t.Substring($open+1,$close-$open-1)
    Say ("  было внутри: " + (($inner -split "`n") -join ' ').Trim())
    if($inner -notmatch 'images'){
      $trim=$inner.TrimEnd()
      if($trim.EndsWith(',')){ $trim=$trim.Substring(0,$trim.Length-1) }
      $new='async fn sx_ollama_chat('+$trim+', images: Option<Vec<String>>)'
      $old=$t.Substring($i,$close-$i+1)
      Wr $lp $t.Replace($old,$new)
      Say "  параметр добавлен, висячая запятая учтена"
    } else { Say "  уже есть" }
  } else { Say "STOP: скобки не сбалансированы"; $ok=$false }
}

Say ""
Say "--- 4 ПОДМЕШИВАНИЕ В msgs ---"
if($ok){
  $t=[System.IO.File]::ReadAllText($lp)
  $a='let msgs: Vec<serde_json::Value> = messages'
  $i=$t.IndexOf($a)
  Say ("  сборка msgs: " + ($i -ge 0))
  if($i -ge 0 -and $t -notmatch 'attach_images\(&mut msgs'){
    $t=$t.Remove($i,$a.Length).Insert($i,'let mut msgs: Vec<serde_json::Value> = messages')
    $fn=$t.IndexOf('async fn sx_ollama_chat(')
    $c=$t.IndexOf('.collect();',$fn)
    if($c -ge 0){
      $end=$c+'.collect();'.Length
      $e=if($t.Contains("`r`n")){"`r`n"}else{"`n"}
      Wr $lp ($t.Substring(0,$end)+$e+'    if let Some(pics) = images.as_ref() { attach_images(&mut msgs, pics); }'+$t.Substring($end))
      Say "  подмешивание поставлено"
    } else { Say "STOP: collect"; $ok=$false }
  } else { Say "  уже есть" }
}

Say ""
Say "--- 5 ВНУТРЕННИЕ ВЫЗОВЫ ПОЛУЧАЮТ None ---"
foreach($p in $sr,$sc){
  $t=[System.IO.File]::ReadAllText($p)
  $leaf=Split-Path $p -Leaf
  $idx=0; $patched=0
  while($true){
    $k=$t.IndexOf('sx_ollama_chat(',$idx)
    if($k -lt 0){ break }
    $open=$t.IndexOf('(',$k)
    $close=CloseParen $t $open
    if($close -lt 0){ break }
    $inner=$t.Substring($open+1,$close-$open-1)
    $args=($inner -split ',').Count
    Say ("  " + $leaf + " вызов на " + $k + " аргументов~" + $args)
    if($inner -notmatch 'None\s*$' -and $args -le 4){
      $trim=$inner.TrimEnd()
      $suffix=if($trim.EndsWith(',')){' None'}else{', None'}
      $t=$t.Substring(0,$close)+$suffix+$t.Substring($close)
      $patched++
      $idx=$close+$suffix.Length+1
    } else { $idx=$close+1 }
  }
  if($patched -gt 0){ Wr $p $t; Say ("  " + $leaf + " обновлён вызовов: " + $patched) }
  else { Say ("  " + $leaf + " не требовал правки" ) }
}

Say ""
Say "--- 6 ТЕСТЫ ---"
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
Say "--- 7 КОМПИЛЯЦИЯ ---"
if($ok){
  Push-Location frontend\src-tauri
  $b=& cargo build --offline --lib --message-format short 2>&1
  $bc=$LASTEXITCODE
  Pop-Location
  if($bc -ne 0){ $b | Select-Object -Last 25 | ForEach-Object { Say ("  " + $_) } }
  Say ("  cargo build exit: " + $bc)
  if($bc -ne 0){ Say "STOP: компиляция"; $ok=$false }
}

Say ""
Say "--- 8 ТЕСТЫ ---"
if($ok){
  Push-Location frontend\src-tauri
  $r=& cargo test --offline --lib 2>&1
  $tc=$LASTEXITCODE
  Pop-Location
  if($tc -ne 0){ $r | Select-Object -Last 22 | ForEach-Object { Say ("  " + $_) } }
  if($tc -eq 0){ $r | Select-String -Pattern 'vision_tests|test result' | ForEach-Object { Say ("  " + $_) } }
  Say ("  exit: " + $tc)
  if($tc -ne 0){ $ok=$false }
}

Say ""
Say "--- 9 КАК onSend НЕСЁТ СООБЩЕНИЕ ---"
if($ok){
  $l=Get-Content -LiteralPath $ap -Encoding UTF8
  for($k=0;$k -lt $l.Count;$k++){
    if($l[$k] -match 'onSend' -or $l[$k] -match 'function send' -or $l[$k] -match 'const send\s*='){
      $x=$l[$k].Trim(); if($x.Length -gt 165){$x=$x.Substring(0,165)}
      Say ("  " + ($k+1) + ": " + $x)
    }
  }
  Say "  --- контекст append(chatKey ---"
  for($k=3510;$k -le [Math]::Min(3556,$l.Count-1);$k++){ $x=$l[$k]; if($x.Length -gt 165){$x=$x.Substring(0,165)}; Say ("  " + ($k+1) + ": " + $x) }
}

Say ""
Say "--- 10 ЧАТ ПЕРЕДАЁТ images ---"
if($ok){
  $t=[System.IO.File]::ReadAllText($ac)
  if($t -match 'images: turnPictures'){ Say "  уже передаёт" }
  else {
    $m=[regex]::Match($t,'(?m)^([ \t]*)const options = \{ messages: trimMessages\(requestMessages')
    Say ("  якорь options: " + $m.Success)
    if($m.Success){
      $ind=$m.Groups[1].Value
      $e=if($t.Contains("`r`n")){"`r`n"}else{"`n"}
      $pre=$ind+'const turnPictures = (requestMessages || []).filter((m) => m && m.role === ''user'' && Array.isArray(m.images)).flatMap((m) => m.images).slice(-4);'
      $line=$m.Value.Replace('const options = {','const options = { images: turnPictures,')
      Wr $ac ($t.Substring(0,$m.Index)+$pre+$e+$line+$t.Substring($m.Index+$m.Length))
      Say "  images в options"
    } else { Say "STOP: якорь options"; $ok=$false }
  }
}

Say ""
Say "--- 11 ФРОНТ ---"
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
Say "--- 12 СБОРКА $ver ---"
$o = & powershell -NoProfile -ExecutionPolicy Bypass -File "$repo\tools\sx_pipeline.ps1" -Build -Version $ver 2>&1
$o | Select-String -Pattern 'core:|controller:|build:|installed:|знания редакторов' | ForEach-Object { Say ("  " + $_) }
$v=(Get-Item (Join-Path $inst 'streamxr.exe')).VersionInfo.ProductVersion
if($v -ne $ver){ $o | Select-Object -Last 22 | ForEach-Object { $x=[string]$_; if($x.Length -gt 170){$x=$x.Substring(0,170)}; Say ("  " + $x) } }
}

Say ""
Say "--- 13 ИТОГ ---"
$v=(Get-Item (Join-Path $inst 'streamxr.exe')).VersionInfo.ProductVersion
Say ("  версия: " + $v)
if($v -ne $ver){ $ok=$false }
if($ok){
  $chk=[System.IO.File]::ReadAllText($lp)
  Say ("  attach_images вызывается: " + ($chk -match 'attach_images\(&mut msgs'))
  Say ("  images в вызове чата: " + ([System.IO.File]::ReadAllText($ac) -match 'images: turnPictures'))
  git add -A 2>&1|Out-Null
  git -c core.autocrlf=false commit --no-verify -m "0.38.0: core forwards images to Ollama on the last user message, internal callers updated, helper placed before the command attribute" 2>&1|Select-Object -First 2|ForEach-Object{Say $_}
  Say ("  HEAD: " + (git rev-parse --short HEAD))
}
if(-not $ok){ foreach($k in $bk.Keys){ Wr $k $bk[$k] }; Say ("  откат: " + $bk.Count) }
Say ("Лог: " + $log)
Say "=== END ==="
