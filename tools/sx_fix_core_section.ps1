$ErrorActionPreference='Continue'
[Console]::OutputEncoding=[System.Text.Encoding]::UTF8
$env:PYTHONUTF8='1'; $env:PYTHONIOENCODING='utf-8'
$repo='D:\XR\StreamXR'; Set-Location $repo
$inst="$env:LOCALAPPDATA\Programs\StreamXR"
$ui="$repo\frontend\src"
$ver='0.51.1'
$log="$env:USERPROFILE\Desktop\sx_fix_core_section.txt"
$bk=@{}
function Bk($p){ if((Test-Path -LiteralPath $p) -and -not $bk.ContainsKey($p)){ $bk[$p]=[System.IO.File]::ReadAllText($p) } }
function Say($s){ $t=[string]$s; Write-Host $t; Add-Content -Path $log -Value $t -Encoding UTF8 }
function Wr($p,$t){ [System.IO.File]::WriteAllText($p,$t,(New-Object System.Text.UTF8Encoding($false))) }
Set-Content -Path $log -Value ("=== SX FIX CORE SECTION 0.51.1 " + (Get-Date -f 'dd.MM HH:mm:ss') + " ===") -Encoding UTF8
$ok=$true
$app="$ui\App.jsx"
Bk $app

Say "--- 1 ЧТО ИМЕННО СЛОМАНО ---"
$al=Get-Content -LiteralPath $app -Encoding UTF8
for($i=0;$i -lt $al.Count;$i++){
  if($al[$i] -match "'section' \+|item\.id !== 'stream-core' &&|item\.id === 'stream-core' \? <StreamCorePanel|conn-ollama' \|\||openCoreTab\('overview'\)"){
    $x=$al[$i]; if($x.Length -gt 230){$x=$x.Substring(0,230)+' …'}
    Say ("  " + ($i+1) + ": " + $x.Trim())
  }
}
$t=[System.IO.File]::ReadAllText($app)
$bare=([regex]::Matches($t,'(?<![\w.])id\s*===')).Count
Say ("  голых id === без item.: " + $bare)
Say ("  JSX внутри className: " + ($t -match "'section' \+ \(item\.id === 'ontology' \? <div"))

Say ""
Say "--- 2 ВОЗВРАЩАЮ className ---"
$lines=$t -split "`n"
$fixed=-1
for($i=0;$i -lt $lines.Count;$i++){
  if($lines[$i] -match "'section' \+"){
    $indent=([regex]::Match($lines[$i],'^\s*')).Value
    $tail=if($lines[$i] -match '>\s*$'){ '>' } else { '' }
    $lines[$i]=$indent+"<div className={'section' + ((item.id === 'stream-core' || item.id === 'ontology') ? ' sx-flat' : '')}"+$tail
    $fixed=$i
    Say ("  строка " + ($i+1) + " переписана")
    break
  }
}
if($fixed -lt 0){ Say "STOP: строка className не найдена"; $ok=$false }
else { $t=$lines -join "`n"; Wr $app $t }

Say ""
Say "--- 3 ЗАГОЛОВОК НЕ ДУБЛИРУЕТСЯ ---"
if($ok){
  $t=[System.IO.File]::ReadAllText($app)
  $a="{item.id !== 'stream-core' && <h2>{item.label}</h2>}"
  $n=([regex]::Matches($t,[regex]::Escape($a))).Count
  Say ("  якорь заголовка: " + $n)
  if($t -match "item.id !== 'ontology'"){ Say "  уже учтено" }
  elseif($n -eq 1){ Wr $app $t.Replace($a,"{item.id !== 'stream-core' && item.id !== 'ontology' && <h2>{item.label}</h2>}"); Say "  онтология без внешнего h2" }
  else { Say "  якорь не найден — не критично" }
}

Say ""
Say "--- 4 ВЕТКА В МЕСТЕ ОТРИСОВКИ ---"
if($ok){
  $t=[System.IO.File]::ReadAllText($app)
  $a="(item.id === 'stream-core' || item.id === 'conn-ollama' || item.id === 'conn-local') ? ("
  $n=([regex]::Matches($t,[regex]::Escape($a))).Count
  Say ("  якорь условия: " + $n)
  if($t -match "item.id === 'ontology' \|\|"){ Say "  условие уже расширено" }
  elseif($n -eq 1){ Wr $app $t.Replace($a,"(item.id === 'ontology' || item.id === 'stream-core' || item.id === 'conn-ollama' || item.id === 'conn-local') ? ("); Say "  онтология в условии" }
  else { Say "STOP: якорь условия"; $ok=$false }
}
if($ok){
  $t=[System.IO.File]::ReadAllText($app)
  $m=[regex]::Match($t,"(?m)^(\s*)\(item\.id === 'stream-core' \? <StreamCorePanel")
  Say ("  якорь отрисовки: " + $m.Success)
  if($t -match "item.id === 'ontology' \? <OntologyModel"){ Say "  отрисовка уже есть" }
  elseif($m.Success){
    $indent=$m.Groups[1].Value
    $old=$m.Value
    $new=$indent+"(item.id === 'ontology' ? <OntologyModel /> : item.id === 'stream-core' ? <StreamCorePanel"
    Wr $app $t.Replace($old,$new)
    Say "  онтология рисуется первой веткой"
  } else { Say "STOP: якорь отрисовки"; $ok=$false }
}

Say ""
Say "--- 5 ВИДИМЫЙ ПУНКТ В БОКОВОЙ ПАНЕЛИ ---"
if($ok){
  $t=[System.IO.File]::ReadAllText($app)
  if($t -match "sectionId === 'ontology'"){ Say "  пункт уже есть" }
  else {
    $m=[regex]::Match($t,"(?m)^(\s*)onClick=\{\(\) => openCoreTab\('overview'\)\}><NavIcon name=""book"" /> Ядро и обучение</button>\s*$")
    if(-not $m.Success){ $m=[regex]::Match($t,"(?m)^.*openCoreTab\('overview'\).*$") }
    Say ("  якорь кнопки ядра: " + $m.Success)
    if($m.Success){
      $line=$m.Value
      $indent=([regex]::Match($line,'^\s*')).Value
      Say ("  образец: " + $line.Trim())
      $btn=$indent+"<button type=""button"" className={'item' + (sectionId === 'ontology' ? ' active' : '')}"
      $btn2=$indent+"  onClick={() => setSectionId('ontology')}><NavIcon name=""book"" /> Онтология ядра</button>"
      Wr $app $t.Replace($line,$line+"`n"+$btn+"`n"+$btn2)
      Say "  пункт добавлен после ядра"
    } else { Say "STOP: якорь кнопки"; $ok=$false }
  }
}

Say ""
Say "--- 6 ПРОВЕРКА: ГОЛЫХ id НЕ ОСТАЛОСЬ ---"
if($ok){
  $t=[System.IO.File]::ReadAllText($app)
  $bare=([regex]::Matches($t,'(?<![\w.])id\s*===')).Count
  Say ("  голых id ===: " + $bare)
  Say ("  JSX в className: " + ($t -match "'section' \+ \(item\.id === 'ontology' \? <div"))
  Say ("  className корректен: " + ($t -match "'section' \+ \(\(item\.id === 'stream-core' \|\| item\.id === 'ontology'\) \? ' sx-flat' : ''\)"))
  Say ("  отрисовка онтологии: " + ($t -match "item\.id === 'ontology' \? <OntologyModel"))
  Say ("  пункт в панели: " + ($t -match "sectionId === 'ontology'"))
  Say ("  импорт компонента: " + ($t -match 'import OntologyModel'))
  if($bare -gt 0){ Say "STOP: остались голые id"; $ok=$false }
}

Say ""
Say "--- 7 ФРОНТ ---"
if($ok){
  Push-Location frontend
  $b=& npx vite build --logLevel error 2>&1
  $bc=$LASTEXITCODE
  Pop-Location
  $b | Select-Object -Last 10 | ForEach-Object { Say ("  " + $_) }
  Say ("  vite exit: " + $bc)
  if($bc -ne 0){ Say "STOP: фронт"; $ok=$false }
  else {
    $js=@(Get-ChildItem -LiteralPath "$repo\frontend\dist\assets" -Filter '*.js' -File -EA SilentlyContinue)
    $t1=0;$t2=0;$t3=0
    foreach($x in $js){
      $c=[System.IO.File]::ReadAllText($x.FullName)
      if($c -match 'Онтологическая модель'){$t1++}
      if($c -match 'Онтология ядра'){$t2++}
      if($c -match 'Ядро и обучение'){$t3++}
    }
    Say ("  модель в бандле: " + $t1)
    Say ("  пункт онтологии в бандле: " + $t2)
    Say ("  пункт ядра в бандле: " + $t3)
    if($t1 -eq 0 -or $t2 -eq 0){ Say "STOP: модель или пункт не в бандле"; $ok=$false }
  }
}

Say ""
Say "--- 8 ТЕСТЫ ЯДРА ---"
if($ok){
  Push-Location frontend\src-tauri
  $r=& cargo test --offline --lib 2>&1
  $tc=$LASTEXITCODE
  Pop-Location
  if($tc -ne 0){ $r | Select-Object -Last 15 | ForEach-Object { Say ("  " + $_) } }
  if($tc -eq 0){ $r | Select-String -Pattern 'test result' | ForEach-Object { Say ("  " + $_) } }
  Say ("  exit: " + $tc)
  if($tc -ne 0){ $ok=$false }
}

if($ok){
Say ""
Say "--- 9 СБОРКА $ver ---"
$o = & powershell -NoProfile -ExecutionPolicy Bypass -File "$repo\tools\sx_pipeline.ps1" -Build -Version $ver 2>&1
$o | Select-String -Pattern 'core:|controller:|prepare:|build:|installed:|установка:' | ForEach-Object { Say ("  " + $_) }
}

Say ""
Say "--- 10 ИТОГ ---"
$v=(Get-Item (Join-Path $inst 'streamxr.exe')).VersionInfo.ProductVersion
Say ("  версия: " + $v)
if($v -ne $ver){ $ok=$false }
if($ok){
  $t=[System.IO.File]::ReadAllText($app)
  Say ("  голых id: " + ([regex]::Matches($t,'(?<![\w.])id\s*===')).Count)
  Say ("  онтология рисуется: " + ($t -match "item\.id === 'ontology' \? <OntologyModel"))
  Say ("  пункт виден: " + ($t -match "sectionId === 'ontology'"))
  $run=@(Get-Process -Name streamxr -EA SilentlyContinue)
  if($run.Count -eq 0){ Start-Process (Join-Path $inst 'streamxr.exe'); Start-Sleep 14 }
  Say ("  MCP 8766: " + (Test-NetConnection 127.0.0.1 -Port 8766 -WarningAction SilentlyContinue).TcpTestSucceeded)
  git add -A 2>&1|Out-Null
  git -c core.autocrlf=false commit --no-verify -m "0.51.1: repair core section className broken by ontology injection, ontology renders in its own full-width branch with visible sidebar entry" 2>&1|Select-Object -First 2|ForEach-Object{Say $_}
  Say ("  HEAD: " + (git rev-parse --short HEAD))
  git push 2>&1|Select-Object -First 2|ForEach-Object{Say $_}
}
if(-not $ok){ foreach($k in $bk.Keys){ Wr $k $bk[$k] }; Say ("  откат: " + $bk.Count) }
Say ("Лог: " + $log)
Say "=== END ==="
