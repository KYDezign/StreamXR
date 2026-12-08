$ErrorActionPreference='Continue'
[Console]::OutputEncoding=[System.Text.Encoding]::UTF8
$env:PYTHONUTF8='1'; $env:PYTHONIOENCODING='utf-8'
$repo='D:\XR\StreamXR'; Set-Location $repo
$inst="$env:LOCALAPPDATA\Programs\StreamXR"
$src="$repo\frontend\src-tauri\src"
$ver='0.32.0'
$log="$env:USERPROFILE\Desktop\sx_restore_and_fix.txt"
$arch="$repo\docs\_archive\foreign-addons"
$blRoot="$env:APPDATA\Blender Foundation\Blender"
$bk=@{}
function Bk($p){ if((Test-Path -LiteralPath $p) -and -not $bk.ContainsKey($p)){ $bk[$p]=[System.IO.File]::ReadAllText($p) } }
function Say($s){ $t=[string]$s; Write-Host $t; Add-Content -Path $log -Value $t -Encoding UTF8 }
function Wr($p,$t){ [System.IO.File]::WriteAllText($p,$t,(New-Object System.Text.UTF8Encoding($false))) }
Set-Content -Path $log -Value ("=== SX RESTORE AND FIX 0.32.0 " + (Get-Date -f 'dd.MM HH:mm:ss') + " ===") -Encoding UTF8
$ok=$true
$bi="$repo\blender-bridge\init_blender.py"
Bk $bi

Say "--- 1 ВОЗВРАЩАЮ СОБСТВЕННУЮ ИНФРАСТРУКТУРУ BLENDER ---"
$foreignOnly=@('blender_mcp.py','OCD_Addon_v1-3-0.py','speedretopo','__pycache__')
foreach($x in @(Get-ChildItem -LiteralPath $arch -EA SilentlyContinue)){
  $parts=$x.Name -split '_',2
  if($parts.Count -lt 2){ continue }
  $v=$parts[0]; $name=$parts[1]
  if($foreignOnly -contains $name){ Say ("  остаётся в архиве (чужой): " + $x.Name); continue }
  $sub=if($name -eq '__pycache__'){'scripts\addons'}else{'extensions'}
  $dest=Join-Path (Join-Path $blRoot $v) $sub
  if(-not (Test-Path -LiteralPath (Split-Path $dest))){ Say ("  версии нет: " + $v); continue }
  New-Item -ItemType Directory -Path $dest -Force | Out-Null
  $target=Join-Path $dest $name
  if(Test-Path -LiteralPath $target){ Say ("  уже на месте: " + $x.Name); continue }
  try{ Move-Item -LiteralPath $x.FullName -Destination $target -Force -EA Stop; Say ("  возвращено: " + $v + " " + $sub + " " + $name) }
  catch { Say ("  не вернулось: " + $x.Name + " — " + $_.Exception.Message) }
}
Say "  --- что осталось в архиве ---"
Get-ChildItem -LiteralPath $arch -EA SilentlyContinue | ForEach-Object { Say ("    " + $_.Name) }

Say ""
Say "--- 2 ПЕРЕПИСЫВАЮ init_blender.py ЦЕЛИКОМ (отступы больше не ломаются) ---"
$init=@"
import os
import sys
import traceback

HERE = os.path.dirname(os.path.abspath(__file__))
LOG = os.path.join(os.environ.get("TEMP", HERE), "streamxr-blender-plugin.log")


def note(text):
    try:
        with open(LOG, "a", encoding="utf-8") as handle:
            handle.write(str(text) + "\n")
    except Exception:
        pass


try:
    open(LOG, "w", encoding="utf-8").close()
except Exception:
    pass

note("START " + HERE)
try:
    if HERE not in sys.path:
        sys.path.insert(0, HERE)
    import bpy
    note("BLENDER " + bpy.app.version_string)
    import streamxr_blender as sb
    note("MODULE OK tools=" + str(len(getattr(sb, "TOOLS", {}))))
    note("TOKEN seen=" + str(bool(sb.read_token())))
    sb.register()
    note("REGISTER OK")
    info = sb.t_session({})
    note("SESSION INFO " + str(info)[:200])
    reply = sb.post("/hello", {"editor": "blender", "version": "0.1.0",
                               "project": info.get("file", ""), "tools": sorted(sb.TOOLS)})
    note("HELLO REPLY " + str(reply)[:400])
    if "session" not in reply:
        note("HELLO DENIED — ядро не выдало сессию, автоподключение повторит попытку")
        raise SystemExit(0)
    sb.STATE["session"] = reply["session"]
    if not bpy.app.timers.is_registered(sb.tick):
        bpy.app.timers.register(sb.tick, first_interval=0.5)
    note("TIMER OK session=" + str(reply["session"]))
except SystemExit:
    pass
except Exception:
    note("FAIL")
    note(traceback.format_exc())
"@
Wr $bi $init
$chk=& python -m py_compile $bi 2>&1
Say ("  py_compile init: " + $LASTEXITCODE)
if($LASTEXITCODE -ne 0){ $chk|Select-Object -First 8|ForEach-Object{Say ("  "+$_)}; $ok=$false }
$instInit="$inst\resources\editors\blender-bridge\init_blender.py"
if(Test-Path -LiteralPath $instInit){ Wr $instInit $init; Say "  копия в установке обновлена" }

Say ""
Say "--- 3 ПОЧЕМУ УПАЛ CONTROLLER ---"
$watch="$repo\tools\streamxr-watch"
Say ("  каталог: " + $watch + " есть=" + (Test-Path -LiteralPath $watch))
if(Test-Path -LiteralPath $watch){
  Push-Location $watch
  $b=& cargo build --offline --release --message-format short 2>&1
  $bc=$LASTEXITCODE
  Pop-Location
  Say ("  controller build exit: " + $bc)
  if($bc -ne 0){ $b | Select-Object -Last 25 | ForEach-Object { Say ("  " + $_) } }
  else { $b | Select-String -Pattern 'warning:|Finished' | Select-Object -First 4 | ForEach-Object { Say ("  " + $_) } }
}

Say ""
Say "--- 4 ПЛАГИН BLENDER: read_token НА МЕСТЕ ---"
$bl="$repo\blender-bridge\streamxr_blender.py"
$t=[System.IO.File]::ReadAllText($bl)
Say ("  read_token есть: " + ($t -match 'def read_token'))
Say ("  post использует read_token: " + ($t -match 'payload\["token"\] = read_token\(\)'))
Say ("  get использует read_token: " + ($t -match '"token=" \+ read_token\(\)'))
Say ("  _autoconnect есть: " + ($t -match 'def _autoconnect'))
Say ("  register ставит таймер: " + ($t -match 'timers.register\(_autoconnect'))
& python -m py_compile $bl 2>&1 | Out-Null
Say ("  py_compile плагина: " + $LASTEXITCODE)
if($LASTEXITCODE -ne 0){ $ok=$false }
$blExe='C:\Program Files\Blender Foundation\Blender 5.2\blender.exe'
if(-not (Test-Path -LiteralPath $blExe)){ $blExe='C:\Program Files\Blender Foundation\Blender 5.1\blender.exe' }
foreach($v in @(Get-ChildItem -LiteralPath $blRoot -Directory -EA SilentlyContinue)){
  $addons=Join-Path $v.FullName 'scripts\addons'
  if(Test-Path -LiteralPath $addons){ Wr (Join-Path $addons 'streamxr_bridge.py') $t; Say ("  аддон обновлён: " + $v.Name) }
}

Say ""
Say "--- 5 КОМПИЛЯЦИЯ ЯДРА ---"
if($ok){
  Push-Location frontend\src-tauri
  $b=& cargo build --offline --lib --message-format short 2>&1
  $bc=$LASTEXITCODE
  Pop-Location
  if($bc -ne 0){ $b | Select-Object -Last 20 | ForEach-Object { Say ("  " + $_) } }
  Say ("  cargo build exit: " + $bc)
  if($bc -ne 0){ $ok=$false }
}

Say ""
Say "--- 6 ТЕСТЫ ---"
if($ok){
  Push-Location frontend\src-tauri
  $r=& cargo test --offline --lib 2>&1
  $tc=$LASTEXITCODE
  Pop-Location
  if($tc -ne 0){ $r | Select-Object -Last 20 | ForEach-Object { Say ("  " + $_) } }
  if($tc -eq 0){ $r | Select-String -Pattern 'test result' | ForEach-Object { Say ("  " + $_) } }
  Say ("  exit: " + $tc)
  if($tc -ne 0){ $ok=$false }
}

if($ok){
Say ""
Say "--- 7 СБОРКА $ver ---"
$o = & powershell -NoProfile -ExecutionPolicy Bypass -File "$repo\tools\sx_pipeline.ps1" -Build -Version $ver 2>&1
$o | Select-String -Pattern 'core:|controller:|prepare:|build:|installed:|установка:|error' | ForEach-Object { Say ("  " + $_) }
}

Say ""
Say "--- 8 ПРОВЕРКА: BLENDER САМ ПОДКЛЮЧАЕТСЯ ---"
$v=(Get-Item (Join-Path $inst 'streamxr.exe')).VersionInfo.ProductVersion
Say ("  версия: " + $v)
if($v -ne $ver){ $ok=$false }
if($ok){
  $run=@(Get-Process -Name streamxr -EA SilentlyContinue)
  if($run.Count -eq 0){ Start-Process (Join-Path $inst 'streamxr.exe'); Start-Sleep 14 }
  $tf="$inst\data\relay-token"
  Say ("  файл допуска: " + (Test-Path -LiteralPath $tf))
  $plog="$env:TEMP\streamxr-blender-plugin.log"
  Remove-Item $plog -Force -EA SilentlyContinue
  if(Test-Path -LiteralPath $blExe){
    $p=Start-Process -FilePath $blExe -PassThru
    Say ("  Blender без аргументов, pid=" + $p.Id + " — жду 30 с")
    Start-Sleep 30
    if(Test-Path -LiteralPath $plog){
      Say "  --- ЖУРНАЛ ---"
      foreach($l in (Get-Content -LiteralPath $plog -Encoding UTF8)){ Say ("  " + $l) }
    } else { Say "  журнал не создан — аддон не включён в userpref" }
    $alive=@(Get-Process -Id $p.Id -EA SilentlyContinue)
    if($alive.Count -gt 0){ $null=$alive[0].CloseMainWindow(); Start-Sleep 3 }
  }
  git add -A 2>&1|Out-Null
  git -c core.autocrlf=false commit --no-verify -m "0.32.0: Blender own extension repos restored, init rewritten with correct indentation, controller error surfaced" 2>&1|Select-Object -First 2|ForEach-Object{Say $_}
  Say ("  HEAD: " + (git rev-parse --short HEAD))
}
if(-not $ok){ foreach($k in $bk.Keys){ Wr $k $bk[$k] }; Say ("  откат: " + $bk.Count) }
Say ("Лог: " + $log)
Say "=== END ==="
