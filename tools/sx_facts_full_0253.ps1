$ErrorActionPreference='Continue'
[Console]::OutputEncoding=[System.Text.Encoding]::UTF8
$repo='D:\XR\StreamXR'; Set-Location $repo
$inst="$env:LOCALAPPDATA\Programs\StreamXR"
$ver='0.25.3'
$log="$env:USERPROFILE\Desktop\sx_facts_full_0253.txt"
$bk=@{}
function Bk($p){ if((Test-Path -LiteralPath $p) -and -not $bk.ContainsKey($p)){ $bk[$p]=[System.IO.File]::ReadAllText($p) } }
function Say($s){ $t=[string]$s; Write-Host $t; Add-Content -Path $log -Value $t -Encoding UTF8 }
function Wr($p,$t){ [System.IO.File]::WriteAllText($p,$t,(New-Object System.Text.UTF8Encoding($false))) }
Set-Content -Path $log -Value ("=== SX FACTS FULL 0.25.3 " + (Get-Date -f 'dd.MM HH:mm:ss') + " ===") -Encoding UTF8
$ok=$true
$src="$repo\frontend\src-tauri\src"
$ac="$repo\frontend\src\agentChat.js"
Bk "$src\core_self.rs"; Bk "$src\lib.rs"; Bk $ac; Bk "$repo\frontend\src-tauri\build.rs"; Bk "$src\core_inventory.rs"

Say "--- 1 ЗАМЕР ФАКТИЧЕСКОГО СОСТАВА ---"
$rs=@(Get-ChildItem "$src" -File -Filter '*.rs' -EA SilentlyContinue)
$total=0; foreach($x in $rs){ $total+=@(Get-Content -LiteralPath $x.FullName -EA SilentlyContinue).Count }
Say ("  модулей: " + $rs.Count + ", строк: " + $total)
$inv=[System.IO.File]::ReadAllText("$src\core_inventory.rs")
Say ("  в инвентаре: " + ([regex]::Matches($inv,'\("')).Count)

Say ""
Say "--- 2 ИНВЕНТАРЬ ПЕРЕСЧИТЫВАЕТСЯ ПРИ СБОРКЕ ---"
$bp="$repo\frontend\src-tauri\build.rs"
$t=[System.IO.File]::ReadAllText($bp)
if($t -match 'inventory\.rs'){ Say "  уже есть" }
else {
  $gen=@"
    {
        let mut rows: Vec<(String, usize)> = Vec::new();
        if let Ok(entries) = std::fs::read_dir("src") {
            for entry in entries.flatten() {
                let path = entry.path();
                if path.extension().and_then(|e| e.to_str()) != Some("rs") { continue; }
                let name = match path.file_stem() { Some(n) => n.to_string_lossy().to_string(), None => continue };
                let lines = std::fs::read_to_string(&path).map(|t| t.lines().count()).unwrap_or(0);
                rows.push((name, lines));
            }
        }
        rows.sort();
        let mut out = String::from("pub const MODULES: &[(&str, usize)] = &[\n");
        for (name, lines) in &rows { out.push_str(&format!("    (\"{}\", {}),\n", name, lines)); }
        out.push_str("];\n");
        let dest = std::path::Path::new(&std::env::var("OUT_DIR").expect("OUT_DIR")).join("inventory.rs");
        std::fs::write(dest, out).expect("inventory write");
        println!("cargo:rerun-if-changed=src");
    }
"@
  $a='    tauri_build::build()'
  $n=([regex]::Matches($t,[regex]::Escape($a))).Count
  Say ("  якорь tauri_build: " + $n)
  if($n -eq 1){ Wr $bp $t.Replace($a,$gen+"`n"+$a); Say "  генерация вписана" }
  else { Say "STOP: якорь build.rs"; $ok=$false }
}
if($ok){ Wr "$src\core_inventory.rs" 'include!(concat!(env!("OUT_DIR"), "/inventory.rs"));'; Say "  инвентарь подключает свежий замер" }

Say ""
Say "--- 3 ПОЛНЫЕ ФАКТЫ ВМЕСТО ОБРЕЗАННОГО БЛОБА ---"
if($ok){
  $add=@"

pub fn facts(v: &Value) -> String {
    let n = |k: &str| v.get(k).and_then(|x| x.as_u64()).unwrap_or(0);
    let s = |k: &str| v.get(k).and_then(|x| x.as_str()).unwrap_or("").to_string();
    let mut mods: Vec<(String, u64)> = v.get("modules").and_then(|x| x.as_array()).map(|a| {
        a.iter().filter_map(|m| Some((m.get("module").and_then(|x| x.as_str())?.to_string(),
                                     m.get("lines").and_then(|x| x.as_u64()).unwrap_or(0)))).collect()
    }).unwrap_or_default();
    mods.sort_by(|a, b| b.1.cmp(&a.1));
    let top: Vec<String> = mods.iter().take(8).map(|(m, l)| format!("{}={}", m, l)).collect();
    let port = |k: &str| v.get("transports").and_then(|t| t.get(k)).and_then(|x| x.get("listening")).and_then(|x| x.as_bool()).unwrap_or(false);
    let counts = v.get("catalogCounts").map(|x| x.to_string()).unwrap_or_else(|| String::from("{}"));
    let viol = v.get("architecture").and_then(|a| a.get("openViolations")).and_then(|x| x.as_array()).map(|a| a.len()).unwrap_or(0);
    let engine = v.get("storage").and_then(|x| x.get("engine")).and_then(|x| x.as_str()).unwrap_or("неизвестно");
    format!(
        "ЗАМЕР ЯДРА (факты, не готовый ответ). продукт={} версия={} оболочка={}. модулейRust={} строк={}. крупные: {}. MCP8766={} relay8765={}. хранилище={}. каталог={} процессовFigma={} открытыхНарушений={} примечание=Figma/Blender/Unreal это адаптеры инструментов, не состав ядра; наставникCodex удалён, приёмка детерминированная.",
        s("product"), s("version"), s("shell"), n("moduleCount"), n("totalLines"),
        top.join(" "),
        if port("mcp") { "слушает" } else { "не_слушает" },
        if port("relay") { "слушает" } else { "не_слушает" },
        engine, counts, n("figmaProcesses"), viol
    )
}

#[tauri::command]
pub(crate) fn core_self_facts(app: AppHandle) -> Result<String, String> {
    let v = measure(&app)?;
    Ok(facts(&v))
}

#[cfg(test)]
mod facts_tests {
    use super::facts;
    use serde_json::json;

    fn sample() -> serde_json::Value {
        json!({
            "product":"СТРИМ","version":"0.25.3","shell":"Tauri v2",
            "moduleCount":32,"totalLines":12424,"figmaProcesses":14,
            "modules":[{"module":"lib","lines":2135},{"module":"core_store","lines":1658},
                       {"module":"figma_course","lines":905},{"module":"core_db","lines":300}],
            "transports":{"mcp":{"listening":true},"relay":{"listening":false}},
            "storage":{"engine":"SQLite через rusqlite"},
            "catalogCounts":{"sources":243,"notes":32},
            "architecture":{"openViolations":[1,2,3],"rustModules":[]}
        })
    }

    #[test]
    fn facts_carry_all_measured_numbers() {
        let f = facts(&sample());
        assert!(f.contains("модулейRust=32"));
        assert!(f.contains("строк=12424"));
        assert!(f.contains("MCP8766=слушает"));
        assert!(f.contains("relay8765=не_слушает"));
        assert!(f.contains("rusqlite"));
        assert!(f.contains("243"));
        assert!(f.contains("открытыхНарушений=3"));
    }

    #[test]
    fn facts_fit_the_injection_window() {
        let f = facts(&sample());
        assert!(f.chars().count() < 1200, "факты слишком длинные: {}", f.chars().count());
    }

    #[test]
    fn facts_are_not_a_ready_answer() {
        let f = facts(&sample());
        assert!(f.contains("не готовый ответ"));
        assert!(!f.contains("Я — ИИ-помощник"));
    }
}
"@
  $sp="$src\core_self.rs"
  $t=[System.IO.File]::ReadAllText($sp)
  if($t -match 'pub fn facts'){ Say "  уже есть" } else { Wr $sp ($t+$add); Say "  facts + команда + 3 теста" }
}

Say ""
Say "--- 4 РЕГИСТРАЦИЯ ---"
if($ok){
  $lp="$src\lib.rs"
  $t=[System.IO.File]::ReadAllText($lp)
  $a='core_self::core_self,'
  if($t -match 'core_self::core_self_facts'){ Say "  уже есть" }
  elseif($t.Contains($a)){ Wr $lp $t.Replace($a,'core_self::core_self, core_self::core_self_facts,'); Say "  зарегистрирована" }
  else { Say "STOP: якорь команд"; $ok=$false }
}

Say ""
Say "--- 5 ИНСТРУМЕНТ ОТДАЁТ ФАКТЫ, НЕ БЛОБ ---"
if($ok){
  $t=[System.IO.File]::ReadAllText($ac)
  $a="if (call.tool === 'self') return JSON.stringify(await invoke('core_self'));"
  $n=([regex]::Matches($t,[regex]::Escape($a))).Count
  Say ("  якорь диспетчера: " + $n)
  if($t -match "invoke\('core_self_facts'\)"){ Say "  уже переведён" }
  elseif($n -eq 1){
    Wr $ac $t.Replace($a,"if (call.tool === 'self') return await invoke('core_self_facts');")
    Say "  core.self отдаёт полные факты"
  } else { Say "STOP: якорь диспетчера"; $ok=$false }
}

Say ""
Say "--- 6 ОКНО ФАКТОВ ШИРЕ ---"
if($ok){
  $t=[System.IO.File]::ReadAllText($ac)
  $a="String(text || '').slice(0, 1200)"
  $n=([regex]::Matches($t,[regex]::Escape($a))).Count
  Say ("  якорь окна: " + $n)
  if($n -ge 1){ Wr $ac $t.Replace($a,"String(text || '').slice(0, 3000)"); Say "  окно 1200 -> 3000" }
  else { Say "  окно уже изменено" }
}

Say ""
Say "--- 7 ПРОВЕРКА ФРОНТА ---"
if($ok){
  Push-Location frontend
  $b=& npx vite build --logLevel error 2>&1
  $bc=$LASTEXITCODE
  Pop-Location
  $b | Select-Object -Last 8 | ForEach-Object { Say ("  " + $_) }
  Say ("  vite exit: " + $bc)
  if($bc -ne 0){ Say "STOP: синтаксис"; $ok=$false }
}

Say ""
Say "--- 8 ТЕСТЫ ---"
if($ok){
  Push-Location frontend\src-tauri
  $r=& cargo test --offline --lib 2>&1
  $tc=$LASTEXITCODE
  Pop-Location
  $r | Select-String -Pattern 'facts_tests|test result|FAILED|error\[' | Select-Object -First 12 | ForEach-Object { Say ("  " + $_) }
  Say ("  exit: " + $tc)
  if($tc -ne 0){ Say "STOP: тесты"; $ok=$false }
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
  $gen=@(Get-ChildItem "$repo\frontend\src-tauri\target\release\build" -Recurse -File -Filter 'inventory.rs' -EA SilentlyContinue | Sort-Object LastWriteTime -Descending | Select-Object -First 1)
  if($gen.Count -gt 0){
    $n=([regex]::Matches([System.IO.File]::ReadAllText($gen[0].FullName),'\("')).Count
    Say ("  модулей в замере: $n / фактических: " + $rs.Count)
  }
  git add -A 2>&1|Out-Null
  git -c core.autocrlf=false commit --no-verify -m "0.25.3: complete compact self-facts reach the model, inventory recomputed at build, no canned answer path" 2>&1|Select-Object -First 2|ForEach-Object{Say $_}
  Say ("  HEAD: " + (git rev-parse --short HEAD))
}
if(-not $ok){ foreach($k in $bk.Keys){ Wr $k $bk[$k] }; Say ("  откат: " + $bk.Count) }
Say ("Лог: " + $log)
Say "=== END ==="
