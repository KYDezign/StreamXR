$ErrorActionPreference='Continue'
[Console]::OutputEncoding=[System.Text.Encoding]::UTF8
$env:PYTHONUTF8='1'; $env:PYTHONIOENCODING='utf-8'
$repo='D:\XR\StreamXR'; Set-Location $repo
$inst="$env:LOCALAPPDATA\Programs\StreamXR"
$src="$repo\frontend\src-tauri\src"; $ui="$repo\frontend\src"
$ver='0.34.0'
$log="$env:USERPROFILE\Desktop\sx_agent_can_act.txt"
$bk=@{}
function Bk($p){ if((Test-Path -LiteralPath $p) -and -not $bk.ContainsKey($p)){ $bk[$p]=[System.IO.File]::ReadAllText($p) } }
function Say($s){ $t=[string]$s; Write-Host $t; Add-Content -Path $log -Value $t -Encoding UTF8 }
function Wr($p,$t){ [System.IO.File]::WriteAllText($p,$t,(New-Object System.Text.UTF8Encoding($false))) }
Set-Content -Path $log -Value ("=== SX AGENT CAN ACT 0.34.0 " + (Get-Date -f 'dd.MM HH:mm:ss') + " ===") -Encoding UTF8
$ok=$true
$eb="$src\editor_bridge.rs"; $ac="$ui\agentChat.js"
Bk $eb; Bk $ac

Say "--- 1 ЧТО АГЕНТ ВИДИТ СЕЙЧАС ---"
$t=[System.IO.File]::ReadAllText($eb)
$m=[regex]::Match($t,'(?s)pub fn editor_tools\(\).*?\n\}')
Say ("  каталог найден: " + $m.Success)
foreach($n in [regex]::Matches($m.Value,'tool\(\s*"([a-z_]+)"')){ Say ("    инструмент: " + $n.Groups[1].Value) }
Say ("  editor_call в каталоге: " + ($m.Value -match 'editor_call'))
$d=[regex]::Match($t,'(?s)pub async fn editor_tool\(.*?\n\}')
Say ("  диспетчер найден: " + $d.Success)
Say ("  editor_call в диспетчере: " + ($d.Value -match '"editor_call"'))

Say ""
Say "--- 2 АРГУМЕНТЫ ИНСТРУМЕНТОВ BLENDER (для точного описания) ---"
$bl="$repo\blender-bridge\streamxr_blender.py"
$bt=[System.IO.File]::ReadAllText($bl)
foreach($fn in 't_create','t_material','t_tree'){
  $mm=[regex]::Match($bt,'(?s)def '+$fn+'\(a\):.*?(?=\ndef )')
  if($mm.Success){
    $v=$mm.Value; if($v.Length -gt 900){$v=$v.Substring(0,900)+' …'}
    Say ("  === " + $fn + " ===")
    foreach($l in ($v -split "`n")){ Say ("  " + $l.TrimEnd()) }
  }
}

Say ""
Say "--- 3 АГЕНТ ПОЛУЧАЕТ editor_call ---"
$t=[System.IO.File]::ReadAllText($eb)
if($t -match '"editor_call" =>'){ Say "  в диспетчере уже есть" }
else {
  $a='        "plugin_state" => Ok(plugin_state()),'
  $n=([regex]::Matches($t,[regex]::Escape($a))).Count
  Say ("  якорь диспетчера: " + $n)
  if($n -eq 1){
    $add=@"
        "editor_call" => {
            let inner = a.get("arguments").cloned().unwrap_or_else(|| json!({}));
            editor_call(app, text("editor"), text("tool"), inner).await
        }
        "plugin_state" => Ok(plugin_state()),
"@
    Wr $eb $t.Replace($a,$add.TrimEnd())
    Say "  editor_call добавлен в диспетчер"
  } else { Say "STOP: якорь диспетчера"; $ok=$false }
}
if($ok){
  $t=[System.IO.File]::ReadAllText($eb)
  $a='        tool(
            "plugin_state",'
  $n=([regex]::Matches($t,[regex]::Escape($a))).Count
  Say ("  якорь каталога: " + $n)
  if($t -match '"editor_call",'){ Say "  в каталоге уже есть" }
  elseif($n -eq 1){
    $spec=@"
        tool(
            "editor_call",
            "Исполнение в сцене подключённого редактора. Сначала editor_connect, затем этот инструмент. Blender: blender_session (состояние), blender_tree (список объектов), blender_create (создать объект), blender_material (назначить цвет), blender_update, blender_delete, blender_render, blender_export. Unreal: ue_session, ue_tree, ue_spawn, ue_update, ue_material. Аргументы передаются в поле arguments объектом; имя объекта и параметры уточняй через blender_tree или ue_tree.",
            json!({
                "editor": {"type": "string", "enum": ["blender", "unreal"]},
                "tool": {"type": "string"},
                "arguments": {"type": "object"}
            }),
            &["editor", "tool"],
        ),
        tool(
            "plugin_state",
"@
    Wr $eb $t.Replace($a,$spec.TrimEnd())
    Say "  editor_call добавлен в каталог"
  } else { Say "STOP: якорь каталога"; $ok=$false }
}

Say ""
Say "--- 4 МОДЕЛЬ УЗНАЁТ, ЧТО РЕДАКТОРЫ НЕ ЧЕРЕЗ SHELL ---"
if($ok){
  $t=[System.IO.File]::ReadAllText($ac)
  $a='    for (const cid of Object.keys(toolsBy || {})) {'
  $n=([regex]::Matches($t,[regex]::Escape($a))).Count
  Say ("  якорь сборки каталога: " + $n)
  if($t -match 'РЕДАКТОРЫ: Blender и Unreal'){ Say "  указание уже есть" }
  elseif($n -eq 1){
    $ins=@"
    if (toolsBy.editors) L.push('РЕДАКТОРЫ: Blender и Unreal ведутся коннектором editors, а не shell. Открыть редактор и подключить плагин — editors.editor_connect (для Unreal нужен путь к .uproject). Создать или изменить объект в сцене — editors.editor_call с полями editor, tool, arguments. Пример: editors.editor_call {"editor":"blender","tool":"blender_create","arguments":{"kind":"sphere","name":"RedSphere"}}. Цвет — editors.editor_call {"editor":"blender","tool":"blender_material","arguments":{"object":"RedSphere","color":[1,0,0,1]}}. Состав сцены — editors.editor_call {"editor":"blender","tool":"blender_tree","arguments":{}}. Запускать редакторы через shell_run запрещено.');
    for (const cid of Object.keys(toolsBy || {})) {
"@
    Wr $ac $t.Replace($a,$ins.TrimEnd())
    Say "  указание добавлено в промпт"
  } else { Say "STOP: якорь промпта"; $ok=$false }
}

Say ""
Say "--- 5 ТЕСТ КАТАЛОГА ---"
if($ok){
  $t=[System.IO.File]::ReadAllText($eb)
  $a='        assert_eq!(tools.len(), 4);'
  $n=([regex]::Matches($t,[regex]::Escape($a))).Count
  Say ("  якорь числа инструментов: " + $n)
  if($n -eq 1){ $t=$t.Replace($a,'        assert_eq!(tools.len(), 5);'); Wr $eb $t; Say "  ожидается 5" }
  $t=[System.IO.File]::ReadAllText($eb)
  if($t -notmatch 'fn agent_can_reach_scene_tools'){
    $test=@"

    #[test]
    fn agent_can_reach_scene_tools() {
        let tools = super::editor_tools().unwrap();
        let call = tools.iter().find(|t| t["name"] == "editor_call").expect("агент должен видеть editor_call");
        let required = call["inputSchema"]["required"].as_array().unwrap();
        assert_eq!(required.len(), 2);
        assert!(call["description"].as_str().unwrap().contains("blender_create"));
        assert!(call["inputSchema"]["properties"]["arguments"]["type"] == "object");
    }
"@
    $i=$t.LastIndexOf('}')
    Wr $eb ($t.Substring(0,$i)+$test+"`n}"+$t.Substring($i+1))
    Say "  тест добавлен"
  }
}

Say ""
Say "--- 6 ФРОНТ ПЕРВЫМ ---"
if($ok){
  Push-Location frontend
  $b=& npx vite build --logLevel error 2>&1
  $bc=$LASTEXITCODE
  Pop-Location
  if($bc -ne 0){ $b | Select-Object -First 15 | ForEach-Object { Say ("  " + $_) } }
  Say ("  vite exit: " + $bc)
  if($bc -ne 0){ Say "STOP: фронт"; $ok=$false }
}

Say ""
Say "--- 7 КОМПИЛЯЦИЯ И ТЕСТЫ ---"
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
    if($tc -ne 0){ $r | Select-Object -Last 25 | ForEach-Object { Say ("  " + $_) } }
    if($tc -eq 0){ $r | Select-String -Pattern 'agent_can_reach|agent_sees|test result' | ForEach-Object { Say ("  " + $_) } }
    Say ("  тесты exit: " + $tc)
    if($tc -ne 0){ $ok=$false }
  } else { $ok=$false }
}

if($ok){
Say ""
Say "--- 8 СБОРКА $ver ---"
$o = & powershell -NoProfile -ExecutionPolicy Bypass -File "$repo\tools\sx_pipeline.ps1" -Build -Version $ver 2>&1
$o | Select-String -Pattern 'core:|controller:|prepare:|build:|installed:|установка:' | ForEach-Object { Say ("  " + $_) }
}

Say ""
Say "--- 9 ИТОГ ---"
$v=(Get-Item (Join-Path $inst 'streamxr.exe')).VersionInfo.ProductVersion
Say ("  версия: " + $v)
if($v -ne $ver){ $ok=$false }
if($ok){
  $chk=[System.IO.File]::ReadAllText($eb)
  Say ("  editor_call в каталоге: " + ($chk -match '"editor_call",'))
  Say ("  editor_call в диспетчере: " + ($chk -match '"editor_call" =>'))
  Say ("  указание про редакторы: " + ([System.IO.File]::ReadAllText($ac) -match 'РЕДАКТОРЫ: Blender и Unreal'))
  git add -A 2>&1|Out-Null
  git -c core.autocrlf=false commit --no-verify -m "0.34.0: agent gets editor_call for scene work and explicit guidance that editors are not driven through shell" 2>&1|Select-Object -First 2|ForEach-Object{Say $_}
  Say ("  HEAD: " + (git rev-parse --short HEAD))
}
if(-not $ok){ foreach($k in $bk.Keys){ Wr $k $bk[$k] }; Say ("  откат: " + $bk.Count) }
Say ("Лог: " + $log)
Say "=== END ==="
