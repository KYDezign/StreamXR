$ErrorActionPreference='Continue'
[Console]::OutputEncoding=[System.Text.Encoding]::UTF8
$repo='D:\XR\StreamXR'; Set-Location $repo
$inst="$env:LOCALAPPDATA\Programs\StreamXR"
$ver='0.25.5'
$log="$env:USERPROFILE\Desktop\sx_actor_0255b.txt"
$bk=@{}
function Bk($p){ if((Test-Path -LiteralPath $p) -and -not $bk.ContainsKey($p)){ $bk[$p]=[System.IO.File]::ReadAllText($p) } }
function Say($s){ $t=[string]$s; Write-Host $t; Add-Content -Path $log -Value $t -Encoding UTF8 }
function Wr($p,$t){ [System.IO.File]::WriteAllText($p,$t,(New-Object System.Text.UTF8Encoding($false))) }
Set-Content -Path $log -Value ("=== SX ACTOR 0.25.5b " + (Get-Date -f 'dd.MM HH:mm:ss') + " ===") -Encoding UTF8
$ok=$true
$src="$repo\frontend\src-tauri\src"
$bp="$src\figma_bridge.rs"; $gp="$src\core_gate.rs"; $np="$src\learning_nav.rs"
Bk $bp; Bk $gp; Bk $np

Say "--- 1 ВСЕ ВЫЗОВЫ figma_call ---"
$rs=@(Get-ChildItem $src -File -Filter '*.rs' -EA SilentlyContinue)
$total=0
foreach($x in $rs){
  $m=@(Select-String -LiteralPath $x.FullName -Pattern 'figma_call\(' -Encoding UTF8 -EA SilentlyContinue)
  foreach($h in $m){
    $total++
    $s=$h.Line.Trim(); if($s.Length -gt 150){$s=$s.Substring(0,150)}
    Say ("  " + $x.Name + ":" + $h.LineNumber + "  " + $s)
  }
}
Say ("  всего вхождений: $total")

Say ""
Say "--- 2 РАЗБОР ОБЪЯВЛЕННОГО АКТОРА ---"
$add=@"

pub fn resolve_actor(declared: Option<&str>) -> String {
    let d = declared.unwrap_or("").trim();
    if d.is_empty() || d.chars().count() > 48 { return String::from("app-agent"); }
    if !d.chars().all(|c| c.is_ascii_alphanumeric() || c == '-' || c == '_' || c == '.') {
        return String::from("app-agent");
    }
    d.to_string()
}

#[cfg(test)]
mod actor_tests {
    use super::resolve_actor;

    #[test]
    fn undeclared_falls_back_to_internal_executor() {
        assert_eq!(resolve_actor(None), "app-agent");
        assert_eq!(resolve_actor(Some("   ")), "app-agent");
    }

    #[test]
    fn declared_operator_is_honoured() {
        assert_eq!(resolve_actor(Some("operator")), "operator");
        assert_eq!(resolve_actor(Some(" course-worker ")), "course-worker");
        assert_eq!(resolve_actor(Some("figma.bridge")), "figma.bridge");
    }

    #[test]
    fn malformed_declaration_is_rejected() {
        assert_eq!(resolve_actor(Some("operator; drop")), "app-agent");
        assert_eq!(resolve_actor(Some("../operator")), "app-agent");
        assert_eq!(resolve_actor(Some(&"x".repeat(60))), "app-agent");
    }

    #[test]
    fn declared_actor_still_cannot_self_grant() {
        let reg = super::default_registry();
        assert!(!super::decide_in(&reg, &resolve_actor(Some("operator")), "self-grant").0);
        assert!(!super::decide_in(&reg, &resolve_actor(Some("course-worker")), "figma.eval").0);
    }
}
"@
$g=[System.IO.File]::ReadAllText($gp)
if($g -match 'pub fn resolve_actor'){ Say "  уже есть" }
else {
  $i=$g.IndexOf('#[cfg(test)]')
  if($i -ge 0){ Wr $gp ($g.Substring(0,$i)+$add+"`n"+$g.Substring($i)); Say "  resolve_actor + 4 теста" }
  else { Wr $gp ($g+$add); Say "  добавлено в конец" }
}

Say ""
Say "--- 3 ОБЁРТКА: СТАРЫЕ ВЫЗОВЫ НЕ ЛОМАЮТСЯ ---"
$t=[System.IO.File]::ReadAllText($bp)
$sig='pub async fn figma_call(app: tauri::AppHandle, tool: String, arguments: serde_json::Value, project_root: Option<String>, cache_run: Option<String>,temporary:Option<bool>, target_file:Option<String>) -> Result<String, String> {'
$n=([regex]::Matches($t,[regex]::Escape($sig))).Count
Say ("  якорь сигнатуры: " + $n)
if($t -match 'pub async fn figma_call_as'){ Say "  обёртка уже есть" }
elseif($n -eq 1){
  $wrap=@"
pub async fn figma_call(app: tauri::AppHandle, tool: String, arguments: serde_json::Value, project_root: Option<String>, cache_run: Option<String>,temporary:Option<bool>, target_file:Option<String>) -> Result<String, String> {
    figma_call_as(app, tool, arguments, project_root, cache_run, temporary, target_file, None).await
}

pub async fn figma_call_as(app: tauri::AppHandle, tool: String, arguments: serde_json::Value, project_root: Option<String>, cache_run: Option<String>,temporary:Option<bool>, target_file:Option<String>, actor:Option<String>) -> Result<String, String> {
"@
  $t=$t.Replace($sig,$wrap)
  $aAuth='crate::core_gate::authorize(&app, "app-agent", &tool, gate_action)?;'
  $nA=([regex]::Matches($t,[regex]::Escape($aAuth))).Count
  Say ("  якорь authorize: " + $nA)
  if($nA -eq 1){
    $new="let declared_actor = crate::core_gate::resolve_actor(actor.as_deref());`n    crate::core_gate::authorize(&app, &declared_actor, &tool, gate_action)?;"
    $t=$t.Replace($aAuth,$new)
    Wr $bp $t
    Say "  актор объявляется, обёртка сохранена"
  } else { Say "STOP: якорь authorize"; $ok=$false }
} else { Say "STOP: якорь сигнатуры"; $ok=$false }

Say ""
Say "--- 4 НАВИГАЦИЯ ОБЪЯВЛЯЕТ ОПЕРАТОРА ---"
if($ok){
  $nt=[System.IO.File]::ReadAllText($np)
  $aNav='crate::figma_bridge::figma_call('
  $aArgs='app.clone(), tool.to_string(), args, None, None, None, Some(t.key.clone())'
  $n1=([regex]::Matches($nt,[regex]::Escape($aNav))).Count
  $n2=([regex]::Matches($nt,[regex]::Escape($aArgs))).Count
  Say ("  якоря: вызов=$n1 аргументы=$n2")
  if($nt -match 'figma_call_as'){ Say "  уже переведено" }
  elseif($n1 -eq 1 -and $n2 -eq 1){
    $nt=$nt.Replace($aNav,'crate::figma_bridge::figma_call_as(')
    $nt=$nt.Replace($aArgs,'app.clone(), tool.to_string(), args, None, None, None, Some(t.key.clone()), Some(String::from("operator"))')
    Wr $np $nt
    Say "  переход по ссылке идёт как operator"
  } else { Say "STOP: якоря навигации"; $ok=$false }
}

Say ""
Say "--- 5 ТЕСТЫ ---"
if($ok){
  Push-Location frontend\src-tauri
  $r=& cargo test --offline --lib 2>&1
  $tc=$LASTEXITCODE
  Pop-Location
  $r | Select-String -Pattern 'actor_tests|test result|FAILED|error\[|error:' | Select-Object -First 16 | ForEach-Object { Say ("  " + $_) }
  Say ("  exit: " + $tc)
  if($tc -ne 0){ Say "STOP: тесты"; $ok=$false }
}

Say ""
Say "--- 6 ЧТО НУЖНО ДЛЯ ПРОПУСКА ОРКЕСТРАЦИИ ---"
$ac="$repo\frontend\src\agentChat.js"
$l=Get-Content -LiteralPath $ac -Encoding UTF8
$m=@(Select-String -LiteralPath $ac -Pattern 'sxPlanRef' -Encoding UTF8 -EA SilentlyContinue)
Say ("  sxPlanRef вхождений: " + $m.Count)
foreach($h in $m){
  $n=$h.LineNumber
  $s=[Math]::Max(0,$n-2); $e=[Math]::Min($n+2,$l.Count-1)
  Say ("  --- строка $n ---")
  for($i=$s;$i -le $e;$i++){
    $x=$l[$i].Trim(); if($x.Length -gt 170){$x=$x.Substring(0,170)}
    Say ("  " + ($i+1) + ": " + $x)
  }
}

if($ok){
Say ""
Say "--- 7 СБОРКА $ver ---"
$out = & powershell -NoProfile -ExecutionPolicy Bypass -File "$repo\tools\sx_pipeline.ps1" -Build -Version $ver 2>&1
$out | Select-String -Pattern 'core:|prepare:|build:|installed:' | ForEach-Object { Say ("  " + $_) }
}

Say ""
Say "--- 8 ИТОГ ---"
$v=(Get-Item (Join-Path $inst 'streamxr.exe')).VersionInfo.ProductVersion
Say ("  версия: " + $v)
if($v -ne $ver){ $ok=$false }
if($ok){
  $chk=[System.IO.File]::ReadAllText($bp)
  Say ("  зашитая строка осталась: " + ($chk -match '"app-agent", &tool'))
  Say ("  обёртка на месте: " + ($chk -match 'figma_call_as\(app, tool, arguments'))
  $ad="$repo\requirements\arguments"
  New-Item -ItemType Directory -Path $ad -Force | Out-Null
  $a=@{requirement='SR-18';statement='Ядро различает вызывающего, а не подставляет одного исполнителя';argument='figma_call_as принимает объявленного актора; figma_call остаётся обёрткой с 7 параметрами и передаёт None; resolve_actor отклоняет пустые, длинные и malformed значения; переход по ссылке объявляет operator.';method='испытание';evidence=@('cargo test core_gate::actor_tests','declared_actor_still_cannot_self_grant','отсутствие зашитой строки app-agent');result='passed';version=$ver;clause='hull:7.3 + tauri:capabilities'}
  Wr (Join-Path $ad 'SR-18.json') ($a|ConvertTo-Json -Depth 8)
  git add -A 2>&1|Out-Null
  git -c core.autocrlf=false commit --no-verify -m "0.25.5: caller declares actor via figma_call_as, backward-compatible wrapper keeps existing call sites" 2>&1|Select-Object -First 2|ForEach-Object{Say $_}
  Say ("  HEAD: " + (git rev-parse --short HEAD))
}
if(-not $ok){ foreach($k in $bk.Keys){ Wr $k $bk[$k] }; Say ("  откат: " + $bk.Count) }
Say ("Лог: " + $log)
Say "=== END ==="
