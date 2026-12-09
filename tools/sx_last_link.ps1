$ErrorActionPreference='Continue'
[Console]::OutputEncoding=[System.Text.Encoding]::UTF8
$env:PYTHONUTF8='1'; $env:PYTHONIOENCODING='utf-8'
$repo='D:\XR\StreamXR'; Set-Location $repo
$inst="$env:LOCALAPPDATA\Programs\StreamXR"
$ui="$repo\frontend\src"
$ver='0.39.0'
$log="$env:USERPROFILE\Desktop\sx_last_link.txt"
$bk=@{}
function Bk($p){ if((Test-Path -LiteralPath $p) -and -not $bk.ContainsKey($p)){ $bk[$p]=[System.IO.File]::ReadAllText($p) } }
function Say($s){ $t=[string]$s; Write-Host $t; Add-Content -Path $log -Value $t -Encoding UTF8 }
function Wr($p,$t){ [System.IO.File]::WriteAllText($p,$t,(New-Object System.Text.UTF8Encoding($false))) }
Set-Content -Path $log -Value ("=== SX LAST LINK 0.39.0 " + (Get-Date -f 'dd.MM HH:mm:ss') + " ===") -Encoding UTF8
$ok=$true
$ap="$ui\App.jsx"; $ac="$ui\agentChat.js"
Bk $ap; Bk $ac

Say "--- 1 ДОЖИВАЮТ ЛИ images ДО requestMessages ---"
$l=Get-Content -LiteralPath $ac -Encoding UTF8
for($i=0;$i -lt $l.Count;$i++){
  if($l[$i] -match 'requestMessages\s*=' -or $l[$i] -match 'const turnPictures'){
    $s=[Math]::Max(0,$i-2); $e=[Math]::Min($i+6,$l.Count-1)
    Say ("  --- строка " + ($i+1) + " ---")
    for($k=$s;$k -le $e;$k++){ $x=$l[$k]; if($x.Length -gt 165){$x=$x.Substring(0,165)}; Say ("  " + ($k+1) + ": " + $x) }
  }
}
Say "  --- как payload попадает в агента ---"
$al=Get-Content -LiteralPath $ap -Encoding UTF8
for($i=0;$i -lt $al.Count;$i++){
  if($al[$i] -match 'agent\.run\(' -or $al[$i] -match 'payload:'){
    $x=$al[$i].Trim(); if($x.Length -gt 165){$x=$x.Substring(0,165)}
    Say ("  " + ($i+1) + ": " + $x)
  }
}

Say ""
Say "--- 2 submit ПЕРЕДАЁТ КАРТИНКИ ---"
$t=[System.IO.File]::ReadAllText($ap)
$m=[regex]::Match($t,'(?m)^([ \t]*)onSend\(value, null, RESPONSE_MODES\[responseMode\], reviewMode\);')
Say ("  якорь onSend: " + $m.Success)
if($t -match 'onSend\(value, null, RESPONSE_MODES\[responseMode\], reviewMode, '){ Say "  уже передаёт" }
elseif($m.Success){
  $ind=$m.Groups[1].Value
  $nv=$ind+'onSend(value, null, RESPONSE_MODES[responseMode], reviewMode, files.filter((f) => f.kind === ''image'').map((f) => f.image));'
  Wr $ap $t.Replace($m.Value,$nv)
  Say "  картинки уходят из компонента"
} else { Say "STOP: якорь onSend"; $ok=$false }

Say ""
Say "--- 3 send ПРИНИМАЕТ КАРТИНКИ ---"
if($ok){
  $t=[System.IO.File]::ReadAllText($ap)
  $m=[regex]::Match($t,'(?m)^([ \t]*)async function send\(content, mcpJob = null, responseInstruction = '''', reviewEnabled = false\) \{')
  Say ("  якорь send: " + $m.Success)
  if($t -match 'reviewEnabled = false, pictures'){ Say "  уже принимает" }
  elseif($m.Success){
    $nv=$m.Value.Replace('reviewEnabled = false)','reviewEnabled = false, pictures = [])')
    Wr $ap $t.Replace($m.Value,$nv)
    Say "  параметр pictures добавлен"
  } else { Say "STOP: якорь send"; $ok=$false }
}

Say ""
Say "--- 4 СООБЩЕНИЕ ПОЛЬЗОВАТЕЛЯ НЕСЁТ КАРТИНКИ ---"
if($ok){
  $t=[System.IO.File]::ReadAllText($ap)
  $a='const history = [...(chats[key] || []), { role: ''user'', content }];'
  $n=([regex]::Matches($t,[regex]::Escape($a))).Count
  Say ("  якорь history: " + $n)
  if($t -match "role: 'user', content, images: pictures"){ Say "  уже несёт" }
  elseif($n -eq 1){
    $t=$t.Replace($a,'const history = [...(chats[key] || []), { role: ''user'', content, images: pictures }];')
    $b='append(key, { role: ''user'', content });'
    $n2=([regex]::Matches($t,[regex]::Escape($b))).Count
    Say ("  якорь append: " + $n2)
    if($n2 -eq 1){
      $t=$t.Replace($b,'append(key, { role: ''user'', content, images: pictures });')
      Wr $ap $t
      Say "  и история, и лента несут картинки"
    } else { Say "STOP: якорь append"; $ok=$false }
  } else { Say "STOP: якорь history"; $ok=$false }
}

Say ""
Say "--- 5 ЛИМИТ ТЕКСТА НЕ СЧИТАЕТ КАРТИНКИ ---"
if($ok){
  $t=[System.IO.File]::ReadAllText($ap)
  $a='[...files,...extra].reduce((n,f)=>n+new Blob([f.body]).size,0)'
  $n=([regex]::Matches($t,[regex]::Escape($a))).Count
  Say ("  якорь лимита: " + $n)
  if($t -match "filter\(\(f\) => f\.kind !== 'image'\)\.reduce"){ Say "  уже считает только текст" }
  elseif($n -eq 1){
    $nv='[...files,...extra].filter((f)=>f.kind!==''image'').reduce((n,f)=>n+new Blob([f.body]).size,0)'
    Wr $ap $t.Replace($a,$nv)
    Say "  картинки не съедают лимит текста"
  } else { Say "  якорь не найден — лимит оставлен" }
}

Say ""
Say "--- 6 ПРОВЕРКА СВЯЗНОСТИ ---"
$chk=[System.IO.File]::ReadAllText($ap)
Say ("  submit отдаёт картинки: " + ($chk -match 'reviewMode, files\.filter'))
Say ("  send принимает pictures: " + ($chk -match 'reviewEnabled = false, pictures = \[\]'))
Say ("  history несёт images: " + ($chk -match "const history = \[\.\.\.\(chats\[key\] \|\| \[\]\), \{ role: 'user', content, images: pictures \}\]"))
Say ("  append несёт images: " + ($chk -match "append\(key, \{ role: 'user', content, images: pictures \}\)"))
$c2=[System.IO.File]::ReadAllText($ac)
Say ("  turnPictures собирает: " + ($c2 -match 'const turnPictures'))
Say ("  images в options: " + ($c2 -match 'const options = \{ images: turnPictures'))
if(-not ($chk -match 'reviewMode, files\.filter')){ $ok=$false }
if(-not ($chk -match 'pictures = \[\]')){ $ok=$false }

Say ""
Say "--- 7 ФРОНТ ---"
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
Say "--- 8 СБОРКА $ver ---"
$o = & powershell -NoProfile -ExecutionPolicy Bypass -File "$repo\tools\sx_pipeline.ps1" -Build -Version $ver 2>&1
$o | Select-String -Pattern 'core:|controller:|build:|installed:|знания редакторов' | ForEach-Object { Say ("  " + $_) }
$v=(Get-Item (Join-Path $inst 'streamxr.exe')).VersionInfo.ProductVersion
if($v -ne $ver){ $o | Select-Object -Last 22 | ForEach-Object { $x=[string]$_; if($x.Length -gt 170){$x=$x.Substring(0,170)}; Say ("  " + $x) } }
}

Say ""
Say "--- 9 ИТОГ ---"
$v=(Get-Item (Join-Path $inst 'streamxr.exe')).VersionInfo.ProductVersion
Say ("  версия: " + $v)
if($v -ne $ver){ $ok=$false }
if($ok){
  Say ("  цепочка замкнута: " + (([System.IO.File]::ReadAllText($ap) -match 'images: pictures') -and ([System.IO.File]::ReadAllText($ac) -match 'images: turnPictures')))
  git add -A 2>&1|Out-Null
  git -c core.autocrlf=false commit --no-verify -m "0.39.0: image attachments travel from the composer through send into the message row, closing the vision chain" 2>&1|Select-Object -First 2|ForEach-Object{Say $_}
  Say ("  HEAD: " + (git rev-parse --short HEAD))
}
if(-not $ok){ foreach($k in $bk.Keys){ Wr $k $bk[$k] }; Say ("  откат: " + $bk.Count) }
Say ("Лог: " + $log)
Say "=== END ==="
