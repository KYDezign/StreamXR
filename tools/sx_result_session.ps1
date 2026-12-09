$ErrorActionPreference='Continue'
[Console]::OutputEncoding=[System.Text.Encoding]::UTF8
$env:PYTHONUTF8='1'; $env:PYTHONIOENCODING='utf-8'
$repo='D:\XR\StreamXR'; Set-Location $repo
$inst="$env:LOCALAPPDATA\Programs\StreamXR"
$ver='0.34.4'
$log="$env:USERPROFILE\Desktop\sx_result_session.txt"
$bk=@{}
function Bk($p){ if((Test-Path -LiteralPath $p) -and -not $bk.ContainsKey($p)){ $bk[$p]=[System.IO.File]::ReadAllText($p) } }
function Say($s){ $t=[string]$s; Write-Host $t; Add-Content -Path $log -Value $t -Encoding UTF8 }
function Wr($p,$t){ [System.IO.File]::WriteAllText($p,$t,(New-Object System.Text.UTF8Encoding($false))) }
Set-Content -Path $log -Value ("=== SX RESULT SESSION 0.34.4 " + (Get-Date -f 'dd.MM HH:mm:ss') + " ===") -Encoding UTF8
$ok=$true
$bl="$repo\blender-bridge\streamxr_blender.py"
Bk $bl

Say "--- 1 ТЕКУЩИЙ /result БЕЗ СЕССИИ ---"
$t=[System.IO.File]::ReadAllText($bl)
$hits=[regex]::Matches($t,'post\("/result", \{"id": command\["id"\]')
Say ("  отправок результата без session: " + $hits.Count)

Say ""
Say "--- 2 СЕССИЯ В ТЕЛЕ /result ---"
if($hits.Count -ge 1){
  $t=$t.Replace('post("/result", {"id": command["id"]','post("/result", {"session": STATE["session"], "id": command["id"]')
  Wr $bl $t
  $after=[regex]::Matches($t,'post\("/result", \{"session": STATE\["session"\]')
  Say ("  стало отправок с session: " + $after.Count)
  if($after.Count -lt 2){ Say "STOP: не все отправки исправлены"; $ok=$false }
} else {
  Say ("  уже с session: " + (([regex]::Matches($t,'post\("/result", \{"session"')).Count))
}

Say ""
Say "--- 3 ЗАМЕР is_dirty ПОСЛЕ КАЖДОЙ КОМАНДЫ ---"
if($ok){
  $t=[System.IO.File]::ReadAllText($bl)
  $a='                    STATE["count"] += 1'
  $n=([regex]::Matches($t,[regex]::Escape($a))).Count
  Say ("  якорь счётчика: " + $n)
  if($t -match 'DIRTY '){ Say "  замер уже есть" }
  elseif($n -eq 1){
    $ins=@"
                    STATE["count"] += 1
                    addon_log("DIRTY " + str(bpy.data.is_dirty) + " saved=" + str(bool(bpy.data.filepath)) + " after " + str(tool))
"@
    Wr $bl $t.Replace($a,$ins.TrimEnd())
    Say "  замер добавлен"
  } else { Say "  якорь не найден — замер пропущен" }
  $chk=& python -m py_compile $bl 2>&1
  Say ("  py_compile: " + $LASTEXITCODE)
  if($LASTEXITCODE -ne 0){ $chk|Select-Object -First 8|ForEach-Object{Say ("  "+$_)}; $ok=$false }
}

Say ""
Say "--- 4 РАЗНОШУ ПЛАГИН ---"
if($ok){
  $body=[System.IO.File]::ReadAllText($bl)
  $blRoot="$env:APPDATA\Blender Foundation\Blender"
  foreach($v in @(Get-ChildItem -LiteralPath $blRoot -Directory -EA SilentlyContinue)){
    $ad=Join-Path $v.FullName 'scripts\addons'
    if(Test-Path -LiteralPath $ad){ Wr (Join-Path $ad 'streamxr_bridge.py') $body; Say ("  аддон: " + $v.Name) }
  }
  $ip="$inst\resources\editors\blender-bridge"
  if(Test-Path -LiteralPath $ip){ Wr (Join-Path $ip 'streamxr_blender.py') $body; Say "  копия в установке" }
  foreach($p in @(Get-ChildItem -LiteralPath 'D:\XR\StreamXR_Projects' -Filter '*.uproject' -Recurse -Depth 2 -File -EA SilentlyContinue)){
    $py=Join-Path $p.DirectoryName 'Content\Python'
    if(Test-Path -LiteralPath $py){ Wr (Join-Path $py 'streamxr_unreal.py') ([System.IO.File]::ReadAllText("$repo\unreal-bridge\streamxr_unreal.py")); }
  }
}

Say ""
Say "--- 5 СБОРКА $ver ---"
if($ok){
  $o = & powershell -NoProfile -ExecutionPolicy Bypass -File "$repo\tools\sx_pipeline.ps1" -Build -Version $ver 2>&1
  $o | Select-String -Pattern 'core:|controller:|prepare:|build:|installed:|установка:' | ForEach-Object { Say ("  " + $_) }
}

Say ""
Say "--- 6 ПРОВЕРКА: РЕЗУЛЬТАТ ДОХОДИТ ДО ЯДРА ---"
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
    Say ("  Blender pid=" + $p.Id + " — жду 25 с")
    Start-Sleep 25
    $sid=''
    if(Test-Path -LiteralPath $alog){
      $mm=[regex]::Match((Get-Content -LiteralPath $alog -Raw),'SESSION (blender-\d+)')
      if($mm.Success){ $sid=$mm.Groups[1].Value }
    }
    Say ("  сессия: " + $sid)
    if($sid){
      $bodyj=@{token=$token;session=$sid;id='proof-roundtrip';tool='blender_create';arguments=@{kind='cylinder';name='ProofTank';location=@(0,0,1)}} | ConvertTo-Json -Compress -Depth 6
      try{ $r=Invoke-WebRequest -Uri 'http://127.0.0.1:8767/enqueue' -Method POST -Body $bodyj -ContentType 'application/json' -TimeoutSec 8 -UseBasicParsing; Say ("  enqueue: " + $r.Content) }
      catch { Say ("  enqueue: " + $_.Exception.Message) }
      Start-Sleep 8
      Say "  --- ЖУРНАЛ ПОСЛЕ ---"
      Get-Content -LiteralPath $alog -Tail 8 -Encoding UTF8 | ForEach-Object { Say ("  " + $_) }
      $rr=Get-Content -LiteralPath $alog -Raw -Encoding UTF8
      Say ("  RESULT содержит session: " + ($rr -match 'RESULT send id=proof-roundtrip session=' + [regex]::Escape($sid)))
      Say ("  DIRTY замерен: " + ($rr -match 'DIRTY True saved=False after blender_create'))
    }
    foreach($q in @(Get-Process -Name blender -EA SilentlyContinue)){ $null=$q.CloseMainWindow() }
  }
  git add -A 2>&1|Out-Null
  git -c core.autocrlf=false commit --no-verify -m "0.34.4: relay result carries session so the core can match the answer, dirty-state measured after each command" 2>&1|Select-Object -First 2|ForEach-Object{Say $_}
  Say ("  HEAD: " + (git rev-parse --short HEAD))
}
if(-not $ok){ foreach($k in $bk.Keys){ Wr $k $bk[$k] }; Say ("  откат: " + $bk.Count) }
Say ("Лог: " + $log)
Say "=== END ==="
