$ErrorActionPreference='Continue'
[Console]::OutputEncoding=[System.Text.Encoding]::UTF8
$env:PYTHONUTF8='1'
$repo='D:\XR\StreamXR'
$log="$env:USERPROFILE\Desktop\sx_reclaim_disk.txt"
function Say($s){ $t=[string]$s; Write-Host $t; Add-Content -Path $log -Value $t -Encoding UTF8 }
function Wr($p,$t){ [System.IO.File]::WriteAllText($p,$t,(New-Object System.Text.UTF8Encoding($true))) }
$skip=@('node_modules','.git','$recycle.bin','system volume information','windows','winsxs')
function DirSize($root,$budget){
  if(-not [System.IO.Directory]::Exists($root)){ return @{bytes=0;files=0;hit=$false} }
  $stack=New-Object System.Collections.Stack; $stack.Push($root)
  $bytes=0; $files=0; $n=0; $hit=$false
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
        else { $bytes += (New-Object System.IO.FileInfo($e)).Length; $files++ }
      } catch {}
    }
  }
  return @{bytes=$bytes;files=$files;hit=$hit}
}
function Free($letter){
  $d=Get-PSDrive -Name $letter -EA SilentlyContinue
  if($d){ return [math]::Round($d.Free/1GB,1) }
  return 0
}
Set-Content -Path $log -Value ("=== SX RECLAIM DISK " + (Get-Date -f 'dd.MM HH:mm:ss') + " ===") -Encoding UTF8
$freeC0=Free 'C'; $freeD0=Free 'D'
Say ("  свободно до:  C=" + $freeC0 + " ГБ   D=" + $freeD0 + " ГБ")

Say ""
Say "--- 1 МОИ АРХИВЫ В D:\XR ---"
$mine=@(Get-ChildItem -LiteralPath 'D:\XR' -Directory -EA SilentlyContinue |
  Where-Object { $_.Name -match '^_sx_(snapshots|archive|install_archive|prerestore|reclaim)' -or $_.Name -match 'quarantine' } |
  Sort-Object Name)
Say ("  папок: " + $mine.Count)
$total=0
$rows=@()
foreach($d in $mine){
  $s=DirSize $d.FullName 20000
  $mb=[math]::Round($s.bytes/1MB,1)
  $total+=$s.bytes
  $rows+=[pscustomobject]@{name=$d.Name;path=$d.FullName;mb=$mb;files=$s.files;time=$d.LastWriteTime}
}
$rows | Sort-Object mb -Descending | Select-Object -First 12 | ForEach-Object { Say ("  " + $_.name.PadRight(42) + " " + $_.mb + " MB  файлов=" + $_.files) }
Say ("  ВСЕГО в моих архивах: " + [math]::Round($total/1GB,2) + " ГБ")

Say ""
Say "--- 2 КРУПНЫЕ ВОССТАНОВИМЫЕ КАТАЛОГИ ---"
$targets=@(
 @{n='Rust target (все артефакты)';p="$repo\frontend\src-tauri\target"},
 @{n='Rust target/debug';p="$repo\frontend\src-tauri\target\debug"},
 @{n='Rust target/release';p="$repo\frontend\src-tauri\target\release"},
 @{n='кэш npm';p="$repo\frontend\node_modules\.cache"},
 @{n='exports';p="$repo\exports"},
 @{n='logs';p="$repo\logs"},
 @{n='установка StreamXR';p="$env:LOCALAPPDATA\Programs\StreamXR"},
 @{n='кэш DDC Unreal (общий)';p="$env:LOCALAPPDATA\UnrealEngine\Common\DerivedDataCache"}
)
$sizes=@{}
foreach($t in $targets){
  $s=DirSize $t.p 250000
  $gb=[math]::Round($s.bytes/1GB,2)
  $sizes[$t.p]=$gb
  $cut=if($s.hit){' (обрезано бюджетом)'}else{''}
  Say ("  " + $t.n.PadRight(30) + " " + $gb + " ГБ  файлов=" + $s.files + $cut)
}

Say ""
Say "--- 3 ПРОВЕРКА: В АРХИВАХ НЕТ ИСХОДНИКОВ ---"
$safe=@()
foreach($r in $rows){
  $src=@(Get-ChildItem -LiteralPath $r.path -Recurse -File -Include '*.rs','*.jsx','*.py','*.blend','*.uproject','*.uasset' -EA SilentlyContinue | Select-Object -First 1)
  if($src.Count -eq 0){ $safe+=$r }
  else { Say ("  ПРОПУСК (есть исходники): " + $r.name) }
}
Say ("  безопасных к удалению: " + $safe.Count)

Say ""
Say "--- 4 УДАЛЯЮ СВОИ СТАРЫЕ АРХИВЫ, СВЕЖИЕ 3 ОСТАВЛЯЮ ---"
$keep=@($safe | Sort-Object name -Descending | Select-Object -First 3)
$drop=@($safe | Sort-Object name -Descending | Select-Object -Skip 3)
Say ("  оставляю: " + (($keep | ForEach-Object { $_.name }) -join ', '))
Say ("  удаляю: " + $drop.Count + " папок")
$freed=0
foreach($r in $drop){
  try{
    Remove-Item -LiteralPath $r.path -Recurse -Force -EA Stop
    $freed+=$r.mb
    Say ("  удалено: " + $r.name + "  " + $r.mb + " MB")
  } catch { Say ("  НЕ УДАЛЕНО: " + $r.name + " — " + $_.Exception.Message) }
}
Say ("  освобождено архивами: " + [math]::Round($freed/1024,2) + " ГБ")

Say ""
Say "--- 5 АРТЕФАКТЫ СБОРКИ (полностью восстановимы) ---"
$dbg="$repo\frontend\src-tauri\target\debug"
if((Test-Path -LiteralPath $dbg) -and $sizes[$dbg] -gt 2){
  Say ("  target/debug = " + $sizes[$dbg] + " ГБ — удаляю, cargo test пересоберёт")
  try{ Remove-Item -LiteralPath $dbg -Recurse -Force -EA Stop; Say "  удалено" }
  catch { Say ("  не удалось: " + $_.Exception.Message) }
} else { Say "  target/debug мал или отсутствует — не трогаю" }
$cache="$repo\frontend\node_modules\.cache"
if(Test-Path -LiteralPath $cache){
  try{ Remove-Item -LiteralPath $cache -Recurse -Force -EA Stop; Say "  кэш npm удалён" } catch { Say "  кэш npm занят" }
}

Say ""
Say "--- 6 ЗАКРЫВАЮ ИСТОЧНИК МУСОРА В ПАЙПЛАЙНЕ ---"
$pp="$repo\tools\sx_pipeline.ps1"
$raw=[System.IO.File]::ReadAllText($pp)
$m=[regex]::Matches($raw,'_sx_snapshots_')
Say ("  упоминаний _sx_snapshots_: " + $m.Count)
$line=[regex]::Match($raw,'(?m)^.*_sx_snapshots_.*$')
Say ("  строка: " + $line.Value.Trim())
if($raw -match '_sx_snapshots_archive'){ Say "  уже один накопитель" }
elseif($line.Success){
  $old=$line.Value
  $new=[regex]::Replace($old,'_sx_snapshots_"\s*\+\s*\(Get-Date[^)]*\)','_sx_snapshots_archive"')
  if($new -eq $old){ $new=[regex]::Replace($old,"_sx_snapshots_\$\([^)]*\)",'_sx_snapshots_archive') }
  if($new -eq $old){ $new=[regex]::Replace($old,'_sx_snapshots_[^"'']*','_sx_snapshots_archive') }
  Say ("  станет: " + $new.Trim())
  if($new -ne $old){
    $bak=$raw
    Wr $pp $raw.Replace($old,$new)
    $errs=$null;$toks=$null
    [System.Management.Automation.Language.Parser]::ParseFile($pp,[ref]$toks,[ref]$errs)|Out-Null
    Say ("  ошибок разбора: " + $errs.Count)
    if($errs.Count -gt 0){ Wr $pp $bak; Say "  откат пайплайна"; $errs|Select-Object -First 2|ForEach-Object{Say ("   " + $_.Message)} }
    else { Say "  новые прогоны больше не плодят папки" }
  } else { Say "  шаблон не распознан — печатаю строку выше, правлю следующим шагом" }
}

Say ""
Say "--- 7 КОМАНДА СОЗДАНИЯ ПРОЕКТА БОЛЬШЕ НЕ ПАДАЕТ НА ОТСУТСТВИИ ПАПКИ ---"
$eb="$repo\frontend\src-tauri\src\editor_bridge.rs"
$t=[System.IO.File]::ReadAllText($eb)
$a='        if !base.is_dir() { return Err(format!("Папка не найдена: {}", base.display())); }'
$n=([regex]::Matches($t,[regex]::Escape($a))).Count
Say ("  якорь: " + $n)
if($n -eq 1){
  $new='        std::fs::create_dir_all(&base).map_err(|e| format!("Не удалось создать папку {}: {e}", base.display()))?;'
  [System.IO.File]::WriteAllText($eb,$t.Replace($a,$new),(New-Object System.Text.UTF8Encoding($false)))
  Say "  папка создаётся сама — три лишних отказа в чате уходят"
} else { Say "  якорь не найден или уже исправлено" }

Say ""
Say "--- 8 СБОРКА ПОСЛЕ ОЧИСТКИ ---"
Push-Location "$repo\frontend\src-tauri"
$b=& cargo build --offline --lib --message-format short 2>&1
$bc=$LASTEXITCODE
Pop-Location
if($bc -ne 0){ $b | Select-Object -Last 12 | ForEach-Object { Say ("  " + $_) } }
Say ("  cargo build exit: " + $bc)
if($bc -eq 0){
  Push-Location "$repo\frontend\src-tauri"
  $r=& cargo test --offline --lib 2>&1
  $tc=$LASTEXITCODE
  Pop-Location
  if($tc -ne 0){ $r | Select-Object -Last 12 | ForEach-Object { Say ("  " + $_) } }
  if($tc -eq 0){ $r | Select-String -Pattern 'test result' | ForEach-Object { Say ("  " + $_) } }
  Say ("  тесты exit: " + $tc)
  if($tc -eq 0){
    $out = & powershell -NoProfile -ExecutionPolicy Bypass -File $pp -Build -Version '0.31.1' 2>&1
    $out | Select-String -Pattern 'prepare:|build:|installed:|установка:|архив:' | ForEach-Object { Say ("  " + $_) }
  }
}

Say ""
Say "--- 9 ИТОГ ---"
$freeC1=Free 'C'; $freeD1=Free 'D'
Say ("  свободно после: C=" + $freeC1 + " ГБ   D=" + $freeD1 + " ГБ")
Say ("  выиграно:       C=" + [math]::Round($freeC1-$freeC0,1) + " ГБ   D=" + [math]::Round($freeD1-$freeD0,1) + " ГБ")
$left=@(Get-ChildItem -LiteralPath 'D:\XR' -Directory -EA SilentlyContinue | Where-Object { $_.Name -match '^_sx_' })
Say ("  моих папок в D:\XR осталось: " + $left.Count)
Say ("  NPZ_Twin на месте: " + (Test-Path -LiteralPath 'D:\XR\StreamXR_Projects\NPZ_Twin'))
Say ("Лог: " + $log)
Say "=== END ==="
