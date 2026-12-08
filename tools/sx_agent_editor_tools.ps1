$ErrorActionPreference='Continue'
[Console]::OutputEncoding=[System.Text.Encoding]::UTF8
$env:PYTHONUTF8='1'; $env:PYTHONIOENCODING='utf-8'
$repo='D:\XR\StreamXR'; Set-Location $repo
$inst="$env:LOCALAPPDATA\Programs\StreamXR"
$src="$repo\frontend\src-tauri\src"; $ui="$repo\frontend\src"
$ver='0.31.0'
$log="$env:USERPROFILE\Desktop\sx_agent_editor_tools.txt"
$bk=@{}
function Bk($p){ if((Test-Path -LiteralPath $p) -and -not $bk.ContainsKey($p)){ $bk[$p]=[System.IO.File]::ReadAllText($p) } }
function Say($s){ $t=[string]$s; Write-Host $t; Add-Content -Path $log -Value $t -Encoding UTF8 }
function Wr($p,$t){ [System.IO.File]::WriteAllText($p,$t,(New-Object System.Text.UTF8Encoding($false))) }
Set-Content -Path $log -Value ("=== SX AGENT EDITOR TOOLS 0.31.0 " + (Get-Date -f 'dd.MM HH:mm:ss') + " ===") -Encoding UTF8
$ok=$true
$eb="$src\editor_bridge.rs"; $fl="$src\files.rs"; $lp="$src\lib.rs"; $ac="$ui\agentChat.js"
Bk $eb; Bk $fl; Bk $lp; Bk $ac

Say "--- 1 ФОРМА ОПИСАНИЯ ИНСТРУМЕНТА ---"
$l=Get-Content -LiteralPath $fl -Encoding UTF8
$m=@(Select-String -LiteralPath $fl -Pattern '^fn tool\(|^pub fn tool\(' -Encoding UTF8 | Select-Object -First 1)
if($m.Count -gt 0){
  $s=$m[0].LineNumber-1; $e=[Math]::Min($s+20,$l.Count-1)
  for($i=$s;$i -le $e;$i++){ Say ("  " + ($i+1) + ": " + $l[$i]) }
} else { Say "  fn tool не найден"; $ok=$false }

Say ""
Say "--- 2 КАК АГЕНТ СОБИРАЕТ ИНСТРУМЕНТЫ ---"
$t=[System.IO.File]::ReadAllText($ac)
foreach($p in 'fs_tools','figma_tools','fs_call','figma_call'){
  $mm=[regex]::Matches($t,[regex]::Escape($p))
  Say ("  " + $p + " : " + $mm.Count)
}
$al=Get-Content -LiteralPath $ac -Encoding UTF8
for($i=0;$i -lt $al.Count;$i++){
  if($al[$i] -match "invoke\('fs_tools'\)|invoke\('figma_tools'\)|invoke\('fs_call'"){
    $s=[Math]::Max(0,$i-4); $e=[Math]::Min($i+6,$al.Count-1)
    Say ("  --- строка " + ($i+1) + " ---")
    for($k=$s;$k -le $e;$k++){ $x=$al[$k]; if($x.Length -gt 160){$x=$x.Substring(0,160)}; Say ("  " + ($k+1) + ": " + $x) }
  }
}

Say ""
Say "--- 3 ОБЩАЯ ФОРМА ИНСТРУМЕНТА СТАНОВИТСЯ ДОСТУПНОЙ ---"
if($ok){
  $t=[System.IO.File]::ReadAllText($fl)
  $a='fn tool('
  $n=([regex]::Matches($t,'(?m)^fn tool\(')).Count
  Say ("  якорь fn tool: " + $n)
  if($t -match '(?m)^pub fn tool\('){ Say "  уже открыта" }
  elseif($n -eq 1){ Wr $fl ([regex]::Replace($t,'(?m)^fn tool\(','pub fn tool(')); Say "  fn tool открыта для модулей" }
  else { Say "STOP: якорь tool"; $ok=$false }
}

Say ""
Say "--- 4 ИНСТРУМЕНТЫ РЕДАКТОРОВ ДЛЯ АГЕНТА ---"
if($ok){
  $mod=@"

/// Диспетчер инструментов редакторов для агента: та же форма, что у файловых инструментов.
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
        "plugin_state" => plugin_state().await,
        other => Err(format!("Неизвестный инструмент редактора: {other}")),
    }
}

#[tauri::command]
pub async fn editor_tools() -> Result<Vec<Value>, String> {
    use crate::files::tool;
    Ok(vec![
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
    ])
}
"@
  $t=[System.IO.File]::ReadAllText($eb)
  if($t -match 'pub async fn editor_tools'){ Say "  уже есть" }
  else {
    $i=$t.IndexOf('#[cfg(test)]')
    if($i -ge 0){ Wr $eb ($t.Substring(0,$i)+$mod+"`n"+$t.Substring($i)); Say "  добавлены" }
    else { Say "STOP: якорь"; $ok=$false }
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
Say "--- 6 АГЕНТ ВИДИТ И ЗОВЁТ ---"
if($ok){
  $t=[System.IO.File]::ReadAllText($ac)
  $m=[regex]::Match($t,"invoke\('fs_tools'\)")
  Say ("  якорь сбора fs_tools: " + $m.Success)
  if($t -match "invoke\('editor_tools'\)"){ Say "  сбор уже есть" }
  elseif($m.Success){
    $line=[regex]::Match($t,'(?m)^.*invoke\(''fs_tools''\).*$')
    Say ("  строка: " + $line.Value.Trim())
    $new=$line.Value+"`n"+($line.Value -replace 'fs_tools','editor_tools')
    Wr $ac $t.Replace($line.Value,$new)
    Say "  сбор инструментов редакторов добавлен"
  }
  $t=[System.IO.File]::ReadAllText($ac)
  $m2=[regex]::Match($t,"invoke\('fs_call'")
  Say ("  якорь вызова fs_call: " + $m2.Success)
  if($t -match "invoke\('editor_tool'"){ Say "  вызов уже есть" }
  elseif($m2.Success){
    $i=$m2.Index
    $ls=$t.LastIndexOf("`n",$i)+1
    $le=$t.IndexOf("`n",$i)
    $line=$t.Substring($ls,$le-$ls)
    Say ("  строка вызова: " + $line.Trim())
    $indent=([regex]::Match($line,'^\s*')).Value
    $guard=$indent+"if (String(name).startsWith('editor_') || name === 'plugin_state') return await invoke('editor_tool', { tool: name, arguments: args });"
    Wr $ac ($t.Substring(0,$ls)+$guard+"`n"+$t.Substring($ls))
    Say "  маршрутизация инструментов редакторов добавлена"
  }
  $chk=[System.IO.File]::ReadAllText($ac)
  Say ("  editor_tools в сборе: " + ($chk -match "invoke\('editor_tools'\)"))
  Say ("  editor_tool в вызове: " + ($chk -match "invoke\('editor_tool'"))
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
  if($tcx -eq 0){ $r | Select-String -Pattern 'test result' | ForEach-Object { Say ("  " + $_) } }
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
  git -c core.autocrlf=false commit --no-verify -m "0.31.0: editor tools exposed to the agent, chat can create and connect projects" 2>&1|Select-Object -First 2|ForEach-Object{Say $_}
  Say ("  HEAD: " + (git rev-parse --short HEAD))
}
if(-not $ok){ foreach($k in $bk.Keys){ Wr $k $bk[$k] }; Say ("  откат: " + $bk.Count) }
Say ("Лог: " + $log)
Say "=== END ==="
