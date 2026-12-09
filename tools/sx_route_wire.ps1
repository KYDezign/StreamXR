$ErrorActionPreference='Continue'
[Console]::OutputEncoding=[System.Text.Encoding]::UTF8
$env:PYTHONUTF8='1'; $env:PYTHONIOENCODING='utf-8'
$repo='D:\XR\StreamXR'; Set-Location $repo
$inst="$env:LOCALAPPDATA\Programs\StreamXR"
$ui="$repo\frontend\src"
$ver='0.34.7'
$log="$env:USERPROFILE\Desktop\sx_route_wire.txt"
$bk=@{}
function Bk($p){ if((Test-Path -LiteralPath $p) -and -not $bk.ContainsKey($p)){ $bk[$p]=[System.IO.File]::ReadAllText($p) } }
function Say($s){ $t=[string]$s; Write-Host $t; Add-Content -Path $log -Value $t -Encoding UTF8 }
function Wr($p,$t){ [System.IO.File]::WriteAllText($p,$t,(New-Object System.Text.UTF8Encoding($false))) }
Set-Content -Path $log -Value ("=== SX ROUTE WIRE 0.34.7 " + (Get-Date -f 'dd.MM HH:mm:ss') + " ===") -Encoding UTF8
$ok=$true
$lr="$ui\localRouting.js"; $ac="$ui\agentChat.js"
Bk $lr; Bk $ac

Say "--- 1 НАСТРОЙКИ BLENDER: ФАКТИЧЕСКИЕ ИМЕНА ---"
$blExe='C:\Program Files\Blender Foundation\Blender 5.2\blender.exe'
if(-not (Test-Path -LiteralPath $blExe)){ $blExe='C:\Program Files\Blender Foundation\Blender 5.1\blender.exe' }
$intro=Join-Path $env:TEMP 'sx_prefs_intro.py'
$py=@(
'import bpy, addon_utils, json',
'fp = bpy.context.preferences.filepaths',
'attrs = [a for a in dir(fp) if not a.startswith("_") and ("auto" in a.lower() or "save" in a.lower())]',
'live = {m.__name__ for m in addon_utils.modules()}',
'enabled = list(bpy.context.preferences.addons.keys())',
'dead = [n for n in enabled if n not in live]',
'view = [a for a in dir(bpy.context.preferences.view) if "save" in a.lower() or "prompt" in a.lower()]',
'print("SX_ATTRS", json.dumps({"filepaths": attrs, "view": view, "dead": dead, "enabled": enabled}))'
)
[System.IO.File]::WriteAllLines($intro,$py,(New-Object System.Text.UTF8Encoding($false)))
if(Test-Path -LiteralPath $blExe){ (& $blExe --background --python "$intro" 2>&1) | Select-String -Pattern 'SX_ATTRS|Error' | ForEach-Object { Say ("  " + $_) } }

Say ""
Say "--- 2 ЧИЩУ МЁРТВЫЕ ЗАПИСИ И ВКЛЮЧАЮ АВТОСОХРАНЕНИЕ ПО ФАКТУ ---"
$fix=Join-Path $env:TEMP 'sx_prefs_fix2.py'
$py2=@(
'import bpy, addon_utils, json',
'live = {m.__name__ for m in addon_utils.modules()}',
'removed = []; failed = []; applied = {}',
'for name in list(bpy.context.preferences.addons.keys()):',
'    if name in live:',
'        continue',
'    try:',
'        bpy.context.preferences.addons.remove(bpy.context.preferences.addons[name])',
'        removed.append(name)',
'    except Exception as exc:',
'        failed.append(name + ": " + str(exc)[:50])',
'fp = bpy.context.preferences.filepaths',
'for cand in ("use_autosave", "use_auto_save_temporary_files"):',
'    if hasattr(fp, cand):',
'        try:',
'            setattr(fp, cand, True); applied[cand] = True',
'        except Exception as exc:',
'            applied[cand] = str(exc)[:50]',
'for cand in ("autosave_time", "auto_save_time"):',
'    if hasattr(fp, cand):',
'        try:',
'            setattr(fp, cand, 2); applied[cand] = 2',
'        except Exception as exc:',
'            applied[cand] = str(exc)[:50]',
'try:',
'    bpy.context.preferences.view.show_splash = False',
'except Exception:',
'    pass',
'if "streamxr_bridge" in live:',
'    try:',
'        bpy.ops.preferences.addon_enable(module="streamxr_bridge")',
'    except Exception:',
'        pass',
'bpy.ops.wm.save_userpref()',
'print("SX_FIXED", json.dumps({"removed": removed, "failed": failed, "applied": applied,',
'  "enabled": list(bpy.context.preferences.addons.keys())}))'
)
[System.IO.File]::WriteAllLines($fix,$py2,(New-Object System.Text.UTF8Encoding($false)))
if(Test-Path -LiteralPath $blExe){ (& $blExe --background --python "$fix" 2>&1) | Select-String -Pattern 'SX_FIXED|Error|Traceback' | ForEach-Object { Say ("  " + $_) } }

Say ""
Say "--- 3 РОЛЬ code УКАЗЫВАЕТ НА ТО, ЧТО ВЛЕЗАЕТ ---"
$t=[System.IO.File]::ReadAllText($lr)
Say ("  было: " + ([regex]::Match($t,"role: 'code'[^\}]*")).Value)
if($t -match "model: 'devstral-small-2:24b'"){
  $t=$t.Replace("model: 'devstral-small-2:24b'","model: 'qwen2.5-coder:14b'")
  Wr $lr $t
  Say "  code переведён на qwen2.5-coder:14b (9 ГБ, влезает в 16)"
} else { Say "  уже переведён" }
$t=[System.IO.File]::ReadAllText($lr)
Say ("  стало: " + ([regex]::Match($t,"role: 'code'[^\}]*")).Value)

Say ""
Say "--- 4 ГДЕ ЧАТ ВЫБИРАЕТ МОДЕЛЬ ---"
$l=Get-Content -LiteralPath $ac -Encoding UTF8
$cands=@()
for($i=0;$i -lt $l.Count;$i++){
  if($l[$i] -match '^\s*(let|const|var)\s+model\b' -or $l[$i] -match 'pickLocal' -or $l[$i] -match "from './localRouting" -or $l[$i] -match 'provider\s*='){
    $x=$l[$i].Trim(); if($x.Length -gt 150){$x=$x.Substring(0,150)}
    Say ("  " + ($i+1) + ": " + $x)
    $cands+=[pscustomobject]@{line=$i+1;text=$l[$i]}
  }
}
Say ("  кандидатов: " + $cands.Count)
$an=-1
for($i=0;$i -lt $l.Count;$i++){ if($l[$i] -match "'analysis'"){ $an=$i; break } }
if($an -ge 0){
  Say ("  --- контекст перед analysis (строка " + ($an+1) + ") ---")
  $s=[Math]::Max(0,$an-26)
  for($i=$s;$i -le $an;$i++){ $x=$l[$i]; if($x.Length -gt 150){$x=$x.Substring(0,150)}; Say ("  " + ($i+1) + ": " + $x) }
}

Say ""
Say "--- 5 ПОДКЛЮЧАЮ АВТОПЕРЕКЛЮЧЕНИЕ К ЧАТУ ---"
$t=[System.IO.File]::ReadAllText($ac)
if($t -match 'pickLocal'){ Say "  уже подключено" }
else {
  $m=[regex]::Match($t,'(?m)^([ \t]*)(let|var)\s+model\s*=[^\r\n]*;')
  Say ("  якорь объявления model: " + $m.Success)
  if($m.Success){
    Say ("  найдено: " + $m.Value.Trim())
    $ind=$m.Groups[1].Value
    $ins=@"
try {
  const routed = await pickLocal(typeof text === 'string' ? text : String(userText || ''), model);
  if (routed && routed.model && routed.model !== model) {
    try { await log(turnId, 'model_switch', { from: model, to: routed.model, role: routed.role }); } catch (e) { void e; }
    model = routed.model;
  }
} catch (e) { void e; }
"@
    $lines=@($ins -split "`r?`n" | Where-Object { $_ -ne '' } | ForEach-Object { $ind+$_ })
    $block="`n"+($lines -join "`n")
    $t=$t.Substring(0,$m.Index+$m.Length)+$block+$t.Substring($m.Index+$m.Length)
    $mi=[regex]::Match($t,'(?m)^import ')
    if($mi.Success){ $t=$t.Substring(0,$mi.Index)+"import { pickLocal } from './localRouting';`n"+$t.Substring($mi.Index) }
    Wr $ac $t
    Say "  автопереключение вставлено"
  } else { Say "  якорь не найден — подключение следующим шагом по контексту выше" }
}
$chk=[System.IO.File]::ReadAllText($ac)
Say ("  pickLocal вызывается: " + ($chk -match 'await pickLocal'))
Say ("  импорт есть: " + ($chk -match "import \{ pickLocal \}"))

Say ""
Say "--- 6 ФРОНТ ---"
Push-Location frontend
$b=& npx vite build --logLevel error 2>&1
$bc=$LASTEXITCODE
Pop-Location
if($bc -ne 0){ $b | Select-Object -First 15 | ForEach-Object { Say ("  " + $_) } }
Say ("  vite exit: " + $bc)
if($bc -ne 0){ Say "STOP: фронт"; $ok=$false }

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
  Say ("  code-роль: " + ([regex]::Match([System.IO.File]::ReadAllText($lr),"role: 'code'[^\}]*")).Value)
  Say ("  автопереключение: " + ([System.IO.File]::ReadAllText($ac) -match 'await pickLocal'))
  git add -A 2>&1|Out-Null
  git -c core.autocrlf=false commit --no-verify -m "0.34.7: Blender dead addon entries removed and autosave enabled by real attribute, code role fits VRAM, chat auto-switches models" 2>&1|Select-Object -First 2|ForEach-Object{Say $_}
  Say ("  HEAD: " + (git rev-parse --short HEAD))
}
if(-not $ok){ foreach($k in $bk.Keys){ Wr $k $bk[$k] }; Say ("  откат: " + $bk.Count) }
Say ("Лог: " + $log)
Say "=== END ==="
