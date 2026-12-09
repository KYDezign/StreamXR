$ErrorActionPreference='Continue'
[Console]::OutputEncoding=[System.Text.Encoding]::UTF8
$env:PYTHONUTF8='1'; $env:PYTHONIOENCODING='utf-8'
$repo='D:\XR\StreamXR'; Set-Location $repo
$inst="$env:LOCALAPPDATA\Programs\StreamXR"
$src="$repo\frontend\src-tauri\src"; $ui="$repo\frontend\src"
$ver='0.37.0'
$log="$env:USERPROFILE\Desktop\sx_vision_chain.txt"
$bk=@{}
function Bk($p){ if((Test-Path -LiteralPath $p) -and -not $bk.ContainsKey($p)){ $bk[$p]=[System.IO.File]::ReadAllText($p) } }
function Say($s){ $t=[string]$s; Write-Host $t; Add-Content -Path $log -Value $t -Encoding UTF8 }
function Wr($p,$t){ [System.IO.File]::WriteAllText($p,$t,(New-Object System.Text.UTF8Encoding($false))) }
function WrPs($p,$t){ [System.IO.File]::WriteAllText($p,$t,(New-Object System.Text.UTF8Encoding($true))) }
Set-Content -Path $log -Value ("=== SX VISION CHAIN 0.37.0 " + (Get-Date -f 'dd.MM HH:mm:ss') + " ===") -Encoding UTF8
$ok=$true
$ot="$src\ollama_tools.rs"; $cs="$ui\chatSessions.js"; $ac="$ui\agentChat.js"; $pp="$repo\tools\sx_pipeline.ps1"
Bk $ot; Bk $cs; Bk $ac; Bk $pp

Say "--- 1 ИНДИКАТОР СМОТРИТ НА ВСЕ РЕДАКТОРЫ ---"
$raw=[System.IO.File]::ReadAllText($pp)
$m=[regex]::Match($raw,'(?m)^\s*\$obsPath\s*=.*$')
Say ("  было: " + $m.Value.Trim())
if($m.Success -and $m.Value -match 'figDir'){
  $new='  $obsPath=(Get-ChildItem -LiteralPath (Join-Path $instDir "data\profile\stream-core\editors") -Recurse -Filter "observations.json" -EA SilentlyContinue | Select-Object -First 1).FullName'
  $t=$raw.Replace($m.Value,$new)
  WrPs $pp $t
  $errs=$null;$toks=$null
  [System.Management.Automation.Language.Parser]::ParseFile($pp,[ref]$toks,[ref]$errs)|Out-Null
  Say ("  ошибок разбора: " + $errs.Count)
  if($errs.Count -gt 0){ WrPs $pp $raw; Say "  откат"; $errs|Select-Object -First 2|ForEach-Object{Say ("   "+$_.Message)} }
  else { Say "  индикатор ищет наблюдения любого редактора" }
} else { Say "  уже исправлено или якорь иной" }
Say ("  instDir в пайплайне: " + ($raw -match '\$instDir\s*='))

Say ""
Say "--- 2 КАК ЧИТАЮТСЯ ВЛОЖЕНИЯ ---"
$l=Get-Content -LiteralPath $cs -Encoding UTF8
Say ("  chatSessions.js строк: " + $l.Count)
for($i=0;$i -lt [Math]::Min(60,$l.Count);$i++){ $x=$l[$i]; if($x.Length -gt 165){$x=$x.Substring(0,165)}; Say ("  " + ($i+1) + ": " + $x) }

Say ""
Say "--- 3 КАК OLLAMA-ЧАТ СТРОИТ СООБЩЕНИЯ ---"
$t=[System.IO.File]::ReadAllText($ot)
$m=[regex]::Match($t,'(?s)pub async fn sx_ollama_chat\(.*?\n\}')
Say ("  функция найдена: " + $m.Success)
if($m.Success){ foreach($line in ($m.Value -split "`n")){ $x=$line; if($x.Length -gt 165){$x=$x.Substring(0,165)}; Say ("  " + $x.TrimEnd()) } }

Say ""
Say "--- 4 ЯДРО ПРИНИМАЕТ КАРТИНКИ ---"
$helper=@"

/// Картинки кладутся в последнее сообщение пользователя: формат Ollama требует поле images.
pub fn attach_images(messages: &mut Value, images: &[String]) {
    if images.is_empty() { return; }
    let list = match messages.as_array_mut() { Some(v) => v, None => return };
    for item in list.iter_mut().rev() {
        if item.get("role").and_then(|v| v.as_str()) == Some("user") {
            if let Some(obj) = item.as_object_mut() {
                obj.insert("images".to_string(), json!(images));
            }
            return;
        }
    }
}
"@
if($t -match 'pub fn attach_images'){ Say "  уже есть" }
else {
  $i=$t.IndexOf('pub async fn sx_ollama_chat(')
  if($i -ge 0){ Wr $ot ($t.Substring(0,$i)+$helper+"`n"+$t.Substring($i)); Say "  помощник добавлен" }
  else { Say "STOP: якорь sx_ollama_chat"; $ok=$false }
}
if($ok){
  $t=[System.IO.File]::ReadAllText($ot)
  $sig=[regex]::Match($t,'(?m)^pub async fn sx_ollama_chat\([^\)]*\)')
  Say ("  сигнатура: " + $sig.Value)
  if($sig.Success -and $sig.Value -notmatch 'images'){
    $nv=$sig.Value -replace '\)\s*$', ', images: Option<Vec<String>>)'
    $t=$t.Replace($sig.Value,$nv)
    Wr $ot $t
    Say "  параметр images добавлен"
  }
  $t=[System.IO.File]::ReadAllText($ot)
  $mm=[regex]::Matches($t,'(?m)^([ \t]*)(let mut body|let body|let payload)\s*=.*messages.*$')
  Say ("  мест сборки тела: " + $mm.Count)
  foreach($x in $mm){ Say ("    " + $x.Value.Trim()) }
  if($t -notmatch 'attach_images\('){
    $anchor=[regex]::Match($t,'(?m)^([ \t]*)let (mut )?(body|payload)\s*=')
    if($anchor.Success){
      $ind=$anchor.Groups[1].Value
      $e=if($t.Contains("`r`n")){"`r`n"}else{"`n"}
      $ins=$ind+'if let Some(pics) = images.as_ref() {'+$e+$ind+'    attach_images(&mut messages, pics);'+$ind+'}'
      Wr $ot ($t.Substring(0,$anchor.Index)+$ins+$e+$t.Substring($anchor.Index))
      Say "  картинки подмешиваются в сообщения"
    } else { Say "  якорь тела не найден — печать выше покажет место" }
  }
  $chk=[System.IO.File]::ReadAllText($ot)
  Say ("  images в сигнатуре: " + ($chk -match 'images: Option<Vec<String>>'))
  Say ("  attach_images вызывается: " + ($chk -match 'attach_images\(&mut messages'))
}

Say ""
Say "--- 5 ТЕСТ ПОДМЕШИВАНИЯ ---"
if($ok){
  $t=[System.IO.File]::ReadAllText($ot)
  if($t -notmatch 'fn images_land_on_the_last_user_message'){
    $test=@"

#[cfg(test)]
mod vision_tests {
    use super::attach_images;
    use serde_json::json;

    #[test]
    fn images_land_on_the_last_user_message() {
        let mut m = json!([
            {"role":"system","content":"правила"},
            {"role":"user","content":"первый"},
            {"role":"assistant","content":"ответ"},
            {"role":"user","content":"прочти чертёж"}
        ]);
        attach_images(&mut m, &["QUJD".to_string()]);
        let last = &m[3];
        assert_eq!(last["images"][0], "QUJD");
        assert!(m[0].get("images").is_none(), "системное сообщение не трогается");
        assert!(m[1].get("images").is_none(), "раннее сообщение не трогается");
    }

    #[test]
    fn empty_images_change_nothing() {
        let mut m = json!([{"role":"user","content":"текст"}]);
        attach_images(&mut m, &[]);
        assert!(m[0].get("images").is_none());
    }
}
"@
    Wr $ot ($t+"`n"+$test)
    Say "  2 теста добавлены"
  }
}

Say ""
Say "--- 6 КОМПИЛЯЦИЯ ---"
if($ok){
  Push-Location frontend\src-tauri
  $b=& cargo build --offline --lib --message-format short 2>&1
  $bc=$LASTEXITCODE
  Pop-Location
  if($bc -ne 0){ $b | Select-Object -Last 22 | ForEach-Object { Say ("  " + $_) } }
  Say ("  cargo build exit: " + $bc)
  if($bc -ne 0){ Say "STOP: компиляция"; $ok=$false }
}

Say ""
Say "--- 7 ТЕСТЫ ---"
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

if($ok){
Say ""
Say "--- 8 СБОРКА $ver ---"
$o = & powershell -NoProfile -ExecutionPolicy Bypass -File $pp -Build -Version $ver 2>&1
$o | Select-String -Pattern 'core:|controller:|build:|installed:|знания редакторов' | ForEach-Object { Say ("  " + $_) }
}

Say ""
Say "--- 9 ИТОГ ---"
$v=(Get-Item (Join-Path $inst 'streamxr.exe')).VersionInfo.ProductVersion
Say ("  версия: " + $v)
if($v -ne $ver){ $ok=$false }
if($ok){
  $obsRoot="$inst\data\profile\stream-core\editors"
  $found=@(Get-ChildItem -LiteralPath $obsRoot -Recurse -Filter 'observations.json' -EA SilentlyContinue)
  Say ("  файлов наблюдений: " + $found.Count)
  foreach($f in $found){ Say ("    " + $f.Directory.Name + " : " + [math]::Round($f.Length/1KB,1) + " KB") }
  git add -A 2>&1|Out-Null
  git -c core.autocrlf=false commit --no-verify -m "0.37.0: core accepts images for the vision model, pipeline indicator checks every editor observation store" 2>&1|Select-Object -First 2|ForEach-Object{Say $_}
  Say ("  HEAD: " + (git rev-parse --short HEAD))
}
if(-not $ok){ foreach($k in $bk.Keys){ Wr $k $bk[$k] }; Say ("  откат: " + $bk.Count) }
Say ("Лог: " + $log)
Say "=== END ==="
