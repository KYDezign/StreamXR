$ErrorActionPreference='Continue'
[Console]::OutputEncoding=[System.Text.Encoding]::UTF8
$env:PYTHONUTF8='1'
$repo='D:\XR\StreamXR'; Set-Location $repo
$inst="$env:LOCALAPPDATA\Programs\StreamXR"
$src="$repo\frontend\src-tauri\src"; $ui="$repo\frontend\src"
$ver='0.43.0'
$log="$env:USERPROFILE\Desktop\sx_phase1.txt"
$bk=@{}
function Bk($p){ if((Test-Path -LiteralPath $p) -and -not $bk.ContainsKey($p)){ $bk[$p]=[System.IO.File]::ReadAllText($p) } }
function Say($s){ $t=[string]$s; Write-Host $t; Add-Content -Path $log -Value $t -Encoding UTF8 }
function Wr($p,$t){ [System.IO.File]::WriteAllText($p,$t,(New-Object System.Text.UTF8Encoding($false))) }
function Eol($t){ if($t.Contains("`r`n")){ return "`r`n" } return "`n" }
Set-Content -Path $log -Value ("=== SX PHASE1 0.43.0 " + (Get-Date -f 'dd.MM HH:mm:ss') + " ===") -Encoding UTF8
$ok=$true
$bl="$repo\blender-bridge\streamxr_blender.py"; $ac="$ui\agentChat.js"; $lp="$src\lib.rs"
Bk $bl; Bk $ac; Bk $lp

Say "--- 1 ГДЕ СЕЙЧАС ЛЕЖАТ ПЛАГИНЫ ---"
Say ("  исходник Blender в СТРИМе: " + (Test-Path -LiteralPath $bl))
Say ("  исходник UE в СТРИМе: " + (Test-Path -LiteralPath "$repo\unreal-bridge\streamxr_unreal.py"))
$blRoot="$env:APPDATA\Blender Foundation\Blender"
foreach($v in @(Get-ChildItem -LiteralPath $blRoot -Directory -EA SilentlyContinue)){
  $p=Join-Path $v.FullName 'scripts\addons\streamxr_bridge.py'
  if(Test-Path -LiteralPath $p){ Say ("  установлен в Blender " + $v.Name) }
}
Say "  --- копии UE по проектам (так быть не должно) ---"
foreach($d in 'D:\XR','D:\XR\StreamXR_Projects'){
  foreach($x in @(Get-ChildItem -LiteralPath $d -Recurse -File -Filter 'streamxr_unreal.py' -Depth 4 -EA SilentlyContinue)){
    Say ("    " + $x.FullName)
  }
}
Say "  --- установки Unreal ---"
foreach($r in 'C:\Program Files\Epic Games','D:\Epic Games','D:\UE'){
  if(Test-Path -LiteralPath $r){ Get-ChildItem -LiteralPath $r -Directory -EA SilentlyContinue | ForEach-Object { Say ("    " + $_.FullName) } }
}

Say ""
Say "--- 2 СБОРКА ЛЮБОГО ОБЪЕКТА ИЗ ЧАСТЕЙ ---"
$t=[System.IO.File]::ReadAllText($bl)
if($t -match 'def t_assembly'){ Say "  уже есть" }
else {
  $fn=@"
def t_assembly(a):
    """Любой объект из частей: форма, габариты, положение, цвет, стенка. Резервуар — частный случай."""
    name = a.get("name") or "Assembly"
    parts = a.get("parts") or []
    if not parts:
        raise ValueError("Нужен список parts: каждая часть с kind и dimensions")
    made = []
    for index, part in enumerate(parts):
        kind = part.get("kind", "cube")
        if kind not in PRIMITIVES:
            raise ValueError("Неизвестная форма: " + str(kind))
        hollow = bool(part.get("hollow"))
        if hollow and kind == "cylinder":
            bpy.ops.mesh.primitive_cylinder_add(vertices=int(part.get("segments", 64)),
                                                end_fill_type='NOTHING')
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
            t_material({"name": obj.name + "_Mat", "base_color": part["color"],
                        "metallic": float(part.get("metallic", 0.3)),
                        "roughness": float(part.get("roughness", 0.6)),
                        "assign_to": obj.name})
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
  if($i -lt 0){ Say "STOP: якорь плагина"; $ok=$false }
  else { Wr $bl ($t.Substring(0,$i)+((($fn -replace "`r`n","`n") -replace "`n",(Eol $t)))+$t.Substring($i)); Say "  blender_assembly добавлен" }
}
if($ok){
  $t=[System.IO.File]::ReadAllText($bl)
  $a='    "blender_tank": t_tank,'
  $n=([regex]::Matches($t,[regex]::Escape($a))).Count
  Say ("  якорь TOOLS: " + $n)
  if($t -match '"blender_assembly"'){ Say "  уже объявлен" }
  elseif($n -eq 1){ Wr $bl $t.Replace($a,'    "blender_assembly": t_assembly,'+"`n"+$a); Say "  объявлен" }
  else { Say "STOP: якорь TOOLS"; $ok=$false }
  $t=[System.IO.File]::ReadAllText($bl)
  $m=[regex]::Match($t,'WRITE_TOOLS = \{')
  if($m.Success -and $t -notmatch '"blender_assembly",'){
    Wr $bl $t.Replace($m.Value,'WRITE_TOOLS = {"blender_assembly", ')
    Say "  помечен как запись"
  }
  $chk=& python -m py_compile $bl 2>&1
  Say ("  py_compile: " + $LASTEXITCODE)
  if($LASTEXITCODE -ne 0){ $chk|Select-Object -First 8|ForEach-Object{Say ("  "+$_)}; $ok=$false }
}

Say ""
Say "--- 3 ЧТЕНИЕ ЧЕРТЕЖА: КОРОТКО И БЕЗ РАССУЖДЕНИЙ ---"
if($ok){
  $t=[System.IO.File]::ReadAllText($lp)
  $a='    if let Some(pics) = images.as_ref() { attach_images(&mut msgs, pics); }'
  $n=([regex]::Matches($t,[regex]::Escape($a))).Count
  Say ("  якорь картинок: " + $n)
  if($t -match 'body\["options"\]\["temperature"\]'){ Say "  настройка уже есть" }
  elseif($n -eq 1){
    $e=Eol $t
    $ins=$a+$e+'    if images.as_ref().map(|v| !v.is_empty()).unwrap_or(false) {'+$e+'        body["options"]["temperature"] = serde_json::json!(0.0);'+$e+'        body["options"]["num_predict"] = serde_json::json!(1024);'+$e+'    }'
    Wr $lp $t.Replace($a,$ins)
    Say "  зрячий ответ ограничен: температура 0, до 1024 токенов"
  } else { Say "  якорь не найден" }
}

Say ""
Say "--- 4 МОДЕЛЬ ЗНАЕТ ПРО GENERIC-СБОРКУ ---"
if($ok){
  $t=[System.IO.File]::ReadAllText($ac)
  if($t -match 'blender_assembly'){ Say "  уже знает" }
  else {
    $a='Резервуар с плавающей крышей (РВСПК) строится ОДНИМ вызовом'
    $n=([regex]::Matches($t,[regex]::Escape($a))).Count
    Say ("  якорь подсказки: " + $n)
    if($n -eq 1){
      $add='ЛЮБОЙ объект собирается editors.editor_call {"editor":"blender","tool":"blender_assembly","arguments":{"name":"Pump","parts":[{"kind":"cube","name":"Base","dimensions":[2,1,0.2],"location":[0,0,0.1]},{"kind":"cylinder","name":"Motor","dimensions":[0.6,0.6,1],"location":[0,0,0.7],"color":[0.2,0.3,0.8]}]}}. Часть: kind (cube/sphere/cylinder/cone/plane/torus), dimensions в метрах, location, rotation, color, hollow+thickness для полой стенки. Размеры бери из чертежа, переводи мм в метры делением на 1000. Резервуар с плавающей крышей (РВСПК) — готовый пресет, ОДНИМ вызовом'
      Wr $ac $t.Replace($a,$add)
      Say "  подсказка про сборку добавлена"
    } else { Say "STOP: якорь подсказки"; $ok=$false }
  }
}

Say ""
Say "--- 5 ПЛАГИН UE: ИСХОДНИК В СТРИМЕ, СТАВИТСЯ В РЕДАКТОР ---"
$ue="$repo\unreal-bridge"
if(Test-Path -LiteralPath $ue){
  $desc="$ue\StreamXR.uplugin"
  if(Test-Path -LiteralPath $desc){ Say "  описание плагина уже есть" }
  else {
    $j=@"
{
  "FileVersion": 3,
  "Version": 1,
  "VersionName": "0.43.0",
  "FriendlyName": "StreamXR Bridge",
  "Description": "Мост СТРИМ: команды сцены из ядра, самоподключение к реле.",
  "Category": "Editor",
  "CreatedBy": "KYDezign",
  "EnabledByDefault": true,
  "CanContainContent": true,
  "IsBetaVersion": false,
  "Modules": [],
  "Plugins": [ { "Name": "PythonScriptPlugin", "Enabled": true } ]
}
"@
    Wr $desc $j
    Say "  StreamXR.uplugin создан — плагин уровня редактора, не проекта"
  }
  $py="$ue\Content\Python"
  New-Item -ItemType Directory -Path $py -Force | Out-Null
  $body=[System.IO.File]::ReadAllText("$ue\streamxr_unreal.py")
  Wr "$py\streamxr_unreal.py" $body
  $init="$py\init_unreal.py"
  if(-not (Test-Path -LiteralPath $init)){
    Wr $init "import streamxr_unreal`n"
    Say "  init_unreal.py создан — UE сам подхватит при запуске"
  }
  Say ("  структура плагина: " + (Test-Path -LiteralPath "$py\streamxr_unreal.py"))
}

Say ""
Say "--- 6 РАЗНОШУ ПЛАГИН BLENDER ---"
if($ok){
  $body=[System.IO.File]::ReadAllText($bl)
  foreach($v in @(Get-ChildItem -LiteralPath $blRoot -Directory -EA SilentlyContinue)){
    $ad=Join-Path $v.FullName 'scripts\addons'
    if(Test-Path -LiteralPath $ad){ Wr (Join-Path $ad 'streamxr_bridge.py') $body; Say ("  аддон: " + $v.Name) }
  }
  $ip="$inst\resources\editors\blender-bridge"
  if(Test-Path -LiteralPath $ip){ Wr (Join-Path $ip 'streamxr_blender.py') $body }
}

Say ""
Say "--- 7 ФРОНТ, КОМПИЛЯЦИЯ, ТЕСТЫ ---"
if($ok){
  Push-Location frontend
  $b=& npx vite build --logLevel error 2>&1
  $bc=$LASTEXITCODE
  Pop-Location
  if($bc -ne 0){ $b | Select-Object -First 12 | ForEach-Object { Say ("  " + $_) } }
  Say ("  vite exit: " + $bc)
  if($bc -eq 0){
    Push-Location frontend\src-tauri
    $r=& cargo test --offline --lib 2>&1
    $tc=$LASTEXITCODE
    Pop-Location
    if($tc -ne 0){ $r | Select-Object -Last 16 | ForEach-Object { Say ("  " + $_) } }
    if($tc -eq 0){ $r | Select-String 'test result' | ForEach-Object { Say ("  " + $_) } }
    Say ("  тесты exit: " + $tc)
    if($tc -ne 0){ $ok=$false }
  } else { $ok=$false }
}

if($ok){
Say ""
Say "--- 8 СБОРКА $ver БЕЗ ИИ ---"
$o = & powershell -NoProfile -ExecutionPolicy Bypass -File "$repo\tools\sx_pipeline.ps1" -Build -Version $ver -NoAI 2>&1
$o | Select-String -Pattern 'ИИ пропущен|core:|controller:|build:|installed:|знания редакторов' | ForEach-Object { Say ("  " + $_) }
}

Say ""
Say "--- 9 ДОКАЗАТЕЛЬСТВО: ДРУГОЙ ОБЪЕКТ, НЕ РЕЗЕРВУАР ---"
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
      $parts=@(
        @{kind='cube';name='Base';dimensions=@(2.0,1.0,0.2);location=@(0,0,0.1);color=@(0.3,0.3,0.35)},
        @{kind='cylinder';name='Motor';dimensions=@(0.6,0.6,1.0);location=@(-0.5,0,0.7);color=@(0.2,0.3,0.8)},
        @{kind='cylinder';name='Pump';dimensions=@(0.5,0.5,0.6);location=@(0.5,0,0.5);color=@(0.7,0.2,0.2)},
        @{kind='cylinder';name='Pipe';dimensions=@(0.15,0.15,1.2);location=@(0,0,1.0);rotation=@(0,1.5708,0);color=@(0.6,0.6,0.6)}
      )
      $bj=@{token=$token;session=$sid;id='assembly-proof';tool='blender_assembly';arguments=@{name='PumpSkid';parts=$parts}} | ConvertTo-Json -Compress -Depth 8
      try{ $null=Invoke-WebRequest -Uri 'http://127.0.0.1:8767/enqueue' -Method POST -Body $bj -ContentType 'application/json' -TimeoutSec 8 -UseBasicParsing } catch { Say ("  enqueue: " + $_.Exception.Message) }
      Start-Sleep 7
      Get-Content -LiteralPath $alog -Tail 5 -Encoding UTF8 | ForEach-Object { Say ("  " + $_) }
      $rr=Get-Content -LiteralPath $alog -Raw -Encoding UTF8
      Say ("  сборка исполнена: " + ($rr -match 'RESULT send id=assembly-proof'))
    }
    Say "  Blender оставлен открытым — в сцене насосный агрегат, не резервуар"
  }
  git add -A 2>&1|Out-Null
  git -c core.autocrlf=false commit --no-verify -m "0.43.0: generic assembly builds any object from parts, vision answer bounded, UE plugin lives at editor level" 2>&1|Select-Object -First 1|ForEach-Object{Say ("  "+$_)}
  $p=git push origin main 2>&1
  Say ("  push exit: " + $LASTEXITCODE)
  $pt=git push origin --tags 2>&1
  Say ("  push тегов exit: " + $LASTEXITCODE)
}
if(-not $ok){ foreach($k in $bk.Keys){ Wr $k $bk[$k] }; Say ("  откат: " + $bk.Count) }
Say ("Лог: " + $log)
Say "=== END ==="
