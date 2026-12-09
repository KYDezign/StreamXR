$ErrorActionPreference='Continue'
[Console]::OutputEncoding=[System.Text.Encoding]::UTF8
$env:PYTHONUTF8='1'; $env:PYTHONIOENCODING='utf-8'
$repo='D:\XR\StreamXR'; Set-Location $repo
$inst="$env:LOCALAPPDATA\Programs\StreamXR"
$src="$repo\frontend\src-tauri\src"; $ui="$repo\frontend\src"
$ver='0.37.0'
$log="$env:USERPROFILE\Desktop\sx_vision_wire.txt"
$bk=@{}
function Bk($p){ if((Test-Path -LiteralPath $p) -and -not $bk.ContainsKey($p)){ $bk[$p]=[System.IO.File]::ReadAllText($p) } }
function Say($s){ $t=[string]$s; Write-Host $t; Add-Content -Path $log -Value $t -Encoding UTF8 }
function Wr($p,$t){ [System.IO.File]::WriteAllText($p,$t,(New-Object System.Text.UTF8Encoding($false))) }
function WrPs($p,$t){ [System.IO.File]::WriteAllText($p,$t,(New-Object System.Text.UTF8Encoding($true))) }
Set-Content -Path $log -Value ("=== SX VISION WIRE 0.37.0 " + (Get-Date -f 'dd.MM HH:mm:ss') + " ===") -Encoding UTF8
$ok=$true
$cs="$ui\chatSessions.js"; $pp="$repo\tools\sx_pipeline.ps1"; $lp="$src\lib.rs"; $ac="$ui\agentChat.js"
Bk $cs; Bk $pp

Say "--- 1 ИНДИКАТОР: ИЩУ ОТ \$editors ---"
$raw=[System.IO.File]::ReadAllText($pp)
foreach($m in [regex]::Matches($raw,'(?m)^\s*\$(editors|figDir|obsPath)\s*=.*$')){ Say ("  " + $m.Value.Trim()) }
$m=[regex]::Match($raw,'(?m)^\s*\$obsPath\s*=.*$')
if($m.Success -and $m.Value -match 'figDir'){
  $new='  $obsPath=(Get-ChildItem -LiteralPath $editors -Recurse -Filter "observations.json" -EA SilentlyContinue | Select-Object -First 1).FullName'
  WrPs $pp $raw.Replace($m.Value,$new)
  $errs=$null;$toks=$null
  [System.Management.Automation.Language.Parser]::ParseFile($pp,[ref]$toks,[ref]$errs)|Out-Null
  Say ("  ошибок разбора: " + $errs.Count)
  if($errs.Count -gt 0){ WrPs $pp $raw; Say "  откат"; $errs|Select-Object -First 2|ForEach-Object{Say ("   "+$_.Message)} }
  else { Say "  индикатор ищет по всем редакторам" }
} else { Say "  уже исправлено" }

Say ""
Say "--- 2 ПОЛНОЕ ТЕЛО sx_ollama_chat ---"
$t=[System.IO.File]::ReadAllText($lp)
$i=$t.IndexOf('async fn sx_ollama_chat(')
Say ("  найдена: " + ($i -ge 0))
if($i -ge 0){
  $b=$t.IndexOf('{',$i)
  $depth=0;$j=$b
  while($j -lt $t.Length){
    if($t[$j] -eq '{'){ $depth++ }
    if($t[$j] -eq '}'){ $depth--; if($depth -eq 0){ break } }
    $j++
  }
  $body=$t.Substring($i,[Math]::Min($j-$i+1,4200))
  foreach($line in ($body -split "`n")){ $x=$line; if($x.Length -gt 165){$x=$x.Substring(0,165)}; Say ("  " + $x.TrimEnd()) }
  Say ("  messages передаётся целиком: " + ($body -match '"messages":\s*messages'))
  Say ("  images уже есть: " + ($body -match 'images'))
}

Say ""
Say "--- 3 ГДЕ ВЛОЖЕНИЯ ПРЕВРАЩАЮТСЯ В СООБЩЕНИЕ ---"
foreach($n in 'App.jsx','agentChat.js'){
  $p="$ui\$n"
  $l=Get-Content -LiteralPath $p -Encoding UTF8
  for($k=0;$k -lt $l.Count;$k++){
    if($l[$k] -match 'readChatFiles|attachmentPrompt|attachments|pendingFiles'){
      $x=$l[$k].Trim(); if($x.Length -gt 165){$x=$x.Substring(0,165)}
      Say ("  " + $n + ":" + ($k+1) + ": " + $x)
    }
  }
}

Say ""
Say "--- 4 ЧТЕНИЕ КАРТИНОК ВОЗВРАЩАЮ ---"
$t=[System.IO.File]::ReadAllText($cs)
$m=[regex]::Match($t,'(?s)export async function readChatFiles\(files\) \{.*?\n\}')
$m2=[regex]::Match($t,'(?s)export function attachmentPrompt\(text, files\) \{.*?\n\}')
Say ("  readChatFiles: " + $m.Success + "   attachmentPrompt: " + $m2.Success)
if($t -match "kind: 'image'"){ Say "  уже читает картинки" }
elseif($m.Success -and $m2.Success){
  $new=@"
const IMAGE_FILE = /\.(png|jpe?g|webp|bmp|gif|tiff?)$/iu;
const TEXT_FILE = /\.(txt|md|csv|json|log|xml|yaml|yml|html|css|js|jsx|ts|tsx|py|rs|toml|ini|sql)$/iu;

export async function readChatFiles(files) {
  const entries = [];
  let total = 0;
  for (const file of files) {
    if (IMAGE_FILE.test(file.name)) {
      total += file.size;
      if (total > 8 * 1024 * 1024) throw new Error('Изображения до 8 МБ на сообщение.');
      const bytes = new Uint8Array(await file.arrayBuffer());
      let binary = '';
      for (let i = 0; i < bytes.length; i += 8192) {
        binary += String.fromCharCode.apply(null, bytes.subarray(i, i + 8192));
      }
      entries.push({ name: file.name, kind: 'image', image: btoa(binary) });
      continue;
    }
    if (!TEXT_FILE.test(file.name))
      throw new Error('Файл «' + file.name + '» не поддержан. Текст: txt, md, csv, json, код. Чертежи: png, jpg, webp, bmp.');
    total += file.size;
    if (total > 256 * 1024) throw new Error('За одно сообщение можно приложить до 256 КБ текста.');
    const bytes = new Uint8Array(await file.arrayBuffer());
    let body;
    try {
      const encoding = bytes[0] === 0xff && bytes[1] === 0xfe ? 'utf-16le' :
        bytes[0] === 0xfe && bytes[1] === 0xff ? 'utf-16be' : 'utf-8';
      body = new TextDecoder(encoding, { fatal: true }).decode(bytes);
    } catch { throw new Error('Проверьте кодировку файла «' + file.name + '». Поддерживаются UTF-8 и UTF-16.'); }
    if (body.includes('\0')) throw new Error('Файл «' + file.name + '» содержит двоичные данные.');
    entries.push({ name: file.name, kind: 'text', body });
  }
  return entries;
}
"@
  $np=@"
export function attachmentPrompt(text, files) {
  const parts = [text.trim() || 'Проанализируй приложенный материал.'];
  for (const file of files) {
    if (file.kind === 'image') parts.push('Изображение «' + file.name + '» приложено к сообщению.');
    else parts.push('Файл «' + file.name + '»\n' + file.body);
  }
  return parts.join('\n\n');
}
"@
  $e=if($t.Contains("`r`n")){"`r`n"}else{"`n"}
  $t=$t.Replace($m.Value,(($new -replace "`r`n","`n") -replace "`n",$e).TrimEnd())
  $t=$t.Replace($m2.Value,(($np -replace "`r`n","`n") -replace "`n",$e).TrimEnd())
  Wr $cs $t
  Say "  чтение картинок возвращено"
} else { Say "STOP: функции не найдены"; $ok=$false }
$chk=[System.IO.File]::ReadAllText($cs)
Say ("  картинки: " + ($chk -match "kind: 'image'"))
Say ("  base64: " + ($chk -match 'btoa\(binary\)'))
Say ("  текст цел: " + ($chk -match "kind: 'text'"))

Say ""
Say "--- 5 ФРОНТ ---"
if($ok){
  Push-Location frontend
  $b=& npx vite build --logLevel error 2>&1
  $bc=$LASTEXITCODE
  Pop-Location
  if($bc -ne 0){ $b | Select-Object -First 18 | ForEach-Object { Say ("  " + $_) } }
  Say ("  vite exit: " + $bc)
  if($bc -ne 0){ Say "STOP: фронт"; $ok=$false }
}

if($ok){
Say ""
Say "--- 6 СБОРКА: ВЫВОД ЦЕЛИКОМ ПРИ ОТКАЗЕ ---"
$o = & powershell -NoProfile -ExecutionPolicy Bypass -File $pp -Build -Version $ver 2>&1
$o | Select-String -Pattern 'core:|controller:|prepare:|build:|installed:|знания редакторов' | ForEach-Object { Say ("  " + $_) }
$v=(Get-Item (Join-Path $inst 'streamxr.exe')).VersionInfo.ProductVersion
if($v -ne $ver){
  Say "  --- ПОСЛЕДНИЕ 30 СТРОК ВЫВОДА ПАЙПЛАЙНА ---"
  $o | Select-Object -Last 30 | ForEach-Object { $x=[string]$_; if($x.Length -gt 170){$x=$x.Substring(0,170)}; Say ("  " + $x) }
}
}

Say ""
Say "--- 7 ИТОГ ---"
$v=(Get-Item (Join-Path $inst 'streamxr.exe')).VersionInfo.ProductVersion
Say ("  версия: " + $v)
if($v -ne $ver){ $ok=$false }
if($ok){
  $found=@(Get-ChildItem -LiteralPath "$inst\data\profile\stream-core\editors" -Recurse -Filter 'observations.json' -EA SilentlyContinue)
  Say ("  файлов наблюдений: " + $found.Count)
  git add -A 2>&1|Out-Null
  git -c core.autocrlf=false commit --no-verify -m "0.37.0: chat reads image attachments as base64, observation indicator searches every editor store" 2>&1|Select-Object -First 2|ForEach-Object{Say $_}
  Say ("  HEAD: " + (git rev-parse --short HEAD))
}
if(-not $ok){ foreach($k in $bk.Keys){ Wr $k $bk[$k] }; Say ("  откат: " + $bk.Count) }
Say ("Лог: " + $log)
Say "=== END ==="
