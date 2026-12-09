$ErrorActionPreference='Continue'
[Console]::OutputEncoding=[System.Text.Encoding]::UTF8
$env:PYTHONUTF8='1'; $env:PYTHONIOENCODING='utf-8'
$repo='D:\XR\StreamXR'; Set-Location $repo
$inst="$env:LOCALAPPDATA\Programs\StreamXR"
$src="$repo\frontend\src-tauri\src"; $ui="$repo\frontend\src"
$ver='0.34.1'
$log="$env:USERPROFILE\Desktop\sx_editors_route_b.txt"
$bk=@{}
function Bk($p){ if((Test-Path -LiteralPath $p) -and -not $bk.ContainsKey($p)){ $bk[$p]=[System.IO.File]::ReadAllText($p) } }
function Say($s){ $t=[string]$s; Write-Host $t; Add-Content -Path $log -Value $t -Encoding UTF8 }
function Wr($p,$t){ [System.IO.File]::WriteAllText($p,$t,(New-Object System.Text.UTF8Encoding($false))) }
Set-Content -Path $log -Value ("=== SX EDITORS ROUTE B 0.34.1 " + (Get-Date -f 'dd.MM HH:mm:ss') + " ===") -Encoding UTF8
$ok=$true
$eb="$src\editor_bridge.rs"; $ac="$ui\agentChat.js"
Bk $eb; Bk $ac

Say "--- 1 ФАКТИЧЕСКАЯ СТРОКА ПРОВЕРКИ ЧИСЛА ---"
$t=[System.IO.File]::ReadAllText($eb)
foreach($m in [regex]::Matches($t,'(?m)^.*tools\.len\(\).*$')){ Say ("  " + $m.Value.Trim()) }
Say ("  editor_call в каталоге: " + ($t -match '"editor_call",'))
Say ("  editor_call в диспетчере: " + ($t -match '"editor_call" =>'))
$at=[System.IO.File]::ReadAllText($ac)
Say ("  указание модели: " + ($at -match 'РЕДАКТОРЫ: Blender и Unreal'))
Say "  --- условие прунинга каталога ---"
$l=Get-Content -LiteralPath $ac -Encoding UTF8
for($i=0;$i -lt $l.Count;$i++){
  if($l[$i] -match "!\['core', 'backlog'\]"){
    $s=[Math]::Max(0,$i-6); $e=[Math]::Min($i+2,$l.Count-1)
    for($k=$s;$k -le $e;$k++){ $x=$l[$k]; if($x.Length -gt 150){$x=$x.Substring(0,150)}; Say ("  " + ($k+1) + ": " + $x) }
  }
}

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
Say "--- 3 ЧИСЛО ИНСТРУМЕНТОВ В СТАРОМ ТЕСТЕ (толерантно) ---"
if($ok){
  $t=[System.IO.File]::ReadAllText($eb)
  $before=([regex]::Matches($t,'assert_eq!\(tools\.len\(\),\s*4')).Count
  Say ("  найдено ожиданий 4: " + $before)
  if($before -ge 1){
    $t=[regex]::Replace($t,'(assert_eq!\(tools\.len\(\),\s*)4','${1}5')
    Wr $eb $t
    $after=([regex]::Matches($t,'assert_eq!\(tools\.len\(\),\s*5')).Count
    Say ("  стало ожиданий 5: " + $after)
    if($after -lt 1){ Say "STOP: число не обновлено"; $ok=$false }
  } else { Say "  ожидание уже не 4" }
  foreach($m in [regex]::Matches($t,'(?m)^.*tools\.len\(\).*$')){ Say ("  " + $m.Value.Trim()) }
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
if (toolsBy.editors) L.push('РЕДАКТОРЫ: Blender и Unreal ведутся коннектором editors, а НЕ shell. Запускать редакторы через shell_run запрещено — команда не пройдёт белый список. Открыть редактор и подключить плагин: editors.editor_connect {"editor":"blender"}. Создать объект: editors.editor_call {"editor":"blender","tool":"blender_create","arguments":{"kind":"cylinder","name":"Tank","location":[0,0,1],"scale":[1,1,1.5]}}. Покрасить: editors.editor_call {"editor":"blender","tool":"blender_material","arguments":{"name":"StreamXR Red","base_color":[1,0,0],"assign_to":"Tank"}}. Состав сцены: editors.editor_call {"editor":"blender","tool":"blender_tree","arguments":{}}. Формы blender_create: cube, sphere, cylinder, cone, plane, torus. Поля blender_material: name, base_color (три числа 0..1), metallic, roughness, assign_to.');
"@
      $line=$m.Groups[1].Value+$body.TrimEnd()
      Wr $ac ($t.Substring(0,$m.Index)+$line+"`n"+$t.Substring($m.Index))
      Say "  указание вставлено"
    } else { Say "STOP: якорь указания"; $ok=$false }
  }
}

Say ""
Say "--- 5 ТЕСТ ДОСТУПА К СЦЕНЕ ---"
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
Say "--- 6 ФРОНТ ---"
if($ok){
  Push-Location frontend
  $b=& npx vite build --logLevel error 2>&1
  $bc=$LASTEXITCODE
  Pop-Location
  if($bc -ne 0){ $b | Select-Object -First 12 | ForEach-Object { Say ("  " + $_) } }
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
  Say ("  указание модели: " + ([System.IO.File]::ReadAllText($ac) -match 'РЕДАКТОРЫ: Blender и Unreal'))
  git add -A 2>&1|Out-Null
  git -c core.autocrlf=false commit --no-verify -m "0.34.1: editor_call reachable by agent, prompt forbids shell for editors, catalog count test updated" 2>&1|Select-Object -First 2|ForEach-Object{Say $_}
  Say ("  HEAD: " + (git rev-parse --short HEAD))
}
if(-not $ok){ foreach($k in $bk.Keys){ Wr $k $bk[$k] }; Say ("  откат: " + $bk.Count) }
Say ("Лог: " + $log)
Say "=== END ==="
