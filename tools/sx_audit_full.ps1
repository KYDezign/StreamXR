$ErrorActionPreference='Continue'
[Console]::OutputEncoding=[System.Text.Encoding]::UTF8
$env:PYTHONUTF8='1'; $env:PYTHONIOENCODING='utf-8'
$repo='D:\XR\StreamXR'; Set-Location $repo
$inst="$env:LOCALAPPDATA\Programs\StreamXR"
$src="$repo\frontend\src-tauri\src"; $ui="$repo\frontend\src"
$log="$env:USERPROFILE\Desktop\sx_audit_full.txt"
$art="$repo\docs\audit-structure.json"
function Say($s){ $t=[string]$s; Write-Host $t; Add-Content -Path $log -Value $t -Encoding UTF8 }
function Wr($p,$t){ [System.IO.File]::WriteAllText($p,$t,(New-Object System.Text.UTF8Encoding($false))) }
function Files($root,$exts){
  if(-not (Test-Path -LiteralPath $root)){ return @() }
  return @(Get-ChildItem -LiteralPath $root -Recurse -File -EA SilentlyContinue | Where-Object { $exts -contains $_.Extension })
}
function Size($root){
  if(-not (Test-Path -LiteralPath $root)){ return 0 }
  $s=(Get-ChildItem -LiteralPath $root -Recurse -File -EA SilentlyContinue | Measure-Object -Property Length -Sum).Sum
  return [math]::Round($s/1MB,1)
}
Set-Content -Path $log -Value ("=== SX AUDIT FULL " + (Get-Date -f 'dd.MM HH:mm:ss') + " ===") -Encoding UTF8
$map=@{}

Say "--- 1 ХРАНИЛИЩА: ГДЕ ЛЕЖАТ ДАННЫЕ ---"
$roots=@{
 'установка/profile'="$inst\data\profile\stream-core"
 'установка/data'="$inst\data"
 'репо/core-submodels'="$repo\core\submodels"
 'репо/data'="$repo\data"
 'репо/exports'="$repo\exports"
 'репо/logs'="$repo\logs"
 'репо/work'="$repo\work"
 'репо/knowledge'="$repo\knowledge"
 'репо/core'="$repo\core"
}
$storeInfo=@()
foreach($k in $roots.Keys){
  $p=$roots[$k]
  $exists=Test-Path -LiteralPath $p
  $n=if($exists){ @(Get-ChildItem -LiteralPath $p -Recurse -File -EA SilentlyContinue).Count } else { 0 }
  $mb=Size $p
  Say ("  " + $k.PadRight(22) + " есть=" + $exists + " файлов=" + $n + " MB=" + $mb)
  $storeInfo+=[pscustomobject]@{name=$k;path=$p;exists=$exists;files=$n;mb=$mb}
}
$map.stores=$storeInfo

Say ""
Say "--- 2 ОДИН И ТОТ ЖЕ ФАЙЛ В НЕСКОЛЬКИХ ХРАНИЛИЩАХ ---"
$byName=@{}
foreach($k in $roots.Keys){
  foreach($x in (Files $roots[$k] @('.json','.sqlite3','.md'))){
    if(-not $byName.ContainsKey($x.Name)){ $byName[$x.Name]=@() }
    $byName[$x.Name]+=[pscustomobject]@{store=$k;path=$x.FullName;kb=[math]::Round($x.Length/1KB,1);write=$x.LastWriteTime.ToString('dd.MM HH:mm')}
  }
}
$dups=@()
foreach($n in $byName.Keys){
  $where=@($byName[$n] | Select-Object -ExpandProperty store -Unique)
  if($where.Count -ge 2){
    $dups+=[pscustomobject]@{file=$n;stores=$where;copies=$byName[$n].Count}
  }
}
Say ("  имён в двух и более хранилищах: " + $dups.Count)
$dups | Sort-Object -Property copies -Descending | Select-Object -First 22 | ForEach-Object {
  Say ("  " + $_.file + "  копий=" + $_.copies + "  хранилища=" + ($_.stores -join ', '))
}
$map.duplicateStores=$dups

Say ""
Say "--- 3 КТО ПИШЕТ КРИТИЧНЫЕ ФАЙЛЫ ---"
$critical='registry.json','catalog.sqlite3','observations.json','practice_attempts.json','versions.json','AI_MAP.md','plugins.json'
$codeFiles=@(Files $src @('.rs')) + @(Files $repo @('.ps1','.py')) + @(Files "$repo\scripts" @('.py')) + @(Files "$repo\tools" @('.ps1'))
$codeFiles=@($codeFiles | Where-Object { $_.FullName -notmatch '\\target\\|\\node_modules\\|\\work\\|\\.git\\' } | Select-Object -Unique)
Say ("  файлов кода просмотрено: " + $codeFiles.Count)
$writers=@()
foreach($name in $critical){
  $hits=@()
  foreach($x in $codeFiles){
    $t=[System.IO.File]::ReadAllText($x.FullName)
    if($t -match [regex]::Escape($name)){
      $writes = ($t -match 'fs::write|Set-Content|Add-Content|ConvertTo-Json|json\.dump|save\(|write_text')
      $hits+=[pscustomobject]@{file=$x.Name;writes=$writes}
    }
  }
  $w=@($hits | Where-Object { $_.writes })
  Say ("  " + $name + " : упоминают=" + $hits.Count + " пишут=" + $w.Count + " -> " + (($w | Select-Object -ExpandProperty file -Unique) -join ', '))
  $writers+=[pscustomobject]@{target=$name;mentions=$hits.Count;writers=@($w | Select-Object -ExpandProperty file -Unique)}
}
$map.writers=$writers

Say ""
Say "--- 4 СВЯЗИ ФРОНТ -> ЯДРО ---"
$fe=Files $ui @('.jsx','.js')
$invoked=@{}
foreach($x in $fe){
  $t=[System.IO.File]::ReadAllText($x.FullName)
  foreach($m in [regex]::Matches($t,"invoke\(\s*'([a-zA-Z0-9_]+)'")){
    $n=$m.Groups[1].Value
    if(-not $invoked.ContainsKey($n)){ $invoked[$n]=@() }
    if($invoked[$n] -notcontains $x.Name){ $invoked[$n]+=$x.Name }
  }
}
Say ("  имён invoke во фронте: " + $invoked.Count)
$lt=[System.IO.File]::ReadAllText("$src\lib.rs")
$i=$lt.IndexOf('generate_handler![')
$registered=@()
if($i -ge 0){
  $b=$lt.IndexOf('[',$i); $depth=0; $j=$b
  while($j -lt $lt.Length){
    if($lt[$j] -eq '['){ $depth++ }
    if($lt[$j] -eq ']'){ $depth--; if($depth -eq 0){ break } }
    $j++
  }
  $block=$lt.Substring($b,$j-$b+1)
  foreach($m in [regex]::Matches($block,'([a-z0-9_]+)::([a-z0-9_]+)')){ $registered+=$m.Groups[2].Value }
  $registered=@($registered | Select-Object -Unique)
}
Say ("  команд зарегистрировано: " + $registered.Count)
$broken=@($invoked.Keys | Where-Object { $registered -notcontains $_ } | Sort-Object)
$dead=@($registered | Where-Object { -not $invoked.ContainsKey($_) } | Sort-Object)
Say ("  ВЫЗЫВАЮТСЯ, НО НЕ ЗАРЕГИСТРИРОВАНЫ: " + $broken.Count)
$broken | Select-Object -First 25 | ForEach-Object { Say ("    " + $_ + "  <- " + ($invoked[$_] -join ', ')) }
Say ("  ЗАРЕГИСТРИРОВАНЫ, НО НЕ ВЫЗЫВАЮТСЯ: " + $dead.Count)
$dead | Select-Object -First 30 | ForEach-Object { Say ("    " + $_) }
$map.brokenInvokes=$broken
$map.deadCommands=$dead

Say ""
Say "--- 5 ЭКРАНЫ: ПУСТЫЕ И ОСИРОТЕВШИЕ ---"
$jsx=Files $ui @('.jsx')
$allFe=''
foreach($x in $fe){ $allFe+=[System.IO.File]::ReadAllText($x.FullName) }
$screens=@()
foreach($x in $jsx){
  $t=[System.IO.File]::ReadAllText($x.FullName)
  $lines=@(Get-Content -LiteralPath $x.FullName).Count
  $inv=([regex]::Matches($t,'invoke\(')).Count
  $used=([regex]::Matches($allFe,[regex]::Escape($x.BaseName))).Count
  $imported=($allFe -match ("from '\./" + [regex]::Escape($x.BaseName)))
  $tag="<" + $x.BaseName
  $rendered=$allFe.Contains($tag)
  $flag='живой'
  if($inv -eq 0 -and -not $rendered){ $flag='МЁРТВЫЙ: нет данных и не рисуется' }
  elseif($inv -eq 0){ $flag='СТАТИЧНЫЙ: нет обращений к ядру' }
  elseif(-not $rendered){ $flag='СИРОТА: есть данные, но не рисуется' }
  $screens+=[pscustomobject]@{name=$x.Name;lines=$lines;invokes=$inv;rendered=$rendered;verdict=$flag}
}
$screens | Sort-Object -Property invokes | ForEach-Object {
  Say ("  " + $_.name.PadRight(30) + " строк=" + $_.lines.ToString().PadLeft(5) + " invoke=" + $_.invokes.ToString().PadLeft(3) + "  " + $_.verdict)
}
$map.screens=$screens

Say ""
Say "--- 6 НАВИГАЦИЯ: ПУНКТЫ БЕЗ ЭКРАНА ---"
$app=[System.IO.File]::ReadAllText("$ui\App.jsx")
$navIds=@()
foreach($m in [regex]::Matches($app,"\[\s*'([a-z0-9\-]+)'\s*,\s*'[^']+'\s*\]")){ $navIds+=$m.Groups[1].Value }
foreach($m in [regex]::Matches($app,"id:\s*'([a-z0-9\-]+)'\s*,\s*label:")){ $navIds+=$m.Groups[1].Value }
$navIds=@($navIds | Select-Object -Unique)
Say ("  пунктов навигации: " + $navIds.Count)
$navBad=@()
foreach($id in $navIds){
  $has=($app -match ("===\s*'" + [regex]::Escape($id) + "'")) -or ($app -match ("case\s+'" + [regex]::Escape($id) + "'")) -or ($app -match ("'" + [regex]::Escape($id) + "'\s*:"))
  if(-not $has){ $navBad+=$id; Say ("  БЕЗ ВЕТКИ ОТРИСОВКИ: " + $id) }
}
if($navBad.Count -eq 0){ Say "  все пункты имеют ветку отрисовки" }
$map.navWithoutScreen=$navBad

Say ""
Say "--- 7 ДУБЛИ ОПРЕДЕЛЕНИЙ В RUST ---"
$rs=Files $src @('.rs')
$fnWhere=@{}
foreach($x in $rs){
  $t=[System.IO.File]::ReadAllText($x.FullName)
  $cut=$t.IndexOf('#[cfg(test)]')
  if($cut -gt 0){ $t=$t.Substring(0,$cut) }
  foreach($m in [regex]::Matches($t,'(?m)^\s*(pub(\([^)]*\))?\s+)?(async\s+)?fn\s+([a-z0-9_]+)\s*\(')){
    $n=$m.Groups[4].Value
    if(-not $fnWhere.ContainsKey($n)){ $fnWhere[$n]=@() }
    if($fnWhere[$n] -notcontains $x.Name){ $fnWhere[$n]+=$x.Name }
  }
}
$fnDup=@($fnWhere.Keys | Where-Object { $fnWhere[$_].Count -ge 2 } | Sort-Object)
Say ("  имён функций в двух и более модулях: " + $fnDup.Count)
$fnDup | Select-Object -First 30 | ForEach-Object { Say ("  " + $_ + " -> " + ($fnWhere[$_] -join ', ')) }
$map.duplicateFunctions=@($fnDup | ForEach-Object { [pscustomobject]@{name=$_;modules=$fnWhere[$_]} })

Say ""
Say "--- 8 ПОРТЫ И КОНСТАНТЫ В НЕСКОЛЬКИХ МЕСТАХ ---"
foreach($port in '8765','8766','8767','8768'){
  $where=@()
  foreach($x in $rs){ $t=[System.IO.File]::ReadAllText($x.FullName); if($t -match $port){ $where+=$x.Name } }
  Say ("  порт " + $port + " объявлен в: " + ($where -join ', '))
}

Say ""
Say "--- 9 ДУБЛЬ ПИСАТЕЛЯ РЕЕСТРА В ПАЙПЛАЙНЕ ---"
$pp="$repo\tools\sx_pipeline.ps1"
$pl=Get-Content -LiteralPath $pp -Encoding UTF8
for($i=22;$i -le [Math]::Min(60,$pl.Count-1);$i++){ Say ("  " + ($i+1) + ": " + $pl[$i]) }

Say ""
Say "--- 10 КАРТА ЗАПИСАНА ---"
New-Item -ItemType Directory -Path (Split-Path $art) -Force | Out-Null
Wr $art ($map | ConvertTo-Json -Depth 6)
Say ("  " + $art + " : " + [math]::Round((Get-Item $art).Length/1KB,1) + " KB")
Say ("  хранилищ=" + $map.stores.Count + " дублей-хранилищ=" + $map.duplicateStores.Count + " битых вызовов=" + $broken.Count + " мёртвых команд=" + $dead.Count + " экранов=" + $screens.Count)
Say ("Лог: " + $log)
Say "=== END ==="
