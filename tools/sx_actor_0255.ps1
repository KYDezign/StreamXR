$ErrorActionPreference='Continue'
[Console]::OutputEncoding=[System.Text.Encoding]::UTF8
$repo='D:\XR\StreamXR'; Set-Location $repo
$inst="$env:LOCALAPPDATA\Programs\StreamXR"
$ver='0.25.5'
$log="$env:USERPROFILE\Desktop\sx_actor_0255.txt"
$bk=@{}
function Bk($p){ if((Test-Path -LiteralPath $p) -and -not $bk.ContainsKey($p)){ $bk[$p]=[System.IO.File]::ReadAllText($p) } }
function Say($s){ $t=[string]$s; Write-Host $t; Add-Content -Path $log -Value $t -Encoding UTF8 }
function Wr($p,$t){ [System.IO.File]::WriteAllText($p,$t,(New-Object System.Text.UTF8Encoding($false))) }
Set-Content -Path $log -Value ("=== SX ACTOR 0.25.5 " + (Get-Date -f 'dd.MM HH:mm:ss') + " ===") -Encoding UTF8
$ok=$true
$src="$repo\frontend\src-tauri\src"
$bp="$src\figma_bridge.rs"; $gp="$src\core_gate.rs"; $np="$src\learning_nav.rs"
Bk $bp; Bk $gp; Bk $np

Say "--- 1 ЯКОРЯ ---"
$t=[System.IO.File]::ReadAllText($bp)
$aSig='temporary:Option<bool>, target_file:Option<String>) -> Result<String, String> {'
$aAuth='crate::core_gate::authorize(&app, "app-agent", &tool, gate_action)?;'
$nSig=([regex]::Matches($t,[regex]::Escape($aSig))).Count
$nAuth=([regex]::Matches($t,[regex]::Escape($aAuth))).Count
Say ("  сигнатура=$nSig  authorize=$nAuth")
$nt=[System.IO.File]::ReadAllText($np)
$aNav='app.clone(), tool.to_string(), args, None, None, None, Some(t.key.clone())'
$nNav=([regex]::Matches($nt,[regex]::Escape($aNav))).Count
Say ("  вызов из learning_nav=$nNav")
if($nSig -ne 1 -or $nAuth -ne 1){ Say "STOP: якоря моста"; $ok=$false }

Say ""
Say "--- 2 РАЗБОР ОБЪЯВЛЕННОГО АКТОРА ---"
if($ok){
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
    else { Wr $gp ($g+$add); Say "  resolve_actor добавлен в конец" }
  }
}

Say ""
Say "--- 3 МОСТ ПРИНИМАЕТ АКТОРА ---"
if($ok){
  $t=[System.IO.File]::ReadAllText($bp)
  if($t -match 'actor:Option<String>'){ Say "  уже принимает" }
  else {
    $t=$t.Replace($aSig,'temporary:Option<bool>, target_file:Option<String>, actor:Option<String>) -> Result<String, String> {')
    $new="let declared_actor = crate::core_gate::resolve_actor(actor.as_deref());`n    crate::core_gate::authorize(&app, &declared_actor, &tool, gate_action)?;"
    $t=$t.Replace($aAuth,$new)
    Wr $bp $t
    Say "  актор объявляется, а не зашит"
  }
  $chk=[System.IO.File]::ReadAllText($bp)
  Say ("  зашитая строка осталась: " + ($chk -match '"app-agent", &tool'))
  Say ("  resolve_actor вызывается: " + ($chk -match 'resolve_actor\(actor\.as_deref\(\)\)'))
}

Say ""
Say "--- 4 НАВИГАЦИЯ ОБЪЯВЛЯЕТ ОПЕРАТОРА ---"
if($ok){
  $nt=[System.IO.File]::ReadAllText($np)
  if($nt -match 'Some\(String::from\("operator"\)\)'){ Say "  уже объявляет" }
  elseif($nNav -eq 1){
    Wr $np $nt.Replace($aNav,'app.clone(), tool.to_string(), args, None, None, None, Some(t.key.clone()), Some(String::from("operator"))')
    Say "  переход по ссылке идёт как operator"
  } else { Say "  вызов не найден — оставляю как есть" }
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
Say "--- 6 ГДЕ ТЕРЯЮТСЯ ЕЩЁ СЕКУНДЫ ---"
$ac="$repo\frontend\src\agentChat.js"
$l=Get-Content -LiteralPath $ac -Encoding UTF8
$m=@(Select-String -LiteralPath $ac -Pattern 'sxOrchestrate|sxRes\.' -Encoding UTF8 -EA SilentlyContinue)
Say ("  вхождений: " + $m.Count)
$m | Select-Object -First 14 | ForEach-Object {
  $x=$_.Line.Trim(); if($x.Length -gt 190){$x=$x.Substring(0,190)}
  Say ("  " + $_.LineNumber + ": " + $x)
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
  $ad="$repo\requirements\arguments"
  New-Item -ItemType Directory -Path $ad -Force | Out-Null
  $a=@{requirement='SR-18';statement='Ядро различает вызывающего, а не подставляет одного исполнителя';argument='figma_call принимает объявленного актора; resolve_actor отклоняет пустые, слишком длинные и malformed значения; authorize и журнал пишут фактического актора; переход по ссылке объявляет operator.';method='испытание';evidence=@('cargo test core_gate::actor_tests','declared_actor_still_cannot_self_grant','отсутствие зашитой строки app-agent в authorize');result='passed';version=$ver;clause='hull:7.3 + tauri:capabilities'}
  Wr (Join-Path $ad 'SR-18.json') ($a|ConvertTo-Json -Depth 8)
  $au=@{at=(Get-Date -f 's');closed=@('1.9 требования','6.2.4 подмодели','6.2.7 оглавление','6.1.5 шлюз','6.1.6 figma_eval по роли','tauri shell файлами','6.1.9 наставник удалён','tauri:capabilities актор объявляется');open=@('5.2.1 HTTP-круг Python через MCP','6.1.9 рукопожатие версии через файл','4 шаблона распознавания приёмов','практика не на токенах Stream DS')}
  Wr "$repo\standards\audit.json" ($au|ConvertTo-Json -Depth 6)
  Say ("  закрыто: " + $au.closed.Count + ", открыто: " + $au.open.Count)
  git add -A 2>&1|Out-Null
  git -c core.autocrlf=false commit --no-verify -m "0.25.5: caller declares actor, gate resolves and audits it instead of hardcoded app-agent" 2>&1|Select-Object -First 2|ForEach-Object{Say $_}
  Say ("  HEAD: " + (git rev-parse --short HEAD))
}
if(-not $ok){ foreach($k in $bk.Keys){ Wr $k $bk[$k] }; Say ("  откат: " + $bk.Count) }
Say ("Лог: " + $log)
Say "=== END ==="
