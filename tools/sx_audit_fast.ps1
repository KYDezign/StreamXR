$ErrorActionPreference='Continue'
[Console]::OutputEncoding=[System.Text.Encoding]::UTF8
$repo='D:\XR\StreamXR'; Set-Location $repo
$inst="$env:LOCALAPPDATA\Programs\StreamXR"
$src="$repo\frontend\src-tauri\src"; $ui="$repo\frontend\src"
$log="$env:USERPROFILE\Desktop\sx_audit_fast.txt"
$art="$repo\docs\audit-structure.json"
function Say($s){ $t=[string]$s; Write-Host $t; Add-Content -Path $log -Value $t -Encoding UTF8 }
function Wr($p,$t){ [System.IO.File]::WriteAllText($p,$t,(New-Object System.Text.UTF8Encoding($false))) }
$skip=@('target','node_modules','.git','dist','.venv','__pycache__','_archive','.cache','.pytest_cache','build')
function Walk($root,$budget){
  $res=New-Object System.Collections.ArrayList
  if(-not [System.IO.Directory]::Exists($root)){ return @{files=@();visited=0} }
  $stack=New-Object System.Collections.Stack
  $stack.Push($root); $visited=0
  while($stack.Count -gt 0 -and $visited -lt $budget){
    $dir=$stack.Pop(); $entries=@()
    try{ $entries=@([System.IO.Directory]::EnumerateFileSystemEntries($dir)) } catch { continue }
    foreach($e in $entries){
      if($visited -ge $budget){ break }
      $visited++
      $name=[System.IO.Path]::GetFileName($e).ToLower()
      try{
        if([System.IO.Directory]::Exists($e)){
          if($skip -contains $name){ continue }
          $stack.Push($e)
        } else {
          [void]$res.Add((New-Object System.IO.FileInfo($e)))
        }
      } catch {}
    }
  }
  return @{files=$res.ToArray();visited=$visited}
}
function Hash($p){
  try{ return (Get-FileHash -LiteralPath $p -Algorithm SHA256 -EA Stop).Hash.Substring(0,12) } catch { return '?' }
}
Set-Content -Path $log -Value ("=== SX AUDIT FAST " + (Get-Date -f 'dd.MM HH:mm:ss') + " ===") -Encoding UTF8
$map=@{}
$sw=[Diagnostics.Stopwatch]::StartNew()

Say "--- 1 ХРАНИЛИЩА БЕЗ ВЛОЖЕНИЯ (обход с отсечением) ---"
$stores=[ordered]@{
 'install/profile'   = @{root="$inst\data\profile\stream-core"; exclude=$null}
 'install/data-прочее'= @{root="$inst\data"; exclude='\profile\'}
 'repo/core-прочее'  = @{root="$repo\core"; exclude='\submodels\'}
 'repo/core-submodels'= @{root="$repo\core\submodels"; exclude=$null}
 'repo/knowledge'    = @{root="$repo\knowledge"; exclude=$null}
 'repo/logs'         = @{root="$repo\logs"; exclude=$null}
 'repo/work'         = @{root="$repo\work"; exclude=$null}
}
$collected=@{}; $storeInfo=@()
foreach($k in $stores.Keys){
  $r=$stores[$k].root; $ex=$stores[$k].exclude
  $w=Walk $r 60000
  $files=@($w.files | Where-Object { -not $ex -or $_.FullName -notmatch $ex })
  $mb=[math]::Round((($files | Measure-Object -Property Length -Sum).Sum)/1MB,1)
  $collected[$k]=$files
  Say ("  " + $k.PadRight(22) + " файлов=" + $files.Count.ToString().PadLeft(5) + " MB=" + $mb.ToString().PadLeft(8) + " пройдено=" + $w.visited)
  $storeInfo+=[pscustomobject]@{name=$k;root=$r;files=$files.Count;mb=$mb}
}
$map.stores=$storeInfo
Say ("  время блока: " + [math]::Round($sw.Elapsed.TotalSeconds,1) + " с")

Say ""
Say "--- 2 НАСТОЯЩИЕ ДУБЛИ: ОДИН ОТНОСИТЕЛЬНЫЙ ПУТЬ В ДВУХ ХРАНИЛИЩАХ ---"
$byRel=@{}
foreach($k in $collected.Keys){
  $root=$stores[$k].root
  foreach($x in $collected[$k]){
    if($x.Extension -notin '.json','.sqlite3','.md','.js','.py'){ continue }
    $rel=$x.FullName.Substring($root.Length).TrimStart('\').ToLower()
    if(-not $byRel.ContainsKey($rel)){ $byRel[$rel]=@() }
    $byRel[$rel]+=[pscustomobject]@{store=$k;path=$x.FullName;len=$x.Length;write=$x.LastWriteTime}
  }
}
$dupKeys=@($byRel.Keys | Where-Object { @($byRel[$_].store | Select-Object -Unique).Count -ge 2 })
Say ("  путей в двух и более хранилищах: " + $dupKeys.Count)
$same=0; $diverged=@(); $hashed=0
foreach($rel in $dupKeys){
  $copies=@($byRel[$rel])
  if($copies[0].len -gt 1MB -or $hashed -ge 500){ continue }
  $hashes=@($copies | ForEach-Object { Hash $_.path })
  $hashed++
  $u=@($hashes | Select-Object -Unique)
  if($u.Count -eq 1){ $same++ }
  else { $diverged+=[pscustomobject]@{rel=$rel;copies=$copies.Count;stores=@($copies.store);sizes=@($copies.len)} }
}
Say ("  проверено хешем: " + $hashed)
Say ("  ОДИНАКОВЫЕ копии (избыточность): " + $same)
Say ("  РАСХОДЯЩИЕСЯ копии (две правды): " + $diverged.Count)
$diverged | Sort-Object -Property copies -Descending | Select-Object -First 25 | ForEach-Object {
  Say ("  " + $_.rel + "  копий=" + $_.copies + "  размеры=" + ($_.sizes -join '/') + "  " + ($_.stores -join ', '))
}
$map.duplicatesIdentical=$same
$map.duplicatesDiverged=$diverged

Say ""
Say "--- 3 КТО ПИШЕТ КРИТИЧНЫЕ ФАЙЛЫ (только каталоги кода) ---"
$codeRoots=@($src,"$repo\scripts","$repo\tools","$repo\streamxr","$repo\frontend\src")
$codeFiles=@()
foreach($r in $codeRoots){
  $w=Walk $r 20000
  $codeFiles+=@($w.files | Where-Object { $_.Extension -in '.rs','.ps1','.py','.js','.jsx' })
}
$codeFiles+=@(Get-ChildItem -LiteralPath $repo -File -Filter '*.py' -EA SilentlyContinue)
$codeFiles=@($codeFiles | Select-Object -Unique)
Say ("  файлов кода: " + $codeFiles.Count)
$texts=@{}
foreach($x in $codeFiles){ try{ $texts[$x.FullName]=[System.IO.File]::ReadAllText($x.FullName) } catch {} }
$critical='registry.json','catalog.sqlite3','observations.json','practice_attempts.json','versions.json','AI_MAP.md','plugins.json'
$writers=@()
foreach($name in $critical){
  $hits=@(); $w=@()
  foreach($p in $texts.Keys){
    $t=$texts[$p]
    if($t -match [regex]::Escape($name)){
      $leaf=[System.IO.Path]::GetFileName($p)
      $hits+=$leaf
      if($t -match 'fs::write|Set-Content|Add-Content|ConvertTo-Json|json\.dump|write_text|save\('){ $w+=$leaf }
    }
  }
  $w=@($w | Select-Object -Unique)
  Say ("  " + $name.PadRight(24) + " упоминают=" + @($hits|Select-Object -Unique).Count + " пишут=" + $w.Count + " -> " + ($w -join ', '))
  $writers+=[pscustomobject]@{target=$name;writers=$w}
}
$map.writers=$writers

Say ""
Say "--- 4 СВЯЗИ ФРОНТ -> ЯДРО ---"
$fe=@((Walk $ui 20000).files | Where-Object { $_.Extension -in '.jsx','.js' })
$invoked=@{}; $allFe=''
foreach($x in $fe){
  $t=[System.IO.File]::ReadAllText($x.FullName); $allFe+=$t
  foreach($m in [regex]::Matches($t,"invoke\(\s*'([a-zA-Z0-9_]+)'")){
    $n=$m.Groups[1].Value
    if(-not $invoked.ContainsKey($n)){ $invoked[$n]=@() }
    if($invoked[$n] -notcontains $x.Name){ $invoked[$n]+=$x.Name }
  }
}
$lt=[System.IO.File]::ReadAllText("$src\lib.rs")
$i=$lt.IndexOf('generate_handler!['); $registered=@()
if($i -ge 0){
  $b=$lt.IndexOf('[',$i); $depth=0; $j=$b
  while($j -lt $lt.Length){
    if($lt[$j] -eq '['){ $depth++ }
    if($lt[$j] -eq ']'){ $depth--; if($depth -eq 0){ break } }
    $j++
  }
  foreach($m in [regex]::Matches($lt.Substring($b,$j-$b+1),'([a-z0-9_]+)::([a-z0-9_]+)')){ $registered+=$m.Groups[2].Value }
  $registered=@($registered | Select-Object -Unique)
}
$broken=@($invoked.Keys | Where-Object { $registered -notcontains $_ } | Sort-Object)
$dead=@($registered | Where-Object { -not $invoked.ContainsKey($_) } | Sort-Object)
Say ("  invoke имён=" + $invoked.Count + " зарегистрировано=" + $registered.Count)
Say ("  БИТЫЕ (вызов есть, команды нет): " + $broken.Count)
$broken | ForEach-Object { Say ("    " + $_ + "  <- " + ($invoked[$_] -join ', ')) }
Say ("  МЁРТВЫЕ (команда есть, вызова нет): " + $dead.Count)
$dead | Select-Object -First 40 | ForEach-Object { Say ("    " + $_) }
$map.brokenInvokes=$broken; $map.deadCommands=$dead

Say ""
Say "--- 5 ЭКРАНЫ ---"
$screens=@()
foreach($x in @($fe | Where-Object { $_.Extension -eq '.jsx' })){
  $t=[System.IO.File]::ReadAllText($x.FullName)
  $inv=([regex]::Matches($t,'invoke\(')).Count
  $rendered=$allFe.Contains('<'+$x.BaseName)
  $flag=if($inv -eq 0 -and -not $rendered){'МЁРТВЫЙ'}elseif($inv -eq 0){'СТАТИЧНЫЙ'}elseif(-not $rendered){'СИРОТА'}else{'живой'}
  $screens+=[pscustomobject]@{name=$x.Name;lines=@(Get-Content -LiteralPath $x.FullName).Count;invokes=$inv;rendered=$rendered;verdict=$flag}
}
$screens | Sort-Object -Property invokes | ForEach-Object { Say ("  " + $_.name.PadRight(30) + " строк=" + $_.lines.ToString().PadLeft(5) + " invoke=" + $_.invokes.ToString().PadLeft(3) + " " + $_.verdict) }
$map.screens=$screens

Say ""
Say "--- 6 НАВИГАЦИЯ БЕЗ ЭКРАНА ---"
$app=[System.IO.File]::ReadAllText("$ui\App.jsx")
$navIds=@()
foreach($m in [regex]::Matches($app,"\[\s*'([a-z0-9\-]+)'\s*,\s*'[^']+'\s*\]")){ $navIds+=$m.Groups[1].Value }
foreach($m in [regex]::Matches($app,"id:\s*'([a-z0-9\-]+)'\s*,\s*label:")){ $navIds+=$m.Groups[1].Value }
$navIds=@($navIds | Select-Object -Unique)
$navBad=@()
foreach($id in $navIds){
  $has=($app -match ("===\s*'"+[regex]::Escape($id)+"'")) -or ($app -match ("case\s+'"+[regex]::Escape($id)+"'")) -or ($app -match ("'"+[regex]::Escape($id)+"'\s*:"))
  if(-not $has){ $navBad+=$id; Say ("  БЕЗ ОТРИСОВКИ: " + $id) }
}
Say ("  пунктов=" + $navIds.Count + " без ветки=" + $navBad.Count)
$map.navWithoutScreen=$navBad

Say ""
Say "--- 7 ДУБЛИ ФУНКЦИЙ И ПОРТЫ ---"
$rs=@((Walk $src 20000).files | Where-Object { $_.Extension -eq '.rs' })
$fnWhere=@{}
foreach($x in $rs){
  $t=[System.IO.File]::ReadAllText($x.FullName)
  $cut=$t.IndexOf('#[cfg(test)]'); if($cut -gt 0){ $t=$t.Substring(0,$cut) }
  foreach($m in [regex]::Matches($t,'(?m)^\s*(pub(\([^)]*\))?\s+)?(async\s+)?fn\s+([a-z0-9_]+)\s*\(')){
    $n=$m.Groups[4].Value
    if(-not $fnWhere.ContainsKey($n)){ $fnWhere[$n]=@() }
    if($fnWhere[$n] -notcontains $x.Name){ $fnWhere[$n]+=$x.Name }
  }
}
$fnDup=@($fnWhere.Keys | Where-Object { $fnWhere[$_].Count -ge 2 } | Sort-Object)
Say ("  функций в 2+ модулях: " + $fnDup.Count)
$fnDup | Select-Object -First 25 | ForEach-Object { Say ("  " + $_ + " -> " + ($fnWhere[$_] -join ', ')) }
$map.duplicateFunctions=@($fnDup | ForEach-Object { [pscustomobject]@{name=$_;modules=$fnWhere[$_]} })
foreach($port in '8765','8766','8767','8768'){
  $where=@(); foreach($x in $rs){ if([System.IO.File]::ReadAllText($x.FullName) -match $port){ $where+=$x.Name } }
  Say ("  порт " + $port + " : " + ($where -join ', '))
}

Say ""
Say "--- 8 КАРТА ---"
New-Item -ItemType Directory -Path (Split-Path $art) -Force | Out-Null
Wr $art ($map | ConvertTo-Json -Depth 6)
Say ("  " + $art + " : " + [math]::Round((Get-Item $art).Length/1KB,1) + " KB")
Say ("  ИТОГ: одинаковых копий=" + $same + " расходящихся=" + $diverged.Count + " битых вызовов=" + $broken.Count + " мёртвых команд=" + $dead.Count + " экранов-мусора=" + @($screens | Where-Object { $_.verdict -ne 'живой' }).Count)
Say ("  всего времени: " + [math]::Round($sw.Elapsed.TotalSeconds,1) + " с")
Say ("Лог: " + $log)
Say "=== END ==="
