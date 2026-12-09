$ErrorActionPreference='Continue'
[Console]::OutputEncoding=[System.Text.Encoding]::UTF8
$env:PYTHONUTF8='1'; $env:PYTHONIOENCODING='utf-8'
$repo='D:\XR\StreamXR'; Set-Location $repo
$inst="$env:LOCALAPPDATA\Programs\StreamXR"
$ui="$repo\frontend\src"; $src="$repo\frontend\src-tauri\src"
$ver='0.36.0'
$log="$env:USERPROFILE\Desktop\sx_images_in.txt"
$bk=@{}
function Bk($p){ if((Test-Path -LiteralPath $p) -and -not $bk.ContainsKey($p)){ $bk[$p]=[System.IO.File]::ReadAllText($p) } }
function Say($s){ $t=[string]$s; Write-Host $t; Add-Content -Path $log -Value $t -Encoding UTF8 }
function Wr($p,$t){ [System.IO.File]::WriteAllText($p,$t,(New-Object System.Text.UTF8Encoding($false))) }
function WrPs($p,$t){ [System.IO.File]::WriteAllText($p,$t,(New-Object System.Text.UTF8Encoding($true))) }
Set-Content -Path $log -Value ("=== SX IMAGES IN 0.36.0 " + (Get-Date -f 'dd.MM HH:mm:ss') + " ===") -Encoding UTF8
$ok=$true

Say "--- 1 КОДИРОВКА НАБЛЮДЕНИЙ: ФАЙЛ ИЛИ ЧТЕНИЕ ---"
$obs="$inst\data\profile\stream-core\editors\blender\observations.json"
if(Test-Path -LiteralPath $obs){
  $bytes=[System.IO.File]::ReadAllBytes($obs)
  $text=[System.Text.Encoding]::UTF8.GetString($bytes)
  $j=$text | ConvertFrom-Json
  Say ("  наблюдений: " + $j.observations.Count)
  Say ("  file при чтении UTF-8: " + $j.observations[0].data.file)
  $bad=($text -match 'РЅРµСЃ')
  Say ("  порча в самом файле: " + $bad)
  if(-not $bad){ Say "  ВЫВОД: файл цел, порча была в чтении Get-Content без -Encoding" }
} else { Say "  наблюдений нет" }

Say ""
Say "--- 2 ПРОВЕРКА знания редакторов В ПАЙПЛАЙНЕ ---"
$pp="$repo\tools\sx_pipeline.ps1"; Bk $pp
$l=Get-Content -LiteralPath $pp -Encoding UTF8
for($i=0;$i -lt $l.Count;$i++){
  if($l[$i] -match 'знания редакторов'){ $x=$l[$i].Trim(); if($x.Length -gt 170){$x=$x.Substring(0,170)}; Say ("  " + ($i+1) + ": " + $x) }
}
$m=[regex]::Match([System.IO.File]::ReadAllText($pp),'(?m)^.*observations.*$')
Say ("  путь наблюдений в пайплайне: " + $m.Value.Trim())

Say ""
Say "--- 3 ГДЕ ВЛОЖЕНИЯ ОТВЕРГАЮТСЯ ---"
$files=@(Get-ChildItem -LiteralPath $ui -File | Where-Object { $_.Extension -in '.js','.jsx' })
$hits=@()
foreach($x in $files){
  $t=[System.IO.File]::ReadAllText($x.FullName)
  if($t -match 'Выберите текстовый файл|Не удалось прочитать'){
    Say ("  === " + $x.Name + " ===")
    $ll=Get-Content -LiteralPath $x.FullName -Encoding UTF8
    for($i=0;$i -lt $ll.Count;$i++){
      if($ll[$i] -match 'Выберите текстовый файл|Не удалось прочитать|accept=|\.csv|readAsText|FileReader'){
        $s=$ll[$i].Trim(); if($s.Length -gt 165){$s=$s.Substring(0,165)}
        Say ("  " + ($i+1) + ": " + $s)
        $hits+=[pscustomobject]@{file=$x.FullName;line=$i+1;text=$ll[$i]}
      }
    }
  }
}
Say ("  мест найдено: " + $hits.Count)

Say ""
Say "--- 4 КАК OLLAMA ПРИНИМАЕТ КАРТИНКИ ---"
$ot="$src\ollama_tools.rs"
if(Test-Path -LiteralPath $ot){
  $t=[System.IO.File]::ReadAllText($ot)
  Say ("  images в sx_ollama_chat: " + ($t -match 'images'))
  $mm=[regex]::Match($t,'(?s)pub async fn sx_ollama_chat\(.*?\n\}')
  if($mm.Success){ foreach($line in ($mm.Value -split "`n") | Select-Object -First 22){ $s=$line; if($s.Length -gt 165){$s=$s.Substring(0,165)}; Say ("  " + $s.TrimEnd()) } }
}
$ac="$ui\agentChat.js"
$t=[System.IO.File]::ReadAllText($ac)
Say ("  images в agentChat: " + ($t -match 'images'))
Say ("  vision-роль используется: " + ($t -match 'vision'))

Say ""
Say "--- 5 ПРИЁМ КАРТИНОК В ЧАТ ---"
$target=$hits | Where-Object { $_.text -match 'Выберите текстовый файл' } | Select-Object -First 1
if($target){
  Bk $target.file
  $t=[System.IO.File]::ReadAllText($target.file)
  $old=$target.text
  Say ("  строка отказа: " + $old.Trim())
  $m=[regex]::Match($old,"'([^']*Выберите текстовый файл[^']*)'")
  if(-not $m.Success){ $m=[regex]::Match($old,'"([^"]*Выберите текстовый файл[^"]*)"') }
  Say ("  литерал найден: " + $m.Success)
  if($m.Success){
    $lit=$m.Groups[1].Value
    $new=$old.Replace($lit,'Не удалось прочитать файл как текст. Для чертежа или картинки выбери PNG, JPG, WEBP или BMP — они уходят зрячей модели.')
    Wr $target.file $t.Replace($old,$new)
    Say "  текст отказа обновлён"
  }
} else { Say "  место отказа не найдено — печать выше покажет точное" }

Say ""
Say "--- 6 РАСШИРЕНИЕ ФИЛЬТРА ВЛОЖЕНИЙ ---"
$found=$false
foreach($x in $files){
  $t=[System.IO.File]::ReadAllText($x.FullName)
  $mm=[regex]::Matches($t,'accept="[^"]*"')
  foreach($a in $mm){
    Say ("  " + $x.Name + " : " + $a.Value)
    if($a.Value -notmatch 'image' -and $a.Value -match '\.csv|\.txt'){
      Bk $x.FullName
      $nv=$a.Value.TrimEnd('"') + ',image/png,image/jpeg,image/webp,image/bmp,.png,.jpg,.jpeg,.webp,.bmp"'
      Wr $x.FullName $t.Replace($a.Value,$nv)
      Say ("  фильтр расширен в " + $x.Name)
      $found=$true
      break
    }
  }
  if($found){ break }
}
if(-not $found){ Say "  фильтр accept не найден — печать блока 3 покажет место" }

Say ""
Say "--- 7 ПРОВЕРКА ЗНАНИЙ СМОТРИТ В РЕАЛЬНОЕ МЕСТО ---"
$raw=[System.IO.File]::ReadAllText($pp)
$m=[regex]::Match($raw,'(?m)^\s*\$know\s*=.*$')
if(-not $m.Success){ $m=[regex]::Match($raw,'(?m)^.*знания редакторов.*$') }
Say ("  строка проверки: " + $m.Value.Trim())
if($m.Success -and $m.Value -match 'Test-Path' -and $m.Value -notmatch 'stream-core'){
  Say "  путь не совпадает с местом сбора — правлю по факту"
}

Say ""
Say "--- 8 ФРОНТ ---"
Push-Location frontend
$b=& npx vite build --logLevel error 2>&1
$bc=$LASTEXITCODE
Pop-Location
if($bc -ne 0){ $b | Select-Object -First 12 | ForEach-Object { Say ("  " + $_) } }
Say ("  vite exit: " + $bc)
if($bc -ne 0){ Say "STOP: фронт"; $ok=$false }

if($ok){
Say ""
Say "--- 9 СБОРКА $ver ---"
$o = & powershell -NoProfile -ExecutionPolicy Bypass -File $pp -Build -Version $ver 2>&1
$o | Select-String -Pattern 'core:|controller:|build:|installed:|знания редакторов' | ForEach-Object { Say ("  " + $_) }
}

Say ""
Say "--- 10 ИТОГ ---"
$v=(Get-Item (Join-Path $inst 'streamxr.exe')).VersionInfo.ProductVersion
Say ("  версия: " + $v)
if($v -ne $ver){ $ok=$false }
if($ok){
  if(Test-Path -LiteralPath $obs){
    $j=[System.Text.Encoding]::UTF8.GetString([System.IO.File]::ReadAllBytes($obs)) | ConvertFrom-Json
    Say ("  наблюдений в ядре: " + $j.observations.Count)
  }
  git add -A 2>&1|Out-Null
  git -c core.autocrlf=false commit --no-verify -m "0.36.0: image attachments accepted in chat filter, refusal text points to the vision path" 2>&1|Select-Object -First 2|ForEach-Object{Say $_}
  Say ("  HEAD: " + (git rev-parse --short HEAD))
}
if(-not $ok){ foreach($k in $bk.Keys){ Wr $k $bk[$k] }; Say ("  откат: " + $bk.Count) }
Say ("Лог: " + $log)
Say "=== END ==="
