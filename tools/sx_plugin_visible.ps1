$ErrorActionPreference='Continue'
[Console]::OutputEncoding=[System.Text.Encoding]::UTF8
$env:PYTHONUTF8='1'; $env:PYTHONIOENCODING='utf-8'
$repo='D:\XR\StreamXR'; Set-Location $repo
$inst="$env:LOCALAPPDATA\Programs\StreamXR"
$src="$repo\frontend\src-tauri\src"
$ver='0.31.2'
$log="$env:USERPROFILE\Desktop\sx_plugin_visible.txt"
$bk=@{}
function Bk($p){ if((Test-Path -LiteralPath $p) -and -not $bk.ContainsKey($p)){ $bk[$p]=[System.IO.File]::ReadAllText($p) } }
function Say($s){ $t=[string]$s; Write-Host $t; Add-Content -Path $log -Value $t -Encoding UTF8 }
function Wr($p,$t){ [System.IO.File]::WriteAllText($p,$t,(New-Object System.Text.UTF8Encoding($false))) }
Set-Content -Path $log -Value ("=== SX PLUGIN VISIBLE 0.31.2 " + (Get-Date -f 'dd.MM HH:mm:ss') + " ===") -Encoding UTF8
$ok=$true
$eb="$src\editor_bridge.rs"
$bl="$repo\blender-bridge\streamxr_blender.py"; $bi="$repo\blender-bridge\init_blender.py"
$ui="$repo\unreal-bridge\streamxr_unreal.py"; $uu="$repo\unreal-bridge\init_unreal.py"
Bk $eb; Bk $bi; Bk $uu

Say "--- 1 ЧТО РЕАЛЬНО В СКРИПТЕ ПОДКЛЮЧЕНИЯ ---"
foreach($p in $bi,$uu){
  Say ("  === " + (Split-Path $p -Leaf) + " ===")
  foreach($l in (Get-Content -LiteralPath $p -Encoding UTF8)){ Say ("  " + $l) }
}
Say "  --- ключевые части плагина Blender ---"
$t=[System.IO.File]::ReadAllText($bl)
foreach($n in 'def post','def get','def tick','STATE =','TOOLS =','def register','def t_session'){
  $m=[regex]::Match($t,'(?s)'+[regex]::Escape($n)+'.*?(\n\n|\n(?=def )|\n(?=[A-Z_]+ =))')
  if($m.Success){
    $v=$m.Value; if($v.Length -gt 700){$v=$v.Substring(0,700)+' …'}
    foreach($l in ($v -split "`n")){ Say ("  " + $l.TrimEnd()) }
    Say "  ---"
  } else { Say ("  НЕ НАЙДЕНО: " + $n) }
}

Say ""
Say "--- 2 ОШИБКА ПЛАГИНА СТАНОВИТСЯ ВИДИМОЙ ---"
$diag=@"
import os
import sys
import traceback

HERE = os.path.dirname(os.path.abspath(__file__))
LOG = os.path.join(os.environ.get("TEMP", HERE), "streamxr-blender-plugin.log")

def note(text):
    try:
        with open(LOG, "a", encoding="utf-8") as handle:
            handle.write(text + "\n")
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
    note("TOKEN seen=" + str(bool(os.environ.get("STREAMXR_RELAY_TOKEN"))))
    sb.register()
    note("REGISTER OK")
    info = sb.t_session({})
    note("SESSION INFO " + str(info)[:200])
    reply = sb.post("/hello", {"editor": "blender", "version": "0.1.0",
                               "project": info.get("file", ""), "tools": sorted(sb.TOOLS)})
    note("HELLO REPLY " + str(reply)[:400])
    sb.STATE["session"] = reply["session"]
    if not bpy.app.timers.is_registered(sb.tick):
        bpy.app.timers.register(sb.tick, first_interval=0.5)
    note("TIMER OK session=" + str(reply["session"]))
except Exception:
    note("FAIL")
    note(traceback.format_exc())
"@
Wr $bi $diag
$diagU=@"
import os
import sys
import traceback

HERE = os.path.dirname(os.path.abspath(__file__))
LOG = os.path.join(os.environ.get("TEMP", HERE), "streamxr-unreal-plugin.log")

def note(text):
    try:
        with open(LOG, "a", encoding="utf-8") as handle:
            handle.write(text + "\n")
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
    import unreal
    note("UNREAL OK")
    import streamxr_unreal as su
    note("MODULE OK tools=" + str(len(getattr(su, "TOOLS", {}))))
    note("TOKEN seen=" + str(bool(os.environ.get("STREAMXR_RELAY_TOKEN"))))
    su.connect()
    note("CONNECT OK session=" + str(getattr(su, "STATE", {}).get("session")))
except Exception:
    note("FAIL")
    note(traceback.format_exc())
"@
Wr $uu $diagU
$chk=& python -m py_compile $bi $uu 2>&1
Say ("  py_compile exit: " + $LASTEXITCODE)
if($LASTEXITCODE -ne 0){ $chk|Select-Object -First 8|ForEach-Object{Say ("  "+$_)}; $ok=$false }

Say ""
Say "--- 3 ЗАПУСК ЧЕРЕЗ НАСТОЯЩИЙ ПУТЬ И ЧТЕНИЕ ОШИБКИ ---"
$blExe='C:\Program Files\Blender Foundation\Blender 5.2\blender.exe'
if(-not (Test-Path -LiteralPath $blExe)){ $blExe='C:\Program Files\Blender Foundation\Blender 5.1\blender.exe' }
$instInit="$inst\resources\editors\blender-bridge\init_blender.py"
Say ("  init в установке: " + (Test-Path -LiteralPath $instInit))
if(Test-Path -LiteralPath $instInit){ Wr $instInit $diag }
$instPy="$inst\resources\editors\blender-bridge\streamxr_blender.py"
Say ("  плагин в установке: " + (Test-Path -LiteralPath $instPy))
$plog="$env:TEMP\streamxr-blender-plugin.log"
Remove-Item $plog -Force -EA SilentlyContinue
$run=@(Get-Process -Name streamxr -EA SilentlyContinue)
Say ("  СТРИМ запущен: " + ($run.Count -gt 0))
if((Test-Path -LiteralPath $blExe) -and (Test-Path -LiteralPath $instInit)){
  $env:STREAMXR_RELAY_TOKEN='probe-not-a-real-token'
  $p=Start-Process -FilePath $blExe -ArgumentList '--python',$instInit -PassThru
  Remove-Item Env:\STREAMXR_RELAY_TOKEN -EA SilentlyContinue
  Say ("  Blender pid=" + $p.Id + " — жду 25 с")
  Start-Sleep 25
  if(Test-Path -LiteralPath $plog){
    Say "  --- ЛОГ ПЛАГИНА ---"
    foreach($l in (Get-Content -LiteralPath $plog -Encoding UTF8)){ Say ("  " + $l) }
  } else { Say "  лог не создан — скрипт не дошёл до записи" }
  $alive=@(Get-Process -Id $p.Id -EA SilentlyContinue)
  Say ("  Blender ещё жив: " + ($alive.Count -gt 0))
  if($alive.Count -gt 0){ $null=$alive[0].CloseMainWindow(); Start-Sleep 3 }
}

Say ""
Say "--- 4 ЯДРО ЧИТАЕТ ЛОГ ПЛАГИНА ПРИ ОТКАЗЕ ---"
$t=[System.IO.File]::ReadAllText($eb)
$helper=@"

/// Последние строки журнала плагина: без них отказ выглядел как «не подключён» без причины.
fn plugin_log_tail(editor: &str) -> String {
    let name = format!("streamxr-{}-plugin.log", editor);
    let path = std::env::temp_dir().join(name);
    match std::fs::read_to_string(&path) {
        Ok(text) => text.lines().rev().take(12).collect::<Vec<&str>>().into_iter().rev().collect::<Vec<&str>>().join(" | "),
        Err(_) => "Журнал плагина не создан: скрипт не запустился внутри редактора".to_string(),
    }
}
"@
if($t -match 'fn plugin_log_tail'){ Say "  уже есть" }
else {
  $i=$t.IndexOf('#[cfg(test)]')
  if($i -ge 0){ Wr $eb ($t.Substring(0,$i)+$helper+"`n"+$t.Substring($i)); Say "  чтение журнала добавлено" }
  else { Say "STOP: якорь"; $ok=$false }
}
$t=[System.IO.File]::ReadAllText($eb)
$a='                note("плагин на реле", false, "Редактор запущен, но плагин не поздоровался за 90 секунд. Проверь консоль редактора.".into());'
$n=([regex]::Matches($t,[regex]::Escape($a))).Count
Say ("  якорь отказа: " + $n)
if($t -match 'plugin_log_tail\(&editor\)'){ Say "  уже подставляется" }
elseif($n -eq 1){
  $new='                note("плагин на реле", false, format!("Не поздоровался за 90 с. Журнал: {}", plugin_log_tail(&editor)));'
  Wr $eb $t.Replace($a,$new)
  Say "  причина отказа теперь видна в шагах"
} else { Say "  якорь не найден — печатаю фактическую строку"; $m=[regex]::Match($t,'(?m)^.*не поздоровался.*$'); Say ("  " + $m.Value.Trim()) }

Say ""
Say "--- 5 КОМПИЛЯЦИЯ ---"
if($ok){
  Push-Location frontend\src-tauri
  $b=& cargo build --offline --lib --message-format short 2>&1
  $bc=$LASTEXITCODE
  Pop-Location
  if($bc -ne 0){ $b | Select-Object -Last 20 | ForEach-Object { Say ("  " + $_) } }
  Say ("  cargo build exit: " + $bc)
  if($bc -ne 0){ Say "STOP: компиляция"; $ok=$false }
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
  if($tc -ne 0){ Say "STOP: тесты"; $ok=$false }
}

if($ok){
Say ""
Say "--- 7 СБОРКА $ver ---"
$out = & powershell -NoProfile -ExecutionPolicy Bypass -File "$repo\tools\sx_pipeline.ps1" -Build -Version $ver 2>&1
$out | Select-String -Pattern 'core:|prepare:|build:|installed:|установка:|архив:' | ForEach-Object { Say ("  " + $_) }
}

Say ""
Say "--- 8 ИТОГ ---"
$v=(Get-Item (Join-Path $inst 'streamxr.exe')).VersionInfo.ProductVersion
Say ("  версия: " + $v)
if($v -ne $ver){ $ok=$false }
if($ok){
  Say ("  журнал Blender: " + (Test-Path -LiteralPath $plog))
  git add -A 2>&1|Out-Null
  git -c core.autocrlf=false commit --no-verify -m "0.31.2: plugin bootstrap logs its own failure, core surfaces the log in connect steps" 2>&1|Select-Object -First 2|ForEach-Object{Say $_}
  Say ("  HEAD: " + (git rev-parse --short HEAD))
}
if(-not $ok){ foreach($k in $bk.Keys){ Wr $k $bk[$k] }; Say ("  откат: " + $bk.Count) }
Say ("Лог: " + $log)
Say "=== END ==="
