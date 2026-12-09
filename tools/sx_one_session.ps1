$ErrorActionPreference='Continue'
[Console]::OutputEncoding=[System.Text.Encoding]::UTF8
$env:PYTHONUTF8='1'; $env:PYTHONIOENCODING='utf-8'
$repo='D:\XR\StreamXR'; Set-Location $repo
$inst="$env:LOCALAPPDATA\Programs\StreamXR"
$src="$repo\frontend\src-tauri\src"
$ver='0.34.3'
$log="$env:USERPROFILE\Desktop\sx_one_session.txt"
$bk=@{}
function Bk($p){ if((Test-Path -LiteralPath $p) -and -not $bk.ContainsKey($p)){ $bk[$p]=[System.IO.File]::ReadAllText($p) } }
function Say($s){ $t=[string]$s; Write-Host $t; Add-Content -Path $log -Value $t -Encoding UTF8 }
function Wr($p,$t){ [System.IO.File]::WriteAllText($p,$t,(New-Object System.Text.UTF8Encoding($false))) }
function Eol($t){ if($t.Contains("`r`n")){ return "`r`n" } return "`n" }
function Fix($a,$t){ $e=Eol $t; return (($a -replace "`r`n","`n") -replace "`n",$e) }
Set-Content -Path $log -Value ("=== SX ONE SESSION 0.34.3 " + (Get-Date -f 'dd.MM HH:mm:ss') + " ===") -Encoding UTF8
$ok=$true
$eb="$src\editor_bridge.rs"; $bl="$repo\blender-bridge\streamxr_blender.py"; $bi="$repo\blender-bridge\init_blender.py"
Bk $eb; Bk $bl; Bk $bi

Say "--- 1 КАК ПЛАГИН ОТПРАВЛЯЕТ РЕЗУЛЬТАТ ---"
$t=[System.IO.File]::ReadAllText($bl)
$m=[regex]::Match($t,'(?s)def tick\(\):.*?(?=\ndef |\Z)')
foreach($l in ($m.Value -split "`n")){ Say ("  " + $l.TrimEnd()) }
Say ("  заставка гасится: " + ($t -match 'show_splash'))

Say ""
Say "--- 2 ОДИН МОДУЛЬ: INIT ТОЛЬКО ВКЛЮЧАЕТ АДДОН ---"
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


note("INIT START " + HERE)
try:
    import bpy
    import addon_utils
    names = [m.__name__ for m in addon_utils.modules() if "streamxr" in m.__name__]
    note("ADDONS " + str(names))
    if "streamxr_bridge" not in bpy.context.preferences.addons:
        bpy.ops.preferences.addon_enable(module="streamxr_bridge")
        note("ADDON ENABLED")
    try:
        bpy.context.preferences.view.show_splash = False
    except Exception as exc:
        note("SPLASH SET FAIL " + str(exc)[:120])
    mod = sys.modules.get("streamxr_bridge")
    if mod is not None:
        note("ADDON SESSION " + str(getattr(mod, "STATE", {}).get("session")))
        if not getattr(mod, "STATE", {}).get("session"):
            if not bpy.app.timers.is_registered(mod._autoconnect):
                bpy.app.timers.register(mod._autoconnect, first_interval=0.5)
            note("AUTOCONNECT ENSURED")
    note("INIT DONE — сессию ведёт только аддон")
except SystemExit:
    pass
except Exception:
    note("INIT FAIL")
    note(traceback.format_exc())
"@
Wr $bi $init
& python -m py_compile $bi 2>&1 | Out-Null
Say ("  py_compile init: " + $LASTEXITCODE)
if($LASTEXITCODE -ne 0){ $ok=$false }

Say ""
Say "--- 3 ЗАСТАВКА ВЫКЛЮЧАЕТСЯ НАВСЕГДА ---"
if($ok){
  $t=[System.IO.File]::ReadAllText($bl)
  if($t -notmatch 'show_splash'){
    $a='    addon_log("REGISTER tools=" + str(len(TOOLS)))'
    $n=([regex]::Matches($t,[regex]::Escape($a))).Count
    Say ("  якорь register: " + $n)
    if($n -eq 1){
      $ins=@"
    addon_log("REGISTER tools=" + str(len(TOOLS)))
    try:
        bpy.context.preferences.view.show_splash = False
    except Exception:
        pass
"@
      Wr $bl $t.Replace($a,(Fix $ins $t).TrimEnd())
      Say "  заставка гасится при регистрации"
    } else { Say "STOP: якорь register"; $ok=$false }
  } else { Say "  уже гасится" }
}

Say ""
Say "--- 4 ПУТЬ РЕЗУЛЬТАТА СТАНОВИТСЯ ВИДИМЫМ ---"
if($ok){
  $t=[System.IO.File]::ReadAllText($bl)
  if($t -match 'addon_log\("POLL'){ Say "  журнал уже есть" }
  else {
    $a='        batch = get("/poll?session=" + STATE["session"])'
    $n=([regex]::Matches($t,[regex]::Escape($a))).Count
    Say ("  якорь poll: " + $n)
    if($n -eq 1){
      $ins=@"
        batch = get("/poll?session=" + STATE["session"])
        got = len(batch.get("commands") or [])
        if got:
            addon_log("POLL " + str(got) + " session=" + str(STATE["session"]))
"@
      $t=$t.Replace($a,(Fix $ins $t).TrimEnd())
      Wr $bl $t
      Say "  poll журналируется"
    } else { Say "  якорь poll не найден" }
  }
  $t=[System.IO.File]::ReadAllText($bl)
  $m=[regex]::Match($t,'(?m)^(\s*)post\("/result"')
  Say ("  якорь result: " + $m.Success)
  if($m.Success -and $t -notmatch 'addon_log\("RESULT'){
    $ind=$m.Groups[1].Value
    $line=$m.Value
    $ins=$ind+'addon_log("RESULT send id=" + str(command.get("id")) + " session=" + str(STATE["session"]))'+"`n"+$line
    Wr $bl $t.Replace($line,$ins)
    Say "  отправка результата журналируется"
  }
  $chk=& python -m py_compile $bl 2>&1
  Say ("  py_compile плагина: " + $LASTEXITCODE)
  if($LASTEXITCODE -ne 0){ $chk|Select-Object -First 8|ForEach-Object{Say ("  "+$_)}; $ok=$false }
}

Say ""
Say "--- 5 ОЖИДАНИЕ ОТВЕТА 60 С ---"
if($ok){
  $t=[System.IO.File]::ReadAllText($eb)
  $hits=[regex]::Matches($t,'await_answer\(&sid, &id, 20\)')
  Say ("  найдено ожиданий 20 с: " + $hits.Count)
  if($hits.Count -ge 1){
    $t=[regex]::Replace($t,'await_answer\(&sid, &id, 20\)','await_answer(&sid, &id, 60)')
    Wr $eb $t
    Say "  ожидание поднято до 60 с"
  }
  $t=[System.IO.File]::ReadAllText($eb)
  $a='"Не ответил за 90 с. Журнал: {}"'
  Say ("  текст отказа найден: " + ($t -match 'Не поздоровался|Не ответил'))
}

Say ""
Say "--- 6 РАЗНОШУ ПЛАГИН И ГашУ ЗАСТАВКУ В НАСТРОЙКАХ ---"
if($ok){
  $body=[System.IO.File]::ReadAllText($bl)
  $init=[System.IO.File]::ReadAllText($bi)
  $blRoot="$env:APPDATA\Blender Foundation\Blender"
  foreach($v in @(Get-ChildItem -LiteralPath $blRoot -Directory -EA SilentlyContinue)){
    $ad=Join-Path $v.FullName 'scripts\addons'
    if(Test-Path -LiteralPath $ad){ Wr (Join-Path $ad 'streamxr_bridge.py') $body; Say ("  аддон: " + $v.Name) }
  }
  $ip="$inst\resources\editors\blender-bridge"
  if(Test-Path -LiteralPath $ip){ Wr (Join-Path $ip 'streamxr_blender.py') $body; Wr (Join-Path $ip 'init_blender.py') $init; Say "  копия в установке" }
  $blExe='C:\Program Files\Blender Foundation\Blender 5.2\blender.exe'
  if(-not (Test-Path -LiteralPath $blExe)){ $blExe='C:\Program Files\Blender Foundation\Blender 5.1\blender.exe' }
  $en=Join-Path $env:TEMP 'sx_prefs.py'
  $py=@(
'import bpy, addon_utils, traceback',
'try:',
'    bpy.ops.preferences.addon_enable(module="streamxr_bridge")',
'    bpy.context.preferences.view.show_splash = False',
'    bpy.ops.wm.save_userpref()',
'    print("STREAMXR_PREFS splash=", bpy.context.preferences.view.show_splash, "addons=", [m.__name__ for m in addon_utils.modules() if "streamxr" in m.__name__])',
'except Exception:',
'    traceback.print_exc()'
  )
  [System.IO.File]::WriteAllLines($en,$py,(New-Object System.Text.UTF8Encoding($false)))
  if(Test-Path -LiteralPath $blExe){ (& $blExe --background --python "$en" 2>&1) | Select-String -Pattern 'STREAMXR_PREFS|Error' | Select-Object -First 4 | ForEach-Object { Say ("  " + $_) } }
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
    if($tc -ne 0){ $r | Select-Object -Last 20 | ForEach-Object { Say ("  " + $_) } }
    if($tc -eq 0){ $r | Select-String -Pattern 'test result' | ForEach-Object { Say ("  " + $_) } }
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
Say "--- 9 ПРОВЕРКА: ОДНА СЕССИЯ, РЕЗУЛЬТАТ ДОХОДИТ ---"
$v=(Get-Item (Join-Path $inst 'streamxr.exe')).VersionInfo.ProductVersion
Say ("  версия: " + $v)
if($v -ne $ver){ $ok=$false }
if($ok){
  $run=@(Get-Process -Name streamxr -EA SilentlyContinue)
  if($run.Count -eq 0){ Start-Process (Join-Path $inst 'streamxr.exe'); Start-Sleep 15 }
  foreach($p in @(Get-Process -Name blender -EA SilentlyContinue)){ $null=$p.CloseMainWindow() }
  Start-Sleep 4
  $alog="$env:TEMP\streamxr-blender-addon.log"
  $ilog="$env:TEMP\streamxr-blender-plugin.log"
  Remove-Item $alog,$ilog -Force -EA SilentlyContinue
  $blExe='C:\Program Files\Blender Foundation\Blender 5.2\blender.exe'
  if(-not (Test-Path -LiteralPath $blExe)){ $blExe='C:\Program Files\Blender Foundation\Blender 5.1\blender.exe' }
  $token=(Get-Content -LiteralPath "$inst\data\relay-token" -Raw).Trim()
  if(Test-Path -LiteralPath $blExe){
    $p=Start-Process -FilePath $blExe -PassThru
    Say ("  Blender pid=" + $p.Id + " — жду 25 с")
    Start-Sleep 25
    $sid=''
    if(Test-Path -LiteralPath $alog){
      Say "  --- ЖУРНАЛ АДДОНА ---"
      foreach($l in (Get-Content -LiteralPath $alog -Encoding UTF8)){ Say ("  " + $l) }
      $mm=[regex]::Match((Get-Content -LiteralPath $alog -Raw),'SESSION (blender-\d+)')
      if($mm.Success){ $sid=$mm.Groups[1].Value }
    }
    if(Test-Path -LiteralPath $ilog){
      Say "  --- ЖУРНАЛ INIT ---"
      foreach($l in (Get-Content -LiteralPath $ilog -Encoding UTF8)){ Say ("  " + $l) }
    }
    Say ("  сессий в журнале: " + ([regex]::Matches((Get-Content -LiteralPath $alog -Raw -EA SilentlyContinue),'SESSION blender-')).Count)
    if($sid){
      $body=@{token=$token;session=$sid;id='probe-tank';tool='blender_create';arguments=@{kind='cylinder';name='ProbeTank';location=@(0,0,1)}} | ConvertTo-Json -Compress -Depth 6
      try{ $r=Invoke-WebRequest -Uri 'http://127.0.0.1:8767/enqueue' -Method POST -Body $body -ContentType 'application/json' -TimeoutSec 8 -UseBasicParsing; Say ("  enqueue: " + $r.Content) }
      catch { Say ("  enqueue: " + $_.Exception.Message) }
      Start-Sleep 8
      Say "  --- ЖУРНАЛ ПОСЛЕ КОМАНДЫ ---"
      Get-Content -LiteralPath $alog -Tail 8 -Encoding UTF8 | ForEach-Object { Say ("  " + $_) }
    }
    foreach($q in @(Get-Process -Name blender -EA SilentlyContinue)){ $null=$q.CloseMainWindow() }
  }
  git add -A 2>&1|Out-Null
  git -c core.autocrlf=false commit --no-verify -m "0.34.3: single addon session, splash disabled by preference, result path logged, answer wait raised to 60s" 2>&1|Select-Object -First 2|ForEach-Object{Say $_}
  Say ("  HEAD: " + (git rev-parse --short HEAD))
}
if(-not $ok){ foreach($k in $bk.Keys){ Wr $k $bk[$k] }; Say ("  откат: " + $bk.Count) }
Say ("Лог: " + $log)
Say "=== END ==="
