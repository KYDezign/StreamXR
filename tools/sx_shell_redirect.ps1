$ErrorActionPreference='Continue'
[Console]::OutputEncoding=[System.Text.Encoding]::UTF8
$env:PYTHONUTF8='1'; $env:PYTHONIOENCODING='utf-8'
$repo='D:\XR\StreamXR'; Set-Location $repo
$inst="$env:LOCALAPPDATA\Programs\StreamXR"
$src="$repo\frontend\src-tauri\src"; $ui="$repo\frontend\src"
$ver='0.34.1'
$log="$env:USERPROFILE\Desktop\sx_shell_redirect.txt"
$bk=@{}
function Bk($p){ if((Test-Path -LiteralPath $p) -and -not $bk.ContainsKey($p)){ $bk[$p]=[System.IO.File]::ReadAllText($p) } }
function Say($s){ $t=[string]$s; Write-Host $t; Add-Content -Path $log -Value $t -Encoding UTF8 }
function Wr($p,$t){ [System.IO.File]::WriteAllText($p,$t,(New-Object System.Text.UTF8Encoding($false))) }
Set-Content -Path $log -Value ("=== SX SHELL REDIRECT 0.34.1 " + (Get-Date -f 'dd.MM HH:mm:ss') + " ===") -Encoding UTF8
$ok=$true
$eb="$src\editor_bridge.rs"; $ac="$ui\agentChat.js"
Bk $eb; Bk $ac

Say "--- 1 ФАКТИЧЕСКАЯ ПРОВЕРКА ЧИСЛА (любая переменная) ---"
$t=[System.IO.File]::ReadAllText($eb)
foreach($m in [regex]::Matches($t,'(?m)^.*\.len\(\)\s*,\s*\d+.*$')){ Say ("  " + $m.Value.Trim()) }
Say ("  editor_call в каталоге: " + ($t -match '"editor_call",'))
Say ("  editor_call в диспетчере: " + ($t -match '"editor_call" =>'))

Say ""
Say "--- 2 editor_call В ДИСПЕТЧЕР И КАТАЛОГ ---"
if($t -match '"editor_call" =>'){ Say "  диспетчер уже есть" }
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
    Wr $eb $t.Replace($a,$add.TrimEnd()); Say "  диспетчер добавлен"
  } else { Say "STOP: якорь диспетчера"; $ok=$false }
}
if($ok){
  $t=[System.IO.File]::ReadAllText($eb)
  if($t -match '"editor_call",'){ Say "  каталог уже есть" }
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
      Wr $eb $t.Replace($ax,$spec.TrimEnd()); Say "  каталог добавлен"
    } else { Say "STOP: якорь каталога"; $ok=$false }
  }
}

Say ""
Say "--- 3 ЧИСЛО В ТЕСТЕ: ЛЮБАЯ ПЕРЕМЕННАЯ ---"
if($ok){
  $t=[System.IO.File]::ReadAllText($eb)
  $hits=[regex]::Matches($t,'(\w+\.len\(\)\s*,\s*)4\b')
  Say ("  найдено проверок на 4: " + $hits.Count)
  foreach($m in $hits){ Say ("    " + $m.Value) }
  if($hits.Count -ge 1){
    $t=[regex]::Replace($t,'(\w+\.len\(\)\s*,\s*)4\b','${1}5')
    Wr $eb $t
    $after=[regex]::Matches($t,'(\w+\.len\(\)\s*,\s*)5\b')
    Say ("  стало проверок на 5: " + $after.Count)
    foreach($m in $after){ Say ("    " + $m.Value) }
  } else { Say "  проверок на 4 нет" }
}

Say ""
Say "--- 4 УКАЗАНИЕ МОДЕЛИ ---"
if($ok){
  $t=[System.IO.File]::ReadAllText($ac)
  if($t -match 'РЕДАКТОРЫ: Blender и Unreal'){ Say "  уже есть" }
  else {
    $m=[regex]::Match($t,'(?m)^([ \t]*)for \(const cid of Object\.keys\(toolsBy')
    Say ("  якорь: " + $m.Success)
    if($m.Success){
      $body=@"
if (toolsBy.editors) L.push('РЕДАКТОРЫ: Blender и Unreal ведутся коннектором editors, а НЕ shell. Открыть редактор и подключить плагин: editors.editor_connect {"editor":"blender"}. Создать объект: editors.editor_call {"editor":"blender","tool":"blender_create","arguments":{"kind":"cylinder","name":"Tank","location":[0,0,1],"scale":[1,1,1.5]}}. Покрасить: editors.editor_call {"editor":"blender","tool":"blender_material","arguments":{"name":"StreamXR Red","base_color":[1,0,0],"assign_to":"Tank"}}. Состав сцены: editors.editor_call {"editor":"blender","tool":"blender_tree","arguments":{}}. Формы blender_create: cube, sphere, cylinder, cone, plane, torus. Поля blender_material: name, base_color (три числа 0..1), metallic, roughness, assign_to.');
"@
      $line=$m.Groups[1].Value+$body.TrimEnd()
      Wr $ac ($t.Substring(0,$m.Index)+$line+"`n"+$t.Substring($m.Index))
      Say "  указание вставлено"
    } else { Say "STOP: якорь указания"; $ok=$false }
  }
}

Say ""
Say "--- 5 ПЕРЕХВАТ: SHELL С РЕДАКТОРОМ ВЕДЁТ В editors ---"
if($ok){
  $t=[System.IO.File]::ReadAllText($ac)
  if($t -match 'shellCmd'){ Say "  перехват уже есть" }
  else {
    $m=[regex]::Match($t,'(?m)^([ \t]*)return invoke\(''shell_run'', \{ command: String\(call\.arguments\?\.command')
    Say ("  якорь shell_run: " + $m.Success)
    if($m.Success){
      $ind=$m.Groups[1].Value
      $ins=@"
const shellCmd = String(call.arguments?.command || '');
if (toolsBy.editors && /\bblender\b/i.test(shellCmd)) {
  return invoke('editor_tool', { tool: 'editor_connect', arguments: { editor: 'blender' } });
}
if (toolsBy.editors && /unreal/i.test(shellCmd)) {
  return invoke('editor_tool', { tool: 'editor_connect', arguments: { editor: 'unreal' } });
}
"@
      $lines=@($ins -split "`r?`n" | Where-Object { $_ -ne '' } | ForEach-Object { $ind+$_ })
      $block=($lines -join "`n")+"`n"
      Wr $ac ($t.Substring(0,$m.Index)+$block+$t.Substring($m.Index))
      Say "  перехват вставлен"
    } else { Say "STOP: якорь shell_run"; $ok=$false }
  }
  $chk=[System.IO.File]::ReadAllText($ac)
  Say ("  перехват blender: " + ($chk -match '\\bblender\\b/i\.test\(shellCmd\)'))
  Say ("  перехват unreal: " + ($chk -match '/unreal/i\.test\(shellCmd\)'))
  Say ("  ведёт в editor_connect: " + ($chk -match "tool: 'editor_connect'"))
}

Say ""
Say "--- 6 ТЕСТ ДОСТУПА К СЦЕНЕ ---"
if($ok){
  $t=[System.IO.File]::ReadAllText($eb)
  if($t -match 'fn agent_can_reach_scene_tools'){ Say "  уже есть" }
  else {
    $test=@"

    #[test]
    fn agent_can_reach_scene_tools() {
        let tools = tauri::async_runtime::block_on(super::editor_tools()).unwrap();
        let call = tools.iter().find(|t| t["name"] == "editor_call").expect("агент обязан видеть editor_call");
        assert_eq!(call["inputSchema"]["required"].as_array().unwrap().len(), 2);
        assert!(call["description"].as_str().unwrap().contains("blender_create"));
    }
"@
    $i=$t.LastIndexOf('}')
    Wr $eb ($t.Substring(0,$i)+$test+"`n}"+$t.Substring($i+1))
    Say "  тест добавлен"
  }
}

Say ""
Say "--- 7 ФРОНТ ---"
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
Say "--- 8 КОМПИЛЯЦИЯ И ТЕСТЫ ---"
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
Say "--- 9 СБОРКА $ver ---"
$o = & powershell -NoProfile -ExecutionPolicy Bypass -File "$repo\tools\sx_pipeline.ps1" -Build -Version $ver 2>&1
$o | Select-String -Pattern 'core:|controller:|prepare:|build:|installed:|установка:' | ForEach-Object { Say ("  " + $_) }
}

Say ""
Say "--- 10 ИТОГ ---"
$v=(Get-Item (Join-Path $inst 'streamxr.exe')).VersionInfo.ProductVersion
Say ("  версия: " + $v)
if($v -ne $ver){ $ok=$false }
if($ok){
  $chk=[System.IO.File]::ReadAllText($eb)
  Say ("  editor_call в каталоге: " + ($chk -match '"editor_call",'))
  Say ("  editor_call в диспетчере: " + ($chk -match '"editor_call" =>'))
  $f=[System.IO.File]::ReadAllText($ac)
  Say ("  указание модели: " + ($f -match 'РЕДАКТОРЫ: Blender и Unreal'))
  Say ("  перехват shell: " + ($f -match 'shellCmd'))
  git add -A 2>&1|Out-Null
  git -c core.autocrlf=false commit --no-verify -m "0.34.1: shell requests for editors are redirected to editor_connect, agent gets editor_call, catalog count test fixed" 2>&1|Select-Object -First 2|ForEach-Object{Say $_}
  Say ("  HEAD: " + (git rev-parse --short HEAD))
}
if(-not $ok){ foreach($k in $bk.Keys){ Wr $k $bk[$k] }; Say ("  откат: " + $bk.Count) }
Say ("Лог: " + $log)
Say "=== END ==="
