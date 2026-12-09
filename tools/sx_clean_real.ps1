$ErrorActionPreference='Continue'
[Console]::OutputEncoding=[System.Text.Encoding]::UTF8
$log="$env:USERPROFILE\Desktop\sx_clean_real.txt"
function Say($s){ $t=[string]$s; Write-Host $t; Add-Content -Path $log -Value $t -Encoding UTF8 }
$skip=@('node_modules','.git','$recycle.bin','system volume information','winsxs')
function Walk($root,$budget){
  $res=New-Object System.Collections.ArrayList
  if(-not [System.IO.Directory]::Exists($root)){ return @{files=@();hit=$false} }
  $stack=New-Object System.Collections.Stack; $stack.Push($root); $n=0; $hit=$false
  while($stack.Count -gt 0){
    if($n -ge $budget){ $hit=$true; break }
    $dir=$stack.Pop(); $entries=@()
    try{ $entries=@([System.IO.Directory]::EnumerateFileSystemEntries($dir)) } catch { continue }
    foreach($e in $entries){
      if($n -ge $budget){ $hit=$true; break }
      $n++
      $name=[System.IO.Path]::GetFileName($e).ToLower()
      try{
        if([System.IO.Directory]::Exists($e)){ if($skip -contains $name){ continue }; $stack.Push($e) }
        else { [void]$res.Add((New-Object System.IO.FileInfo($e))) }
      } catch {}
    }
  }
  return @{files=$res.ToArray();hit=$hit}
}
function GB($files){ return [math]::Round((($files|Measure-Object -Property Length -Sum).Sum)/1GB,2) }
function Free($l){ $d=Get-PSDrive -Name $l -EA SilentlyContinue; if($d){return [math]::Round($d.Free/1GB,1)} return 0 }
Set-Content -Path $log -Value ("=== SX CLEAN REAL " + (Get-Date -f 'dd.MM HH:mm:ss') + " ===") -Encoding UTF8
$c0=Free 'C'; $d0=Free 'D'
Say ("  свободно до: C=" + $c0 + " ГБ  D=" + $d0 + " ГБ")

Say ""
Say "--- 1 ЧТО РЕАЛЬНО В МОИХ АРХИВАХ ---"
$dirs=@(Get-ChildItem -LiteralPath 'D:\XR' -Directory -EA SilentlyContinue | Where-Object { $_.Name -like '_sx_*' -or $_.Name -like '*quarantine*' } | Sort-Object Name)
Say ("  папок: " + $dirs.Count)
$rows=@()
foreach($d in $dirs){
  $w=Walk $d.FullName 40000
  $ext=@{}
  foreach($f in $w.files){ $k=$f.Extension.ToLower(); if(-not $ext.ContainsKey($k)){$ext[$k]=0}; $ext[$k]++ }
  $code=@($w.files | Where-Object { $_.Extension -in '.rs','.jsx','.js','.py','.blend','.uproject','.uasset','.ts','.tsx' })
  $top=($ext.GetEnumerator() | Sort-Object Value -Descending | Select-Object -First 4 | ForEach-Object { $_.Key + '=' + $_.Value }) -join ' '
  $rows+=[pscustomobject]@{name=$d.Name;path=$d.FullName;mb=[math]::Round((($w.files|Measure-Object -Property Length -Sum).Sum)/1MB,1);files=$w.files.Count;code=$code.Count;top=$top;hit=$w.hit}
}
$rows | Sort-Object mb -Descending | Select-Object -First 8 | ForEach-Object {
  Say ("  " + $_.name.PadRight(40) + " " + $_.mb.ToString().PadLeft(9) + " MB файлов=" + $_.files.ToString().PadLeft(5) + " кода=" + $_.code.ToString().PadLeft(4) + "  " + $_.top)
}
$onlySnap=@($rows | Where-Object { $_.code -eq 0 -and -not $_.hit -and $_.files -gt 0 })
$withCode=@($rows | Where-Object { $_.code -gt 0 })
Say ("  ТОЛЬКО снимки: " + $onlySnap.Count + " на " + [math]::Round((($onlySnap|Measure-Object mb -Sum).Sum)/1024,2) + " ГБ")
Say ("  содержат код: " + $withCode.Count + " на " + [math]::Round((($withCode|Measure-Object mb -Sum).Sum)/1024,2) + " ГБ")

Say ""
Say "--- 2 УДАЛЯЮ СНИМОЧНЫЕ, СВЕЖИЕ 3 ОСТАВЛЯЮ ---"
$keep=@($onlySnap | Sort-Object name -Descending | Select-Object -First 3)
$drop=@($onlySnap | Sort-Object name -Descending | Select-Object -Skip 3)
Say ("  оставляю: " + (($keep | ForEach-Object { $_.name }) -join ', '))
Say ("  удаляю: " + $drop.Count)
$freed=0
foreach($r in $drop){
  try{ Remove-Item -LiteralPath $r.path -Recurse -Force -EA Stop; $freed+=$r.mb }
  catch { Say ("  занято: " + $r.name) }
}
Say ("  освобождено: " + [math]::Round($freed/1024,2) + " ГБ")

Say ""
Say "--- 3 ДАТА ИЗ ИМЕНИ АРХИВА ---"
$pp='D:\XR\StreamXR\tools\sx_pipeline.ps1'
$raw=[System.IO.File]::ReadAllText($pp)
$line=[regex]::Match($raw,"(?m)^\`$arch\s*=.*$")
Say ("  было: " + $line.Value.Trim())
if($line.Success -and $line.Value -match 'Get-Date'){
  $new='$arch=''D:\XR\_sx_snapshots_archive'''
  $bak=$raw
  [System.IO.File]::WriteAllText($pp,$raw.Replace($line.Value,$new),(New-Object System.Text.UTF8Encoding($true)))
  $errs=$null;$toks=$null
  [System.Management.Automation.Language.Parser]::ParseFile($pp,[ref]$toks,[ref]$errs)|Out-Null
  Say ("  стало: " + $new + "   ошибок разбора: " + $errs.Count)
  if($errs.Count -gt 0){ [System.IO.File]::WriteAllText($pp,$bak,(New-Object System.Text.UTF8Encoding($true))); Say "  откат" }
} else { Say "  даты уже нет" }

Say ""
Say "--- 4 ЧТО СЪЕДАЕТ ДИСК C ---"
$targets=@{
 'Модели Ollama'       = "$env:USERPROFILE\.ollama"
 'Модели LM Studio'    = "$env:USERPROFILE\.lmstudio"
 'Кэш LM Studio'       = "$env:USERPROFILE\.cache\lm-studio"
 'Cargo registry'      = "$env:USERPROFILE\.cargo"
 'Rustup toolchains'   = "$env:USERPROFILE\.rustup"
 'Temp пользователя'   = "$env:LOCALAPPDATA\Temp"
 'Temp Windows'        = 'C:\Windows\Temp'
 'npm-cache Local'     = "$env:LOCALAPPDATA\npm-cache"
 'npm-cache Roaming'   = "$env:APPDATA\npm-cache"
 'pip cache'           = "$env:LOCALAPPDATA\pip\Cache"
 'Установка StreamXR'  = "$env:LOCALAPPDATA\Programs\StreamXR"
 'Programs прочие'     = "$env:LOCALAPPDATA\Programs"
 'Figma'               = "$env:LOCALAPPDATA\Figma"
 'Кэш WebView2'        = "$env:LOCALAPPDATA\Microsoft\EdgeWebView"
 'Packages Store'      = "$env:LOCALAPPDATA\Packages"
 'Package Cache'       = 'C:\ProgramData\Package Cache'
 'Windows Installer'   = 'C:\Windows\Installer'
 'Обновления Windows'  = 'C:\Windows\SoftwareDistribution\Download'
 'Docker'              = "$env:LOCALAPPDATA\Docker"
 'CrashDumps'          = "$env:LOCALAPPDATA\CrashDumps"
}
$csizes=@{}
foreach($k in ($targets.Keys | Sort-Object)){
  $p=$targets[$k]
  if(-not [System.IO.Directory]::Exists($p)){ continue }
  $w=Walk $p 200000
  $gb=GB $w.files
  $csizes[$p]=$gb
  $cut=if($w.hit){' (обрезано)'}else{''}
  if($gb -ge 0.05){ Say ("  " + $k.PadRight(22) + " " + $gb.ToString().PadLeft(8) + " ГБ  файлов=" + $w.files.Count + $cut) }
}
Say "  --- крупные папки профиля ---"
foreach($d in @(Get-ChildItem -LiteralPath $env:USERPROFILE -Directory -Force -EA SilentlyContinue)){
  if($d.Name -in 'AppData','.ollama','.lmstudio','.cargo','.rustup'){ continue }
  $w=Walk $d.FullName 60000
  $gb=GB $w.files
  if($gb -ge 1){ Say ("  " + $d.Name.PadRight(22) + " " + $gb + " ГБ") }
}
Say "  --- системные файлы ---"
foreach($f in 'C:\hiberfil.sys','C:\pagefile.sys','C:\swapfile.sys'){
  $i=Get-Item -LiteralPath $f -Force -EA SilentlyContinue
  if($i){ Say ("  " + $f + " : " + [math]::Round($i.Length/1GB,2) + " ГБ") }
}
$rb=Walk 'C:\$Recycle.Bin' 100000
Say ("  Корзина C: " + (GB $rb.files) + " ГБ (не чищу без твоего слова)")

Say ""
Say "--- 5 ЧИЩУ ВОССТАНОВИМОЕ НА C ---"
$safeC=@("$env:LOCALAPPDATA\Temp",'C:\Windows\Temp',"$env:LOCALAPPDATA\npm-cache","$env:APPDATA\npm-cache","$env:LOCALAPPDATA\pip\Cache",'C:\Windows\SoftwareDistribution\Download',"$env:LOCALAPPDATA\CrashDumps")
$cfreed=0
foreach($p in $safeC){
  if(-not [System.IO.Directory]::Exists($p)){ continue }
  $before=$csizes[$p]
  if(-not $before){ $w=Walk $p 200000; $before=GB $w.files }
  $fail=0
  foreach($e in @(Get-ChildItem -LiteralPath $p -Force -EA SilentlyContinue)){
    try{ Remove-Item -LiteralPath $e.FullName -Recurse -Force -EA Stop } catch { $fail++ }
  }
  $w2=Walk $p 200000
  $after=GB $w2.files
  $gain=[math]::Round($before-$after,2)
  $cfreed+=$gain
  Say ("  " + (Split-Path $p -Leaf).PadRight(24) + " " + $before + " -> " + $after + " ГБ  выиграно " + $gain + "  занято=" + $fail)
}
Say ("  всего по C: " + [math]::Round($cfreed,2) + " ГБ")

Say ""
Say "--- 6 ИТОГ ---"
$c1=Free 'C'; $d1=Free 'D'
Say ("  свободно после: C=" + $c1 + " ГБ  D=" + $d1 + " ГБ")
Say ("  выиграно:       C=" + [math]::Round($c1-$c0,1) + " ГБ  D=" + [math]::Round($d1-$d0,1) + " ГБ")
$left=@(Get-ChildItem -LiteralPath 'D:\XR' -Directory -EA SilentlyContinue | Where-Object { $_.Name -like '_sx_*' -or $_.Name -like '*quarantine*' })
Say ("  моих папок осталось: " + $left.Count)
Say ("  с кодом — решаем отдельно:")
$withCode | Sort-Object mb -Descending | Select-Object -First 8 | ForEach-Object { Say ("    " + $_.name.PadRight(40) + " " + $_.mb + " MB  " + $_.top) }
Say ("Лог: " + $log)
Say "=== END ==="
