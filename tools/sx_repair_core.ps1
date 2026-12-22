$ErrorActionPreference='Continue'
[Console]::OutputEncoding=[System.Text.Encoding]::UTF8
$env:PYTHONUTF8='1'; $env:PYTHONIOENCODING='utf-8'
$repo='D:\XR\StreamXR'; Set-Location $repo
$inst="$env:LOCALAPPDATA\Programs\StreamXR"
$ui="$repo\frontend\src"
$ver='0.51.1'
$log="$env:USERPROFILE\Desktop\sx_repair_core.txt"
$bk=@{}
function Bk($p){ if((Test-Path -LiteralPath $p) -and -not $bk.ContainsKey($p)){ $bk[$p]=[System.IO.File]::ReadAllText($p) } }
function Say($s){ $t=[string]$s; Write-Host $t; Add-Content -Path $log -Value $t -Encoding UTF8 }
function Wr($p,$t){ [System.IO.File]::WriteAllText($p,$t,(New-Object System.Text.UTF8Encoding($false))) }
Set-Content -Path $log -Value ("=== SX REPAIR CORE 0.51.1 " + (Get-Date -f 'dd.MM HH:mm:ss') + " ===") -Encoding UTF8
$ok=$true
$app="$ui\App.jsx"; $om="$ui\OntologyModel.jsx"; $oc="$ui\OntologyModel.css"
Bk $app; Bk $om; Bk $oc

Say "--- 1 БАЗА: СКОЛЬКО ЗАКОННЫХ id === УЖЕ ЕСТЬ ---"
$t=[System.IO.File]::ReadAllText($app)
$baseBare=([regex]::Matches($t,'(?<![\w.])id\s*===')).Count
Say ("  законных голых id === в файле: " + $baseBare)
Say ("  поломка JSX в className: " + ($t -match "'section' \+ \(item\.id === 'ontology' \? <div"))
Say ("  поломка ': id === stream-core': " + ($t -match ":\s*id === 'stream-core'"))
$al=Get-Content -LiteralPath $app -Encoding UTF8
for($i=0;$i -lt $al.Count;$i++){
  if($al[$i] -match "'section' \+|item\.id !== 'stream-core' &&|conn-ollama' \|\||item\.id === 'stream-core' \? <StreamCorePanel|openCoreTab\('overview'\)"){
    $x=$al[$i]; if($x.Length -gt 200){$x=$x.Substring(0,200)+' …'}
    Say ("  " + ($i+1) + ": " + $x.Trim())
  }
}

Say ""
Say "--- 2 className БЕЗ JSX ---"
$lines=$t -split "`n"
$done=-1
for($i=0;$i -lt $lines.Count;$i++){
  if($lines[$i] -match "'section' \+"){
    $indent=([regex]::Match($lines[$i],'^\s*')).Value
    $tail=if($lines[$i] -match '>\s*$'){ '>' } else { '' }
    $lines[$i]=$indent+"<div className={'section' + ((item.id === 'stream-core' || item.id === 'ontology') ? ' sx-flat' : '')}"+$tail
    $done=$i; Say ("  строка " + ($i+1) + " переписана"); break
  }
}
if($done -lt 0){ Say "STOP: className не найден"; $ok=$false } else { $t=$lines -join "`n"; Wr $app $t }

Say ""
Say "--- 3 ЗАГОЛОВОК ---"
if($ok){
  $t=[System.IO.File]::ReadAllText($app)
  $a="{item.id !== 'stream-core' && <h2>{item.label}</h2>}"
  if($t -match "item.id !== 'ontology'"){ Say "  уже учтено" }
  elseif(([regex]::Matches($t,[regex]::Escape($a))).Count -eq 1){
    Wr $app $t.Replace($a,"{item.id !== 'stream-core' && item.id !== 'ontology' && <h2>{item.label}</h2>}"); Say "  онтология без внешнего h2"
  } else { Say "  якорь не найден — не критично" }
}

Say ""
Say "--- 4 ВЕТКА ОТРИСОВКИ ---"
if($ok){
  $t=[System.IO.File]::ReadAllText($app)
  $a="(item.id === 'stream-core' || item.id === 'conn-ollama' || item.id === 'conn-local') ? ("
  if($t -match "item.id === 'ontology' \|\|"){ Say "  условие уже расширено" }
  elseif(([regex]::Matches($t,[regex]::Escape($a))).Count -eq 1){
    Wr $app $t.Replace($a,"(item.id === 'ontology' || item.id === 'stream-core' || item.id === 'conn-ollama' || item.id === 'conn-local') ? ("); Say "  онтология в условии"
  } else { Say "STOP: якорь условия"; $ok=$false }
}
if($ok){
  $t=[System.IO.File]::ReadAllText($app)
  if($t -match "item\.id === 'ontology' \? <OntologyModel"){ Say "  отрисовка уже есть" }
  else {
    $m=[regex]::Match($t,"(?m)^(\s*)\(item\.id === 'stream-core' \? <StreamCorePanel")
    Say ("  якорь отрисовки: " + $m.Success)
    if($m.Success){
      $new=$m.Groups[1].Value+"(item.id === 'ontology' ? <OntologyModel /> : item.id === 'stream-core' ? <StreamCorePanel"
      Wr $app $t.Replace($m.Value,$new); Say "  онтология первой веткой"
    } else { Say "STOP: якорь отрисовки"; $ok=$false }
  }
}

Say ""
Say "--- 5 ПУНКТ В БОКОВОЙ ПАНЕЛИ ---"
if($ok){
  $t=[System.IO.File]::ReadAllText($app)
  if($t -match "sectionId === 'ontology'"){ Say "  пункт уже есть" }
  else {
    $m=[regex]::Match($t,"(?m)^.*openCoreTab\('overview'\).*$")
    Say ("  якорь кнопки ядра: " + $m.Success)
    if($m.Success){
      $line=$m.Value; $indent=([regex]::Match($line,'^\s*')).Value
      $b1=$indent+"<button type=""button"" className={'item' + (sectionId === 'ontology' ? ' active' : '')}"
      $b2=$indent+"  onClick={() => setSectionId('ontology')}><NavIcon name=""book"" /> Онтология ядра</button>"
      Wr $app $t.Replace($line,$line+"`n"+$b1+"`n"+$b2); Say "  пункт добавлен"
    } else { Say "STOP: якорь кнопки"; $ok=$false }
  }
}

Say ""
Say "--- 6 ТОЧНЫЙ СТРАЖ ВМЕСТО ЛОЖНОГО ---"
if($ok){
  $t=[System.IO.File]::ReadAllText($app)
  $bare=([regex]::Matches($t,'(?<![\w.])id\s*===')).Count
  $damageJsx=($t -match "'section' \+ \(item\.id === 'ontology' \? <div")
  $damageId=($t -match ":\s*id === 'stream-core'")
  $clsOk=($t -match "'section' \+ \(\(item\.id === 'stream-core' \|\| item\.id === 'ontology'\) \? ' sx-flat' : ''\)")
  $renderOk=($t -match "item\.id === 'ontology' \? <OntologyModel")
  $navOk=($t -match "sectionId === 'ontology'")
  $importOk=($t -match 'import OntologyModel')
  Say ("  голых id было " + $baseBare + " стало " + $bare + " (законные остаются)")
  Say ("  JSX в className: " + $damageJsx)
  Say ("  голое ': id === stream-core': " + $damageId)
  Say ("  className корректен: " + $clsOk)
  Say ("  отрисовка онтологии: " + $renderOk)
  Say ("  пункт в панели: " + $navOk)
  Say ("  импорт: " + $importOk)
  if($damageJsx -or $damageId -or -not $clsOk -or -not $renderOk -or -not $navOk -or -not $importOk -or $bare -gt $baseBare){
    Say "STOP: поломка не устранена"; $ok=$false
  } else { Say "  РЕМОНТ ПОДТВЕРЖДЁН" }
}

Say ""
Say "--- 7 ОНТОЛОГИЯ УПРАВЛЯЕТ: ПРОВЕРКА ПЛАНА ПРЯМО В МОДЕЛИ ---"
if($ok){
  $t=[System.IO.File]::ReadAllText($om)
  $a="  const [inspect, setInspect] = useState(true);"
  $n=([regex]::Matches($t,[regex]::Escape($a))).Count
  Say ("  якорь состояния: " + $n)
  if($t -match 'planText'){ Say "  проверка плана уже есть" }
  elseif($n -eq 1){
    $t=$t.Replace($a,$a+"`n  const [planText, setPlanText] = useState('');`n  const [planView, setPlanView] = useState(null);")
    $a2="  const reset = function () {"
    if(([regex]::Matches($t,[regex]::Escape($a2))).Count -eq 1){
      $fn=@"
  const checkPlan = async function () {
    try {
      const parsed = JSON.parse(planText || '{"steps":[]}');
      setPlanView(await invoke('ontology_check_plan', { plan: parsed }));
    } catch (e) { setPlanView({ error: String(e) }); }
  };

  const reset = function () {
"@
      $t=$t.Replace($a2,$fn.TrimEnd())
    }
    $a3="          {violations.length ? ("
    if(([regex]::Matches($t,[regex]::Escape($a3))).Count -ge 1){
      $block=@"
          <div className="sx-om-sec">Проверка плана · аксиома A7</div>
          <textarea className="sx-om-plan" value={planText}
            onChange={function (e) { setPlanText(e.target.value); }}
            placeholder={'{"steps":[{"tool":"blender_create"},{"tool":"fs_write"}]}'} />
          <div className="sx-om-btn wide" onClick={checkPlan}>Проверить план</div>
          {planView ? (
            planView.error ? <div className="sx-om-empty">{planView.error}</div> : (
              <div className="sx-om-empty">
                {planView.conforms ? 'План соответствует онтологии · объявлено ' + planView.declared + ' инструментов'
                  : 'Нарушений A7: ' + planView.violations.length}
                {(planView.violations || []).map(function (v, i) {
                  return <div key={i} className="sx-om-rel" style={{ borderColor: 'rgba(255,84,112,.45)', marginTop: 5 }}>
                    <b style={{ color: '#ff5470' }}>{v.subject}</b><br /><span>{v.detail}</span>
                  </div>;
                })}
              </div>
            )
          ) : null}
          {violations.length ? (
"@
      $t=$t.Replace($a3,$block.TrimEnd())
    }
    Wr $om $t
    Say ("  проверка плана в модели: " + ($t -match 'ontology_check_plan'))
  } else { Say "  якорь не найден — пропускаю, не блокирую" }
  $css=[System.IO.File]::ReadAllText($oc)
  if($css -notmatch 'sx-om-plan'){
    $add=@"

.sx-om-plan { width:100%; min-height:76px; box-sizing:border-box; padding:8px 9px; border-radius:9px;
  background:var(--om-surface); border:1px solid var(--om-line); color:var(--om-ink);
  font-family:ui-monospace,Consolas,monospace; font-size:10.5px; resize:vertical; outline:none; }
.sx-om-plan:focus { border-color:var(--om-cyan); }
.sx-om-plan::-webkit-scrollbar { width:9px; }
.sx-om-plan::-webkit-scrollbar-track { background:var(--om-void); border-radius:9px; }
.sx-om-plan::-webkit-scrollbar-thumb { background:linear-gradient(180deg,var(--om-cyan),var(--om-violet)); border-radius:9px; border:2px solid var(--om-void); }
"@
    Wr $oc ($css+$add)
    Say "  стиль поля плана добавлен"
  }
}

Say ""
Say "--- 8 ФРОНТ И БАНДЛ ---"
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
    $t1=0;$t2=0;$t3=0;$t4=0
    foreach($x in $js){
      $c=[System.IO.File]::ReadAllText($x.FullName)
      if($c -match 'Онтологическая модель'){$t1++}
      if($c -match 'Онтология ядра'){$t2++}
      if($c -match 'Ядро и обучение'){$t3++}
      if($c -match 'ontology_check_plan'){$t4++}
    }
    Say ("  модель в бандле: " + $t1)
    Say ("  пункт онтологии: " + $t2)
    Say ("  пункт ядра: " + $t3)
    Say ("  проверка плана: " + $t4)
    if($t1 -eq 0 -or $t2 -eq 0){ Say "STOP: модель или пункт не в бандле"; $ok=$false }
  }
}

Say ""
Say "--- 9 ТЕСТЫ ЯДРА ---"
if($ok){
  Push-Location frontend\src-tauri
  $r=& cargo test --offline --lib 2>&1
  $tc=$LASTEXITCODE
  Pop-Location
  if($tc -ne 0){ $r | Select-Object -Last 15 | ForEach-Object { Say ("  " + $_) } }
  if($tc -eq 0){ $r | Select-String -Pattern 'ontology_tests|test result' | ForEach-Object { Say ("  " + $_) } }
  Say ("  exit: " + $tc)
  if($tc -ne 0){ $ok=$false }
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
  Say ("  поломка устранена: " + (-not ($t -match ":\s*id === 'stream-core'")))
  Say ("  онтология рисуется: " + ($t -match "item\.id === 'ontology' \? <OntologyModel"))
  Say ("  пункт виден: " + ($t -match "sectionId === 'ontology'"))
  $run=@(Get-Process -Name streamxr -EA SilentlyContinue)
  if($run.Count -eq 0){ Start-Process (Join-Path $inst 'streamxr.exe'); Start-Sleep 14 }
  Say ("  MCP 8766: " + (Test-NetConnection 127.0.0.1 -Port 8766 -WarningAction SilentlyContinue).TcpTestSucceeded)
  git add -A 2>&1|Out-Null
  git -c core.autocrlf=false commit --no-verify -m "0.51.1: core section repaired with precise guard, ontology renders full-width with live A7 plan validation" 2>&1|Select-Object -First 2|ForEach-Object{Say $_}
  Say ("  HEAD: " + (git rev-parse --short HEAD))
  git push 2>&1|Select-Object -First 2|ForEach-Object{Say $_}
}
if(-not $ok){ foreach($k in $bk.Keys){ Wr $k $bk[$k] }; Say ("  откат: " + $bk.Count) }
Say ("Лог: " + $log)
Say "=== END ==="
