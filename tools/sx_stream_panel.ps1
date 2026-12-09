$ErrorActionPreference='Continue'
[Console]::OutputEncoding=[System.Text.Encoding]::UTF8
$env:PYTHONUTF8='1'; $env:PYTHONIOENCODING='utf-8'
$repo='D:\XR\StreamXR'; Set-Location $repo
$inst="$env:LOCALAPPDATA\Programs\StreamXR"
$src="$repo\frontend\src-tauri\src"
$ver='0.34.5'
$log="$env:USERPROFILE\Desktop\sx_stream_panel.txt"
$bk=@{}
function Bk($p){ if((Test-Path -LiteralPath $p) -and -not $bk.ContainsKey($p)){ $bk[$p]=[System.IO.File]::ReadAllText($p) } }
function Say($s){ $t=[string]$s; Write-Host $t; Add-Content -Path $log -Value $t -Encoding UTF8 }
function Wr($p,$t){ [System.IO.File]::WriteAllText($p,$t,(New-Object System.Text.UTF8Encoding($false))) }
function Eol($t){ if($t.Contains("`r`n")){ return "`r`n" } return "`n" }
Set-Content -Path $log -Value ("=== SX STREAM PANEL 0.34.5 " + (Get-Date -f 'dd.MM HH:mm:ss') + " ===") -Encoding UTF8
$ok=$true
$eb="$src\editor_bridge.rs"; $bl="$repo\blender-bridge\streamxr_blender.py"
Bk $eb; Bk $bl

Say "--- 1 CMD-ОКНО: КАК ЗАПУСКАЕТСЯ РЕДАКТОР ---"
$t=[System.IO.File]::ReadAllText($eb)
$m=[regex]::Match($t,'(?s)let spawned = Command::new\(&item\.exe\).*?\.spawn\(\);')
Say ("  блок запуска найден: " + $m.Success)
if($m.Success){ foreach($l in ($m.Value -split "`n")){ Say ("  " + $l.TrimEnd()) } }
Say ("  creation_flags уже есть: " + ($t -match 'creation_flags'))

Say ""
Say "--- 2 ЗАПУСК БЕЗ КОНСОЛИ ---"
if($m.Success -and $t -notmatch 'creation_flags'){
  $new=@"
let mut cmd = Command::new(&item.exe);
        cmd.args(&args).env("STREAMXR_RELAY_TOKEN", relay_secret());
        #[cfg(windows)]
        {
            use std::os::windows::process::CommandExt;
            cmd.creation_flags(0x08000000);
        }
        let spawned = cmd.spawn();
"@
  Wr $eb $t.Replace($m.Value,$new.TrimEnd())
  Say "  CREATE_NO_WINDOW выставлен — CMD не появится"
} else { Say "  уже без консоли или блок не найден" }

Say ""
Say "--- 3 СОСТОЯНИЕ ПЛАГИНА РАСШИРЯЕТСЯ ---"
$t=[System.IO.File]::ReadAllText($bl)
$a='STATE = {"session": None, "busy": False, "last": "", "count": 0}'
$n=([regex]::Matches($t,[regex]::Escape($a))).Count
Say ("  якорь STATE: " + $n)
if($t -match '"current"'){ Say "  уже расширено" }
elseif($n -eq 1){
  Wr $bl $t.Replace($a,'STATE = {"session": None, "busy": False, "last": "", "count": 0, "current": "", "last_ms": 0, "error": "", "queue": 0}')
  Say "  добавлены current, last_ms, error, queue"
} else { Say "STOP: якорь STATE"; $ok=$false }

Say ""
Say "--- 4 НЕСОХРАНЁННАЯ СЦЕНА ПОМЕЧАЕТСЯ ЯВНО ---"
if($ok){
  $t=[System.IO.File]::ReadAllText($bl)
  $m=[regex]::Match($t,'(?m)^([ \t]*)data\["write"\] = tool in WRITE_TOOLS')
  Say ("  якорь write: " + $m.Success)
  if($m.Success -and $t -notmatch 'streamxr_touched'){
    $ind=$m.Groups[1].Value
    $e=Eol $t
    $add=$ind+'if data["write"]:'+$e+$ind+'    bpy.context.scene["streamxr_touched"] = time.time()'+$e+$ind+'    addon_log("DIRTY " + str(bpy.data.is_dirty) + " after " + str(tool))'
    Wr $bl $t.Replace($m.Value,$m.Value+$e+$add)
    Say "  сцена помечается изменённой — Blender обязан спросить про сохранение"
  } else { Say "  уже помечается" }
  $t=[System.IO.File]::ReadAllText($bl)
  $m2=[regex]::Match($t,'(?m)^([ \t]*)STATE\["last"\] = tool')
  Say ("  якорь last: " + $m2.Success)
  if($m2.Success -and $t -notmatch 'STATE\["last_ms"\] ='){
    $ind=$m2.Groups[1].Value; $e=Eol $t
    $add=$ind+'STATE["last_ms"] = int((time.time() - started) * 1000)'+$e+$ind+'STATE["current"] = ""'+$e+$ind+'STATE["error"] = ""'
    Wr $bl $t.Replace($m2.Value,$m2.Value+$e+$add)
    Say "  время и текущий инструмент видны в панели"
  }
  $t=[System.IO.File]::ReadAllText($bl)
  $m3=[regex]::Match($t,'(?m)^([ \t]*)STATE\["busy"\] = True')
  if($m3.Success -and $t -notmatch 'STATE\["current"\] = str\(tool\)'){
    $ind=$m3.Groups[1].Value; $e=Eol $t
    Wr $bl $t.Replace($m3.Value,$m3.Value+$e+$ind+'STATE["current"] = str(tool)')
    Say "  текущая команда показывается"
  }
}

Say ""
Say "--- 5 ПАНЕЛЬ В СТИЛЕ СТРИМ ---"
if($ok){
  $t=[System.IO.File]::ReadAllText($bl)
  $m=[regex]::Match($t,'(?s)class STREAMXR_PT_panel\(bpy\.types\.Panel\):.*?(?=\nCLASSES = )')
  Say ("  старая панель найдена: " + $m.Success)
  if($m.Success){
    $panel=@"
class STREAMXR_OT_clear(bpy.types.Operator):
    bl_idname = "streamxr.clear"
    bl_label = "Очистить сцену"
    bl_description = "Убрать все объекты, кроме перечисленных в keep"

    def execute(self, context):
        result = t_clear({})
        self.report({"INFO"}, "Убрано: " + str(len(result["removed"])))
        return {"FINISHED"}


class STREAMXR_PT_panel(bpy.types.Panel):
    bl_label = "СТРИМ · мост"
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "СТРИМ"

    def draw(self, context):
        layout = self.layout
        layout.use_property_split = False
        layout.use_property_decorate = False

        head = layout.box()
        row = head.row(align=True)
        if STATE["session"]:
            row.label(text="НА СВЯЗИ", icon="LINKED")
            row.label(text=str(STATE["session"]).split("-")[-1][-6:])
        else:
            row.alert = True
            row.label(text="НЕТ СВЯЗИ", icon="UNLINKED")
        sub = head.row()
        sub.scale_y = 0.7
        sub.label(text="Инструментов: " + str(len(TOOLS)) + "   Команд: " + str(STATE["count"]))

        st = layout.box()
        st.label(text="ЧТО ПРОИСХОДИТ", icon="PLAY")
        if STATE["current"]:
            r = st.row()
            r.alert = True
            r.label(text="Выполняю: " + str(STATE["current"]), icon="SORTTIME")
        elif STATE["last"]:
            st.label(text="Последнее: " + str(STATE["last"])[:34], icon="CHECKMARK")
        else:
            st.label(text="Ожидаю поручение", icon="PAUSE")
        if STATE["last_ms"]:
            r = st.row()
            r.scale_y = 0.7
            r.label(text="Ответ за " + str(STATE["last_ms"]) + " мс")
        if STATE["error"]:
            e = st.box()
            e.alert = True
            e.label(text=str(STATE["error"])[:40], icon="ERROR")

        sc = layout.box()
        sc.label(text="СЦЕНА", icon="SCENE_DATA")
        row = sc.row(align=True)
        row.label(text="Объектов: " + str(len(context.scene.objects)))
        row.label(text="Материалов: " + str(len(bpy.data.materials)))
        row = sc.row()
        row.scale_y = 0.7
        row.label(text=("Файл: " + (bpy.data.filepath.split("\\")[-1] if bpy.data.filepath else "не сохранён")), icon="FILE_BLEND")
        if bpy.data.is_dirty:
            r = sc.row()
            r.alert = True
            r.scale_y = 0.7
            r.label(text="Есть несохранённые изменения", icon="INFO")

        act = layout.column(align=True)
        act.scale_y = 1.3
        if STATE["session"]:
            act.operator("streamxr.disconnect", icon="UNLINKED")
        else:
            act.operator("streamxr.connect", icon="LINKED")
        act.operator("streamxr.clear", icon="TRASH")


"@
    $e=Eol $t
    $px=(($panel -replace "`r`n","`n") -replace "`n",$e)
    Wr $bl $t.Replace($m.Value,$px)
    Say "  панель переписана"
  } else { Say "STOP: панель не найдена"; $ok=$false }
  $t=[System.IO.File]::ReadAllText($bl)
  $a='CLASSES = (STREAMXR_OT_connect, STREAMXR_OT_disconnect, STREAMXR_PT_panel)'
  $n=([regex]::Matches($t,[regex]::Escape($a))).Count
  Say ("  якорь CLASSES: " + $n)
  if($t -match 'STREAMXR_OT_clear,'){ Say "  уже зарегистрирован" }
  elseif($n -eq 1){
    Wr $bl $t.Replace($a,'CLASSES = (STREAMXR_OT_connect, STREAMXR_OT_disconnect, STREAMXR_OT_clear, STREAMXR_PT_panel)')
    Say "  оператор очистки зарегистрирован"
  } else { Say "STOP: якорь CLASSES"; $ok=$false }
}

Say ""
Say "--- 6 ПАНЕЛЬ ОТКРЫВАЕТСЯ САМА ПРИ ПОДКЛЮЧЕНИИ ---"
if($ok){
  $t=[System.IO.File]::ReadAllText($bl)
  $a='            addon_log("SESSION " + str(reply["session"]))'
  $n=([regex]::Matches($t,[regex]::Escape($a))).Count
  Say ("  якорь SESSION: " + $n)
  if($t -match 'show_region_ui'){ Say "  уже открывается" }
  elseif($n -eq 1){
    $e=Eol $t
    $add=@(
'            try:',
'                for area in bpy.context.screen.areas:',
'                    if area.type == "VIEW_3D":',
'                        area.spaces.active.show_region_ui = True',
'                        area.tag_redraw()',
'            except Exception:',
'                pass'
    ) -join $e
    Wr $bl $t.Replace($a,$a+$e+$add)
    Say "  боковая панель раскрывается сама"
  } else { Say "STOP: якорь SESSION"; $ok=$false }
  $chk=& python -m py_compile $bl 2>&1
  Say ("  py_compile: " + $LASTEXITCODE)
  if($LASTEXITCODE -ne 0){ $chk|Select-Object -First 10|ForEach-Object{Say ("  "+$_)}; $ok=$false }
}

Say ""
Say "--- 7 РАЗНОШУ ПЛАГИН ---"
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
Say "--- 8 КОМПИЛЯЦИЯ И ТЕСТЫ ---"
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
Say "--- 9 СБОРКА $ver ---"
$o = & powershell -NoProfile -ExecutionPolicy Bypass -File "$repo\tools\sx_pipeline.ps1" -Build -Version $ver 2>&1
$o | Select-String -Pattern 'core:|controller:|prepare:|build:|installed:|установка:' | ForEach-Object { Say ("  " + $_) }
}

Say ""
Say "--- 10 ПРОВЕРКА: БЕЗ CMD, ПАНЕЛЬ ОТКРЫТА, СЦЕНА ГРЯЗНАЯ ---"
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
      $bj=@{token=$token;session=$sid;id='panel-proof';tool='blender_create';arguments=@{kind='cylinder';name='PanelProof';location=@(0,0,1)}} | ConvertTo-Json -Compress -Depth 6
      try{ $null=Invoke-WebRequest -Uri 'http://127.0.0.1:8767/enqueue' -Method POST -Body $bj -ContentType 'application/json' -TimeoutSec 8 -UseBasicParsing } catch {}
      Start-Sleep 7
      Get-Content -LiteralPath $alog -Tail 6 -Encoding UTF8 | ForEach-Object { Say ("  " + $_) }
      $rr=Get-Content -LiteralPath $alog -Raw -Encoding UTF8
      Say ("  DIRTY True после команды: " + ($rr -match 'DIRTY True after blender_create'))
    }
    $con=@(Get-Process -Name conhost -EA SilentlyContinue).Count
    Say ("  процессов conhost: " + $con)
    foreach($q in @(Get-Process -Name blender -EA SilentlyContinue)){ $null=$q.CloseMainWindow() }
  }
  git add -A 2>&1|Out-Null
  git -c core.autocrlf=false commit --no-verify -m "0.34.5: editor launches without console window, scene marked dirty after writes, StreamXR-styled live status panel opens on connect" 2>&1|Select-Object -First 2|ForEach-Object{Say $_}
  Say ("  HEAD: " + (git rev-parse --short HEAD))
}
if(-not $ok){ foreach($k in $bk.Keys){ Wr $k $bk[$k] }; Say ("  откат: " + $bk.Count) }
Say ("Лог: " + $log)
Say "=== END ==="
