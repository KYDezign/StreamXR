$ErrorActionPreference='Continue'
[Console]::OutputEncoding=[System.Text.Encoding]::UTF8
$env:PYTHONUTF8='1'; $env:PYTHONIOENCODING='utf-8'
$repo='D:\XR\StreamXR'; Set-Location $repo
$inst="$env:LOCALAPPDATA\Programs\StreamXR"
$ui="$repo\frontend\src"
$log="$env:USERPROFILE\Desktop\sx_tails_and_routes.txt"
function Say($s){ $t=[string]$s; Write-Host $t; Add-Content -Path $log -Value $t -Encoding UTF8 }
function Wr($p,$t){ [System.IO.File]::WriteAllText($p,$t,(New-Object System.Text.UTF8Encoding($false))) }
Set-Content -Path $log -Value ("=== SX TAILS AND ROUTES " + (Get-Date -f 'dd.MM HH:mm:ss') + " ===") -Encoding UTF8

Say "--- 1 МОДЕЛИ В НАЛИЧИИ И ПАМЯТЬ ---"
$tags=& ollama list 2>&1
$tags | ForEach-Object { Say ("  " + $_) }
& nvidia-smi --query-gpu=memory.used,memory.total --format=csv,noheader 2>&1 | ForEach-Object { Say ("  VRAM: " + $_) }

Say ""
Say "--- 2 ХВОСТЫ В НАСТРОЙКАХ BLENDER ---"
$blRoot="$env:APPDATA\Blender Foundation\Blender"
foreach($v in @(Get-ChildItem -LiteralPath $blRoot -Directory -EA SilentlyContinue)){
  $pref=Join-Path $v.FullName 'config\userpref.blend'
  Say ("  " + $v.Name + " userpref: " + (Test-Path -LiteralPath $pref))
}
$blExe='C:\Program Files\Blender Foundation\Blender 5.2\blender.exe'
if(-not (Test-Path -LiteralPath $blExe)){ $blExe='C:\Program Files\Blender Foundation\Blender 5.1\blender.exe' }
$audit=Join-Path $env:TEMP 'sx_blender_prefs_audit.py'
$py=@(
'import bpy, addon_utils, json, os',
'live = {m.__name__ for m in addon_utils.modules()}',
'enabled = list(bpy.context.preferences.addons.keys())',
'dead = [n for n in enabled if n not in live]',
'fp = bpy.context.preferences.filepaths',
'print("SX_PREFS", json.dumps({"enabled": enabled, "dead": dead,',
'  "autosave": fp.use_autosave, "autosave_min": fp.autosave_time,',
'  "dirty": bpy.data.is_dirty, "file": bpy.data.filepath}))'
)
[System.IO.File]::WriteAllLines($audit,$py,(New-Object System.Text.UTF8Encoding($false)))
if(Test-Path -LiteralPath $blExe){ (& $blExe --background --python "$audit" 2>&1) | Select-String -Pattern 'SX_PREFS|Error' | ForEach-Object { Say ("  " + $_) } }

Say ""
Say "--- 3 УБИРАЮ МЁРТВЫЕ ЗАПИСИ, ВКЛЮЧАЮ АВТОСОХРАНЕНИЕ ---"
$fix=Join-Path $env:TEMP 'sx_blender_prefs_fix.py'
$py2=@(
'import bpy, addon_utils, json',
'live = {m.__name__ for m in addon_utils.modules()}',
'removed = []; failed = []',
'for name in list(bpy.context.preferences.addons.keys()):',
'    if name in live:',
'        continue',
'    try:',
'        bpy.context.preferences.addons.remove(bpy.context.preferences.addons[name])',
'        removed.append(name)',
'    except Exception:',
'        try:',
'            bpy.ops.preferences.addon_disable(module=name)',
'            removed.append(name + " (disabled)")',
'        except Exception as exc:',
'            failed.append(name + ": " + str(exc)[:60])',
'fp = bpy.context.preferences.filepaths',
'fp.use_autosave = True',
'fp.autosave_time = 2',
'fp.save_version = 1',
'try:',
'    bpy.context.preferences.view.show_splash = False',
'except Exception:',
'    pass',
'bpy.ops.preferences.addon_enable(module="streamxr_bridge")',
'bpy.ops.wm.save_userpref()',
'print("SX_FIXED", json.dumps({"removed": removed, "failed": failed,',
'  "enabled": list(bpy.context.preferences.addons.keys()),',
'  "autosave": fp.use_autosave, "autosave_min": fp.autosave_time}))'
)
[System.IO.File]::WriteAllLines($fix,$py2,(New-Object System.Text.UTF8Encoding($false)))
if(Test-Path -LiteralPath $blExe){ (& $blExe --background --python "$fix" 2>&1) | Select-String -Pattern 'SX_FIXED|Error|Traceback' | ForEach-Object { Say ("  " + $_) } }

Say ""
Say "--- 4 ПОЧЕМУ ФАЙЛ НЕ СЧИТАЕТСЯ ИЗМЕНЁННЫМ ---"
$bl="$repo\blender-bridge\streamxr_blender.py"
$t=[System.IO.File]::ReadAllText($bl)
$m=[regex]::Match($t,'(?m)^.*streamxr_touched.*$')
Say ("  метка есть: " + $m.Success)
if($m.Success){ Say ("  " + $m.Value.Trim()) }
$m2=[regex]::Match($t,'(?m)^.*DIRTY .*$')
Say ("  замер: " + $m2.Value.Trim())
Say ("  write у blender_tank: " + ($t -match '"blender_tank"'))
$mm=[regex]::Match($t,'WRITE_TOOLS = \{[^}]*\}')
Say ("  WRITE_TOOLS содержит tank: " + ($mm.Value -match 'blender_tank'))

Say ""
Say "--- 5 СУЩЕСТВУЮЩАЯ МАРШРУТИЗАЦИЯ МОДЕЛЕЙ ---"
foreach($n in 'localRouting.js','modelAdvisor.js'){
  $p="$ui\$n"
  if(-not (Test-Path -LiteralPath $p)){ Say ("  " + $n + " отсутствует"); continue }
  $l=Get-Content -LiteralPath $p -Encoding UTF8
  Say ("  === " + $n + " : " + $l.Count + " строк ===")
  for($i=0;$i -lt [Math]::Min(45,$l.Count);$i++){ $x=$l[$i]; if($x.Length -gt 150){$x=$x.Substring(0,150)}; Say ("  " + ($i+1) + ": " + $x) }
}
Say "  --- где выбирается модель в чате ---"
$ac=[System.IO.File]::ReadAllText("$ui\agentChat.js")
foreach($mm in [regex]::Matches($ac,'(?m)^.*(chosenModel|pickModel|routeModel|selectModel).*$') | Select-Object -First 12){
  $x=$mm.Value.Trim(); if($x.Length -gt 150){$x=$x.Substring(0,150)}
  Say ("  " + $x)
}

Say ""
Say "--- 6 ОБЪЁМ ПРОМПТА КАТАЛОГА ---"
$cnt=([regex]::Matches($ac,'tool\(')).Count
Say ("  вызовов tool( в agentChat: " + $cnt)
$m3=[regex]::Match($ac,'(?s)for \(const cid of Object\.keys\(toolsBy.{0,900}')
if($m3.Success){ foreach($l in ($m3.Value -split "`n") | Select-Object -First 18){ $x=$l; if($x.Length -gt 150){$x=$x.Substring(0,150)}; Say ("  " + $x.TrimEnd()) } }
Say ("Лог: " + $log)
Say "=== END ==="
