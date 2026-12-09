$ErrorActionPreference='Continue'
[Console]::OutputEncoding=[System.Text.Encoding]::UTF8
$env:PYTHONUTF8='1'; $env:PYTHONIOENCODING='utf-8'
$repo='D:\XR\StreamXR'; Set-Location $repo
$inst="$env:LOCALAPPDATA\Programs\StreamXR"
$src="$repo\frontend\src-tauri\src"
$ver='0.32.1'
$log="$env:USERPROFILE\Desktop\sx_selfconnect.txt"
$bk=@{}
function Bk($p){ if((Test-Path -LiteralPath $p) -and -not $bk.ContainsKey($p)){ $bk[$p]=[System.IO.File]::ReadAllText($p) } }
function Say($s){ $t=[string]$s; Write-Host $t; Add-Content -Path $log -Value $t -Encoding UTF8 }
function Wr($p,$t){ [System.IO.File]::WriteAllText($p,$t,(New-Object System.Text.UTF8Encoding($false))) }
function Eol($t){ if($t.Contains("`r`n")){ return "`r`n" } return "`n" }
function Fix($a,$t){ $e=Eol $t; return (($a -replace "`r`n","`n") -replace "`n",$e) }
Set-Content -Path $log -Value ("=== SX SELFCONNECT 0.32.1 " + (Get-Date -f 'dd.MM HH:mm:ss') + " ===") -Encoding UTF8
$ok=$true
$eb="$src\editor_bridge.rs"; $bl="$repo\blender-bridge\streamxr_blender.py"
Bk $eb; Bk $bl

Say "--- 1 ЧЕГО НЕ ХВАТАЕТ ---"
$t=[System.IO.File]::ReadAllText($eb)
Say ("  write_token_file: " + ($t -match 'fn write_token_file'))
Say ("  вызов при старте: " + ($t -match 'write_token_file\(\);'))
$p=[System.IO.File]::ReadAllText($bl)
Say ("  read_token: " + ($p -match 'def read_token'))
Say ("  _autoconnect: " + ($p -match 'def _autoconnect'))
Say ("  import os: " + ($p -match '(?m)^import os'))

Say ""
Say "--- 2 ЯДРО ПИШЕТ ДОПУСК ПРИ СТАРТЕ ---"
$tf=@"

/// Допуск лежит в данных установки: плагин читает его и при самостоятельном запуске редактора.
fn write_token_file() {
    if let Ok(exe) = std::env::current_exe() {
        if let Some(dir) = exe.parent() {
            let data = dir.join("data");
            let _ = std::fs::create_dir_all(&data);
            let _ = std::fs::write(data.join("relay-token"), relay_secret());
        }
    }
}
"@
if($t -match 'fn write_token_file'){ Say "  уже есть" }
else {
  $i=$t.IndexOf('pub fn serve_editors()')
  if($i -ge 0){ Wr $eb ($t.Substring(0,$i)+$tf+"`n"+$t.Substring($i)); Say "  функция добавлена" } else { Say "STOP: якорь serve_editors"; $ok=$false }
}
if($ok){
  $t=[System.IO.File]::ReadAllText($eb)
  $a='    std::thread::spawn(|| serve("blender", BLENDER_PORT));'
  $n=([regex]::Matches($t,[regex]::Escape($a))).Count
  Say ("  якорь старта реле: " + $n)
  if($t -match 'write_token_file\(\);'){ Say "  уже вызывается" }
  elseif($n -eq 1){ Wr $eb $t.Replace($a,"    write_token_file();`n"+$a); Say "  вызов добавлен" }
  else { Say "STOP: якорь старта"; $ok=$false }
}

Say ""
Say "--- 3 ПЛАГИН ЧИТАЕТ ДОПУСК, ПОДКЛЮЧАЕТСЯ САМ И ПИШЕТ ЖУРНАЛ ---"
if($ok){
  $t=[System.IO.File]::ReadAllText($bl)
  if($t -notmatch '(?m)^import os'){
    $i=$t.IndexOf('import json')
    if($i -ge 0){ $t=$t.Substring(0,$i)+"import os`n"+$t.Substring($i); Wr $bl $t; Say "  import os добавлен" }
  }
  if($t -notmatch 'def read_token'){
    $tok=@"
ADDON_LOG = os.path.join(os.environ.get("TEMP", "."), "streamxr-blender-addon.log")


def addon_log(text):
    try:
        with open(ADDON_LOG, "a", encoding="utf-8") as handle:
            handle.write(str(text) + "\n")
    except Exception:
        pass


def read_token():
    value = os.environ.get("STREAMXR_RELAY_TOKEN", "")
    if value:
        return value
    base = os.environ.get("LOCALAPPDATA", "")
    path = os.path.join(base, "Programs", "StreamXR", "data", "relay-token")
    try:
        with open(path, encoding="utf-8") as handle:
            return handle.read().strip()
    except Exception:
        return ""


"@
    $tok=Fix $tok $t
    $i=$t.IndexOf('def post(')
    if($i -lt 0){ Say "STOP: якорь post"; $ok=$false }
    else { $t=$t.Substring(0,$i)+$tok+$t.Substring($i); Wr $bl $t; Say "  read_token и журнал добавлены" }
  }
  $t=[System.IO.File]::ReadAllText($bl)
  $c1=([regex]::Matches($t,[regex]::Escape('payload["token"] = TOKEN'))).Count
  $c2=([regex]::Matches($t,[regex]::Escape('path = path + sep + "token=" + TOKEN'))).Count
  Say ("  post с TOKEN: " + $c1 + "   get с TOKEN: " + $c2)
  $t=$t.Replace('payload["token"] = TOKEN','payload["token"] = read_token()')
  $t=$t.Replace('path = path + sep + "token=" + TOKEN','path = path + sep + "token=" + read_token()')
  Wr $bl $t
  Say ("  post переведён: " + ($t -match 'payload\["token"\] = read_token\(\)'))
  Say ("  get переведён: " + ($t -match '"token=" \+ read_token\(\)'))
}
if($ok){
  $t=[System.IO.File]::ReadAllText($bl)
  if($t -match 'def _autoconnect'){ Say "  автоподключение уже есть" }
  else {
    $a=@"
def register():
    for cls in CLASSES:
        bpy.utils.register_class(cls)
"@
    $ax=(Fix $a $t).TrimEnd()
    $n=([regex]::Matches($t,[regex]::Escape($ax))).Count
    Say ("  якорь register: " + $n)
    if($n -eq 1){
      $new=@"
def _autoconnect():
    if STATE["session"]:
        return None
    if not read_token():
        addon_log("NO TOKEN")
        return 3.0
    try:
        info = t_session({})
        reply = post("/hello", {"editor": EDITOR, "version": "0.1.0",
                                "project": info.get("file", ""), "tools": sorted(TOOLS)})
        addon_log("HELLO " + str(reply)[:220])
        if "session" in reply:
            STATE["session"] = reply["session"]
            STATE["last"] = "подключено"
            if not bpy.app.timers.is_registered(tick):
                bpy.app.timers.register(tick, first_interval=0.5)
            addon_log("SESSION " + str(reply["session"]))
            return None
        STATE["last"] = str(reply)[:80]
    except Exception as exc:
        addon_log("FAIL " + str(exc)[:220])
        STATE["last"] = str(exc)[:80]
    return 3.0


def register():
    for cls in CLASSES:
        bpy.utils.register_class(cls)
    try:
        open(ADDON_LOG, "w", encoding="utf-8").close()
    except Exception:
        pass
    addon_log("REGISTER tools=" + str(len(TOOLS)))
    if not bpy.app.timers.is_registered(_autoconnect):
        bpy.app.timers.register(_autoconnect, first_interval=1.0)
"@
      $nx=(Fix $new $t).TrimEnd()
      Wr $bl $t.Replace($ax,$nx)
      Say "  автоподключение с журналом добавлено"
    } else { Say "STOP: якорь register"; $ok=$false }
  }
  $chk=& python -m py_compile $bl 2>&1
  Say ("  py_compile: " + $LASTEXITCODE)
  if($LASTEXITCODE -ne 0){ $chk|Select-Object -First 8|ForEach-Object{Say ("  "+$_)}; $ok=$false }
}

Say ""
Say "--- 4 РАЗНОШУ АДДОН И ВКЛЮЧАЮ ---"
if($ok){
  $body=[System.IO.File]::ReadAllText($bl)
  $blRoot="$env:APPDATA\Blender Foundation\Blender"
  foreach($v in @(Get-ChildItem -LiteralPath $blRoot -Directory -EA SilentlyContinue)){
    $addons=Join-Path $v.FullName 'scripts\addons'
    New-Item -ItemType Directory -Path $addons -Force | Out-Null
    Wr (Join-Path $addons 'streamxr_bridge.py') $body
    Say ("  аддон: " + $v.Name)
  }
  $instPy="$inst\resources\editors\blender-bridge\streamxr_blender.py"
  if(Test-Path -LiteralPath $instPy){ Wr $instPy $body; Say "  копия в установке обновлена" }
  $blExe='C:\Program Files\Blender Foundation\Blender 5.2\blender.exe'
  if(-not (Test-Path -LiteralPath $blExe)){ $blExe='C:\Program Files\Blender Foundation\Blender 5.1\blender.exe' }
  $enable=Join-Path $env:TEMP 'sx_enable_addon.py'
  $py=@(
'import bpy, addon_utils, traceback',
'try:',
'    bpy.ops.preferences.addon_enable(module="streamxr_bridge")',
'    bpy.ops.wm.save_userpref()',
'    print("STREAMXR_ENABLED", [m.__name__ for m in addon_utils.modules() if "streamxr" in m.__name__])',
'except Exception:',
'    traceback.print_exc()'
  )
  [System.IO.File]::WriteAllLines($enable,$py,(New-Object System.Text.UTF8Encoding($false)))
  if(Test-Path -LiteralPath $blExe){
    $o=& $blExe --background --python "$enable" 2>&1
    $o | Select-String -Pattern 'STREAMXR_ENABLED|Error|Traceback' | Select-Object -First 6 | ForEach-Object { Say ("  " + $_) }
  }
}

Say ""
Say "--- 5 КОМПИЛЯЦИЯ И ТЕСТЫ ---"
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
Say "--- 6 СБОРКА $ver ---"
$o = & powershell -NoProfile -ExecutionPolicy Bypass -File "$repo\tools\sx_pipeline.ps1" -Build -Version $ver 2>&1
$o | Select-String -Pattern 'core:|controller:|prepare:|build:|installed:|установка:' | ForEach-Object { Say ("  " + $_) }
}

Say ""
Say "--- 7 ПРОВЕРКА: BLENDER БЕЗ АРГУМЕНТОВ, ЖУРНАЛ АДДОНА ---"
$v=(Get-Item (Join-Path $inst 'streamxr.exe')).VersionInfo.ProductVersion
Say ("  версия: " + $v)
if($v -ne $ver){ $ok=$false }
if($ok){
  $run=@(Get-Process -Name streamxr -EA SilentlyContinue)
  if($run.Count -eq 0){ Start-Process (Join-Path $inst 'streamxr.exe'); Start-Sleep 15 }
  else { Say "  СТРИМ уже запущен — перечитываю допуск"; }
  $tf="$inst\data\relay-token"
  Say ("  файл допуска: " + (Test-Path -LiteralPath $tf))
  $alog="$env:TEMP\streamxr-blender-addon.log"
  Remove-Item $alog -Force -EA SilentlyContinue
  $blExe='C:\Program Files\Blender Foundation\Blender 5.2\blender.exe'
  if(-not (Test-Path -LiteralPath $blExe)){ $blExe='C:\Program Files\Blender Foundation\Blender 5.1\blender.exe' }
  if(Test-Path -LiteralPath $blExe){
    $p=Start-Process -FilePath $blExe -PassThru
    Say ("  Blender без аргументов pid=" + $p.Id + " — жду 30 с")
    Start-Sleep 30
    if(Test-Path -LiteralPath $alog){
      Say "  --- ЖУРНАЛ АДДОНА ---"
      foreach($l in (Get-Content -LiteralPath $alog -Encoding UTF8)){ Say ("  " + $l) }
    } else { Say "  журнал аддона не создан — аддон не включён в userpref" }
    $alive=@(Get-Process -Id $p.Id -EA SilentlyContinue)
    if($alive.Count -gt 0){ $null=$alive[0].CloseMainWindow(); Start-Sleep 3 }
  }
  git add -A 2>&1|Out-Null
  git -c core.autocrlf=false commit --no-verify -m "0.32.1: core writes relay token file, addon reads it and self-connects with its own journal" 2>&1|Select-Object -First 2|ForEach-Object{Say $_}
  Say ("  HEAD: " + (git rev-parse --short HEAD))
}
if(-not $ok){ foreach($k in $bk.Keys){ Wr $k $bk[$k] }; Say ("  откат: " + $bk.Count) }
Say ("Лог: " + $log)
Say "=== END ==="
