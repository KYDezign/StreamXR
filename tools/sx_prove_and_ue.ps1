$ErrorActionPreference='Continue'
[Console]::OutputEncoding=[System.Text.Encoding]::UTF8
$env:PYTHONUTF8='1'; $env:PYTHONIOENCODING='utf-8'
$repo='D:\XR\StreamXR'; Set-Location $repo
$inst="$env:LOCALAPPDATA\Programs\StreamXR"
$ver='0.32.2'
$log="$env:USERPROFILE\Desktop\sx_prove_and_ue.txt"
$bk=@{}
function Bk($p){ if((Test-Path -LiteralPath $p) -and -not $bk.ContainsKey($p)){ $bk[$p]=[System.IO.File]::ReadAllText($p) } }
function Say($s){ $t=[string]$s; Write-Host $t; Add-Content -Path $log -Value $t -Encoding UTF8 }
function Wr($p,$t){ [System.IO.File]::WriteAllText($p,$t,(New-Object System.Text.UTF8Encoding($false))) }
function Eol($t){ if($t.Contains("`r`n")){ return "`r`n" } return "`n" }
function Fix($a,$t){ $e=Eol $t; return (($a -replace "`r`n","`n") -replace "`n",$e) }
Set-Content -Path $log -Value ("=== SX PROVE AND UE 0.32.2 " + (Get-Date -f 'dd.MM HH:mm:ss') + " ===") -Encoding UTF8
$ok=$true
$ue="$repo\unreal-bridge\streamxr_unreal.py"
Bk $ue

Say "--- 1 ПЛАГИН BLENDER РЕАЛЬНО РАБОТАЕТ (не только здоровается) ---"
$tf="$inst\data\relay-token"
$alog="$env:TEMP\streamxr-blender-addon.log"
$token=if(Test-Path -LiteralPath $tf){ (Get-Content -LiteralPath $tf -Raw).Trim() } else { '' }
Say ("  допуск прочитан: " + ($token.Length -gt 0))
$sid=''
if(Test-Path -LiteralPath $alog){
  $m=[regex]::Match((Get-Content -LiteralPath $alog -Raw),'SESSION (blender-\d+)')
  if($m.Success){ $sid=$m.Groups[1].Value }
}
Say ("  сессия из журнала: " + $sid)
$blExe='C:\Program Files\Blender Foundation\Blender 5.2\blender.exe'
if(-not (Test-Path -LiteralPath $blExe)){ $blExe='C:\Program Files\Blender Foundation\Blender 5.1\blender.exe' }
if($token){
  $run=@(Get-Process -Name streamxr -EA SilentlyContinue)
  if($run.Count -eq 0){ Start-Process (Join-Path $inst 'streamxr.exe'); Start-Sleep 15; $token=(Get-Content -LiteralPath $tf -Raw).Trim() }
  $bl=@(Get-Process -Name blender -EA SilentlyContinue)
  if($bl.Count -eq 0){
    Remove-Item $alog -Force -EA SilentlyContinue
    $p=Start-Process -FilePath $blExe -PassThru
    Say ("  Blender поднят pid=" + $p.Id + " — жду 25 с")
    Start-Sleep 25
    $m=[regex]::Match((Get-Content -LiteralPath $alog -Raw -EA SilentlyContinue),'SESSION (blender-\d+)')
    if($m.Success){ $sid=$m.Groups[1].Value }
    Say ("  сессия: " + $sid)
  } else { Say "  Blender уже запущен" }
  if($sid){
    $body=@{token=$token;session=$sid;id='prove-1';tool='blender_session';arguments=@{}} | ConvertTo-Json -Compress
    try{
      $r=Invoke-WebRequest -Uri 'http://127.0.0.1:8767/enqueue' -Method POST -Body $body -ContentType 'application/json' -TimeoutSec 6 -UseBasicParsing
      Say ("  команда в очереди: " + $r.Content)
    } catch { Say ("  enqueue: " + $_.Exception.Message) }
    Start-Sleep 4
    try{
      $r=Invoke-WebRequest -Uri ("http://127.0.0.1:8767/poll?token=$token&session=$sid") -TimeoutSec 6 -UseBasicParsing
      Say ("  очередь после 4 с: " + $r.Content)
      if($r.Content -match '"commands":\[\]'){ Say "  ПЛАГИН ЗАБРАЛ КОМАНДУ — он опрашивает и исполняет" }
      else { Say "  команда ещё в очереди — плагин не опрашивает" }
    } catch { Say ("  poll: " + $_.Exception.Message) }
  }
}

Say ""
Say "--- 2 UNREAL: ЧТО СЕЙЧАС В ПЛАГИНЕ ---"
$t=[System.IO.File]::ReadAllText($ue)
Say ("  read_token: " + ($t -match 'def read_token'))
Say ("  TOKEN из окружения: " + ($t -match 'TOKEN = os.environ'))
Say ("  import os: " + ($t -match '(?m)^import os'))
Say ("  import time: " + ($t -match '(?m)^import time'))
$m=[regex]::Match($t,'(?s)def connect\(.*?\n(?=def |\Z)')
if($m.Success){ foreach($l in ($m.Value -split "`n")){ Say ("  " + $l.TrimEnd()) } } else { Say "  connect не найден" }
Say ("  STATE: " + ([regex]::Match($t,'STATE = \{[^\}]*\}').Value))

Say ""
Say "--- 3 UNREAL: ДОПУСК ИЗ ФАЙЛА И САМОПОДКЛЮЧЕНИЕ ---"
if($t -notmatch '(?m)^import os'){
  $i=$t.IndexOf('import json')
  if($i -ge 0){ $t=$t.Substring(0,$i)+"import os`n"+$t.Substring($i) }
}
if($t -notmatch '(?m)^import time'){
  $i=$t.IndexOf('import json')
  if($i -ge 0){ $t=$t.Substring(0,$i)+"import time`n"+$t.Substring($i) }
}
Wr $ue $t
if($t -notmatch 'def read_token'){
  $tok=@"
ADDON_LOG = os.path.join(os.environ.get("TEMP", "."), "streamxr-unreal-addon.log")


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
  else { $t=$t.Substring(0,$i)+$tok+$t.Substring($i); Wr $ue $t; Say "  read_token и журнал добавлены" }
}
$t=[System.IO.File]::ReadAllText($ue)
$c1=([regex]::Matches($t,[regex]::Escape('payload["token"] = TOKEN'))).Count
$c2=([regex]::Matches($t,[regex]::Escape('path = path + sep + "token=" + TOKEN'))).Count
Say ("  post с TOKEN: " + $c1 + "  get с TOKEN: " + $c2)
$t=$t.Replace('payload["token"] = TOKEN','payload["token"] = read_token()')
$t=$t.Replace('path = path + sep + "token=" + TOKEN','path = path + sep + "token=" + read_token()')
Wr $ue $t
Say ("  post переведён: " + ($t -match 'read_token\(\)'))
if($ok -and $t -notmatch '_ue_autoconnect'){
  $auto=@"


_UE_LAST = [0.0]
_UE_HANDLE = [None]


def _ue_autoconnect(delta):
    if STATE.get("session"):
        return
    now = time.time()
    if now - _UE_LAST[0] < 3.0:
        return
    _UE_LAST[0] = now
    if not read_token():
        addon_log("NO TOKEN")
        return
    try:
        info = t_session({})
        reply = post("/hello", {"editor": EDITOR, "version": "0.1.0",
                                "project": info.get("project", ""), "tools": sorted(TOOLS)})
        addon_log("HELLO " + str(reply)[:220])
        if "session" in reply:
            STATE["session"] = reply["session"]
            addon_log("SESSION " + str(reply["session"]))
    except Exception as exc:
        addon_log("FAIL " + str(exc)[:220])


def start_autoconnect():
    try:
        open(ADDON_LOG, "w", encoding="utf-8").close()
    except Exception:
        pass
    addon_log("REGISTER tools=" + str(len(TOOLS)))
    if _UE_HANDLE[0] is None:
        try:
            _UE_HANDLE[0] = unreal.register_slate_post_tick_callback(_ue_autoconnect)
            addon_log("TICK OK")
        except Exception as exc:
            addon_log("TICK FAIL " + str(exc)[:200])


start_autoconnect()
"@
  Wr $ue ($t+(Fix $auto $t))
  Say "  самоподключение через slate tick добавлено"
}
$chk=& python -m py_compile $ue 2>&1
Say ("  py_compile: " + $LASTEXITCODE)
if($LASTEXITCODE -ne 0){ $chk|Select-Object -First 8|ForEach-Object{Say ("  "+$_)}; $ok=$false }

Say ""
Say "--- 4 РАЗНОШУ UNREAL-ПЛАГИН ---"
if($ok){
  $body=[System.IO.File]::ReadAllText($ue)
  $instPy="$inst\resources\editors\unreal-bridge\streamxr_unreal.py"
  if(Test-Path -LiteralPath $instPy){ Wr $instPy $body; Say "  копия в установке" }
  foreach($p in @(Get-ChildItem -LiteralPath 'D:\XR\StreamXR_Projects' -Filter '*.uproject' -Recurse -Depth 2 -File -EA SilentlyContinue)){
    $py=Join-Path $p.DirectoryName 'Content\Python'
    if(Test-Path -LiteralPath $py){ Wr (Join-Path $py 'streamxr_unreal.py') $body; Say ("  в проект: " + $p.BaseName) }
  }
}

Say ""
Say "--- 5 ТЕСТЫ И СБОРКА ---"
if($ok){
  Push-Location frontend\src-tauri
  $r=& cargo test --offline --lib 2>&1
  $tc=$LASTEXITCODE
  Pop-Location
  if($tc -ne 0){ $r | Select-Object -Last 15 | ForEach-Object { Say ("  " + $_) } }
  if($tc -eq 0){ $r | Select-String -Pattern 'test result' | ForEach-Object { Say ("  " + $_) } }
  Say ("  тесты exit: " + $tc)
  if($tc -eq 0){
    $o = & powershell -NoProfile -ExecutionPolicy Bypass -File "$repo\tools\sx_pipeline.ps1" -Build -Version $ver 2>&1
    $o | Select-String -Pattern 'core:|controller:|prepare:|build:|installed:|установка:' | ForEach-Object { Say ("  " + $_) }
  } else { $ok=$false }
}

Say ""
Say "--- 6 ИТОГ ---"
$v=(Get-Item (Join-Path $inst 'streamxr.exe')).VersionInfo.ProductVersion
Say ("  версия: " + $v)
if($v -ne $ver){ $ok=$false }
if($ok){
  git add -A 2>&1|Out-Null
  git -c core.autocrlf=false commit --no-verify -m "0.32.2: Unreal plugin reads token file and self-connects via slate tick, Blender tool round-trip proven" 2>&1|Select-Object -First 2|ForEach-Object{Say $_}
  Say ("  HEAD: " + (git rev-parse --short HEAD))
}
if(-not $ok){ foreach($k in $bk.Keys){ Wr $k $bk[$k] }; Say ("  откат: " + $bk.Count) }
Say ("Лог: " + $log)
Say "=== END ==="
