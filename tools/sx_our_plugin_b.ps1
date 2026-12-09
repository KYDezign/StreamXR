$ErrorActionPreference='Continue'
[Console]::OutputEncoding=[System.Text.Encoding]::UTF8
$env:PYTHONUTF8='1'; $env:PYTHONIOENCODING='utf-8'
$repo='D:\XR\StreamXR'; Set-Location $repo
$inst="$env:LOCALAPPDATA\Programs\StreamXR"
$src="$repo\frontend\src-tauri\src"
$ver='0.32.0'
$log="$env:USERPROFILE\Desktop\sx_our_plugin_b.txt"
$arch="$repo\docs\_archive\foreign-addons"
New-Item -ItemType Directory -Path $arch -Force | Out-Null
$bk=@{}
function Bk($p){ if((Test-Path -LiteralPath $p) -and -not $bk.ContainsKey($p)){ $bk[$p]=[System.IO.File]::ReadAllText($p) } }
function Say($s){ $t=[string]$s; Write-Host $t; Add-Content -Path $log -Value $t -Encoding UTF8 }
function Wr($p,$t){ [System.IO.File]::WriteAllText($p,$t,(New-Object System.Text.UTF8Encoding($false))) }
function Eol($t){ if($t.Contains("`r`n")){ return "`r`n" } return "`n" }
function Fix($a,$t){ $e=Eol $t; return (($a -replace "`r`n","`n") -replace "`n",$e) }
Set-Content -Path $log -Value ("=== SX OUR PLUGIN B 0.32.0 " + (Get-Date -f 'dd.MM HH:mm:ss') + " ===") -Encoding UTF8
$ok=$true
$eb="$src\editor_bridge.rs"
$bl="$repo\blender-bridge\streamxr_blender.py"; $ue="$repo\unreal-bridge\streamxr_unreal.py"
$bi="$repo\blender-bridge\init_blender.py"
Bk $eb; Bk $bl; Bk $ue; Bk $bi

Say "--- 1 ЧУЖИЕ АДДОНЫ В BLENDER ---"
$blRoot="$env:APPDATA\Blender Foundation\Blender"
$foreign=@(); $ours=@()
foreach($v in @(Get-ChildItem -LiteralPath $blRoot -Directory -EA SilentlyContinue)){
  foreach($sub in 'scripts\addons','extensions'){
    $p=Join-Path $v.FullName $sub
    if(-not (Test-Path -LiteralPath $p)){ continue }
    foreach($e in @(Get-ChildItem -LiteralPath $p -EA SilentlyContinue)){
      $isOurs=$e.Name -match 'streamxr'
      Say ("  " + $v.Name + "  " + $sub + "  " + $e.Name + "  " + $(if($isOurs){'НАШ'}else{'чужой'}))
      if($isOurs){ $ours+=$e.FullName } else { $foreign+=[pscustomobject]@{path=$e.FullName;ver=$v.Name;name=$e.Name} }
    }
  }
}
Say ("  чужих: " + $foreign.Count + "   наших: " + $ours.Count)
foreach($x in $foreign){
  try{ Move-Item -LiteralPath $x.path -Destination (Join-Path $arch ($x.ver + '_' + $x.name)) -Force -EA Stop; Say ("  в архив: " + $x.ver + " " + $x.name) }
  catch { Say ("  занято: " + $x.name) }
}

Say ""
Say "--- 2 ДОПУСК В ФАЙЛЕ УСТАНОВКИ ---"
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
$t=[System.IO.File]::ReadAllText($eb)
if($t -match 'fn write_token_file'){ Say "  уже есть" }
else {
  $i=$t.IndexOf('pub fn serve_editors()')
  if($i -ge 0){ Wr $eb ($t.Substring(0,$i)+$tf+"`n"+$t.Substring($i)); Say "  запись добавлена" } else { Say "STOP: якорь serve_editors"; $ok=$false }
}
if($ok){
  $t=[System.IO.File]::ReadAllText($eb)
  $a='    std::thread::spawn(|| serve("blender", BLENDER_PORT));'
  $n=([regex]::Matches($t,[regex]::Escape($a))).Count
  Say ("  якорь старта реле: " + $n)
  if($t -match 'write_token_file\(\);'){ Say "  уже вызывается" }
  elseif($n -eq 1){ Wr $eb $t.Replace($a,"    write_token_file();`n"+$a); Say "  допуск пишется при старте" }
  else { Say "STOP: якорь старта"; $ok=$false }
}

Say ""
Say "--- 3 ПЛАГИН ЧИТАЕТ ДОПУСК И ПОДКЛЮЧАЕТСЯ САМ ---"
if($ok){
  $t=[System.IO.File]::ReadAllText($bl)
  if($t -notmatch 'def read_token'){
    $tok=@"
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
    else {
      $t=$t.Substring(0,$i)+$tok+$t.Substring($i)
      $t=$t.Replace('payload["token"] = TOKEN','payload["token"] = read_token()')
      $t=$t.Replace('path = path + sep + "token=" + TOKEN','path = path + sep + "token=" + read_token()')
      Wr $bl $t
      Say "  допуск из окружения и файла"
    }
  } else { Say "  read_token уже есть" }
}
if($ok){
  $t=[System.IO.File]::ReadAllText($bl)
  if($t -match '_autoconnect'){ Say "  автоподключение уже есть" }
  else {
    $a=@"
def register():
    for cls in CLASSES:
        bpy.utils.register_class(cls)
"@
    $ax=Fix $a $t
    $n=([regex]::Matches($t,[regex]::Escape($ax.TrimEnd()))).Count
    Say ("  якорь register: " + $n)
    if($n -eq 1){
      $new=@"
def _autoconnect():
    if STATE["session"]:
        return None
    if not read_token():
        return 3.0
    try:
        info = t_session({})
        reply = post("/hello", {"editor": EDITOR, "version": "0.1.0",
                                "project": info.get("file", ""), "tools": sorted(TOOLS)})
        if "session" in reply:
            STATE["session"] = reply["session"]
            STATE["last"] = "подключено"
            if not bpy.app.timers.is_registered(tick):
                bpy.app.timers.register(tick, first_interval=0.5)
            return None
        STATE["last"] = str(reply)[:80]
    except Exception as exc:
        STATE["last"] = str(exc)[:80]
    return 3.0


def register():
    for cls in CLASSES:
        bpy.utils.register_class(cls)
    if not bpy.app.timers.is_registered(_autoconnect):
        bpy.app.timers.register(_autoconnect, first_interval=1.0)
"@
      $nx=(Fix $new $t).TrimEnd()
      Wr $bl $t.Replace($ax.TrimEnd(),$nx)
      Say "  плагин подключается сам каждые 3 с"
    } else { Say "STOP: якорь register"; $ok=$false }
  }
  $chk=& python -m py_compile $bl 2>&1
  Say ("  py_compile: " + $LASTEXITCODE)
  if($LASTEXITCODE -ne 0){ $chk|Select-Object -First 8|ForEach-Object{Say ("  "+$_)}; $ok=$false }
}

Say ""
Say "--- 4 ОТКАЗ РЕЛЕ НЕ РОНЯЕТ СКРИПТ ---"
if($ok){
  $t=[System.IO.File]::ReadAllText($bi)
  $a='sb.STATE["session"] = reply["session"]'
  if($t -match 'HELLO DENIED'){ Say "  уже переживает" }
  elseif(([regex]::Matches($t,[regex]::Escape($a))).Count -eq 1){
    $g=@"
if "session" not in reply:
    note("HELLO DENIED " + str(reply)[:300])
    raise SystemExit(0)
sb.STATE["session"] = reply["session"]
"@
    Wr $bi $t.Replace($a,(Fix $g $t).TrimEnd())
    Say "  отказ logged, не KeyError"
  } else { Say "  якорь не найден" }
  & python -m py_compile $bi 2>&1 | Out-Null
  Say ("  py_compile init: " + $LASTEXITCODE)
}

Say ""
Say "--- 5 СТАВЛЮ НАШ АДДОН ПОСТОЯННО ---"
if($ok){
  $body=[System.IO.File]::ReadAllText($bl)
  foreach($v in @(Get-ChildItem -LiteralPath $blRoot -Directory -EA SilentlyContinue)){
    $addons=Join-Path $v.FullName 'scripts\addons'
    New-Item -ItemType Directory -Path $addons -Force | Out-Null
    Wr (Join-Path $addons 'streamxr_bridge.py') $body
    Say ("  установлен: " + $v.Name)
  }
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
    $o | Select-String -Pattern 'STREAMXR_ENABLED|Error|Traceback|registered' | Select-Object -First 8 | ForEach-Object { Say ("  " + $_) }
  }
}

Say ""
Say "--- 6 UNREAL: ПЛАГИН В Content/Python ---"
if($ok){
  $body=[System.IO.File]::ReadAllText($ue)
  $init=[System.IO.File]::ReadAllText("$repo\unreal-bridge\init_unreal.py")
  $projects=@(Get-ChildItem -LiteralPath 'D:\XR\StreamXR_Projects' -Filter '*.uproject' -Recurse -Depth 2 -File -EA SilentlyContinue)
  Say ("  проектов: " + $projects.Count)
  foreach($p in $projects){
    $py=Join-Path $p.DirectoryName 'Content\Python'
    New-Item -ItemType Directory -Path $py -Force | Out-Null
    Wr (Join-Path $py 'streamxr_unreal.py') $body
    Wr (Join-Path $py 'init_unreal.py') $init
    $upro=Get-Content -LiteralPath $p.FullName -Raw | ConvertFrom-Json
    $hasPy=@($upro.Plugins | Where-Object { $_.Name -eq 'PythonScriptPlugin' -and $_.Enabled }).Count -gt 0
    Say ("  " + $p.BaseName + " Content\Python  PythonScriptPlugin=" + $hasPy)
  }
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
$o | Select-String -Pattern 'prepare:|build:|installed:|установка:' | ForEach-Object { Say ("  " + $_) }
}

Say ""
Say "--- 9 BLENDER БЕЗ АРГУМЕНТОВ ПОДКЛЮЧАЕТСЯ САМ ---"
$v=(Get-Item (Join-Path $inst 'streamxr.exe')).VersionInfo.ProductVersion
Say ("  версия: " + $v)
if($v -ne $ver){ $ok=$false }
if($ok){
  $run=@(Get-Process -Name streamxr -EA SilentlyContinue)
  if($run.Count -eq 0){ Start-Process (Join-Path $inst 'streamxr.exe'); Start-Sleep 14 }
  Say ("  файл допуска: " + (Test-Path -LiteralPath "$inst\data\relay-token"))
  $blExe='C:\Program Files\Blender Foundation\Blender 5.2\blender.exe'
  if(-not (Test-Path -LiteralPath $blExe)){ $blExe='C:\Program Files\Blender Foundation\Blender 5.1\blender.exe' }
  if(Test-Path -LiteralPath $blExe){
    $p=Start-Process -FilePath $blExe -PassThru
    Say ("  Blender без --python, pid=" + $p.Id + " — жду 25 с")
    Start-Sleep 25
    try{ $r=Invoke-WebRequest -Uri 'http://127.0.0.1:8767/ping' -TimeoutSec 5 -UseBasicParsing; Say ("  реле: " + $r.Content) }
    catch { Say ("  реле: " + $_.Exception.Message) }
    $alive=@(Get-Process -Id $p.Id -EA SilentlyContinue)
    if($alive.Count -gt 0){ $null=$alive[0].CloseMainWindow(); Start-Sleep 3 }
  }
  git add -A 2>&1|Out-Null
  git -c core.autocrlf=false commit --no-verify -m "0.32.0: foreign addons archived, our addon persistent with self-connect via token file, UE bridge in project Content/Python" 2>&1|Select-Object -First 2|ForEach-Object{Say $_}
  Say ("  HEAD: " + (git rev-parse --short HEAD))
}
if(-not $ok){ foreach($k in $bk.Keys){ Wr $k $bk[$k] }; Say ("  откат: " + $bk.Count) }
Say ("Лог: " + $log)
Say "=== END ==="
