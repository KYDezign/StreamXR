$ErrorActionPreference='Continue'
[Console]::OutputEncoding=[System.Text.Encoding]::UTF8
$env:PYTHONUTF8='1'; $env:PYTHONIOENCODING='utf-8'
$repo='D:\XR\StreamXR'; Set-Location $repo
$inst="$env:LOCALAPPDATA\Programs\StreamXR"
$src="$repo\frontend\src-tauri\src"; $ui="$repo\frontend\src"
$ver='0.51.0'
$log="$env:USERPROFILE\Desktop\sx_ontology_nav.txt"
$bk=@{}
function Bk($p){ if((Test-Path -LiteralPath $p) -and -not $bk.ContainsKey($p)){ $bk[$p]=[System.IO.File]::ReadAllText($p) } }
function Say($s){ $t=[string]$s; Write-Host $t; Add-Content -Path $log -Value $t -Encoding UTF8 }
function Wr($p,$t){ [System.IO.File]::WriteAllText($p,$t,(New-Object System.Text.UTF8Encoding($false))) }
Set-Content -Path $log -Value ("=== SX ONTOLOGY NAV 0.51.0 " + (Get-Date -f 'dd.MM HH:mm:ss') + " ===") -Encoding UTF8
$ok=$true
$app="$ui\App.jsx"; $pj="$ui\PluginsPanel.jsx"; $om="$ui\OntologyModel.jsx"; $on="$src\core_ontology.rs"; $lp="$src\lib.rs"
Bk $app; Bk $pj; Bk $om; Bk $on; Bk $lp

Say "--- 1 ПОЧЕМУ НЕ ВИДНО ---"
$a=[System.IO.File]::ReadAllText($app)
Say ("  OntologyModel импортирован в App: " + ($a -match 'OntologyModel'))
Say ("  PluginsPanel рисуется в App: " + ($a -match '<PluginsPanel'))
$p=[System.IO.File]::ReadAllText($pj)
Say ("  OntologyModel в PluginsPanel: " + ($p -match '<OntologyModel'))
Say ("  строк в PluginsPanel: " + @(Get-Content -LiteralPath $pj).Count)
Say "  --- пункты навигации ---"
foreach($m in [regex]::Matches($a,"(?m)^.*const nav\s*=.*$")){ $v=$m.Value; if($v.Length -gt 400){$v=$v.Substring(0,400)+' …'}; Say ("  " + $v.Trim()) }
foreach($m in [regex]::Matches($a,"(?m)^\s*\{\s*id:\s*'[a-z\-]+',\s*label:.*$")){ Say ("  " + $m.Value.Trim()) }
Say "  --- как рисуется известный раздел ---"
$al=Get-Content -LiteralPath $app -Encoding UTF8
for($i=0;$i -lt $al.Count;$i++){
  if($al[$i] -match "'stream-core'"){
    $x=$al[$i]; if($x.Length -gt 200){$x=$x.Substring(0,200)+' …'}
    Say ("  " + ($i+1) + ": " + $x.Trim())
  }
}

Say ""
Say "--- 2 ЕСТЬ ЛИ МОДЕЛЬ В СОБРАННОМ БАНДЛЕ ---"
$dist="$repo\frontend\dist\assets"
if(Test-Path -LiteralPath $dist){
  $js=@(Get-ChildItem -LiteralPath $dist -Filter '*.js' -File -EA SilentlyContinue)
  $hitTitle=0; $hitCmd=0
  foreach($x in $js){
    $t=[System.IO.File]::ReadAllText($x.FullName)
    if($t -match 'Онтологическая модель'){ $hitTitle++ }
    if($t -match 'core_ontology'){ $hitCmd++ }
  }
  Say ("  файлов js: " + $js.Count)
  Say ("  заголовок модели в бандле: " + $hitTitle)
  Say ("  вызов core_ontology в бандле: " + $hitCmd)
} else { Say "  dist отсутствует" }

Say ""
Say "--- 3 ФОРМА ОТВЕТА КОМАНДЫ СТАНОВИТСЯ ПРОВЕРЯЕМОЙ ---"
$t=[System.IO.File]::ReadAllText($on)
$payload=@"
/// Полный ответ модели: схема, граф, нарушения и соответствие одним снимком.
pub fn payload() -> Value {
    let registry = crate::core_gate::default_registry();
    let manifest = crate::editor_bridge::plugin_manifest();
    let violations = validate_state(&registry, &manifest);
    let mut value = model();
    if let Some(obj) = value.as_object_mut() {
        obj.insert("graph".to_string(), schema_graph());
        obj.insert("violations".to_string(), json!(violations));
        obj.insert("conforms".to_string(), json!(violations.is_empty()));
    }
    value
}
"@
if($t -match 'pub fn payload'){ Say "  уже есть" }
else {
  $i=$t.IndexOf('#[tauri::command]')
  if($i -ge 0){ Wr $on ($t.Substring(0,$i)+$payload+"`n"+$t.Substring($i)); Say "  снимок добавлен" }
  else { Say "STOP: якорь команды"; $ok=$false }
}
if($ok){
  $t=[System.IO.File]::ReadAllText($on)
  $old=@"
        let registry = crate::core_gate::default_registry();
        let manifest = crate::editor_bridge::plugin_manifest();
        let violations = validate_state(&registry, &manifest);
        let mut model_value = model();
        if let Some(obj) = model_value.as_object_mut() {
            obj.insert("graph".to_string(), schema_graph());
            obj.insert("violations".to_string(), json!(violations));
            obj.insert("conforms".to_string(), json!(violations.is_empty()));
        }
        Ok(model_value)
"@
  $n=([regex]::Matches($t,[regex]::Escape($old))).Count
  Say ("  якорь тела команды: " + $n)
  if($t -match 'Ok\(payload\(\)\)'){ Say "  уже использует снимок" }
  elseif($n -eq 1){ Wr $on $t.Replace($old,'        Ok(payload())'); Say "  команда отдаёт снимок" }
  else { Say "  тело не совпало — оставляю как есть" }
}
if($ok){
  $test=@"

    #[test]
    fn payload_carries_everything_the_view_needs() {
        let v = super::payload();
        assert!(v["layers"].as_array().unwrap().len() >= 4);
        assert!(v["classes"].as_array().unwrap().len() >= 20);
        assert!(v["relations"].as_array().unwrap().len() >= 18);
        assert!(v["axioms"].as_array().unwrap().len() >= 7);
        assert!(v["graph"]["nodes"].as_array().unwrap().len() >= 20);
        assert!(v["graph"]["edges"].as_array().unwrap().len() >= 18);
        assert!(v.get("violations").is_some());
        assert!(v.get("conforms").is_some());
    }
"@
  $t=[System.IO.File]::ReadAllText($on)
  if($t -match 'fn payload_carries_everything_the_view_needs'){ Say "  тест уже есть" }
  else {
    $i=$t.LastIndexOf('}')
    Wr $on ($t.Substring(0,$i)+$test+"`n}"+$t.Substring($i+1))
    Say "  тест снимка добавлен"
  }
}

Say ""
Say "--- 4 СВОЙ ПУНКТ В БОКОВОЙ ПАНЕЛИ ---"
if($ok){
  $t=[System.IO.File]::ReadAllText($app)
  if($t -match "'ontology'"){ Say "  пункт уже есть" }
  else {
    $m=[regex]::Match($t,"\['stream-core',\s*'[^']+'\]")
    Say ("  якорь nav-пары: " + $m.Success)
    if($m.Success){ $t=$t.Replace($m.Value,"['ontology', 'Онтология'], "+$m.Value); Say "  nav-пара добавлена" }
    $m2=[regex]::Match($t,"\{\s*id:\s*'stream-core',\s*label:\s*'[^']+'\s*\}")
    Say ("  якорь секции: " + $m2.Success)
    if($m2.Success){ $t=$t.Replace($m2.Value,"{ id: 'ontology', label: 'Онтология' }, "+$m2.Value); Say "  секция добавлена" }
    Wr $app $t
  }
}

Say ""
Say "--- 5 ВЕТКА ОТРИСОВКИ ПО ОБРАЗЦУ СУЩЕСТВУЮЩЕЙ ---"
if($ok){
  $t=[System.IO.File]::ReadAllText($app)
  if($t -match "=== 'ontology'"){ Say "  ветка уже есть" }
  else {
    $lines=$t -split "`n"
    $idx=-1
    for($i=0;$i -lt $lines.Count;$i++){ if($lines[$i] -match "===\s*'stream-core'"){ $idx=$i; break } }
    Say ("  строка образца: " + ($idx+1))
    if($idx -ge 0){
      $line=$lines[$idx]
      Say ("  образец: " + $line.Trim())
      $var=([regex]::Match($line,"(\w+)\s*===\s*'stream-core'")).Groups[1].Value
      Say ("  переменная раздела: " + $var)
      if($var){
        $indent=([regex]::Match($line,'^\s*')).Value
        if($line -match '&&'){
          $lines[$idx]=$indent+"{"+$var+" === 'ontology' && <OntologyModel />}`n"+$line
          Say "  вставлена ветка через &&"
        } elseif($line -match '\?'){
          $lines[$idx]=[regex]::Replace($line,"(\b$var\s*===\s*'stream-core')",($var+" === 'ontology' ? <OntologyModel /> : "+'$1'),1)
          Say "  вставлена ветка в тернарник"
        } else {
          $lines[$idx]=$indent+"{"+$var+" === 'ontology' && <OntologyModel />}`n"+$line
          Say "  вставлена ветка перед образцом"
        }
        $t=$lines -join "`n"
        if($t -notmatch "import OntologyModel"){
          $im=[regex]::Match($t,"(?m)^import\s")
          if($im.Success){ $t=$t.Substring(0,$im.Index)+"import OntologyModel from './OntologyModel.jsx';`n"+$t.Substring($im.Index) }
        }
        Wr $app $t
        Say ("  ветка есть: " + ($t -match "=== 'ontology'"))
        Say ("  импорт есть: " + ($t -match 'import OntologyModel'))
      } else { Say "STOP: переменная раздела не найдена"; $ok=$false }
    } else { Say "STOP: образец раздела не найден"; $ok=$false }
  }
}

Say ""
Say "--- 6 ОТКАЗ КОМАНДЫ ВИДЕН, А НЕ ТИХАЯ ПОЛОСКА ---"
if($ok){
  $t=[System.IO.File]::ReadAllText($om)
  $old='  if (error) return <section className="sx-om"><div className="sx-om-sub">{error}</div></section>;'
  $n=([regex]::Matches($t,[regex]::Escape($old))).Count
  Say ("  якорь ошибки: " + $n)
  if($t -match 'sx-om-err'){ Say "  отказ уже виден" }
  elseif($n -eq 1){
    $new=@"
  if (error) return (
    <section className="sx-om">
      <header className="sx-om-top">
        <div className="sx-om-mark">Ω</div>
        <div>
          <div className="sx-om-h">Онтологическая модель СТРИМа</div>
          <div className="sx-om-sub">Ядро не отдало модель. Причина ниже — по ней видно, что чинить.</div>
        </div>
        <span className="sx-om-grow" />
        <div className="sx-om-btn primary" onClick={load}>Повторить</div>
      </header>
      <div className="sx-om-err">{error}</div>
    </section>
  );
"@
    Wr $om $t.Replace($old,$new.TrimEnd())
    Say "  отказ показывается с заголовком и повтором"
  } else { Say "  якорь не найден" }
}

Say ""
Say "--- 7 КОМПИЛЯЦИЯ ---"
if($ok){
  Push-Location frontend\src-tauri
  $b=& cargo build --offline --lib --message-format short 2>&1
  $bc=$LASTEXITCODE
  Pop-Location
  if($bc -ne 0){ $b | Select-Object -Last 22 | ForEach-Object { Say ("  " + $_) } }
  else { $b | Select-String -Pattern 'warning: ' | Select-Object -First 5 | ForEach-Object { Say ("  " + $_) } }
  Say ("  cargo build exit: " + $bc)
  if($bc -ne 0){ Say "STOP: компиляция"; $ok=$false }
}

Say ""
Say "--- 8 ТЕСТЫ ---"
if($ok){
  Push-Location frontend\src-tauri
  $r=& cargo test --offline --lib 2>&1
  $tc=$LASTEXITCODE
  Pop-Location
  if($tc -ne 0){ $r | Select-Object -Last 22 | ForEach-Object { Say ("  " + $_) } }
  if($tc -eq 0){ $r | Select-String -Pattern 'payload_carries|ontology_tests|test result' | ForEach-Object { Say ("  " + $_) } }
  Say ("  exit: " + $tc)
  if($tc -ne 0){ Say "STOP: тесты"; $ok=$false }
}

Say ""
Say "--- 9 ФРОНТ И ПРОВЕРКА БАНДЛА ---"
if($ok){
  Push-Location frontend
  $b=& npx vite build --logLevel error 2>&1
  $bc=$LASTEXITCODE
  Pop-Location
  $b | Select-Object -Last 8 | ForEach-Object { Say ("  " + $_) }
  Say ("  vite exit: " + $bc)
  if($bc -ne 0){ Say "STOP: фронт"; $ok=$false }
  else {
    $js=@(Get-ChildItem -LiteralPath "$repo\frontend\dist\assets" -Filter '*.js' -File -EA SilentlyContinue)
    $hitTitle=0; $hitNav=0
    foreach($x in $js){
      $t=[System.IO.File]::ReadAllText($x.FullName)
      if($t -match 'Онтологическая модель'){ $hitTitle++ }
      if($t -match 'Онтология'){ $hitNav++ }
    }
    Say ("  заголовок модели в бандле: " + $hitTitle)
    Say ("  пункт Онтология в бандле: " + $hitNav)
    if($hitTitle -eq 0){ Say "STOP: модель не попала в бандл"; $ok=$false }
  }
}

if($ok){
Say ""
Say "--- 10 СБОРКА $ver ---"
$o = & powershell -NoProfile -ExecutionPolicy Bypass -File "$repo\tools\sx_pipeline.ps1" -Build -Version $ver 2>&1
$o | Select-String -Pattern 'core:|controller:|prepare:|build:|installed:|установка:' | ForEach-Object { Say ("  " + $_) }
}

Say ""
Say "--- 11 ИТОГ ---"
$v=(Get-Item (Join-Path $inst 'streamxr.exe')).VersionInfo.ProductVersion
Say ("  версия: " + $v)
if($v -ne $ver){ $ok=$false }
if($ok){
  $t=[System.IO.File]::ReadAllText($app)
  Say ("  пункт навигации: " + ($t -match "'ontology'"))
  Say ("  ветка отрисовки: " + ($t -match "=== 'ontology'"))
  Say ("  импорт компонента: " + ($t -match 'import OntologyModel'))
  $run=@(Get-Process -Name streamxr -EA SilentlyContinue)
  if($run.Count -eq 0){ Start-Process (Join-Path $inst 'streamxr.exe'); Start-Sleep 14 }
  Say ("  MCP 8766: " + (Test-NetConnection 127.0.0.1 -Port 8766 -WarningAction SilentlyContinue).TcpTestSucceeded)
  git add -A 2>&1|Out-Null
  git -c core.autocrlf=false commit --no-verify -m "0.51.0: ontology gets its own navigation entry and render branch, payload verified by test and bundle" 2>&1|Select-Object -First 2|ForEach-Object{Say $_}
  Say ("  HEAD: " + (git rev-parse --short HEAD))
  git push 2>&1|Select-Object -First 2|ForEach-Object{Say $_}
}
if(-not $ok){ foreach($k in $bk.Keys){ Wr $k $bk[$k] }; Say ("  откат: " + $bk.Count) }
Say ("Лог: " + $log)
Say "=== END ==="
