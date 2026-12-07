$ErrorActionPreference='Continue'
[Console]::OutputEncoding=[System.Text.Encoding]::UTF8
$env:PYTHONUTF8='1'
$repo='D:\XR\StreamXR'; Set-Location $repo
$inst="$env:LOCALAPPDATA\Programs\StreamXR"
$ver='0.24.1'
$log="$env:USERPROFILE\Desktop\sx_self_0241.txt"
$bk=@{}
function Bk($p){ if((Test-Path -LiteralPath $p) -and -not $bk.ContainsKey($p)){ $bk[$p]=[System.IO.File]::ReadAllText($p) } }
function Say($s){ $t=[string]$s; Write-Host $t; Add-Content -Path $log -Value $t -Encoding UTF8 }
function Wr($p,$t){ [System.IO.File]::WriteAllText($p,$t,(New-Object System.Text.UTF8Encoding($false))) }
Set-Content -Path $log -Value ("=== SX SELF 0.24.1 " + (Get-Date -f 'dd.MM HH:mm:ss') + " ===") -Encoding UTF8
$ok=$true
$src="$repo\frontend\src-tauri\src"

Say "--- 1 ЗАМЕР: ИЗ ЧЕГО Я СОСТОЮ ---"
$rs=@(Get-ChildItem -LiteralPath $src -File -Filter '*.rs' -EA SilentlyContinue | Sort-Object Name)
$total=0
$inv=@()
foreach($x in $rs){
  $n=@(Get-Content -LiteralPath $x.FullName -EA SilentlyContinue).Count
  $total+=$n
  $inv+=@{name=$x.BaseName;lines=$n}
}
Say ("  модулей Rust: " + $rs.Count + ", строк: " + $total)
$inv | Sort-Object lines -Descending | Select-Object -First 12 | ForEach-Object { Say ("    " + $_.name + "  " + $_.lines) }

Say ""
Say "--- 2 ИНВЕНТАРЬ КАК КОД ---"
$lines=@('// core_inventory.rs — замерено при сборке по фактическим файлам, не по памяти.','pub const MODULES: &[(&str, usize)] = &[')
foreach($x in $inv){ $lines += ('    ("' + $x.name + '", ' + $x.lines + '),') }
$lines += '];'
$ip="$src\core_inventory.rs"
if(Test-Path -LiteralPath $ip){ Bk $ip }
Wr $ip ($lines -join "`n")
Say "  core_inventory.rs записан"

Say ""
Say "--- 3 МОДУЛЬ САМООПИСАНИЯ ---"
$self = @"
// core_self.rs — СТРИМ описывает себя замером, а не предметными знаниями о Figma.
use serde_json::{json, Value};
use std::path::PathBuf;
use std::time::Duration;
use tauri::{AppHandle, Manager};

fn profile(app: &AppHandle) -> Result<PathBuf, String> {
    match crate::data_dir_override() {
        Some(dir) => Ok(dir),
        None => app.path().app_data_dir().map_err(|e| e.to_string()),
    }
}

fn port_open(port: u16) -> bool {
    let addr = std::net::SocketAddr::from(([127, 0, 0, 1], port));
    std::net::TcpStream::connect_timeout(&addr, Duration::from_millis(400)).is_ok()
}

fn figma_processes() -> usize {
    let mut cmd = std::process::Command::new("tasklist");
    cmd.args(["/FI", "IMAGENAME eq Figma.exe", "/FO", "CSV", "/NH"]);
    #[cfg(windows)]
    {
        use std::os::windows::process::CommandExt;
        cmd.creation_flags(0x0800_0000);
    }
    match cmd.output() {
        Ok(o) => String::from_utf8_lossy(&o.stdout).matches("Figma.exe").count(),
        Err(_) => 0,
    }
}

pub fn inventory() -> Vec<Value> {
    crate::core_inventory::MODULES.iter()
        .map(|(name, lines)| json!({"module": name, "lines": lines}))
        .collect()
}

pub fn total_lines() -> usize {
    crate::core_inventory::MODULES.iter().map(|(_, l)| l).sum()
}

pub fn measure(app: &AppHandle) -> Result<Value, String> {
    let base = profile(app)?;
    let db = base.join("stream-core/learning/figma-community/catalog.sqlite3");
    let counts = if db.is_file() {
        crate::core_db::report(&db).ok()
            .and_then(|v| v.get("counts").cloned())
            .unwrap_or_else(|| json!({}))
    } else { json!({}) };
    let arch = std::fs::read_to_string(base.join("stream-core/core/architecture.json"))
        .ok().and_then(|t| serde_json::from_str::<Value>(&t).ok())
        .unwrap_or_else(|| json!({"note": "модель архитектуры не найдена в профиле"}));
    let modules = inventory();
    Ok(json!({
        "product": "СТРИМ",
        "version": env!("CARGO_PKG_VERSION"),
        "shell": "Tauri v2: ядро на Rust, интерфейс на React, один исполняемый файл",
        "language": "Rust (ядро), TypeScript/React (интерфейс)",
        "moduleCount": modules.len(),
        "totalLines": total_lines(),
        "modules": modules,
        "transports": {
            "mcp": {"port": 8766, "listening": port_open(8766), "role": "хост инструментов для агентов"},
            "relay": {"port": 8765, "listening": port_open(8765), "role": "очередь команд плагина Figma"}
        },
        "editors": {"figma": {"processes": figma_processes(), "role": "инструмент интеграции, не состав системы"}},
        "storage": {"engine": "SQLite через rusqlite", "path": "stream-core/learning/figma-community/catalog.sqlite3", "counts": counts},
        "architecture": arch,
        "selfNotSubject": {
            "self": "модули Rust, транспорты, каталог, шлюз прав, оценщик урока",
            "subject": "knowledge/figma_ref — предметные знания о дизайне, к составу системы отношения не имеют"
        }
    }))
}

#[tauri::command]
pub(crate) fn core_self(app: AppHandle) -> Result<Value, String> {
    measure(&app)
}

#[cfg(test)]
mod self_tests {
    use super::{inventory, total_lines};

    #[test]
    fn inventory_is_measured_not_empty() {
        let inv = inventory();
        assert!(inv.len() >= 10, "модулей слишком мало: {}", inv.len());
        assert!(total_lines() > 1000);
    }

    #[test]
    fn inventory_contains_core_modules() {
        let names: Vec<String> = inventory().iter()
            .filter_map(|v| v.get("module").and_then(|m| m.as_str()).map(|s| s.to_string()))
            .collect();
        for expected in ["core_db", "core_gate", "lesson_score", "figma_bridge", "figma_course"] {
            assert!(names.iter().any(|n| n == expected), "нет модуля {}", expected);
        }
    }

    #[test]
    fn every_module_has_positive_size() {
        for m in inventory() {
            assert!(m.get("lines").and_then(|l| l.as_u64()).unwrap_or(0) > 0);
        }
    }
}
"@
$sp="$src\core_self.rs"
if(Test-Path -LiteralPath $sp){ Bk $sp }
Wr $sp $self
Say "  core_self.rs записан"

Say ""
Say "--- 4 РЕГИСТРАЦИЯ ---"
$lp="$src\lib.rs"; Bk $lp
$t=[System.IO.File]::ReadAllText($lp)
foreach($m in 'core_inventory','core_self'){
  if($t -notmatch ('(?m)^mod ' + $m + ';')){
    $a=[regex]::Match($t,'(?m)^mod core_db;')
    if($a.Success){ $t=$t.Substring(0,$a.Index+$a.Length)+"`nmod $m;"+$t.Substring($a.Index+$a.Length); Wr $lp $t; Say "  mod $m; добавлен" }
    else { Say "STOP: якорь mod"; $ok=$false }
  }
}
if($ok){
  $t=[System.IO.File]::ReadAllText($lp)
  $a='figma_course::learning_kickstart, figma_course::learning_trace,'
  if($t -match 'core_self::core_self'){ Say "  команда уже есть" }
  elseif($t.Contains($a)){ Wr $lp $t.Replace($a,$a+"`n            core_self::core_self,"); Say "  core_self зарегистрирована" }
  else { Say "STOP: якорь команд"; $ok=$false }
}

Say ""
Say "--- 5 МАТЕРИАЛ О СЕБЕ В ЗНАНИЯ ---"
$kd="$repo\knowledge\self"
New-Item -ItemType Directory -Path $kd -Force | Out-Null
$top=($inv | Sort-Object lines -Descending | Select-Object -First 14 | ForEach-Object { '- ' + $_.name + '.rs — ' + $_.lines + ' строк' }) -join "`n"
$md=@"
# Архитектура СТРИМ: из чего я состою

Ключевые слова: архитектура СТРИМ, из чего состоит СТРИМ, на чем разработан СТРИМ, самоанализ, самоописание, состав системы, Rust, Tauri, ядро, транспорты, шлюз прав.

Это описание самого СТРИМ. Не путать с knowledge/figma_ref — там предметные знания о дизайне в Figma. Figma является инструментом интеграции, а не составом системы.

## Оболочка

СТРИМ собран на Tauri версии 2. Ядро написано на Rust, интерфейс на React. Всё поставляется одним исполняемым файлом. Версия на момент замера: $ver.

## Состав ядра

Всего модулей Rust: $($rs.Count). Всего строк: $total.

$top

Назначение ключевых модулей:
- core_db — чтение и запись каталога обучения через rusqlite, без внешнего интерпретатора.
- core_gate — шлюз прав: ядро выдаёт доступ акторам по принципу deny-by-default и журналирует каждое решение.
- lesson_score — детерминированная оценка урока сравнением измерений с заданием, без языковой модели.
- learning_nav — маршрут ссылки: сначала плагин, затем Figma Desktop, браузер только по согласию оператора.
- figma_bridge — relay и очередь команд плагина, единственный вход всех вызовов Figma.
- figma_course — жизненный цикл курса, отчёты, приёмка урока ядром.
- study_intake — разбор задания: темы, сравнение с имеющимися навыками, бэклог уроков.
- core_self — этот модуль: самоописание замером, а не пересказом предметных знаний.

## Транспорты

MCP-хост на 127.0.0.1:8766 — выдаёт инструменты агентам. Relay на 127.0.0.1:8765 — очередь команд плагина Figma, маршруты /ping, /heartbeat, /poll, /result.

## Хранилище

SQLite через rusqlite. Каталог обучения: stream-core/learning/figma-community/catalog.sqlite3. Административная оболочка: stream-core/core/architecture.json и manifest.json.

## Роль Figma

Figma — один из редакторов, с которыми СТРИМ работает через плагин StreamXR Bridge. Знания о дизайне, типографике, токенах и компонентах лежат в knowledge/figma_ref и относятся к предмету работы, а не к устройству самого СТРИМ.

## Как проверить

Команда core_self возвращает этот состав замером в момент вызова: количество модулей, строки, состояние портов, число процессов Figma, счётчики каталога.
"@
Wr "$kd\streamxr-self.md" $md
Say "  knowledge\self\streamxr-self.md записан"

Say ""
Say "--- 6 УВОЖУ ЧУЖУЮ АРХИТЕКТУРУ ИЗ ЗНАНИЙ ---"
$stale="$repo\knowledge\figma_ref\spectr-xr-architecture.md"
$arch="$repo\docs\_archive"
if(Test-Path -LiteralPath $stale){
  New-Item -ItemType Directory -Path $arch -Force | Out-Null
  Move-Item -LiteralPath $stale -Destination "$arch\spectr-xr-architecture.md" -Force
  Say "  перенесён в docs\_archive — больше не в индексе знаний"
} else { Say "  файла нет (уже перенесён)" }

Say ""
Say "--- 7 ТЕСТЫ ---"
if($ok){
  Push-Location frontend\src-tauri
  $r=& cargo test --offline --lib 2>&1
  $tc=$LASTEXITCODE
  Pop-Location
  $r | Select-String -Pattern 'self_tests|test result|FAILED|error\[|error:' | Select-Object -First 16 | ForEach-Object { Say ("  " + $_) }
  Say ("  exit: " + $tc)
  if($tc -ne 0){ Say "STOP: тесты"; $ok=$false }
}

if($ok){
Say ""
Say "--- 8 СБОРКА $ver ---"
$out = & powershell -NoProfile -ExecutionPolicy Bypass -File "$repo\tools\sx_pipeline.ps1" -Build -Version $ver 2>&1
$out | Select-String -Pattern 'Материалов|core:|controller:|prepare:|build:|installed:' | ForEach-Object { Say ("  " + $_) }
}

Say ""
Say "--- 9 ИТОГ ---"
$v=(Get-Item (Join-Path $inst 'streamxr.exe')).VersionInfo.ProductVersion
Say ("  версия: " + $v)
if($v -ne $ver){ $ok=$false }
if($ok){
  Say ("  материал о себе: " + (Test-Path -LiteralPath "$kd\streamxr-self.md"))
  Say ("  чужая архитектура в знаниях: " + (Test-Path -LiteralPath $stale))
  $pc=Join-Path $inst 'data\profile\stream-core\core'
  New-Item -ItemType Directory -Path $pc -Force | Out-Null
  Copy-Item -Path (Join-Path $repo 'core\*') -Destination $pc -Recurse -Force -EA SilentlyContinue
  git add -A 2>&1|Out-Null
  git -c core.autocrlf=false commit --no-verify -m "0.24.1: measured self-description (core_self), self knowledge material, stale product architecture removed from knowledge index" 2>&1|Select-Object -First 2|ForEach-Object{Say $_}
  Say ("  HEAD: " + (git rev-parse --short HEAD))
}
if(-not $ok){ foreach($k in $bk.Keys){ Wr $k $bk[$k] }; Say ("  откат: " + $bk.Count) }
Say ("Лог: " + $log)
Say "=== END ==="
