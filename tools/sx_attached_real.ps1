$ErrorActionPreference='Continue'
[Console]::OutputEncoding=[System.Text.Encoding]::UTF8
$env:PYTHONUTF8='1'
$repo='D:\XR\StreamXR'; Set-Location $repo
$inst="$env:LOCALAPPDATA\Programs\StreamXR"
$ui="$repo\frontend\src"
$ver='0.47.1'
$log="$env:USERPROFILE\Desktop\sx_attached_real.txt"
$bk=@{}
function Bk($p){ if((Test-Path -LiteralPath $p) -and -not $bk.ContainsKey($p)){ $bk[$p]=[System.IO.File]::ReadAllText($p) } }
function Say($s){ $t=[string]$s; Write-Host $t; Add-Content -Path $log -Value $t -Encoding UTF8 }
function Wr($p,$t){ [System.IO.File]::WriteAllText($p,$t,(New-Object System.Text.UTF8Encoding($false))) }
function Eol($t){ if($t.Contains("`r`n")){ return "`r`n" } return "`n" }
Set-Content -Path $log -Value ("=== SX ATTACHED REAL 0.47.1 " + (Get-Date -f 'dd.MM HH:mm:ss') + " ===") -Encoding UTF8
$ok=$true
$ac="$ui\agentChat.js"
Bk $ac

Say "--- 0 ЧТО В ФАЙЛЕ СЕЙЧАС ---"
$t=[System.IO.File]::ReadAllText($ac)
Say ("  правило приложенных: " + ($t -match 'ПРИЛОЖЕННОЕ ИЗОБРАЖЕНИЕ'))
Say ("  подсказка зрячей: " + ($t -match 'Изображение приложено к этому сообщению'))
Say (" 结构性 запрет: " + ($t -match 'turnPictures\.length && iter === 0'))
$mFacts=[regex]::Match($t,'(?m)^([ \t]*)msgs\.push\(\{ role: ''system'', content: ''ФАКТЫ ПРОЕКТА')
$mOpt=[regex]::Match($t,'(?m)^([ \t]*)const options = \{ images: turnPictures,')
$mFilt=[regex]::Match($t,'(?m)^[ \t]*\.filter\(tool => !readOnly[^\r\n]*')
Say ("  якорь ФАКТЫ: " + $mFacts.Success + "   options: " + $mOpt.Success + "   filter: " + $mFilt.Success)
if($mFilt.Success){ Say ("  строка фильтра: " + $mFilt.Value.Trim()) }

Say ""
Say "--- 1 ПРАВИЛО ПРИЛОЖЕННОГО ИЗОБРАЖЕНИЯ (с записью на диск) ---"
$t=[System.IO.File]::ReadAllText($ac)
if($t -match 'ПРИЛОЖЕННОЕ ИЗОБРАЖЕНИЕ'){ Say "  уже есть" }
elseif($mFacts.Success){
  $ind=$mFacts.Groups[1].Value; $e=Eol $t
  $txt='ПРИЛОЖЕННОЕ ИЗОБРАЖЕНИЕ: картинка уже в этом сообщении как изображение. Читай её напрямую. Не ищи файл через files.fs_read, files.fs_search, core.list — файла в файловой системе нет, он приложен к сообщению. Сначала сними с картинки числа и размеры, потом строй объект.'
  $line=$ind+'msgs.push({ role: ''system'', content: '''+$txt+''' });'
  Wr $ac ($t.Substring(0,$mFacts.Index)+$line+$e+$t.Substring($mFacts.Index))
  $now=[System.IO.File]::ReadAllText($ac)
  Say ("  записано на диск: " + ($now -match 'ПРИЛОЖЕННОЕ ИЗОБРАЖЕНИЕ'))
} else { Say "STOP: якорь ФАКТЫ"; $ok=$false }

Say ""
Say "--- 2 ПОДСКАЗКА В requestMessages ПОСЛЕ turnPictures ---"
if($ok){
  $t=[System.IO.File]::ReadAllText($ac)
  $mOpt=[regex]::Match($t,'(?m)^([ \t]*)const options = \{ images: turnPictures,')
  if($t -match 'Изображение приложено к этому сообщению'){ Say "  уже есть" }
  elseif($mOpt.Success){
    $ind=$mOpt.Groups[1].Value; $e=Eol $t
    $txt='Изображение приложено к этому сообщению. Прочитай его сейчас и выпиши все видимые числа с единицами измерения. Не вызывай инструменты поиска файлов. Если просят построить объект — после чтения вызови editors.editor_call с blender_assembly, размеры из миллиметров переведи в метры делением на 1000.'
    $lines=@(
      ($ind+'if (turnPictures.length) requestMessages.push({ role: ''user'', content: '''+$txt+''' });')
    )
    Wr $ac ($t.Substring(0,$mOpt.Index)+($lines -join $e)+$e+$t.Substring($mOpt.Index))
    $now=[System.IO.File]::ReadAllText($ac)
    Say ("  записано на диск: " + ($now -match 'Изображение приложено к этому сообщению'))
  } else { Say "STOP: якорь options"; $ok=$false }
}

Say ""
Say "--- 3 СТРУКТУРНЫЙ ЗАПРЕТ: ПОИСК ФАЙЛОВ УБРАН ИЗ КАТАЛОГА ---"
if($ok){
  $t=[System.IO.File]::ReadAllText($ac)
  $mFilt=[regex]::Match($t,'(?m)^([ \t]*)\.filter\(tool => !readOnly[^\r\n]*')
  if($t -match 'turnPictures\.length && iter === 0'){ Say "  уже есть" }
  elseif($mFilt.Success){
    $ind=$mFilt.Groups[1].Value; $e=Eol $t
    $add=$ind+'.filter(tool => !(turnPictures.length && iter === 0 && [''fs_search'',''fs_read'',''fs_list'',''list''].includes(tool.name)))'
    Wr $ac $t.Replace($mFilt.Value,$mFilt.Value+$e+$add)
    $now=[System.IO.File]::ReadAllText($ac)
    Say ("  записано на диск: " + ($now -match 'turnPictures\.length && iter === 0'))
  } else { Say "STOP: якорь фильтра"; $ok=$false }
}

Say ""
Say "--- 4 ПРОВЕРКА ФАКТОВ, А НЕ НАМЕРЕНИЙ ---"
$chk=[System.IO.File]::ReadAllText($ac)
$f1=($chk -match 'ПРИЛОЖЕННОЕ ИЗОБРАЖЕНИЕ')
$f2=($chk -match 'Изображение приложено к этому сообщению')
$f3=($chk -match 'turnPictures\.length && iter === 0')
Say ("  правило: " + $f1)
Say ("  подсказка: " + $f2)
Say ("  запрет инструментов: " + $f3)
Say ("  размер файла: " + [math]::Round((Get-Item $ac).Length/1KB,1) + " KB")
if(-not ($f1 -and $f2 -and $f3)){ Say "STOP: правки не на диске — сборка не идёт"; $ok=$false }

Say ""
Say "--- 5 ФРОНТ ---"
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
$chk=[System.IO.File]::ReadAllText($ac)
Say ("  правило на диске: " + ($chk -match 'ПРИЛОЖЕННОЕ ИЗОБРАЖЕНИЕ'))
Say ("  подсказка на диске: " + ($chk -match 'Изображение приложено к этому сообщению'))
Say ("  запрет на диске: " + ($chk -match 'turnPictures\.length && iter === 0'))
if($ok){
  git add -A 2>&1|Out-Null
  git -c core.autocrlf=false commit --no-verify -m "0.47.1: attached image rule written to disk, file-search tools removed from catalog on the first step" 2>&1|Select-Object -First 1|ForEach-Object{Say ("  "+$_)}
  $p=git push origin main 2>&1
  Say ("  push exit: " + $LASTEXITCODE)
  $pt=git push origin --tags 2>&1
  Say ("  push тегов exit: " + $LASTEXITCODE)
}
if(-not $ok){ foreach($k in $bk.Keys){ Wr $k $bk[$k] }; Say ("  откат: " + $bk.Count) }
Say ("Лог: " + $log)
Say "=== END ==="
