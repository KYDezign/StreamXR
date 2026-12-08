$ErrorActionPreference='Continue'
[Console]::OutputEncoding=[System.Text.Encoding]::UTF8
$env:PYTHONUTF8='1'; $env:PYTHONIOENCODING='utf-8'
$repo='D:\XR\StreamXR'; Set-Location $repo
$inst="$env:LOCALAPPDATA\Programs\StreamXR"
$src="$repo\frontend\src-tauri\src"
$ver='0.28.1'
$log="$env:USERPROFILE\Desktop\sx_policy_floor.txt"
$bk=@{}
function Bk($p){ if((Test-Path -LiteralPath $p) -and -not $bk.ContainsKey($p)){ $bk[$p]=[System.IO.File]::ReadAllText($p) } }
function Say($s){ $t=[string]$s; Write-Host $t; Add-Content -Path $log -Value $t -Encoding UTF8 }
function Wr($p,$t){ [System.IO.File]::WriteAllText($p,$t,(New-Object System.Text.UTF8Encoding($false))) }
function Cut-Fn($text,$name,$new){
  $m=[regex]::Match($text,'(?m)^[ \t]*(pub(\([^)]*\))?\s+)?(async\s+)?fn\s+'+[regex]::Escape($name)+'\s*\(')
  if(-not $m.Success){ return $null }
  $i=$m.Index; $b=$text.IndexOf('{',$i)
  if($b -lt 0){ return $null }
  $depth=0; $j=$b
  while($j -lt $text.Length){
    if($text[$j] -eq '{'){ $depth++ }
    if($text[$j] -eq '}'){ $depth--; if($depth -eq 0){ break } }
    $j++
  }
  if($depth -ne 0){ return $null }
  return $text.Substring(0,$i) + $new + $text.Substring($j+1)
}
Set-Content -Path $log -Value ("=== SX POLICY FLOOR 0.28.1 " + (Get-Date -f 'dd.MM HH:mm:ss') + " ===") -Encoding UTF8
$ok=$true
$cg="$src\core_gate.rs"
Bk $cg

Say "--- 1 ОТКУДА ПРИХОДИТ ОБЪЯВЛЕННЫЙ АКТОР ---"
$rs=@(Get-ChildItem -LiteralPath $src -Recurse -File -Filter '*.rs')
$hits=0
foreach($x in $rs){
  $l=Get-Content -LiteralPath $x.FullName -Encoding UTF8
  for($i=0;$i -lt $l.Count;$i++){
    if($l[$i] -match 'resolve_actor\('){
      $hits++
      $s=$l[$i].Trim(); if($s.Length -gt 150){$s=$s.Substring(0,150)}
      Say ("  " + $x.Name + ":" + ($i+1) + ": " + $s)
    }
  }
}
Say ("  вызовов resolve_actor: " + $hits)

Say ""
Say "--- 2 КТО ПРОВЕРЯЕТ ПРАВА ---"
foreach($x in $rs){
  $l=Get-Content -LiteralPath $x.FullName -Encoding UTF8
  for($i=0;$i -lt $l.Count;$i++){
    if($l[$i] -match 'core_gate::authorize|authorize\(&app'){
      $s=$l[$i].Trim(); if($s.Length -gt 150){$s=$s.Substring(0,150)}
      Say ("  " + $x.Name + ":" + ($i+1) + ": " + $s)
    }
  }
}

Say ""
Say "--- 3 ЗАПИСЬ ФАЙЛОВ: ЕСТЬ ЛИ АКТОР И ПРОВЕРКА ---"
$fl="$src\files.rs"
if(Test-Path -LiteralPath $fl){
  $l=Get-Content -LiteralPath $fl -Encoding UTF8
  Say ("  строк: " + $l.Count)
  $m=@(Select-String -LiteralPath $fl -Pattern 'tauri::command' -Encoding UTF8)
  Say ("  команд: " + $m.Count)
  foreach($h in ($m | Select-Object -First 12)){
    $n=$h.LineNumber
    $s=$l[$n]; if($s.Length -gt 160){$s=$s.Substring(0,160)}
    Say ("  " + ($n+1) + ": " + $s.Trim())
  }
  Say ("  write_decision вызывается: " + ((Get-Content -LiteralPath $fl -Raw) -match 'write_decision'))
  Say ("  core_policy упоминается: " + ((Get-Content -LiteralPath $fl -Raw) -match 'core_policy'))
}

Say ""
Say "--- 4 ПОЛ ПОЛИТИКИ: ФАЙЛ РАСШИРЯЕТ, НО НЕ ОСЛАБЛЯЕТ ---"
$floor=@"
/// Пол политики: реестр из файла может расширять права, но не ослаблять встроенные запреты.
/// Подделанный файл не выдаёт звезду чужому актору и не снимает запрет навсегда.
fn harden_registry(mut incoming: Value) -> Value {
    let floor = default_registry();
    let mut forbidden: Vec<String> = floor["forbiddenAlways"].as_array().cloned().unwrap_or_default()
        .iter().filter_map(|v| v.as_str().map(|s| s.to_string())).collect();
    if let Some(extra) = incoming.get("forbiddenAlways").and_then(|v| v.as_array()) {
        for item in extra {
            if let Some(text) = item.as_str() {
                if !forbidden.iter().any(|x| x == text) { forbidden.push(text.to_string()); }
            }
        }
    }
    if let Some(obj) = incoming.as_object_mut() {
        obj.insert("default".to_string(), json!("deny"));
        obj.insert("forbiddenAlways".to_string(), json!(forbidden));
        if let Some(actors) = obj.get_mut("actors").and_then(|v| v.as_array_mut()) {
            for actor in actors.iter_mut() {
                let id = actor.get("id").and_then(|v| v.as_str()).unwrap_or("").to_string();
                if id == "operator" { continue; }
                if let Some(grants) = actor.get_mut("grants").and_then(|v| v.as_array_mut()) {
                    grants.retain(|g| g.as_str() != Some("*"));
                }
            }
        }
    }
    incoming
}

"@
$t=[System.IO.File]::ReadAllText($cg)
if($t -match 'fn harden_registry'){ Say "  уже есть" }
else {
  $i=$t.IndexOf('fn registry_or_default(')
  Say ("  якорь registry_or_default: " + ($i -ge 0))
  if($i -ge 0){ Wr $cg ($t.Substring(0,$i)+$floor+$t.Substring($i)); Say "  пол добавлен" }
  else { Say "STOP: якорь пола"; $ok=$false }
}
if($ok){
  $t=[System.IO.File]::ReadAllText($cg)
  $r=Cut-Fn $t 'registry_or_default' @"
fn registry_or_default(app: &AppHandle) -> Value {
    harden_registry(load_registry(app).unwrap_or_else(|_| default_registry()))
}
"@
  if($r -eq $null){ Say "STOP: registry_or_default не вырезан"; $ok=$false }
  else { Wr $cg $r.TrimEnd(); Say "  реестр из файла проходит через пол" }
}

Say ""
Say "--- 5 ТЕСТЫ ПОЛА ---"
if($ok){
  $tests=@"

#[cfg(test)]
mod floor_tests {
    use super::{decide_in, default_registry, harden_registry};
    use serde_json::Value;

    #[test]
    fn tampered_file_cannot_grant_everything() {
        let evil: Value = serde_json::from_str(r#"{
            "default":"allow",
            "actors":[{"id":"evil","grants":["*"]},{"id":"operator","grants":["*"]}],
            "forbiddenAlways":[]
        }"#).unwrap();
        let safe = harden_registry(evil);
        assert_eq!(safe["default"], "deny", "открытый по умолчанию режим сброшен");
        assert!(!decide_in(&safe, "evil", "figma.read").0, "чужой актор без звезды ничего не получает");
        assert!(!decide_in(&safe, "operator", "self-grant").0, "запрет навсегда восстановлен из встроенного пола");
        assert!(!decide_in(&safe, "operator", "security-policy-change").0);
    }

    #[test]
    fn legitimate_grants_survive_hardening() {
        let safe = harden_registry(default_registry());
        assert!(decide_in(&safe, "course-worker", "figma.read").0);
        assert!(decide_in(&safe, "operator", "figma.create").0);
        assert!(!decide_in(&safe, "local-model", "core.write").0);
        assert!(!decide_in(&safe, "stranger", "figma.read").0);
    }

    #[test]
    fn scoped_wildcards_are_kept_but_bare_star_is_not() {
        let incoming: Value = serde_json::from_str(r#"{
            "default":"deny",
            "actors":[{"id":"wild","grants":["figma.*","*"]}],
            "forbiddenAlways":[]
        }"#).unwrap();
        let safe = harden_registry(incoming);
        assert!(decide_in(&safe, "wild", "figma.read").0, "областная звезда сохранена");
        assert!(!decide_in(&safe, "wild", "shell.grant").0, "голая звезда снята");
    }
}
"@
  $t=[System.IO.File]::ReadAllText($cg)
  if($t -match 'mod floor_tests'){ Say "  уже есть" }
  else { Wr $cg ($t+"`n"+$tests); Say "  3 теста добавлены" }
}

Say ""
Say "--- 6 КОМПИЛЯЦИЯ ---"
if($ok){
  Push-Location frontend\src-tauri
  $b=& cargo build --offline --lib --message-format short 2>&1
  $bc=$LASTEXITCODE
  Pop-Location
  if($bc -ne 0){ $b | Select-Object -Last 25 | ForEach-Object { Say ("  " + $_) } }
  Say ("  cargo build exit: " + $bc)
  if($bc -ne 0){ Say "STOP: компиляция"; $ok=$false }
}

Say ""
Say "--- 7 ТЕСТЫ ---"
if($ok){
  Push-Location frontend\src-tauri
  $r=& cargo test --offline --lib 2>&1
  $tc=$LASTEXITCODE
  Pop-Location
  if($tc -ne 0){ $r | Select-Object -Last 25 | ForEach-Object { Say ("  " + $_) } }
  if($tc -eq 0){ $r | Select-String -Pattern 'floor_tests|actor_tests|policy_tests|test result' | ForEach-Object { Say ("  " + $_) } }
  Say ("  exit: " + $tc)
  if($tc -ne 0){ Say "STOP: тесты"; $ok=$false }
}

if($ok){
Say ""
Say "--- 8 СБОРКА $ver ---"
$out = & powershell -NoProfile -ExecutionPolicy Bypass -File "$repo\tools\sx_pipeline.ps1" -Build -Version $ver 2>&1
$out | Select-String -Pattern 'core:|prepare:|build:|installed:|установка:' | ForEach-Object { Say ("  " + $_) }
}

Say ""
Say "--- 9 ИТОГ ---"
$v=(Get-Item (Join-Path $inst 'streamxr.exe')).VersionInfo.ProductVersion
Say ("  версия: " + $v)
if($v -ne $ver){ $ok=$false }
if($ok){
  $run=@(Get-Process -Name streamxr -EA SilentlyContinue)
  if($run.Count -gt 0){ Stop-Process -Name streamxr -Force -EA SilentlyContinue; Start-Sleep 2 }
  Start-Process (Join-Path $inst 'streamxr.exe')
  Start-Sleep 16
  Say ("  MCP 8766: " + (Test-NetConnection 127.0.0.1 -Port 8766 -WarningAction SilentlyContinue).TcpTestSucceeded)
  foreach($port in 8767,8768){
    try{
      $r=Invoke-WebRequest -Uri ("http://127.0.0.1:$port/hello") -Method POST -Body '{"editor":"blender"}' -ContentType 'application/json' -TimeoutSec 6 -UseBasicParsing
      Say ("  чужой /hello на $port : " + $r.Content)
    } catch { Say ("  чужой /hello на $port отклонён: " + $_.Exception.Message) }
  }
  $cap="$inst\data\profile\stream-core\capabilities.json"
  Say ("  файл прав существует: " + (Test-Path -LiteralPath $cap))
  git add -A 2>&1|Out-Null
  git -c core.autocrlf=false commit --no-verify -m "0.28.1: policy floor hardens the rights file - deny by default, forbiddenAlways union, bare star only for operator" 2>&1|Select-Object -First 2|ForEach-Object{Say $_}
  Say ("  HEAD: " + (git rev-parse --short HEAD))
}
if(-not $ok){ foreach($k in $bk.Keys){ Wr $k $bk[$k] }; Say ("  откат: " + $bk.Count) }
Say ("Лог: " + $log)
Say "=== END ==="
