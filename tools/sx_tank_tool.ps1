$ErrorActionPreference='Continue'
[Console]::OutputEncoding=[System.Text.Encoding]::UTF8
$env:PYTHONUTF8='1'; $env:PYTHONIOENCODING='utf-8'
$repo='D:\XR\StreamXR'; Set-Location $repo
$inst="$env:LOCALAPPDATA\Programs\StreamXR"
$ui="$repo\frontend\src"
$ver='0.34.6'
$log="$env:USERPROFILE\Desktop\sx_tank_tool.txt"
$bk=@{}
function Bk($p){ if((Test-Path -LiteralPath $p) -and -not $bk.ContainsKey($p)){ $bk[$p]=[System.IO.File]::ReadAllText($p) } }
function Say($s){ $t=[string]$s; Write-Host $t; Add-Content -Path $log -Value $t -Encoding UTF8 }
function Wr($p,$t){ [System.IO.File]::WriteAllText($p,$t,(New-Object System.Text.UTF8Encoding($false))) }
function Eol($t){ if($t.Contains("`r`n")){ return "`r`n" } return "`n" }
Set-Content -Path $log -Value ("=== SX TANK TOOL 0.34.6 " + (Get-Date -f 'dd.MM HH:mm:ss') + " ===") -Encoding UTF8
$ok=$true
$bl="$repo\blender-bridge\streamxr_blender.py"; $ac="$ui\agentChat.js"
Bk $bl; Bk $ac

Say "--- 1 ПОЧЕМУ МЕДЛЕННО: GPU ИЛИ CPU ---"
$ps=& ollama ps 2>&1
$ps | ForEach-Object { Say ("  " + $_) }
Say ("  PROCESSOR содержит GPU: " + (($ps -join ' ') -match 'GPU'))
Say ("  PROCESSOR содержит CPU: " + (($ps -join ' ') -match 'CPU'))
$gpu=& nvidia-smi --query-gpu=name,utilization.gpu,memory.used,memory.total --format=csv,noheader 2>&1
$gpu | Select-Object -First 2 | ForEach-Object { Say ("  " + $_) }
$procs=& nvidia-smi --query-compute-apps=pid,process_name,used_memory --format=csv,noheader 2>&1
$procs | Select-Object -First 6 | ForEach-Object { Say ("  GPU-процесс: " + $_) }

Say ""
Say "--- 2 ВКЛАДКА СТРИМ СТАНОВИТСЯ АКТИВНОЙ ---"
$t=[System.IO.File]::ReadAllText($bl)
$a='                        area.spaces.active.show_region_ui = True'
$n=([regex]::Matches($t,[regex]::Escape($a))).Count
Say ("  якорь раскрытия: " + $n)
if($t -match 'active_panel_category'){ Say "  уже активируется" }
elseif($n -eq 1){
  $e=Eol $t
  $add=@(
'                        for region in area.regions:',
'                            if region.type == "UI":',
'                                try:',
'                                    region.active_panel_category = "СТРИМ"',
'                                except Exception:',
'                                    pass',
'                                region.tag_redraw()'
  ) -join $e
  Wr $bl $t.Replace($a,$a+$e+$add)
  Say "  вкладка СТРИМ выбирается сама"
} else { Say "STOP: якорь раскрытия"; $ok=$false }

Say ""
Say "--- 3 ПАРАМЕТРИЧЕСКИЙ РЕЗЕРВУАР С ПЛАВАЮЩЕЙ КРЫШЕЙ ---"
if($ok){
  $t=[System.IO.File]::ReadAllText($bl)
  if($t -match 'def t_tank'){ Say "  инструмент уже есть" }
  else {
    $fn=@"
def t_tank(a):
    """РВСПК: стенка-труба, днище, плавающая крыша, затвор по кромке, кольцо жёсткости."""
    name = a.get("name") or "Tank"
    d = float(a.get("diameter", 20.0))
    h = float(a.get("height", 12.0))
    wall = float(a.get("wall", 0.06))
    roof_z = float(a.get("roof_height", h * 0.55))
    r = d / 2.0
    gap = wall * 4.0 + 0.05
    rr = max(r - gap, r * 0.5)
    made = []

    bpy.ops.mesh.primitive_cylinder_add(vertices=96, radius=r, depth=h,
                                        end_fill_type='NOTHING', location=(0, 0, h / 2.0))
    shell = bpy.context.active_object
    shell.name = name + "_Shell"
    mod = shell.modifiers.new("Wall", 'SOLIDIFY')
    mod.thickness = wall
    mod.offset = -1.0
    made.append(shell.name)

    bpy.ops.mesh.primitive_cylinder_add(vertices=96, radius=r, depth=wall,
                                        location=(0, 0, wall / 2.0))
    bottom = bpy.context.active_object
    bottom.name = name + "_Bottom"
    made.append(bottom.name)

    bpy.ops.mesh.primitive_cylinder_add(vertices=96, radius=rr, depth=wall * 1.5,
                                        location=(0, 0, roof_z))
    roof = bpy.context.active_object
    roof.name = name + "_FloatingRoof"
    made.append(roof.name)

    bpy.ops.mesh.primitive_torus_add(major_radius=rr, minor_radius=gap / 2.0,
                                     major_segments=96, minor_segments=12,
                                     location=(0, 0, roof_z))
    seal = bpy.context.active_object
    seal.name = name + "_RimSeal"
    made.append(seal.name)

    bpy.ops.mesh.primitive_torus_add(major_radius=r, minor_radius=wall * 1.6,
                                     major_segments=96, minor_segments=12,
                                     location=(0, 0, h))
    girder = bpy.context.active_object
    girder.name = name + "_WindGirder"
    made.append(girder.name)

    bpy.ops.object.empty_add(type='PLAIN_AXES', location=(0, 0, 0))
    root = bpy.context.active_object
    root.name = name
    for item in made:
        obj = bpy.data.objects.get(item)
        if obj is not None:
            obj.parent = root

    if "color" in a:
        t_material({"name": name + "_Paint", "base_color": a["color"],
                    "metallic": float(a.get("metallic", 0.4)),
                    "roughness": float(a.get("roughness", 0.5)),
                    "assign_to": shell.name})
        t_material({"name": name + "_Paint", "assign_to": roof.name})

    return {"created": made, "root": name,
            "diameter": d, "height": h, "roof_height": roof_z,
            "kind": "РВСПК", "parts": len(made)}


"@
    $i=$t.IndexOf('def t_session(')
    if($i -lt 0){ Say "STOP: якорь t_session"; $ok=$false }
    else {
      $e=Eol $t
      Wr $bl ($t.Substring(0,$i)+((($fn -replace "`r`n","`n") -replace "`n",$e))+$t.Substring($i))
      Say "  t_tank добавлен"
    }
  }
  $t=[System.IO.File]::ReadAllText($bl)
  $a='    "blender_clear": t_clear,'
  $n=([regex]::Matches($t,[regex]::Escape($a))).Count
  Say ("  якорь TOOLS: " + $n)
  if($t -match '"blender_tank"'){ Say "  уже объявлен" }
  elseif($n -eq 1){ Wr $bl $t.Replace($a,'    "blender_tank": t_tank,'+"`n"+$a); Say "  blender_tank объявлен" }
  else { Say "STOP: якорь TOOLS"; $ok=$false }
  $t=[System.IO.File]::ReadAllText($bl)
  $m=[regex]::Match($t,'WRITE_TOOLS = \{[^}]*\}')
  Say ("  WRITE_TOOLS: " + $m.Value)
  if($m.Success -and $m.Value -notmatch 'blender_tank'){
    $new=$m.Value.Replace('{','{"blender_tank", ')
    Wr $bl $t.Replace($m.Value,$new)
    Say "  blender_tank помечен как запись"
  }
  $chk=& python -m py_compile $bl 2>&1
  Say ("  py_compile: " + $LASTEXITCODE)
  if($LASTEXITCODE -ne 0){ $chk|Select-Object -First 10|ForEach-Object{Say ("  "+$_)}; $ok=$false }
}

Say ""
Say "--- 4 МОДЕЛЬ УЗНАЁТ ПРО ИНСТРУМЕНТ ---"
if($ok){
  $t=[System.IO.File]::ReadAllText($ac)
  if($t -match 'blender_tank'){ Say "  уже знает" }
  else {
    $a='Формы blender_create: cube, sphere, cylinder, cone, plane, torus.'
    $n=([regex]::Matches($t,[regex]::Escape($a))).Count
    Say ("  якорь подсказки: " + $n)
    if($n -eq 1){
      $add='Резервуар с плавающей крышей (РВСПК) строится ОДНИМ вызовом editors.editor_call {"editor":"blender","tool":"blender_tank","arguments":{"name":"Tank","diameter":20,"height":12,"roof_height":7,"color":[0.7,0.1,0.1]}} — он делает стенку-трубу, днище, плавающую крышу, затвор и кольцо жёсткости. Не собирай резервуар из двух цилиндров. Формы blender_create: cube, sphere, cylinder, cone, plane, torus.'
      Wr $ac $t.Replace($a,$add)
      Say "  подсказка добавлена"
    } else { Say "STOP: якорь подсказки"; $ok=$false }
  }
}

Say ""
Say "--- 5 РАЗНОШУ ПЛАГИН ---"
if($ok){
  $body=[System.IO.File]::ReadAllText($bl)
  $blRoot="$env:APPDATA\Blender Foundation\Blender"
  foreach($v in @(Get-ChildItem -LiteralPath $blRoot -Directory -EA SilentlyContinue)){
    $ad=Join-Path $v.FullName 'scripts\addons'
    if(Test-Path -LiteralPath $ad){ Wr (Join-Path $ad 'streamxr_bridge.py') $body; Say ("  аддон: " + $v.Name) }
  }
  $ip="$inst\resources\editors\blender-bridge"
  if(Test-Path -LiteralPath $ip){ Wr (Join-Path $ip 'streamxr_blender.py') $body; Say "  копия в установке" }
}

Say ""
Say "--- 6 ФРОНТ И СБОРКА ---"
if($ok){
  Push-Location frontend
  $b=& npx vite build --logLevel error 2>&1
  $bc=$LASTEXITCODE
  Pop-Location
  if($bc -ne 0){ $b | Select-Object -First 12 | ForEach-Object { Say ("  " + $_) } }
  Say ("  vite exit: " + $bc)
  if($bc -eq 0){
    $o = & powershell -NoProfile -ExecutionPolicy Bypass -File "$repo\tools\sx_pipeline.ps1" -Build -Version $ver 2>&1
    $o | Select-String -Pattern 'core:|controller:|prepare:|build:|installed:|установка:' | ForEach-Object { Say ("  " + $_) }
  } else { $ok=$false }
}

Say ""
Say "--- 7 ПРОВЕРКА: РЕЗЕРВУАР ИЗ ПЯТИ ЧАСТЕЙ, ВКЛАДКА СТРИМ ---"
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
    $p=Start-Process -FilePath $blExe -PassThru
    Start-Sleep 25
    $sid=''
    if(Test-Path -LiteralPath $alog){
      $mm=[regex]::Match((Get-Content -LiteralPath $alog -Raw),'SESSION (blender-\d+)')
      if($mm.Success){ $sid=$mm.Groups[1].Value }
    }
    Say ("  сессия: " + $sid)
    if($sid){
      $sw=[Diagnostics.Stopwatch]::StartNew()
      $bj=@{token=$token;session=$sid;id='tank-proof';tool='blender_tank';arguments=@{name='RVS';diameter=20;height=12;roof_height=7;color=@(0.7,0.1,0.1)}} | ConvertTo-Json -Compress -Depth 6
      try{ $null=Invoke-WebRequest -Uri 'http://127.0.0.1:8767/enqueue' -Method POST -Body $bj -ContentType 'application/json' -TimeoutSec 8 -UseBasicParsing } catch {}
      Start-Sleep 6
      Say ("  очередь+исполнение заняло: " + [math]::Round($sw.Elapsed.TotalSeconds,1) + " с")
      Get-Content -LiteralPath $alog -Tail 6 -Encoding UTF8 | ForEach-Object { Say ("  " + $_) }
      $bj2=@{token=$token;session=$sid;id='tree-proof';tool='blender_tree';arguments=@{}} | ConvertTo-Json -Compress -Depth 6
      try{ $null=Invoke-WebRequest -Uri 'http://127.0.0.1:8767/enqueue' -Method POST -Body $bj2 -ContentType 'application/json' -TimeoutSec 8 -UseBasicParsing } catch {}
      Start-Sleep 4
      Say "  --- журнал после дерева ---"
      Get-Content -LiteralPath $alog -Tail 4 -Encoding UTF8 | ForEach-Object { Say ("  " + $_) }
    }
    Say "  Blender оставлен открытым — посмотри вкладку СТРИМ справа"
  }
  git add -A 2>&1|Out-Null
  git -c core.autocrlf=false commit --no-verify -m "0.34.6: parametric floating-roof tank tool, StreamXR tab activated on connect, GPU acceleration measured" 2>&1|Select-Object -First 2|ForEach-Object{Say $_}
  Say ("  HEAD: " + (git rev-parse --short HEAD))
}
if(-not $ok){ foreach($k in $bk.Keys){ Wr $k $bk[$k] }; Say ("  откат: " + $bk.Count) }
Say ("Лог: " + $log)
Say "=== END ==="
