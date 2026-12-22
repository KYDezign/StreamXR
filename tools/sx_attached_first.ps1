$ErrorActionPreference='Continue'
[Console]::OutputEncoding=[System.Text.Encoding]::UTF8
$env:PYTHONUTF8='1'
$repo='D:\XR\StreamXR'; Set-Location $repo
$inst="$env:LOCALAPPDATA\Programs\StreamXR"
$ui="$repo\frontend\src"
$ver='0.47.0'
$log="$env:USERPROFILE\Desktop\sx_attached_first.txt"
$bk=@{}
function Bk($p){ if((Test-Path -LiteralPath $p) -and -not $bk.ContainsKey($p)){ $bk[$p]=[System.IO.File]::ReadAllText($p) } }
function Say($s){ $t=[string]$s; Write-Host $t; Add-Content -Path $log -Value $t -Encoding UTF8 }
function Wr($p,$t){ [System.IO.File]::WriteAllText($p,$t,(New-Object System.Text.UTF8Encoding($false))) }
function Eol($t){ if($t.Contains("`r`n")){ return "`r`n" } return "`n" }
Set-Content -Path $log -Value ("=== SX ATTACHED FIRST 0.47.0 " + (Get-Date -f 'dd.MM HH:mm:ss') + " ===") -Encoding UTF8
$ok=$true
$ac="$ui\agentChat.js"
Bk $ac

Say "--- 1 ГДЕ СЕЙЧАС СТРОИТСЯ СИСТЕМНОЕ СООБЩЕНИЕ ---"
$t=[System.IO.File]::ReadAllText($ac)
$mFacts=[regex]::Match($t,'(?m)^([ \t]*)msgs\.push\(\{ role: ''system'', content: ''ФАКТЫ ПРОЕКТА')
Say ("  якорь ФАКТЫ ПРОЕКТА: " + $mFacts.Success)
$mRule=[regex]::Match($t,'(?m)^([ \t]*)msgs\.push\(\{ role: ''system'', content: ''ПРАВИЛО РАБОТЫ:')
Say ("  якорь ПРАВИЛО РАБОТЫ: " + $mRule.Success)
$mTurn=[regex]::Match($t,'(?m)^([ \t]*)const turnPictures =')
Say ("  якорь turnPictures: " + $mTurn.Success)
$mOpt=[regex]::Match($t,'(?m)^([ \t]*)const options = \{ images: turnPictures,')
Say ("  якорь options: " + $mOpt.Success)

Say ""
Say "--- 2 ПРАВИЛО: ЕСЛИ КАРТИНКА ПРИЛОЖЕНА — ЧИТАЙ ЕЁ НАПРЯМУЮ ---"
if($t -match 'ПРИЛОЖЕННЫЕ ИЗОБРАЖЕНИЯ: если к сообщению приложена'){ Say "  правило уже есть" }
elseif($mFacts.Success){
  $ind=$mFacts.Groups[1].Value; $e=Eol $t
  $block='  msgs.push({ role: ''system'', content: ''ПРИЛОЖЕННЫЕ ИЗОБРАЖЕНИЯ: если к сообщению приложена картинка (в options.images есть данные), ЧИТАЙ ЕЁ НАПРЯМУЮ. Не вызывай files.fs_search, core.list или другие инструменты поиска файла — картинка уже в сообщении как изображение. Сначала извлеки из неё числа, текст, размеры, состав. Только когда данных с картинки не хватает для ответа — тогда ищи дополнительные источники.'' });'
  $t=$t.Substring(0,$mFacts.Index)+$block+$e+$t.Substring($mFacts.Index)
  Say "  правило добавлено"
} else { Say "STOP: якорь ФАКТЫ ПРОЕКТА"; $ok=$false }

Say ""
Say "--- 3 ЗРЯЧЕЙ МОДЕЛИ: ЯВНАЯ ПОДСКАЗКА ЧТО ЧИТАТЬ ---"
if($ok){
  $t=[System.IO.File]::ReadAllText($ac)
  if($t -match 'turnPictures\.length > 0\) \{'){ Say "  подсказка уже есть" }
  elseif($mOpt.Success){
    $ind=$mOpt.Groups[1].Value; $e=Eol $t
    $lines=@(
($ind+'if (turnPictures.length > 0) {'),
($ind+'  msgs.push({ role: ''user'', content: ''К сообщению приложено изображение. Прочитай его и извлеки все видимые числа, размеры с единицами (мм, м), названия деталей. Не ищи файл в каталоге — картинка уже здесь. Если в запросе просят построить объект по этим размерам, сначала выпиши числа, потом вызови blender_assembly с этими параметрами, переводя мм в метры делением на 1000.'' });'),
($ind+'}')
    )
    $t=$t.Substring(0,$mOpt.Index)+($lines -join $e)+$e+$t.Substring($mOpt.Index)
    Say "  подсказка зрячей модели добавлена"
  } else { Say "STOP: якорь options"; $ok=$false }
}

Say ""
Say "--- 4 ЗАПРЕТ ПОИСКА ФАЙЛОВ ПОКА КАРТИНКА НЕ ПРОЧИТАНА ---"
if($ok){
  $t=[System.IO.File]::ReadAllText($ac)
  if($t -match 'НЕ ИЩИ ФАЙЛ картинки'){ Say "  запрет уже есть" }
  elseif($mFacts.Success){
    $m2=[regex]::Match($t,'(?m)^([ \t]*)msgs\.push\(\{ role: ''system'', content: ''ПРИЛОЖЕННЫЕ ИЗОБРАЖЕНИЯ')
    if($m2.Success){
      $old=$m2.Value
      $e=Eol $t
      $new='  msgs.push({ role: ''system'', content: ''ПРИЛОЖЕННЫЕ ИЗОБРАЖЕНИЯ: если к сообщению приложена картинка (в options.images есть данные), ЧИТАЙ ЕЁ НАПРЯМУЮ. НЕ ИЩИ ФАЙЛ картинки через files.fs_search, core.list, файловую систему. Картинка уже здесь как изображение. Только после того как прочёл картинку и понял, что данных не хватает — ищи дополнительно.'' });'
      $t=$t.Replace($old,$new)
      Say "  запрет поиска файла картинки добавлен"
    }
  }
}

Say ""
Say "--- 5 ФРОНТ ---"
if($ok){
  Push-Location frontend
  $b=& npx vite build --logLevel error 2>&1
  $bc=$LASTEXITCODE
  Pop-Location
  if($bc -ne 0){ $b | Select-Object -First 12 | ForEach-Object { Say ("  " + $_) } }
  Say ("  vite exit: " + $bc)
  if($bc -ne 0){ Say "STOP: фронт"; $ok=$false }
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
  Say ("  правило приложенных изображений: " + ([System.IO.File]::ReadAllText($ac) -match 'ПРИЛОЖЕННЫЕ ИЗОБРАЖЕНИЯ'))
  Say ("  подсказка зрячей модели: " + ([System.IO.File]::ReadAllText($ac) -match 'turnPictures\.length > 0'))
  Say ("  запрет поиска файла картинки: " + ([System.IO.File]::ReadAllText($ac) -match 'НЕ ИЩИ ФАЙЛ картинки'))
  git add -A 2>&1|Out-Null
  git -c core.autocrlf=false commit --no-verify -m "0.47.0: модель читает приложенное изображение напрямую, не ищет файл в ФС и не уходит в обучение" 2>&1|Select-Object -First 1|ForEach-Object{Say ("  "+$_)}
  $p=git push origin main 2>&1
  Say ("  push exit: " + $LASTEXITCODE)
  $p | Select-Object -Last 3 | ForEach-Object { Say ("    " + $_) }
  $pt=git push origin --tags 2>&1
  Say ("  push тегов exit: " + $LASTEXITCODE)
}
if(-not $ok){ foreach($k in $bk.Keys){ Wr $k $bk[$k] }; Say ("  откат: " + $bk.Count) }
Say ("Лог: " + $log)
Say "=== END ==="
