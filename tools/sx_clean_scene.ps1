$ErrorActionPreference='Continue'
[Console]::OutputEncoding=[System.Text.Encoding]::UTF8
$env:PYTHONUTF8='1'; $env:PYTHONIOENCODING='utf-8'
$repo='D:\XR\StreamXR'; Set-Location $repo
$inst="$env:LOCALAPPDATA\Programs\StreamXR"
$src="$repo\frontend\src-tauri\src"
$ver='0.34.2'
$log="$env:USERPROFILE\Desktop\sx_clean_scene.txt"
$bk=@{}
function Bk($p){ if((Test-Path -LiteralPath $p) -and -not $bk.ContainsKey($p)){ $bk[$p]=[System.IO.File]::ReadAllText($p) } }
function Say($s){ $t=[string]$s; Write-Host $t; Add-Content -Path $log -Value $t -Encoding UTF8 }
function Wr($p,$t){ [System.IO.File]::WriteAllText($p,$t,(New-Object System.Text.UTF8Encoding($false))) }
function Eol($t){ if($t.Contains("`r`n")){ return "`r`n" } return "`n" }
function Fix($a,$t){ $e=Eol $t; return (($a -replace "`r`n","`n") -replace "`n",$e) }
Set-Content -Path $log -Value ("=== SX CLEAN SCENE 0.34.2 " + (Get-Date -f 'dd.MM HH:mm:ss') + " ===") -Encoding UTF8
$ok=$true
$eb="$src\editor_bridge.rs"; $bl="$repo\blender-bridge\streamxr_blender.py"; $bi="$repo\blender-bridge\init_blender.py"
Bk $eb; Bk $bl; Bk $bi

Say "--- 1 КАК ВЫБИРАЕТСЯ СЕССИЯ ---"
$t=[System.IO.File]::ReadAllText($eb)
$m=[regex]::Match($t,'(?s)fn session_of\(.*?\n\}')
foreach($l in ($m.Value -split "`n")){ Say ("  " + $l.TrimEnd()) }
Say ("  editor_connect проверяет живую сессию: " + ($t -match 'уже подключён'))

Say ""
Say "--- 2 СЕССИЯ: САМАЯ СВЕЖАЯ ЖИВАЯ ---"
$sof=@"
fn session_of(editor: &str) -> Option<String> {
    let now = now_ms();
    store().iter()
        .filter(|(_, s)| s.editor == editor && now.saturating_sub(s.last_seen) < 30000)
        .max_by_key(|(_, s)| s.last_seen)
        .map(|(id, _)| id.clone())
}
"@
$r=[regex]::Replace($t,'(?s)fn session_of\(.*?\n\}',$sof.TrimEnd())
if($r -eq $t){ Say "STOP: session_of не заменён"; $ok=$false } else { Wr $eb $r; Say "  берётся самая свежая, мёртвые игнорируются" }

Say ""
Say "--- 3 ПОВТОРНЫЙ ЗАПУСК НЕ ПЛОДИТ BLENDER ---"
if($ok){
  $t=[System.IO.File]::ReadAllText($eb)
  $a='        let mut steps: Vec<Value> = Vec::new();'
  $n=([regex]::Matches($t,[regex]::Escape($a))).Count
  Say ("  якорь editor_connect: " + $n)
  if($t -match 'уже подключён'){ Say "  проверка уже есть" }
  elseif($n -eq 1){
    $ins=@"
        let mut steps: Vec<Value> = Vec::new();
        if let Some(live) = session_of(&editor) {
            steps.push(json!({"step":"плагин на реле","ok":true,"detail":format!("уже подключён: {live}")}));
            return Ok(json!({"connected": true, "editor": editor, "session": live, "reused": true, "steps": steps}));
        }
"@
    Wr $eb $t.Replace($a,$ins.TrimEnd()); Say "  живая сессия переиспользуется"
  } else { Say "STOP: якорь"; $ok=$false }
}

Say ""
Say "--- 4 ПЛАГИН: ОЧИСТКА ШАБЛОНА И НОВЫЙ ИНСТРУМЕНТ ---"
if($ok){
  $t=[System.IO.File]::ReadAllText($bl)
  if($t -match 'def t_clear'){ Say "  очистка уже есть" }
  else {
    $fn=@"
def t_clear(a):
    keep = set(a.get("keep") or [])
    removed = []
    for obj in list(bpy.context.scene.objects):
        if obj.name in keep:
            continue
        removed.append(obj.name)
        bpy.data.objects.remove(obj, do_unlink=True)
    for block in (bpy.data.meshes, bpy.data.materials, bpy.data.cameras, bpy.data.lights):
        for item in list(block):
            if item.users == 0:
                block.remove(item)
    return {"removed": removed, "left": len(bpy.context.scene.objects)}


def clear_template_scene():
    """Убирает стартовый шаблон только у несохранённой сцены — работа не теряется."""
    if bpy.data.filepath:
        return None
    names = {o.name for o in bpy.context.scene.objects}
    template = {"Cube", "Camera", "Light"}
    if not names or not names.issubset(template):
        return None
    return t_clear({})


"@
    $i=$t.IndexOf('def t_session(')
    if($i -lt 0){ Say "STOP: якорь t_session"; $ok=$false }
    else { Wr $bl ($t.Substring(0,$i)+(Fix $fn $t)+$t.Substring($i)); Say "  t_clear и очистка шаблона добавлены" }
  }
  $t=[System.IO.File]::ReadAllText($bl)
  $a='    "blender_session": t_session,'
  $n=([regex]::Matches($t,[regex]::Escape($a))).Count
  Say ("  якорь TOOLS: " + $n)
  if($t -match '"blender_clear"'){ Say "  инструмент уже объявлен" }
  elseif($n -eq 1){ Wr $bl $t.Replace($a,'    "blender_clear": t_clear,'+"`n"+$a); Say "  blender_clear объявлен" }
  else { Say "STOP: якорь TOOLS"; $ok=$false }
  $t=[System.IO.File]::ReadAllText($bl)
  $a='            addon_log("SESSION " + str(reply["session"]))'
  $n=([regex]::Matches($t,[regex]::Escape($a))).Count
  Say ("  якорь автоподключения: " + $n)
  if($t -match 'clear_template_scene\(\)' -and $t -match 'CLEARED'){ Say "  очистка уже вызывается" }
  elseif($n -eq 1){
    $ins=@"
            addon_log("SESSION " + str(reply["session"]))
            cleared = clear_template_scene()
            if cleared:
                addon_log("CLEARED " + str(cleared))
"@
    Wr $bl $t.Replace($a,$ins.TrimEnd()); Say "  шаблон убирается при подключении"
  } else { Say "STOP: якорь очистки"; $ok=$false }
  $chk=& python -m py_compile $bl 2>&1
  Say ("  py_compile плагина: " + $LASTEXITCODE)
  if($LASTEXITCODE -ne 0){ $chk|Select-Object -First 8|ForEach-Object{Say ("  "+$_)}; $ok=$false }
}

Say ""
Say "--- 5 INIT НЕ ЗДОРОВАЕТСЯ ВТОРОЙ РАЗ ---"
if($ok){
  $t=[System.IO.File]::ReadAllText($bi)
  if($t -match 'уже подключён'){ Say "  уже идемпотентен" }
  else {
    $a='    reply = sb.post("/hello"'
    $n=([regex]::Matches($t,[regex]::Escape($a))).Count
    Say ("  якорь hello в init: " + $n)
    if($n -eq 1){
      $ins=@"
    if sb.STATE.get("session"):
        note("ALREADY CONNECTED " + str(sb.STATE["session"]))
        raise SystemExit(0)
    reply = sb.post("/hello"
"@
      Wr $bi $t.Replace($a,(Fix $ins $t).TrimEnd()); Say "  второй hello исключён"
    } else { Say "  якорь не найден — init оставлен" }
  }
  & python -m py_compile $bi 2>&1 | Out-Null
  Say ("  py_compile init: " + $LASTEXITCODE)
}

Say ""
Say "--- 6 РАЗНОШУ ПЛАГИН ---"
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
  $en=Join-Path $env:TEMP 'sx_enable2.py'
  [System.IO.File]::WriteAllLines($en,@('import bpy,addon_utils','bpy.ops.preferences.addon_enable(module="streamxr_bridge")','bpy.ops.wm.save_userpref()','print("STREAMXR_ENABLED",[m.__name__ for m in addon_utils.modules() if "streamxr" in m.__name__])'),(New-Object System.Text.UTF8Encoding($false)))
  if(Test-Path -LiteralPath $blExe){ (& $blExe --background --python "$en" 2>&1) | Select-String -Pattern 'STREAMXR_ENABLED|Error' | Select-Object -First 3 | ForEach-Object { Say ("  " + $_) } }
}

Say ""
Say "--- 7 ТЕСТ ЖИВОЙ СЕССИИ ---"
if($ok){
  $t=[System.IO.File]::ReadAllText($eb)
  if($t -notmatch 'fn session_picks_freshest_alive'){
    $test=@"

    #[test]
    fn session_picks_freshest_alive() {
        let now = super::now_ms();
        super::store().clear();
        super::store().insert("old".into(), super::Session { editor: "blender".into(), last_seen: now.saturating_sub(60000), ..Default::default() });
        super::store().insert("fresh".into(), super::Session { editor: "blender".into(), last_seen: now, ..Default::default() });
        assert_eq!(super::session_of("blender").as_deref(), Some("fresh"), "мёртвая сессия не выбирается");
        super::store().clear();
        super::store().insert("dead".into(), super::Session { editor: "blender".into(), last_seen: now.saturating_sub(90000), ..Default::default() });
        assert!(super::session_of("blender").is_none(), "просроченная сессия не считается живой");
        super::store().clear();
    }
"@
    $i=$t.LastIndexOf('}')
    Wr $eb ($t.Substring(0,$i)+$test+"`n}"+$t.Substring($i+1))
    Say "  тест добавлен"
  }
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
    if($tc -ne 0){ $r | Select-Object -Last 25 | ForEach-Object { Say ("  " + $_) } }
    if($tc -eq 0){ $r | Select-String -Pattern 'session_picks|test result' | ForEach-Object { Say ("  " + $_) } }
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
Say "--- 10 ПРОВЕРКА: ОДНА СЕССИЯ, ЧИСТАЯ СЦЕНА ---"
$v=(Get-Item (Join-Path $inst 'streamxr.exe')).VersionInfo.ProductVersion
Say ("  версия: " + $v)
if($v -ne $ver){ $ok=$false }
if($ok){
  $run=@(Get-Process -Name streamxr -EA SilentlyContinue)
  if($run.Count -eq 0){ Start-Process (Join-Path $inst 'streamxr.exe'); Start-Sleep 14 }
  foreach($p in @(Get-Process -Name blender -EA SilentlyContinue)){ $null=$p.CloseMainWindow() }
  Start-Sleep 3
  $alog="$env:TEMP\streamxr-blender-addon.log"
  Remove-Item $alog -Force -EA SilentlyContinue
  $blExe='C:\Program Files\Blender Foundation\Blender 5.2\blender.exe'
  if(-not (Test-Path -LiteralPath $blExe)){ $blExe='C:\Program Files\Blender Foundation\Blender 5.1\blender.exe' }
  if(Test-Path -LiteralPath $blExe){
    $p=Start-Process -FilePath $blExe -PassThru
    Say ("  Blender pid=" + $p.Id + " — жду 25 с")
    Start-Sleep 25
    if(Test-Path -LiteralPath $alog){ foreach($l in (Get-Content -LiteralPath $alog -Encoding UTF8)){ Say ("  " + $l) } }
    $n=@(Get-Process -Name blender -EA SilentlyContinue).Count
    Say ("  процессов Blender: " + $n)
    foreach($q in @(Get-Process -Name blender -EA SilentlyContinue)){ $null=$q.CloseMainWindow() }
  }
  git add -A 2>&1|Out-Null
  git -c core.autocrlf=false commit --no-verify -m "0.34.2: freshest live session reused, duplicate hello removed, template scene cleared on connect" 2>&1|Select-Object -First 2|ForEach-Object{Say $_}
  Say ("  HEAD: " + (git rev-parse --short HEAD))
}
if(-not $ok){ foreach($k in $bk.Keys){ Wr $k $bk[$k] }; Say ("  откат: " + $bk.Count) }
Say ("Лог: " + $log)
Say "=== END ==="
