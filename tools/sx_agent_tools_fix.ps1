$ErrorActionPreference='Continue'
[Console]::OutputEncoding=[System.Text.Encoding]::UTF8
$env:PYTHONUTF8='1'; $env:PYTHONIOENCODING='utf-8'
$repo='D:\XR\StreamXR'; Set-Location $repo
$inst="$env:LOCALAPPDATA\Programs\StreamXR"
$src="$repo\frontend\src-tauri\src"; $ui="$repo\frontend\src"
$ver='0.31.0'
$log="$env:USERPROFILE\Desktop\sx_agent_tools_fix.txt"
$bk=@{}
function Bk($p){ if((Test-Path -LiteralPath $p) -and -not $bk.ContainsKey($p)){ $bk[$p]=[System.IO.File]::ReadAllText($p) } }
function Say($s){ $t=[string]$s; Write-Host $t; Add-Content -Path $log -Value $t -Encoding UTF8 }
function Wr($p,$t){ [System.IO.File]::WriteAllText($p,$t,(New-Object System.Text.UTF8Encoding($false))) }
Set-Content -Path $log -Value ("=== SX AGENT TOOLS FIX 0.31.0 " + (Get-Date -f 'dd.MM HH:mm:ss') + " ===") -Encoding UTF8
$ok=$true
$eb="$src\editor_bridge.rs"; $fl="$src\files.rs"; $lp="$src\lib.rs"; $ac="$ui\agentChat.js"
Bk $eb; Bk $fl; Bk $lp; Bk $ac

Say "--- 1 ЧТО ОСТАЛОСЬ ПОСЛЕ ОТКАТА ---"
$t=[System.IO.File]::ReadAllText($eb)
Say ("  editor_tools есть: " + ($t -match 'pub async fn editor_tools'))
Say ("  editor_tool есть: " + ($t -match 'pub async fn editor_tool'))
Say ("  plugin_state синхронная: " + ($t -match 'pub fn plugin_state\(\) -> Value'))
$f2=[System.IO.File]::ReadAllText($fl)
Say ("  fn tool открыта: " + ($f2 -match '(?m)^pub fn tool\('))
$a2=[System.IO.File]::ReadAllText($ac)
Say ("  editor_tools во фронте: " + ($a2 -match "invoke\('editor_tools'\)"))
Say ("  кривая вставка есть: " + ($a2 -match "String\(name\)\.startsWith\('editor_'\)"))

Say ""
Say "--- 2 ОБЩАЯ ФОРМА ИНСТРУМЕНТА ---"
$a='fn tool(name: &str, description: &str, props: Value, required: &[&str]) -> Value {'
$n=([regex]::Matches($f2,[regex]::Escape($a))).Count
Say ("  якорь fn tool: " + $n)
if($f2 -match '(?m)^pub fn tool\('){ Say "  уже открыта" }
elseif($n -eq 1){ Wr $fl $f2.Replace($a,'pub fn tool(name: &str, description: &str, props: Value, required: &[&str]) -> Value {'); Say "  открыта" }
else { Say "STOP: якорь tool"; $ok=$false }

Say ""
Say "--- 3 ИНСТРУМЕНТЫ РЕДАКТОРОВ: СПЕКИ ОТДЕЛЬНО ОТ ASYNC ---"
if($ok){
  $mod=@"

/// Описания инструментов редакторов для агента. Синхронно, чтобы покрыть тестом.
pub fn editor_tool_specs() -> Vec<Value> {
    use crate::files::tool;
    vec![
        tool(
            "editor_projects",
            "Чтение: проекты Blender (.blend) и Unreal (.uproject) в разрешённых папках. Автосохранения в Saved пропускаются.",
            json!({}),
            &[],
        ),
        tool(
            "editor_new_project",
            "Создание: чистый проект редактора в указанной папке. Blender сохраняет пустую сцену .blend, Unreal получает .uproject с включённым Python. Имя латиницей до 48 символов.",
            json!({
                "editor": {"type": "string", "enum": ["blender", "unreal"]},
                "directory": {"type": "string"},
                "name": {"type": "string"}
            }),
            &["editor", "directory", "name"],
        ),
        tool(
            "editor_connect",
            "Подключение: запускает редактор с мостом, ждёт сессию плагина и возвращает шаги с диагнозом. Для Unreal обязателен путь к .uproject, иначе Python не выполнится.",
            json!({
                "editor": {"type": "string", "enum": ["blender", "unreal"]},
                "project": {"type": "string"}
            }),
            &["editor"],
        ),
        tool(
            "plugin_state",
            "Чтение: состояние плагинов редакторов — версия, реле, сессии, сверка инструментов, найденные файлы моста.",
            json!({}),
            &[],
        ),
    ]
}

#[tauri::command]
pub async fn editor_tools() -> Result<Vec<Value>, String> {
    Ok(editor_tool_specs())
}

/// Диспетчер инструментов редакторов: та же форма вызова, что у файловых.
#[tauri::command]
pub async fn editor_tool(app: tauri::AppHandle, tool: String, arguments: Option<Value>) -> Result<Value, String> {
    let a = arguments.unwrap_or_else(|| json!({}));
    let text = |key: &str| -> String { a.get(key).and_then(|v| v.as_str()).unwrap_or("").to_string() };
    match tool.as_str() {
        "editor_projects" => editor_projects(app).await,
        "editor_new_project" => editor_new_project(text("editor"), text("directory"), text("name")).await,
        "editor_connect" => {
            let project = a.get("project").and_then(|v| v.as_str()).map(|s| s.to_string());
            editor_connect(text("editor"), project).await
        }
        "plugin_state" => Ok(plugin_state()),
        other => Err(format!("Неизвестный инструмент редактора: {other}")),
    }
}
"@
  $t=[System.IO.File]::ReadAllText($eb)
  if($t -match 'pub fn editor_tool_specs'){ Say "  уже есть" }
  else {
    $i=$t.IndexOf('#[cfg(test)]')
    if($i -ge 0){ Wr $eb ($t.Substring(0,$i)+$mod+"`n"+$t.Substring($i)); Say "  добавлены, plugin_state без await" }
    else { Say "STOP: якорь"; $ok=$false }
  }
}

Say ""
Say "--- 4 ТЕСТ ОПИСАНИЙ ---"
if($ok){
  $test=@"

    #[test]
    fn agent_sees_four_editor_tools_with_schemas() {
        let specs = super::editor_tool_specs();
        assert_eq!(specs.len(), 4);
        let names: Vec<&str> = specs.iter().map(|t| t["name"].as_str().unwrap()).collect();
        assert!(names.contains(&"editor_projects"));
        assert!(names.contains(&"editor_new_project"));
        assert!(names.contains(&"editor_connect"));
        assert!(names.contains(&"plugin_state"));
        let create = specs.iter().find(|t| t["name"] == "editor_new_project").unwrap();
        let required = create["inputSchema"]["required"].as_array().unwrap();
        assert_eq!(required.len(), 3, "создание требует редактор, папку и имя");
        assert_eq!(create["inputSchema"]["properties"]["editor"]["enum"][0], "blender");
        for spec in &specs {
            assert!(spec["description"].as_str().unwrap().len() > 20, "описание нужно модели");
            assert_eq!(spec["inputSchema"]["type"], "object");
        }
    }
"@
  $t=[System.IO.File]::ReadAllText($eb)
  if($t -match 'fn agent_sees_four_editor_tools_with_schemas'){ Say "  уже есть" }
  else {
    $i=$t.LastIndexOf('}')
    Wr $eb ($t.Substring(0,$i)+$test+"`n}"+$t.Substring($i+1))
    Say "  тест добавлен"
  }
}

Say ""
Say "--- 5 РЕГИСТРАЦИЯ ---"
if($ok){
  $t=[System.IO.File]::ReadAllText($lp)
  $a='editor_bridge::editor_projects,'
  $n=([regex]::Matches($t,[regex]::Escape($a))).Count
  Say ("  якорь: " + $n)
  if($t -match 'editor_bridge::editor_tools'){ Say "  уже есть" }
  elseif($n -eq 1){ Wr $lp $t.Replace($a,$a+" editor_bridge::editor_tools, editor_bridge::editor_tool,"); Say "  зарегистрированы" }
  else { Say "STOP: якорь команд"; $ok=$false }
}

Say ""
Say "--- 6 ФРОНТ: СБОР В СВОЮ ГРУППУ, ВЫЗОВ ДО ТЕРНАРНИКА ---"
if($ok){
  $t=[System.IO.File]::ReadAllText($ac)
  $bad=[regex]::Matches($t,'(?m)^[ \t]*if \(String\(name\)\.startsWith\(''editor_''\).*\r?\n')
  Say ("  кривых вставок: " + $bad.Count)
  if($bad.Count -gt 0){ $t=[regex]::Replace($t,'(?m)^[ \t]*if \(String\(name\)\.startsWith\(''editor_''\).*\r?\n','') }
  $wrong=[regex]::Matches($t,'out\.files = await invoke\(''editor_tools''\)')
  Say ("  перезапись files: " + $wrong.Count)
  if($wrong.Count -gt 0){ $t=$t.Replace("out.files = await invoke('editor_tools')","out.editors = await invoke('editor_tools')") }
  if($t -notmatch "invoke\('editor_tools'\)"){
    $a="  try { out.files = await invoke('fs_tools'); } catch { /* нет файлового коннектора */ }"
    $n=([regex]::Matches($t,[regex]::Escape($a))).Count
    Say ("  якорь сбора fs_tools: " + $n)
    if($n -eq 1){ $t=$t.Replace($a,$a+"`n"+"  try { out.editors = await invoke('editor_tools'); } catch { /* каталог редакторов недоступен */ }") }
    else { Say "STOP: якорь сбора"; $ok=$false }
  }
  Wr $ac $t
  $t=[System.IO.File]::ReadAllText($ac)
  Say ("  своя группа editors: " + ($t -match "out\.editors = await invoke\('editor_tools'\)"))
  Say ("  files не перезаписан: " + ($t -match "out\.files = await invoke\('fs_tools'\)"))
}
if($ok){
  $t=[System.IO.File]::ReadAllText($ac)
  $a="    return call.connector === 'files'"
  $n=([regex]::Matches($t,[regex]::Escape($a))).Count
  Say ("  якорь начала оператора: " + $n)
  if($t -match "call.connector === 'editors'"){ Say "  маршрутизация уже есть" }
  elseif($n -eq 1){
    $guard="    if (call.connector === 'editors') return invoke('editor_tool', { tool: call.tool, arguments: call.arguments });"
    Wr $ac $t.Replace($a,$guard+"`n"+$a)
    Say "  вызов идёт до тернарника"
  } else { Say "STOP: якорь вызова"; $ok=$false }
  $chk=[System.IO.File]::ReadAllText($ac)
  Say ("  редакторы маршрутизируются: " + ($chk -match "call.connector === 'editors'"))
  Say ("  тернарник цел: " + ($chk -match "\? invoke\('fs_call'"))
}

Say ""
Say "--- 7 КОМПИЛЯЦИЯ ---"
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
Say "--- 8 ТЕСТЫ ---"
if($ok){
  Push-Location frontend\src-tauri
  $r=& cargo test --offline --lib 2>&1
  $tcx=$LASTEXITCODE
  Pop-Location
  if($tcx -ne 0){ $r | Select-Object -Last 25 | ForEach-Object { Say ("  " + $_) } }
  if($tcx -eq 0){ $r | Select-String -Pattern 'agent_sees_four|test result' | ForEach-Object { Say ("  " + $_) } }
  Say ("  exit: " + $tcx)
  if($tcx -ne 0){ Say "STOP: тесты"; $ok=$false }
}

Say ""
Say "--- 9 ФРОНТ ---"
if($ok){
  Push-Location frontend
  $b=& npx vite build --logLevel error 2>&1
  $bc=$LASTEXITCODE
  Pop-Location
  $b | Select-Object -Last 8 | ForEach-Object { Say ("  " + $_) }
  Say ("  vite exit: " + $bc)
  if($bc -ne 0){ Say "STOP: фронт"; $ok=$false }
}

if($ok){
Say ""
Say "--- 10 СБОРКА $ver ---"
$out = & powershell -NoProfile -ExecutionPolicy Bypass -File "$repo\tools\sx_pipeline.ps1" -Build -Version $ver 2>&1
$out | Select-String -Pattern 'core:|prepare:|build:|installed:|установка:' | ForEach-Object { Say ("  " + $_) }
}

Say ""
Say "--- 11 ИТОГ ---"
$v=(Get-Item (Join-Path $inst 'streamxr.exe')).VersionInfo.ProductVersion
Say ("  версия: " + $v)
if($v -ne $ver){ $ok=$false }
if($ok){
  $run=@(Get-Process -Name streamxr -EA SilentlyContinue)
  if($run.Count -eq 0){ Start-Process (Join-Path $inst 'streamxr.exe'); Start-Sleep 14 }
  Say ("  MCP 8766: " + (Test-NetConnection 127.0.0.1 -Port 8766 -WarningAction SilentlyContinue).TcpTestSucceeded)
  git add -A 2>&1|Out-Null
  git -c core.autocrlf=false commit --no-verify -m "0.31.0: editor tools reach the agent through their own connector, plugin_state called synchronously" 2>&1|Select-Object -First 2|ForEach-Object{Say $_}
  Say ("  HEAD: " + (git rev-parse --short HEAD))
}
if(-not $ok){ foreach($k in $bk.Keys){ Wr $k $bk[$k] }; Say ("  откат: " + $bk.Count) }
Say ("Лог: " + $log)
Say "=== END ==="
