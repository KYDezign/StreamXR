$ErrorActionPreference='Continue'
[Console]::OutputEncoding=[System.Text.Encoding]::UTF8
$repo='D:\XR\StreamXR'; Set-Location $repo
$inst="$env:LOCALAPPDATA\Programs\StreamXR"
$src="$repo\frontend\src-tauri\src"; $ui="$repo\frontend\src"
$log="$env:USERPROFILE\Desktop\sx_verify_dedup.txt"
$bk=@{}
function Bk($p){ if((Test-Path -LiteralPath $p) -and -not $bk.ContainsKey($p)){ $bk[$p]=[System.IO.File]::ReadAllText($p) } }
function Say($s){ $t=[string]$s; Write-Host $t; Add-Content -Path $log -Value $t -Encoding UTF8 }
function Wr($p,$t){ [System.IO.File]::WriteAllText($p,$t,(New-Object System.Text.UTF8Encoding($false))) }
$skip=@('target','node_modules','.git','dist','.venv','__pycache__','_archive','build')
function Walk($root,$budget){
  $res=New-Object System.Collections.ArrayList
  if(-not [System.IO.Directory]::Exists($root)){ return @() }
  $stack=New-Object System.Collections.Stack; $stack.Push($root); $n=0
  while($stack.Count -gt 0 -and $n -lt $budget){
    $dir=$stack.Pop(); $entries=@()
    try{ $entries=@([System.IO.Directory]::EnumerateFileSystemEntries($dir)) } catch { continue }
    foreach($e in $entries){
      if($n -ge $budget){ break }
      $n++
      $name=[System.IO.Path]::GetFileName($e).ToLower()
      try{
        if([System.IO.Directory]::Exists($e)){ if($skip -contains $name){ continue }; $stack.Push($e) }
        else { [void]$res.Add((New-Object System.IO.FileInfo($e))) }
      } catch {}
    }
  }
  return $res.ToArray()
}
Set-Content -Path $log -Value ("=== SX VERIFY DEDUP " + (Get-Date -f 'dd.MM HH:mm:ss') + " ===") -Encoding UTF8
$ok=$true

Say "--- 1 ИСПРАВЛЕННЫЙ ЗАМЕР ХРАНИЛИЩ (строковое исключение, не regex) ---"
$stores=[ordered]@{
 'install/profile'=@{root="$inst\data\profile\stream-core";ex=$null}
 'install/data-прочее'=@{root="$inst\data";ex='\profile\'}
 'repo/core-прочее'=@{root="$repo\core";ex='\submodels\'}
 'repo/core-submodels'=@{root="$repo\core\submodels";ex=$null}
 'repo/knowledge'=@{root="$repo\knowledge";ex=$null}
}
$col=@{}
foreach($k in $stores.Keys){
  $r=$stores[$k].root; $ex=$stores[$k].ex
  $all=Walk $r 60000
  $files=@($all | Where-Object { -not $ex -or $_.FullName.IndexOf($ex,[StringComparison]::OrdinalIgnoreCase) -lt 0 })
  $col[$k]=$files
  $mb=[math]::Round((($files|Measure-Object -Property Length -Sum).Sum)/1MB,1)
  Say ("  " + $k.PadRight(22) + " файлов=" + $files.Count.ToString().PadLeft(5) + " MB=" + $mb)
}

Say ""
Say "--- 2 ДУБЛИ ПО ОТНОСИТЕЛЬНОМУ ПУТИ ---"
$byRel=@{}
foreach($k in $col.Keys){
  $root=$stores[$k].root
  foreach($x in $col[$k]){
    if($x.Extension -notin '.json','.sqlite3','.md','.py','.js'){ continue }
    $rel=$x.FullName.Substring($root.Length).TrimStart('\').ToLower()
    if(-not $byRel.ContainsKey($rel)){ $byRel[$rel]=@() }
    $byRel[$rel]+=[pscustomobject]@{store=$k;path=$x.FullName;len=$x.Length}
  }
}
$dup=@($byRel.Keys | Where-Object { @($byRel[$_].store|Select-Object -Unique).Count -ge 2 })
Say ("  путей в 2+ хранилищах: " + $dup.Count)
$same=0; $diff=@()
foreach($rel in ($dup | Select-Object -First 400)){
  $c=@($byRel[$rel])
  if($c[0].len -gt 2MB){ continue }
  $h=@($c | ForEach-Object { try{ (Get-FileHash -LiteralPath $_.path -Algorithm SHA256 -EA Stop).Hash.Substring(0,10) } catch { '?' } })
  if(@($h|Select-Object -Unique).Count -eq 1){ $same++ } else { $diff+=[pscustomobject]@{rel=$rel;sizes=@($c.len);stores=@($c.store)} }
}
Say ("  одинаковых: " + $same + "   РАСХОДЯЩИХСЯ: " + $diff.Count)
$diff | Select-Object -First 20 | ForEach-Object { Say ("  " + $_.rel + "  " + ($_.sizes -join '/') + "  " + ($_.stores -join ', ')) }

Say ""
Say "--- 3 ПРОВЕРКА 33 «БИТЫХ» ВЫЗОВОВ ---"
$rs=@(Walk $src 20000 | Where-Object { $_.Extension -eq '.rs' })
$allRs=''
$handlers=''
foreach($x in $rs){
  $t=[System.IO.File]::ReadAllText($x.FullName); $allRs+=$t
  $pos=0
  while(($i=$t.IndexOf('generate_handler!',$pos)) -ge 0){
    $b=$t.IndexOf('[',$i); $depth=0; $j=$b
    while($j -lt $t.Length){
      if($t[$j] -eq '['){ $depth++ }
      if($t[$j] -eq ']'){ $depth--; if($depth -eq 0){ break } }
      $j++
    }
    if($j -gt $b){ $handlers+=$t.Substring($b,$j-$b+1) }
    $pos=$i+17
  }
}
Say ("  блоков generate_handler во всех .rs: " + ([regex]::Matches($handlers,'generate_handler|\[')).Count)
$regNames=@()
foreach($m in [regex]::Matches($handlers,'([a-z0-9_]+)::([a-z0-9_]+)')){ $regNames+=$m.Groups[2].Value }
$regNames=@($regNames | Select-Object -Unique)
Say ("  зарегистрировано всего: " + $regNames.Count)
$suspect='app_version','journal_read','journal_append','shell_run','web_search','diagnose','check_update','sx_ollama_list','sx_ollama_tags','gigachat_chat','router_models','connection_status','github_login','save_credentials','run_installer','installation_report','yandex_folder','local_bridge_request','agent_stats','journal_level','journal_info','clear_credentials','sx_ollama_pull'
$really=@()
foreach($n in $suspect){
  $hasFn=($allRs -match ('fn ' + $n + '\s*\('))
  $inReg=($regNames -contains $n)
  $verdict=if($inReg){'ЛОЖНАЯ ТРЕВОГА: зарегистрирована'}elseif($hasFn){'НЕ ЗАРЕГИСТРИРОВАНА, но функция есть'}else{'ФУНКЦИИ НЕТ В ЯДРЕ'}
  if(-not $inReg){ $really+=$n }
  Say ("  " + $n.PadRight(24) + " fn=" + $hasFn + " reg=" + $inReg + "  " + $verdict)
}
Say ("  действительно не зарегистрированы: " + $really.Count)

Say ""
Say "--- 4 ПРОВЕРКА «СИРОТ» СРЕДИ ЭКРАНОВ ---"
$fe=@(Walk $ui 20000 | Where-Object { $_.Extension -in '.jsx','.js' })
$allFe=''
foreach($x in $fe){ $allFe+=[System.IO.File]::ReadAllText($x.FullName) }
foreach($n in 'BacklogPanel','Dock','localModels','LearningDynamics','LiveLearningFlow','LessonJournal','LocalMap','ArsenalPanel','BacklogView'){
  $import=($allFe -match ("from '\./" + $n))
  $tag=$allFe.Contains('<'+$n)
  $cap=$n.Substring(0,1).ToUpper()+$n.Substring(1)
  $tagCap=$allFe.Contains('<'+$cap)
  $lazy=($allFe -match ("import\(.*" + $n))
  $verdict=if($tag -or $tagCap -or $lazy){'рисуется'}elseif($import){'импортируется, но не рисуется'}else{'НИГДЕ НЕ УПОМЯНУТ'}
  Say ("  " + $n.PadRight(20) + " import=" + $import + " tag=" + ($tag -or $tagCap) + " lazy=" + $lazy + "  " + $verdict)
}

Say ""
Say "--- 5 УБИРАЮ ДОКАЗАННОГО ДУБЛЯ-ПИСАТЕЛЯ ---"
$pp="$repo\tools\sx_pipeline.ps1"; Bk $pp
$pl=Get-Content -LiteralPath $pp -Encoding UTF8
$a=-1; $b=-1
for($i=0;$i -lt $pl.Count;$i++){
  if($a -lt 0 -and $pl[$i] -match '--- 1 РЕЕСТР РЕДАКТОРОВ'){ $a=$i }
  if($a -ge 0 -and $b -lt 0 -and $pl[$i] -match '--- 2 ЗАБОР ЗНАНИЙ'){ $b=$i }
}
Say ("  блок писателя: строки " + ($a+1) + ".." + $b)
if($a -lt 0 -or $b -le $a){ Say "STOP: границы блока"; $ok=$false }
else {
  $span=$b-$a
  Say ("  длина блока: " + $span)
  if($span -gt 40){ Say "STOP: блок слишком длинный"; $ok=$false }
  else {
    for($i=$a;$i -lt $b;$i++){ $x=$pl[$i]; if($x.Length -gt 130){$x=$x.Substring(0,130)}; Say ("  - " + ($i+1) + ": " + $x) }
    $new=@(
      'Say "--- 1 РЕЕСТР РЕДАКТОРОВ (единственный писатель — ядро) ---"',
      'New-Item -ItemType Directory -Path $editors -Force | Out-Null',
      '$regPath=Join-Path $editors ''registry.json''',
      'if(Test-Path -LiteralPath $regPath){',
      '  try { $rj=Get-Content -LiteralPath $regPath -Raw | ConvertFrom-Json; Say ("  редакторов в реестре ядра: " + $rj.editors.Count) }',
      '  catch { Say "  реестр ядра не читается" }',
      '} else { Say "  реестр ещё не создан ядром — создастся при запуске приложения" }',
      ''
    )
    $kept=@()
    for($i=0;$i -lt $pl.Count;$i++){ if($i -lt $a -or $i -ge $b){ $kept+=$pl[$i] } }
    $out=@()
    for($i=0;$i -lt $kept.Count;$i++){
      $out+=$kept[$i]
      if($kept[$i] -match '--- 0 |^Set-Content -Path \$log'){ }
    }
    $head=$kept[0..($a-1)]
    $tail=$kept[$a..($kept.Count-1)]
    Wr $pp (($head+$new+$tail) -join "`r`n")
    Say "  писатель удалён, блок стал отчётом"
  }
}

Say ""
Say "--- 6 ПАЙПЛАЙН ЖИВ ---"
if($ok){
  $errs=$null;$toks=$null
  [System.Management.Automation.Language.Parser]::ParseFile($pp,[ref]$toks,[ref]$errs)|Out-Null
  Say ("  ошибок разбора пайплайна: " + $errs.Count)
  if($errs.Count -gt 0){ $errs|Select-Object -First 3|ForEach-Object{ Say ("  строка " + $_.Extent.StartLineNumber + ": " + $_.Message) }; $ok=$false }
  $t=[System.IO.File]::ReadAllText($pp)
  Say ("  запись registry осталась: " + ($t -match 'Set-Content.*regPath|\$reg\s*\|\s*ConvertTo-Json'))
}
if(-not $ok){ foreach($k in $bk.Keys){ Wr $k $bk[$k] }; Say ("  откат: " + $bk.Count) }
Say ("Лог: " + $log)
Say "=== END ==="
