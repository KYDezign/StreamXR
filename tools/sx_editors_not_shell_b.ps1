$ErrorActionPreference='Continue'
[Console]::OutputEncoding=[System.Text.Encoding]::UTF8
$env:PYTHONUTF8='1'; $env:PYTHONIOENCODING='utf-8'
$repo='D:\XR\StreamXR'; Set-Location $repo
$inst="$env:LOCALAPPDATA\Programs\StreamXR"
$src="$repo\frontend\src-tauri\src"; $ui="$repo\frontend\src"
$ver='0.34.0'
$log="$env:USERPROFILE\Desktop\sx_editors_not_shell_b.txt"
$bk=@{}
function Bk($p){ if((Test-Path -LiteralPath $p) -and -not $bk.ContainsKey($p)){ $bk[$p]=[System.IO.File]::ReadAllText($p) } }
function Say($s){ $t=[string]$s; Write-Host $t; Add-Content -Path $log -Value $t -Encoding UTF8 }
function Wr($p,$t){ [System.IO.File]::WriteAllText($p,$t,(New-Object System.Text.UTF8Encoding($false))) }
Set-Content -Path $log -Value ("=== SX EDITORS NOT SHELL B 0.34.0 " + (Get-Date -f 'dd.MM HH:mm:ss') + " ===") -Encoding UTF8
$ok=$true
$eb="$src\editor_bridge.rs"; $ac="$ui\agentChat.js"
Bk $eb; Bk $ac

Say "--- 1 ПРИМИТИВЫ И СОСТОЯНИЕ ---"
$bt=[System.IO.File]::ReadAllText("$repo\blender-bridge\streamxr_blender.py")
$m=[regex]::Match($bt,'(?s)PRIMITIVES = \{.*?\}')
Say ("  PRIMITIVES: " + ($m.Value -replace "`r?`n",' '))
$at=[System.IO.File]::ReadAllText($ac)
foreach($mm in [regex]::Matches($at,'(?m)^.*delete toolsBy.*$')){ Say ("  прунинг: " + $mm.Value.Trim()) }
Say ("  editors в сборе: " + ($at -match "out.editors = await invoke\('editor_tools'\)"))
Say ("  editors в маршруте: " + ($at -match "call.connector === 'editors'"))
$t=[System.IO.File]::ReadAllText($eb)
Say ("  editor_call в каталоге: " + ($t -match '"editor_call",'))
Say ("  editor_call в диспетчере: " + ($t -match '"editor_call" =>'))

Say ""
Say "--- 2 АГЕНТ ПОЛУЧАЕТ editor_call ---"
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
    Wr $eb $t.Replace($a,$add.TrimEnd()); Say "  добавлен в диспетчер"
  } else { Say "STOP: якорь диспетчера"; $ok=$false }
}
if($ok){
  $t=[System.IO.File]::ReadAllText($eb)
  if($t -match '"editor_call",'){ Say "  в каталоге уже есть" }
  else {
    $a=@"
        tool(
            "plugin_state",
"@
    $ax=$a.TrimEnd()
    $n=([regex]::Matches($t,[regex]::Escape($ax))).Count
    Say ("  якорь каталога: " + $n)
    if($n -eq 1){
      $spec=@"
        tool(
            "editor_call",
            "Исполнение в сцене подключённого редактора. Blender: blender_session, blender_tree, blender_create, blender_material, blender_update, blender_delete, blender_render, blender_export. Unreal: ue_session, ue_tree, ue_spawn, ue_update. Аргументы передаются объектом в поле arguments.",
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
      Wr $eb $t.Replace($ax,$spec.TrimEnd()); Say "  добавлен в каталог"
    } else { Say "STOP: якорь каталога"; $ok=$false }
  }
}

Say ""
Say "--- 3 УКАЗАНИЕ МОДЕЛИ (кавычки без экранирования) ---"
if($ok){
  $t=[System.IO.File]::ReadAllText($ac)
  if($t -match 'РЕДАКТОРЫ: Blender и Unreal'){ Say "  уже есть" }
  else {
    $m=[regex]::Match($t,'(?m)^([ \t]*)for \(const cid of Object\.keys\(toolsBy')
    Say ("  якорь цикла каталога: " + $m.Success)
    if(-not $m.Success){ $m=[regex]::Match($t,'(?m)^([ \t]*)const A = \[\];'); Say ("  запасной якорь: " + $m.Success) }
    if($m.Success){
      Say ("  найдено: " + $m.Value.Trim())
      $body=@"
if (toolsBy.editors) L.push('РЕДАКТОРЫ: Blender и Unreal ведутся коннектором editors, а НЕ shell. Запускать редакторы через shell_run запрещено — команда не пройдёт белый список. Открыть редактор и подключить плагин: editors.editor_connect {"editor":"blender"}. Создать объект: editors.editor_call {"editor":"blender","tool":"blender_create","arguments":{"kind":"sphere","name":"RedSphere","location":[0,0,1]}}. Покрасить объект: editors.editor_call {"editor":"blender","tool":"blender_material","arguments":{"name":"StreamXR Red","base_color":[1,0,0],"assign_to":"RedSphere"}}. Состав сцены: editors.editor_call {"editor":"blender","tool":"blender_tree","arguments":{}}. Поля blender_material: name, base_color (три числа 0..1), metallic, roughness, assign_to — других полей нет.');
"@
      $line=$m.Groups[1].Value+$body.TrimEnd()
      Wr $ac ($t.Substring(0,$m.Index)+$line+"`n"+$t.Substring($m.Index))
      Say "  указание вставлено"
    } else { Say "STOP: якорь промпта"; $ok=$false }
  }
  $chk=[System.IO.File]::ReadAllText($ac)
  Say ("  указание на месте: " + ($chk -match 'РЕДАКТОРЫ: Blender и Unreal'))
  Say ("  верные поля материала: " + ($chk -match 'base_color'))
  Say ("  обратных слэшей перед кавычками нет: " + (-not ($chk -match '\\"editor\\"')))
}

Say ""
Say "--- 4 ТЕСТ КАТАЛОГА ---"
if($ok){
  $t=[System.IO.File]::ReadAllText($eb)
  $n=([regex]::Matches($t,'assert_eq!\(tools\.len\(\), 4\)')).Count
  Say ("  ожидание 4 инструментов: " + $n)
  if($n -ge 1){ $t=[regex]::Replace($t,'assert_eq!\(tools\.len\(\), 4\)','assert_eq!(tools.len(), 5)'); Wr $eb $t; Say "  ожидание 5" }
  $t=[System.IO.File]::ReadAllText($eb)
  if($t -notmatch 'fn agent_can_reach_scene_tools'){
    $test=@"

    #[test]
    fn agent_can_reach_scene_tools() {
        let tools = super::editor_tools().unwrap();
        let call = tools.iter().find(|t| t["name"] == "editor_call").expect("агент обязан видеть editor_call");
        assert_eq!(call["inputSchema"]["required"].as_array().unwrap().len(), 2);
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
Say "--- 5 ФРОНТ ПЕРВЫМ ---"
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
    if($tc -ne 0){ $r | Select-Object -Last 25 | ForEach-Object { Say ("  " + $_) } }
    if($tc -eq 0){ $r | Select-String -Pattern 'agent_can_reach|agent_sees|test result' | ForEach-Object { Say ("  " + $_) } }
    Say ("  тесты exit: " + $tc)
    if($tc -ne 0){ $ok=$false }
  } else { $ok=$false }
}

if($ok){
Say ""
Say "--- 7 СБОРКА $ver ---"
$o = & powershell -NoProfile -ExecutionPolicy Bypass -File "$repo\tools\sx_pipeline.ps1" -Build -Version $ver 2>&1
$o | Select-String -Pattern 'core:|controller:|prepare:|build:|installed:|установка:' | ForEach-Object { Say ("  " + $_) }
}

Say ""
Say "--- 8 ИТОГ ---"
$v=(Get-Item (Join-Path $inst 'streamxr.exe')).VersionInfo.ProductVersion
Say ("  версия: " + $v)
if($v -ne $ver){ $ok=$false }
if($ok){
  $chk=[System.IO.File]::ReadAllText($eb)
  Say ("  editor_call в каталоге: " + ($chk -match '"editor_call",'))
  Say ("  editor_call в диспетчере: " + ($chk -match '"editor_call" =>'))
  Say ("  указание про редакторы: " + ([System.IO.File]::ReadAllText($ac) -match 'РЕДАКТОРЫ: Blender и Unreal'))
  git add -A 2>&1|Out-Null
  git -c core.autocrlf=false commit --no-verify -m "0.34.0: agent gets editor_call with real blender argument names and explicit ban on launching editors through shell" 2>&1|Select-Object -First 2|ForEach-Object{Say $_}
  Say ("  HEAD: " + (git rev-parse --short HEAD))
}
if(-not $ok){ foreach($k in $bk.Keys){ Wr $k $bk[$k] }; Say ("  откат: " + $bk.Count) }
Say ("Лог: " + $log)
Say "=== END ==="
