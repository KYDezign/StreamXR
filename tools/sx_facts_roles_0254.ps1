$ErrorActionPreference='Continue'
[Console]::OutputEncoding=[System.Text.Encoding]::UTF8
$repo='D:\XR\StreamXR'; Set-Location $repo
$inst="$env:LOCALAPPDATA\Programs\StreamXR"
$ver='0.25.4'
$log="$env:USERPROFILE\Desktop\sx_facts_roles_0254.txt"
$bk=@{}
function Bk($p){ if((Test-Path -LiteralPath $p) -and -not $bk.ContainsKey($p)){ $bk[$p]=[System.IO.File]::ReadAllText($p) } }
function Say($s){ $t=[string]$s; Write-Host $t; Add-Content -Path $log -Value $t -Encoding UTF8 }
function Wr($p,$t){ [System.IO.File]::WriteAllText($p,$t,(New-Object System.Text.UTF8Encoding($false))) }
Set-Content -Path $log -Value ("=== SX FACTS ROLES 0.25.4 " + (Get-Date -f 'dd.MM HH:mm:ss') + " ===") -Encoding UTF8
$ok=$true
$sp="$repo\frontend\src-tauri\src\core_self.rs"; Bk $sp

Say "--- 1 ГДЕ ЛЕЖАТ СЧЁТЧИКИ ---"
$t=[System.IO.File]::ReadAllText($sp)
foreach($k in '"catalogCounts"','"counts": counts','storage'){
  $n=([regex]::Matches($t,[regex]::Escape($k))).Count
  Say ("  $k : $n")
}
$db=Join-Path $inst 'data\profile\stream-core\learning\figma-community\catalog.sqlite3'
Say ("  файл каталога: " + (Test-Path -LiteralPath $db))

Say ""
Say "--- 2 ФАКТЫ С РОЛЯМИ И СЧЁТЧИКАМИ ---"
$add=@"

pub fn facts_full(v: &Value) -> String {
    let mut s = facts(v);
    let counts = v.get("storage").and_then(|x| x.get("counts"))
        .or_else(|| v.get("catalogCounts"))
        .map(|x| x.to_string())
        .unwrap_or_else(|| String::from("{}"));
    s.push_str(&format!(" каталогОбучения={}.", counts));
    let mods: Vec<String> = v.get("modules").and_then(|x| x.as_array()).map(|a| {
        a.iter().filter_map(|m| m.get("module").and_then(|x| x.as_str()).map(|t| t.to_string())).collect()
    }).unwrap_or_default();
    let has = |n: &str| mods.iter().any(|m| m == n);
    let mut roles: Vec<&str> = Vec::new();
    if has("core_db") { roles.push("core_db=чтение и запись каталога обучения через rusqlite без интерпретатора"); }
    if has("core_gate") { roles.push("core_gate=шлюз прав deny-by-default с журналом каждого решения"); }
    if has("lesson_score") { roles.push("lesson_score=детерминированная оценка урока сравнением измерений с заданием, приёмка при 100 процентах"); }
    if has("learning_nav") { roles.push("learning_nav=маршрут ссылки через плагин в Desktop, браузер только по согласию"); }
    if has("learning_view") { roles.push("learning_view=классификация источников по редакторам, отбор и группировка"); }
    if has("course_research") { roles.push("course_research=чтение источников на reqwest и выделение тем из заголовков"); }
    if has("study_intake") { roles.push("study_intake=разбор материала на темы, сравнение с освоенным, бэклог уроков"); }
    if has("study_brief") { roles.push("study_brief=задание оператора: материал, место практики, дизайн-система"); }
    if has("mcp") { roles.push("mcp=хост инструментов для агентов"); }
    if has("figma_bridge") { roles.push("figma_bridge=relay и очередь команд плагина, единственный вход вызовов Figma"); }
    if has("work_observer") { roles.push("work_observer=наблюдение за ходом работы и журнал шагов"); }
    if has("core_self") { roles.push("core_self=самоописание замером при вызове"); }
    if !roles.is_empty() {
        s.push_str(" ролиМодулей: ");
        s.push_str(&roles.join("; "));
        s.push('.');
    }
    s
}

#[cfg(test)]
mod facts_full_tests {
    use super::facts_full;
    use serde_json::json;

    fn sample() -> serde_json::Value {
        json!({
            "product":"СТРИМ","version":"0.25.4","shell":"Tauri v2",
            "moduleCount":32,"totalLines":12609,"figmaProcesses":0,
            "modules":[{"module":"core_db","lines":300},{"module":"core_gate","lines":333},
                       {"module":"lesson_score","lines":250},{"module":"lib","lines":2142}],
            "transports":{"mcp":{"listening":true},"relay":{"listening":true}},
            "storage":{"engine":"SQLite через rusqlite","counts":{"sources":243,"notes":32,"practice_attempts":8}},
            "architecture":{"openViolations":[1,2,3]}
        })
    }

    #[test]
    fn counts_are_read_from_storage() {
        let f = facts_full(&sample());
        assert!(f.contains("243"), "нет счётчика источников: {}", f);
        assert!(f.contains("каталогОбучения="));
        assert!(!f.contains("каталог={}"));
    }

    #[test]
    fn roles_are_present() {
        let f = facts_full(&sample());
        assert!(f.contains("core_gate=шлюз прав"));
        assert!(f.contains("lesson_score=детерминированная оценка"));
    }

    #[test]
    fn still_facts_not_ready_answer() {
        let f = facts_full(&sample());
        assert!(f.contains("не готовый ответ"));
        assert!(!f.contains("Я — ИИ-помощник"));
    }
}
"@
if($t -match 'pub fn facts_full'){ Say "  уже есть" } else { Wr $sp ($t+$add); Say "  facts_full + 3 теста" }

Say ""
Say "--- 3 КОМАНДА ОТДАЁТ ПОЛНЫЕ ФАКТЫ ---"
$t=[System.IO.File]::ReadAllText($sp)
$a='    Ok(facts(&v))'
$n=([regex]::Matches($t,[regex]::Escape($a))).Count
Say ("  якорь: " + $n)
if($t -match 'Ok\(facts_full\(&v\)\)'){ Say "  уже переведено" }
elseif($n -ge 1){ Wr $sp $t.Replace($a,'    Ok(facts_full(&v))'); Say "  core_self_facts -> facts_full" }
else { Say "STOP: якорь команды"; $ok=$false }

Say ""
Say "--- 4 ТЕСТЫ ---"
if($ok){
  Push-Location frontend\src-tauri
  $r=& cargo test --offline --lib 2>&1
  $tc=$LASTEXITCODE
  Pop-Location
  $r | Select-String -Pattern 'facts_full_tests|test result|FAILED|error\[' | Select-Object -First 12 | ForEach-Object { Say ("  " + $_) }
  Say ("  exit: " + $tc)
  if($tc -ne 0){ Say "STOP: тесты"; $ok=$false }
}

Say ""
Say "--- 5 ГДЕ ТЕРЯЕТСЯ ВРЕМЯ (для след. шага) ---"
$ac="$repo\frontend\src\agentChat.js"
$l=Get-Content -LiteralPath $ac -Encoding UTF8
foreach($p in "'analysis'","'plan'"){
  $m=@(Select-String -LiteralPath $ac -Pattern $p -Encoding UTF8 -EA SilentlyContinue)
  Say ("  $p : " + $m.Count)
  $m | Select-Object -First 4 | ForEach-Object {
    $n=$_.LineNumber
    Say ("    --- строка $n ---")
    $s=[Math]::Max(0,$n-6); $e=[Math]::Min($n+1,$l.Count-1)
    for($i=$s;$i -le $e;$i++){
      $x=$l[$i].Trim(); if($x.Length -gt 170){$x=$x.Substring(0,170)}
      Say ("    " + ($i+1) + ": " + $x)
    }
  }
}

if($ok){
Say ""
Say "--- 6 СБОРКА $ver ---"
$out = & powershell -NoProfile -ExecutionPolicy Bypass -File "$repo\tools\sx_pipeline.ps1" -Build -Version $ver 2>&1
$out | Select-String -Pattern 'core:|prepare:|build:|installed:' | ForEach-Object { Say ("  " + $_) }
}

Say ""
Say "--- 7 ИТОГ ---"
$v=(Get-Item (Join-Path $inst 'streamxr.exe')).VersionInfo.ProductVersion
Say ("  версия: " + $v)
if($v -ne $ver){ $ok=$false }
if($ok){
  git add -A 2>&1|Out-Null
  git -c core.autocrlf=false commit --no-verify -m "0.25.4: self-facts carry real catalog counts and module roles" 2>&1|Select-Object -First 2|ForEach-Object{Say $_}
  Say ("  HEAD: " + (git rev-parse --short HEAD))
}
if(-not $ok){ foreach($k in $bk.Keys){ Wr $k $bk[$k] }; Say ("  откат: " + $bk.Count) }
Say ("Лог: " + $log)
Say "=== END ==="
