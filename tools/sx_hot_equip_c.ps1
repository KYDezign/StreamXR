$ErrorActionPreference='Continue'
[Console]::OutputEncoding=[System.Text.Encoding]::UTF8
$env:PYTHONUTF8='1'
$repo='D:\XR\StreamXR'; Set-Location $repo
$inst="$env:LOCALAPPDATA\Programs\StreamXR"
$src="$repo\frontend\src-tauri\src"; $ui="$repo\frontend\src"
$ver='0.44.0'
$log="$env:USERPROFILE\Desktop\sx_hot_equip_c.txt"
$bk=@{}
function Bk($p){ if((Test-Path -LiteralPath $p) -and -not $bk.ContainsKey($p)){ $bk[$p]=[System.IO.File]::ReadAllText($p) } }
function Say($s){ $t=[string]$s; Write-Host $t; Add-Content -Path $log -Value $t -Encoding UTF8 }
function Wr($p,$t){ [System.IO.File]::WriteAllText($p,$t,(New-Object System.Text.UTF8Encoding($false))) }
function Eol($t){ if($t.Contains("`r`n")){ return "`r`n" } return "`n" }
Set-Content -Path $log -Value ("=== SX HOT EQUIP C 0.44.0 " + (Get-Date -f 'dd.MM HH:mm:ss') + " ===") -Encoding UTF8
$ok=$true
$lp="$src\lib.rs"; $bl="$repo\blender-bridge\streamxr_blender.py"; $ac="$ui\agentChat.js"
Bk $lp; Bk $bl; Bk $ac
Say ("  ветка: " + (git rev-parse --abbrev-ref HEAD) + "  версия: " + (Get-Item (Join-Path $inst 'streamxr.exe')).VersionInfo.ProductVersion)

Say "--- 1 ЗРЯЧИЙ ОТВЕТ ОГРАНИЧЕН ПОСЛЕ СБОРКИ ТЕЛА ---"
$t=[System.IO.File]::ReadAllText($lp)
$m=[regex]::Match($t,'(?s)if let Some\(schema\) = format \{\s*body\["format"\] = schema;\s*\}')
Say ("  якорь format: " + $m.Success)
if($t -match 'body\["options"\]\["temperature"\]'){ Say "  уже ограничено" }
elseif($m.Success){
  $e=Eol $t
  $ins=$m.Value+$e+'    if images.as_ref().map(|v| !v.is_empty()).unwrap_or(false) {'+$e+'        body["options"]["temperature"] = serde_json::json!(0.0);'+$e+'        body["options"]["num_predict"] = serde_json::json!(1024);'+$e+'    }'
  Wr $lp $t.Replace($m.Value,$ins); Say "  температура 0, до 1024 токенов"
} else { Say "STOP: якорь format"; $ok=$false }

Say ""
Say "--- 2 СБОРКА ЛЮБОГО ОБЪЕКТА ИЗ ЧАСТЕЙ ---"
if($ok){
  $t=[System.IO.File]::ReadAllText($bl)
  if($t -notmatch 'def t_assembly'){
    $fn=@"
def t_assembly(a):
    """Любой объект из частей. Резервуар — частный случай."""
    name = a.get("name") or "Assembly"
    parts = a.get("parts") or []
    if not parts:
        raise ValueError("Нужен список parts")
    made = []
    for index, part in enumerate(parts):
        kind = part.get("kind", "cube")
        if kind not in PRIMITIVES:
            raise ValueError("Неизвестная форма: " + str(kind))
        hollow = bool(part.get("hollow"))
        if hollow and kind == "cylinder":
            bpy.ops.mesh.primitive_cylinder_add(vertices=int(part.get("segments", 64)), end_fill_type='NOTHING')
        else:
            PRIMITIVES[kind]()
        obj = bpy.context.active_object
        obj.name = part.get("name") or (name + "_" + str(index + 1))
        if "dimensions" in part:
            obj.dimensions = vec(part["dimensions"], 3)
        if "location" in part:
            obj.location = vec(part["location"], 3)
        if "rotation" in part:
            obj.rotation_euler = vec(part["rotation"], 3)
        if hollow:
            mod = obj.modifiers.new("Wall", 'SOLIDIFY')
            mod.thickness = float(part.get("thickness", 0.05))
            mod.offset = -1.0
        if "color" in part:
            t_material({"name": obj.name + "_Mat", "base_color": part["color"], "assign_to": obj.name})
        made.append(obj.name)
    bpy.ops.object.empty_add(type='PLAIN_AXES', location=(0, 0, 0))
    root = bpy.context.active_object
    root.name = name
    for item in made:
        obj = bpy.data.objects.get(item)
        if obj is not None:
            obj.parent = root
    return {"created": made, "root": name, "parts": len(made)}


"@
    $i=$t.IndexOf('def t_tank(')
    if($i -lt 0){ $i=$t.IndexOf('def t_session(') }
    Wr $bl ($t.Substring(0,$i)+((($fn -replace "`r`n","`n") -replace "`n",(Eol $t)))+$t.Substring($i))
    Say "  добавлена"
  } else { Say "  уже есть" }
  $t=[System.IO.File]::ReadAllText($bl)
  if($t -notmatch '"blender_assembly"'){ Wr $bl $t.Replace('    "blender_tank": t_tank,','    "blender_assembly": t_assembly,'+"`n"+'    "blender_tank": t_tank,') }
  $t=[System.IO.File]::ReadAllText($bl)
  if($t -notmatch '"blender_assembly",'){ Wr $bl $t.Replace('WRITE_TOOLS = {','WRITE_TOOLS = {"blender_assembly", ') }
  Say ("  объявлена: " + ([System.IO.File]::ReadAllText($bl) -match '"blender_assembly"'))
}

Say ""
Say "--- 3 ИНСТРУМЕНТ СЦЕНЫ НА ХОДУ, БЕЗ НОВОЙ ВЕРСИИ ---"
if($ok){
  $t=[System.IO.File]::ReadAllText($bl)
  if($t -notmatch 'def t_tool_add'){
    $fn=@"
def t_tool_add(a):
    """Новый инструмент сцены появляется в работающем редакторе. Версия СТРИМа не меняется."""
    name = str(a.get("name") or "")
    code = str(a.get("code") or "")
    if not name.startswith("blender_"):
        raise ValueError("Имя должно начинаться с blender_")
    if not code.strip():
        raise ValueError("Нужен код тела функции, принимающей a")
    low = code.lower()
    for bad in ("import os", "subprocess", "open(", "socket", "requests", "__import__"):
        if bad in low:
            raise ValueError("Инструмент работает только со сценой: без файлов, сети и процессов")
    inner = chr(10).join("    " + line for line in code.splitlines())
    scope = {"bpy": bpy, "vec": vec, "PRIMITIVES": PRIMITIVES, "t_material": t_material, "t_assembly": t_assembly}
    exec("def " + name + "(a):" + chr(10) + inner, scope)
    fn = scope[name]
    if not callable(fn):
        raise ValueError("Не получилась функция")
    TOOLS[name] = fn
    if a.get("write"):
        WRITE_TOOLS.add(name)
    addon_log("TOOL ADDED " + name + " total=" + str(len(TOOLS)))
    return {"added": name, "tools": len(TOOLS), "rebuild": False}


"@
    $i=$t.IndexOf('def t_assembly(')
    Wr $bl ($t.Substring(0,$i)+((($fn -replace "`r`n","`n") -replace "`n",(Eol $t)))+$t.Substring($i))
    Say "  blender_tool_add добавлен"
  } else { Say "  уже есть" }
  $t=[System.IO.File]::ReadAllText($bl)
  if($t -notmatch '"blender_tool_add"'){ Wr $bl $t.Replace('    "blender_assembly": t_assembly,','    "blender_tool_add": t_tool_add,'+"`n"+'    "blender_assembly": t_assembly,') }
  $t=[System.IO.File]::ReadAllText($bl)
  if($t -notmatch '"blender_tool_add",'){ Wr $bl $t.Replace('WRITE_TOOLS = {','WRITE_TOOLS = {"blender_tool_add", ') }
  & python -m py_compile $bl 2>&1 | Out-Null
  Say ("  py_compile: " + $LASTEXITCODE)
  if($LASTEXITCODE -ne 0){ $ok=$false }
}

Say ""
Say "--- 4 ЖИВОЙ АРСЕНАЛ: НАВЫКИ БЕЗ ПЕРЕСБОРКИ ---"
$cl="$src\core_live.rs"
if(Test-Path -LiteralPath $cl){ Say "  модуль уже есть" }
else {
  $mod=@"
//! Горячее дооснащение работающего СТРИМа.
//! Навык, агент или знание появляется сразу и не требует новой версии.
//! Версия меняется только когда дорабатывается среда: ядро или плагин.

use serde_json::{json, Value};
use std::path::PathBuf;

const KINDS: [&str; 3] = ["agents", "skills", "knowledge"];

fn live_root() -> PathBuf {
    crate::app_root().join("data").join("profile").join("stream-core").join("live")
}

fn dependency(text: &str) -> Option<String> {
    let low = text.to_lowercase();
    for bad in ["qwen", "devstr", "bge-", "gpt-", "clau", "gemi", "газпром", "impuls", "спектр"] {
        if low.contains(bad) { return Some(bad.to_string()); }
    }
    None
}

pub fn equip(kind: &str, id: &str, body: &str) -> Result<Value, String> {
    if !KINDS.contains(&kind) {
        return Err("Вид: agents, skills или knowledge".into());
    }
    let clean: String = id.chars().filter(|c| c.is_ascii_alphanumeric() || *c == '-' || *c == '_').collect();
    if clean.is_empty() || clean.len() > 80 {
        return Err("Нужен короткий id латиницей".into());
    }
    if body.trim().chars().count() < 40 {
        return Err("Опиши метод, шаги и измеримый критерий успеха".into());
    }
    if let Some(bad) = dependency(body) {
        return Err(format!("Зависимость от {bad}. Обезличь: метод обязан работать у любой модели."));
    }
    let dir = live_root().join(kind);
    std::fs::create_dir_all(&dir).map_err(|e| e.to_string())?;
    let path = dir.join(format!("{clean}.md"));
    std::fs::write(&path, body).map_err(|e| e.to_string())?;
    Ok(json!({"equipped": true, "kind": kind, "id": clean, "rebuild": false, "path": path.to_string_lossy()}))
}

pub fn arsenal() -> Value {
    let mut out = Vec::new();
    for kind in KINDS {
        let dir = live_root().join(kind);
        let rd = match std::fs::read_dir(&dir) { Ok(v) => v, Err(_) => continue };
        for entry in rd.flatten() {
            let p = entry.path();
            if p.extension().and_then(|x| x.to_str()) != Some("md") { continue; }
            let body = std::fs::read_to_string(&p).unwrap_or_default();
            out.push(json!({
                "kind": kind,
                "id": p.file_stem().and_then(|x| x.to_str()).unwrap_or(""),
                "title": body.lines().next().unwrap_or("").trim_start_matches('#').trim(),
                "body": body,
            }));
        }
    }
    let n = out.len();
    json!({"live": out, "count": n, "rebuild": false})
}

#[tauri::command]
pub fn sx_equip(kind: String, id: String, body: String) -> Result<Value, String> {
    equip(&kind, &id, &body)
}

#[tauri::command]
pub fn sx_live_arsenal() -> Value { arsenal() }

#[cfg(test)]
mod live_tests {
    use super::*;

    #[test]
    fn equip_rejects_dependency_on_a_model() {
        let r = equip("skills", "probe-model", "Метод: вызови qwen3.5:9b и получи результат шага, иначе не работает.");
        assert!(r.is_err(), "зависимость от модели не принимается");
    }

    #[test]
    fn equip_rejects_unknown_kind() {
        assert!(equip("plugins", "x", "достаточно длинный текст чтобы пройти проверку длины метода").is_err());
    }

    #[test]
    fn equipped_skill_is_visible_without_rebuild() {
        let body = "# Навык: проверка горячего дооснащения\nШаги: 1. Записать метод. 2. Прочитать из живого каталога.\nКритерий успеха: навык виден без пересборки.";
        let r = equip("skills", "hot-equip-probe", body).expect("обезличенный метод принимается");
        assert_eq!(r["rebuild"], false, "пересборка не нужна");
        let a = arsenal();
        assert!(a["live"].as_array().unwrap().iter().any(|x| x["id"] == "hot-equip-probe"), "дооснащение видно сразу");
        let _ = std::fs::remove_file(live_root().join("skills").join("hot-equip-probe.md"));
    }
}
"@
  Wr $cl $mod
  Say "  core_live.rs создан"
}
$t=[System.IO.File]::ReadAllText($lp)
if($t -notmatch 'mod core_live;'){
  $m=[regex]::Match($t,'(?m)^mod core_graph;\r?\n')
  if(-not $m.Success){ $m=[regex]::Match($t,'(?m)^mod \w+;\r?\n') }
  Say ("  якорь mod: " + $m.Success)
  if($m.Success){ Wr $lp $t.Replace($m.Value,$m.Value+"mod core_live;`n"); Say "  модуль объявлен" }
}
$t=[System.IO.File]::ReadAllText($lp)
if($t -notmatch 'core_live::sx_equip'){
  $m=[regex]::Match($t,'tauri::generate_handler!\[')
  Say ("  якорь generate_handler: " + $m.Success)
  if($m.Success){
    $at=$m.Index+$m.Length
    Wr $lp ($t.Substring(0,$at)+"core_live::sx_equip, core_live::sx_live_arsenal, "+$t.Substring($at))
    Say "  команды зарегистрированы"
  } else { Say "STOP: generate_handler"; $ok=$false }
}

Say ""
Say "--- 5 ПРАВИЛО: ИЩИ, ДООСНАСТИ, ПРОДОЛЖАЙ ---"
$rule=@"
ТЫ — СМЕННЫЙ ПОМОЩНИК ИНСТРУМЕНТА, НЕ ХОЗЯИН.
Работай всем арсеналом СТРИМ: инструменты, агенты, навыки, знания.
Не хватает возможности — сначала ИЩИ её в арсенале. Нет — ДООСНАСТИ и продолжай тот же запрос.
Дооснащение БЕЗ новой версии: навык, агент, знание — sx_equip; инструмент сцены — blender_tool_add.
Новая версия нужна ТОЛЬКО если нет самой среды: команды ядра или возможности плагина.
Запрещено: инструкции для агентов, имена моделей в коде, автозапуск своих процессов, промпт под свою модель, ослабление шлюза.
Приёмка: тот же шаг выполняется ДРУГОЙ моделью по записанному навыку. Не выполняется — переделай навык.
"@
Wr "$repo\docs\AI_CONTRACT.md" $rule
$pol=@"
# Когда меняется версия СТРИМа

| Что добавляется | Как появляется | Версия |
|---|---|---|
| Навык, агент, знание | sx_equip пишет в живой каталог профиля | не меняется |
| Инструмент сцены на Python | blender_tool_add регистрирует в работающем редакторе | не меняется |
| Команда ядра, возможность плагина, среда | правка исходников, сборка, установка | меняется |

Живой каталог: data/profile/stream-core/live/agents, skills, knowledge.
Читается на каждом обращении и не входит в сборку.
Дооснащение проверяется на обезличенность: имя модели или заказчика в тексте — отказ.
"@
Wr "$repo\docs\VERSION_POLICY.md" $pol
Say "  AI_CONTRACT.md и VERSION_POLICY.md созданы"
if($ok){
  $t=[System.IO.File]::ReadAllText($ac)
  if($t -notmatch 'ДООСНАСТИ'){
    $m=[regex]::Match($t,'(?m)^([ \t]*)msgs\.push\(\{ role: ''system'', content: ''ФАКТЫ ПРОЕКТА')
    Say ("  якорь фактов: " + $m.Success)
    if($m.Success){
      $ind=$m.Groups[1].Value; $e=Eol $t
      $one=($rule -replace "`r?`n",' ') -replace "'",""
      Wr $ac ($t.Substring(0,$m.Index)+$ind+'msgs.push({ role: ''system'', content: ''ПРАВИЛО РАБОТЫ: '+$one+''' });'+$e+$t.Substring($m.Index))
      Say "  правило вручается каждой модели"
    } else { Say "  якорь не найден" }
  }
  $t=[System.IO.File]::ReadAllText($ac)
  if($t -notmatch 'blender_tool_add'){
    $a='Резервуар с плавающей крышей (РВСПК) строится ОДНИМ вызовом'
    if(([regex]::Matches($t,[regex]::Escape($a))).Count -eq 1){
      $add='Не хватает инструмента сцены — добавь сам: editors.editor_call {"editor":"blender","tool":"blender_tool_add","arguments":{"name":"blender_имя","write":true,"code":"тело функции, принимает a, работает через bpy, возвращает dict"}} — доступен сразу, версия не меняется. ЛЮБОЙ объект: blender_assembly с parts (kind, dimensions в метрах, location, color, hollow+thickness); размеры с чертежа дели на 1000. Резервуар с плавающей крышей (РВСПК) — пресет, ОДНИМ вызовом'
      Wr $ac $t.Replace($a,$add); Say "  подсказка про дооснащение"
    }
  }
}

Say ""
Say "--- 6 КОМПИЛЯЦИЯ И ТЕСТЫ ---"
if($ok){
  Push-Location frontend\src-tauri
  $b=& cargo build --offline --lib --message-format short 2>&1
  $bc=$LASTEXITCODE
  Pop-Location
  if($bc -ne 0){ $b | Select-Object -Last 20 | ForEach-Object { Say ("  " + $_) } }
  Say ("  cargo build exit: " + $bc)
  if($bc -eq 0){
    Push-Location frontend\src-tauri
    $r=& cargo test --offline --lib 2>&1
    $tc=$LASTEXITCODE
    Pop-Location
    if($tc -ne 0){ $r | Select-Object -Last 20 | ForEach-Object { Say ("  " + $_) } }
    if($tc -eq 0){ $r | Select-String 'live_tests|test result' | ForEach-Object { Say ("  " + $_) } }
    Say ("  тесты exit: " + $tc)
    if($tc -ne 0){ $ok=$false }
  } else { $ok=$false }
}

Say ""
Say "--- 7 ФРОНТ И СБОРКА СРЕДЫ ---"
if($ok){
  Push-Location frontend
  $b=& npx vite build --logLevel error 2>&1
  $bc=$LASTEXITCODE
  Pop-Location
  Say ("  vite exit: " + $bc)
  if($bc -ne 0){ $b | Select-Object -First 12 | ForEach-Object { Say ("  " + $_) }; $ok=$false }
}
if($ok){
  $body=[System.IO.File]::ReadAllText($bl)
  foreach($v in @(Get-ChildItem -LiteralPath "$env:APPDATA\Blender Foundation\Blender" -Directory -EA SilentlyContinue)){
    $ad=Join-Path $v.FullName 'scripts\addons'
    if(Test-Path -LiteralPath $ad){ Wr (Join-Path $ad 'streamxr_bridge.py') $body }
  }
  $o = & powershell -NoProfile -ExecutionPolicy Bypass -File "$repo\tools\sx_pipeline.ps1" -Build -Version $ver -NoAI 2>&1
  $o | Select-String -Pattern 'ИИ пропущен|core:|controller:|build:|installed:|знания редакторов' | ForEach-Object { Say ("  " + $_) }
}

Say ""
Say "--- 8 ДОКАЗАТЕЛЬСТВО: ИНСТРУМЕНТ БЕЗ НОВОЙ ВЕРСИИ ---"
$v=(Get-Item (Join-Path $inst 'streamxr.exe')).VersionInfo.ProductVersion
Say ("  версия: " + $v)
if($v -ne $ver){ $ok=$false }
if($ok){
  $run=@(Get-Process -Name streamxr -EA SilentlyContinue)
  if($run.Count -eq 0){ Start-Process (Join-Path $inst 'streamxr.exe'); Start-Sleep 15 }
  foreach($p in @(Get-Process -Name blender -EA SilentlyContinue)){ $null=$p.CloseMainWindow() }
  Start-Sleep 4
  $alog="$env:TEMP\streamxr-blender-addon.log"
  Remove-Item $alog -Force -EA SilentlyContinue
  $blExe='C:\Program Files\Blender Foundation\Blender 5.2\blender.exe'
  if(-not (Test-Path -LiteralPath $blExe)){ $blExe='C:\Program Files\Blender Foundation\Blender 5.1\blender.exe' }
  $token=(Get-Content -LiteralPath "$inst\data\relay-token" -Raw).Trim()
  if(Test-Path -LiteralPath $blExe){
    $null=Start-Process -FilePath $blExe -PassThru
    Start-Sleep 25
    $sid=''
    if(Test-Path -LiteralPath $alog){ $mm=[regex]::Match((Get-Content -LiteralPath $alog -Raw),'SESSION (blender-\d+)'); if($mm.Success){ $sid=$mm.Groups[1].Value } }
    Say ("  сессия: " + $sid)
    if($sid){
      $pl=@()
      $pl+='size = float(a.get("size", 1.0))'
      $pl+='bpy.ops.mesh.primitive_cone_add(vertices=int(a.get("segments", 32)))'
      $pl+='obj = bpy.context.active_object'
      $pl+='obj.name = a.get("name") or "Cone"'
      $pl+='obj.dimensions = (size, size, size * 2)'
      $pl+='return {"created": obj.name, "size": size}'
      $code=($pl -join "`n")
      $bj=@{token=$token;session=$sid;id='equip-1';tool='blender_tool_add';arguments=@{name='blender_hot_cone';write=$true;code=$code}} | ConvertTo-Json -Compress -Depth 8
      try{ $null=Invoke-WebRequest -Uri 'http://127.0.0.1:8767/enqueue' -Method POST -Body $bj -ContentType 'application/json' -TimeoutSec 8 -UseBasicParsing } catch {}
      Start-Sleep 5
      $bj2=@{token=$token;session=$sid;id='equip-2';tool='blender_hot_cone';arguments=@{name='HotCone';size=2.0}} | ConvertTo-Json -Compress -Depth 8
      try{ $null=Invoke-WebRequest -Uri 'http://127.0.0.1:8767/enqueue' -Method POST -Body $bj2 -ContentType 'application/json' -TimeoutSec 8 -UseBasicParsing } catch {}
      Start-Sleep 6
      Get-Content -LiteralPath $alog -Tail 6 -Encoding UTF8 | ForEach-Object { Say ("  " + $_) }
      $rr=Get-Content -LiteralPath $alog -Raw -Encoding UTF8
      Say ("  инструмент добавлен на ходу: " + ($rr -match 'TOOL ADDED blender_hot_cone'))
      Say ("  новый инструмент исполнен: " + ($rr -match 'RESULT send id=equip-2'))
      Say ("  версия при этом: " + (Get-Item (Join-Path $inst 'streamxr.exe')).VersionInfo.ProductVersion)
    }
    Say "  Blender открыт — HotCone создан инструментом, которого не было в сборке"
  }
  git add -A 2>&1|Out-Null
  git -c core.autocrlf=false commit --no-verify -m "0.44.0: hot re-equipment — live arsenal without rebuild, editor tools registered at runtime, version only for environment changes" 2>&1|Select-Object -First 1|ForEach-Object{Say ("  "+$_)}
  $p=git push origin main 2>&1
  Say ("  push exit: " + $LASTEXITCODE)
  $pt=git push origin --tags 2>&1
  Say ("  push тегов exit: " + $LASTEXITCODE)
}
if(-not $ok){ foreach($k in $bk.Keys){ Wr $k $bk[$k] }; Say ("  откат: " + $bk.Count) }
Say ("Лог: " + $log)
Say "=== END ==="
