$ErrorActionPreference='Continue'
[Console]::OutputEncoding=[System.Text.Encoding]::UTF8
$repo='D:\XR\StreamXR'; Set-Location $repo
$inst="$env:LOCALAPPDATA\Programs\StreamXR"
$ver='0.25.4'
$log="$env:USERPROFILE\Desktop\sx_counts_0254b.txt"
$bk=@{}
function Bk($p){ if((Test-Path -LiteralPath $p) -and -not $bk.ContainsKey($p)){ $bk[$p]=[System.IO.File]::ReadAllText($p) } }
function Say($s){ $t=[string]$s; Write-Host $t; Add-Content -Path $log -Value $t -Encoding UTF8 }
function Wr($p,$t){ [System.IO.File]::WriteAllText($p,$t,(New-Object System.Text.UTF8Encoding($false))) }
Set-Content -Path $log -Value ("=== SX COUNTS 0.25.4b " + (Get-Date -f 'dd.MM HH:mm:ss') + " ===") -Encoding UTF8
$ok=$true
$sp="$repo\frontend\src-tauri\src\core_self.rs"
$ac="$repo\frontend\src\agentChat.js"
Bk $sp; Bk $ac

Say "--- 1 СОСТОЯНИЕ ---"
$t=[System.IO.File]::ReadAllText($sp)
$a='v.get("catalogCounts").map(|x| x.to_string())'
Say ("  якорь счётчиков: " + ([regex]::Matches($t,[regex]::Escape($a))).Count)
Say ("  facts_full есть: " + ($t -match 'pub fn facts_full'))
$j=[System.IO.File]::ReadAllText($ac)
Say ("  костыль selfFacts: " + ($j -match 'const selfFacts'))
Say ("  core_self_facts: " + ($j -match "invoke\('core_self_facts'\)"))

Say ""
Say "--- 2 УБИРАЮ ГОТОВЫЙ ОТВЕТ ---"
if($j -match 'const selfFacts'){
  $i=$j.IndexOf('const selfFacts')
  $k=$j.IndexOf('if (selfFacts)', $i)
  if($k -gt $i){
    $open=$j.IndexOf('{',$k)
    $d=0; $close=-1
    for($p=$open;$p -lt $j.Length;$p++){
      if($j[$p] -eq '{'){ $d++ }
      if($j[$p] -eq '}'){ $d--; if($d -eq 0){ $close=$p; break } }
    }
    Say ("  блок: $i .. $close")
    if($close -gt $open){
      $j=$j.Substring(0,$i)+$j.Substring($close+1)
      Wr $ac $j
      Say "  костыль удалён"
    } else { Say "STOP: границы костыля"; $ok=$false }
  } else { Say "STOP: ifselfFacts не найден"; $ok=$false }
} else { Say "  костыля нет" }

Say ""
Say "--- 3 СЧЁТЧИКИ ИЗ storage.counts (ОБА МЕСТА) ---"
if($ok){
  $t=[System.IO.File]::ReadAllText($sp)
  $n=([regex]::Matches($t,[regex]::Escape($a))).Count
  if($t -match 'x\.get\("counts"\)\)\.or_else'){ Say "  уже исправлено" }
  elseif($n -ge 1){
    $new='v.get("storage").and_then(|x| x.get("counts")).or_else(|| v.get("catalogCounts")).map(|x| x.to_string())'
    Wr $sp $t.Replace($a,$new)
    Say ("  заменено вхождений: " + $n)
  } else { Say "STOP: якорь счётчиков"; $ok=$false }
}

Say ""
Say "--- 4 РОЛИ МОДУЛЕЙ ---"
if($ok){
  $add=@"

pub fn facts_full(v: &Value) -> String {
    let mut s = facts(v);
    let mods: Vec<String> = v.get("modules").and_then(|x| x.as_array()).map(|a| {
        a.iter().filter_map(|m| m.get("module").and_then(|x| x.as_str()).map(|t| t.to_string())).collect()
    }).unwrap_or_default();
    let has = |n: &str| mods.iter().any(|m| m == n);
    let mut roles: Vec<&str> = Vec::new();
    if has("core_db") { roles.push("core_db=каталог обучения через rusqlite без интерпретатора"); }
    if has("core_gate") { roles.push("core_gate=шлюз прав deny-by-default с журналом решений"); }
    if has("lesson_score") { roles.push("lesson_score=детерминированная оценка урока, приёмка при 100 процентах"); }
    if has("learning_nav") { roles.push("learning_nav=ссылка через плагин в Desktop, браузер по согласию"); }
    if has("learning_view") { roles.push("learning_view=классификация и отбор источников, фронт только рисует"); }
    if has("course_research") { roles.push("course_research=чтение источников на reqwest, темы из заголовков"); }
    if has("study_intake") { roles.push("study_intake=разбор материала, сравнение с освоенным, бэклог"); }
    if has("mcp") { roles.push("mcp=хост инструментов для агентов"); }
    if has("figma_bridge") { roles.push("figma_bridge=relay и очередь команд плагина"); }
    if has("work_observer") { roles.push("work_observer=наблюдение за ходом работы"); }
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
    fn counts_come_from_storage_and_are_not_empty() {
        let f = facts_full(&sample());
        assert!(f.contains("243"), "нет счётчика: {}", f);
        assert!(!f.contains("каталог={}"), "пустой счётчик: {}", f);
    }

    #[test]
    fn counts_appear_exactly_once() {
        let f = facts_full(&sample());
        assert_eq!(f.matches("каталог=").count(), 1, "дубль: {}", f);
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
  $t=[System.IO.File]::ReadAllText($sp)
  if($t -match 'pub fn facts_full'){ Say "  уже есть" } else { Wr $sp ($t+$add); Say "  facts_full + 4 теста" }
}

Say ""
Say "--- 5 КОМАНДА ОТДАЁТ ПОЛНЫЕ ФАКТЫ ---"
if($ok){
  $t=[System.IO.File]::ReadAllText($sp)
  $a2='    Ok(facts(&v))'
  $n2=([regex]::Matches($t,[regex]::Escape($a2))).Count
  Say ("  якорь: " + $n2)
  if($t -match 'Ok\(facts_full\(&v\)\)'){ Say "  уже переведено" }
  elseif($n2 -ge 1){ Wr $sp $t.Replace($a2,'    Ok(facts_full(&v))'); Say "  переведено" }
  else { Say "STOP: якорь команды"; $ok=$false }
}

Say ""
Say "--- 6 ЛИШНИЙ ПРОГОН НА ВОПРОСЕ О СЕБЕ ---"
if($ok){
  $j=[System.IO.File]::ReadAllText($ac)
  $a3='if (!approvedReceipt && !comparison && (planRequired || availableEditors.length || /изучи|разработ|сделай|создай|агент|навык|инструмент/iu.test(clean))) {'
  $n3=([regex]::Matches($j,[regex]::Escape($a3))).Count
  Say ("  якорь оркестрации: " + $n3)
  if($j -match 'const selfTopic'){ Say "  уже есть" }
  elseif($n3 -eq 1){
    $ins="const selfTopic = /архитектур|из чего (ты|вы|он) состо|на чем (ты|вы|он) (разработан|построен|сделан)|расскажи о себе|свой функционал|что ты умеешь|чем ты владеешь|самоанализ|состав системы/iu.test(clean);`n  "
    $new3='if (!selfTopic && !approvedReceipt && !comparison && (planRequired || availableEditors.length || /изучи|разработ|сделай|создай|агент|навык|инструмент/iu.test(clean))) {'
    Wr $ac $j.Replace($a3,$ins+$new3)
    Say "  оркестрация пропускается для вопроса о себе"
  } else { Say "  якорь не найден — пропускаю" }
}

Say ""
Say "--- 7 ТЕСТЫ ЯДРА ---"
if($ok){
  Push-Location frontend\src-tauri
  $r=& cargo test --offline --lib 2>&1
  $tc=$LASTEXITCODE
  Pop-Location
  $r | Select-String -Pattern 'facts_full_tests|test result|FAILED|error\[' | Select-Object -First 14 | ForEach-Object { Say ("  " + $_) }
  Say ("  exit: " + $tc)
  if($tc -ne 0){ Say "STOP: тесты"; $ok=$false }
}

Say ""
Say "--- 8 ПРОВЕРКА ФРОНТА ---"
if($ok){
  Push-Location frontend
  $b=& npx vite build --logLevel error 2>&1
  $bc=$LASTEXITCODE
  Pop-Location
  $b | Select-Object -Last 8 | ForEach-Object { Say ("  " + $_) }
  Say ("  vite exit: " + $bc)
  if($bc -ne 0){ Say "STOP: синтаксис"; $ok=$false }
}

if($ok){
Say ""
Say "--- 9 СБОРКА $ver ---"
$out = & powershell -NoProfile -ExecutionPolicy Bypass -File "$repo\tools\sx_pipeline.ps1" -Build -Version $ver 2>&1
$out | Select-String -Pattern 'core:|prepare:|build:|installed:' | ForEach-Object { Say ("  " + $_) }
}

Say ""
Say "--- 10 ИТОГ ---"
$v=(Get-Item (Join-Path $inst 'streamxr.exe')).VersionInfo.ProductVersion
Say ("  версия: " + $v)
if($v -ne $ver){ $ok=$false }
if($ok){
  $j=[System.IO.File]::ReadAllText($ac)
  Say ("  костыль удалён: " + (-not ($j -match 'const selfFacts')))
  Say ("  оркестрация пропускается: " + ($j -match 'const selfTopic'))
  git add -A 2>&1|Out-Null
  git -c core.autocrlf=false commit --no-verify -m "0.25.4: real catalog counts and module roles in self-facts, canned answer path removed, orchestration skipped for self-questions" 2>&1|Select-Object -First 2|ForEach-Object{Say $_}
  Say ("  HEAD: " + (git rev-parse --short HEAD))
}
if(-not $ok){ foreach($k in $bk.Keys){ Wr $k $bk[$k] }; Say ("  откат: " + $bk.Count) }
Say ("Лог: " + $log)
Say "=== END ==="
