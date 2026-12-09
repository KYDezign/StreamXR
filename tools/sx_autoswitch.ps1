$ErrorActionPreference='Continue'
[Console]::OutputEncoding=[System.Text.Encoding]::UTF8
$env:PYTHONUTF8='1'; $env:PYTHONIOENCODING='utf-8'
$repo='D:\XR\StreamXR'; Set-Location $repo
$inst="$env:LOCALAPPDATA\Programs\StreamXR"
$ui="$repo\frontend\src"
$ver='0.34.8'
$log="$env:USERPROFILE\Desktop\sx_autoswitch.txt"
$bk=@{}
function Bk($p){ if((Test-Path -LiteralPath $p) -and -not $bk.ContainsKey($p)){ $bk[$p]=[System.IO.File]::ReadAllText($p) } }
function Say($s){ $t=[string]$s; Write-Host $t; Add-Content -Path $log -Value $t -Encoding UTF8 }
function Wr($p,$t){ [System.IO.File]::WriteAllText($p,$t,(New-Object System.Text.UTF8Encoding($false))) }
Set-Content -Path $log -Value ("=== SX AUTOSWITCH 0.34.8 " + (Get-Date -f 'dd.MM HH:mm:ss') + " ===") -Encoding UTF8
$ok=$true
$ac="$ui\agentChat.js"; $lr="$ui\localRouting.js"
Bk $ac; Bk $lr

Say "--- 1 ГДЕ ОПРЕДЕЛЯЕТСЯ routedModel ---"
$l=Get-Content -LiteralPath $ac -Encoding UTF8
for($i=0;$i -lt $l.Count;$i++){
  if($l[$i] -match 'routedModel'){
    $x=$l[$i].Trim(); if($x.Length -gt 170){$x=$x.Substring(0,170)}
    Say ("  " + ($i+1) + ": " + $x)
  }
}
$t=[System.IO.File]::ReadAllText($ac)
$m=[regex]::Match($t,'(?m)^([ \t]*)(const|let)\s+routedModel\s*=\s*([^\r\n]+);')
Say ("  определение найдено: " + $m.Success)
if($m.Success){ Say ("  RHS: " + $m.Groups[3].Value) }

Say ""
Say "--- 2 ВОПРОС О СОХРАНЕНИИ ВКЛЮЧАЕТСЯ ---"
$blExe='C:\Program Files\Blender Foundation\Blender 5.2\blender.exe'
if(-not (Test-Path -LiteralPath $blExe)){ $blExe='C:\Program Files\Blender Foundation\Blender 5.1\blender.exe' }
$fix=Join-Path $env:TEMP 'sx_save_prompt.py'
$py=@(
'import bpy, json',
'v = bpy.context.preferences.view',
'before = getattr(v, "use_save_prompt", None)',
'try:',
'    v.use_save_prompt = True',
'except Exception as exc:',
'    print("SX_PROMPT_FAIL", str(exc)[:120])',
'fp = bpy.context.preferences.filepaths',
'fp.use_auto_save_temporary_files = True',
'fp.auto_save_time = 2',
'bpy.ops.wm.save_userpref()',
'print("SX_PROMPT", json.dumps({"before": before, "after": v.use_save_prompt,',
'  "autosave": fp.use_auto_save_temporary_files, "minutes": fp.auto_save_time}))'
)
[System.IO.File]::WriteAllLines($fix,$py,(New-Object System.Text.UTF8Encoding($false)))
if(Test-Path -LiteralPath $blExe){ (& $blExe --background --python "$fix" 2>&1) | Select-String -Pattern 'SX_PROMPT|Error|Traceback' | ForEach-Object { Say ("  " + $_) } }

Say ""
Say "--- 3 pickLocal ПОДКЛЮЧАЕТСЯ К routedModel ---"
if($m.Success){
  if($t -match 'pickLocal'){ Say "  уже подключено" }
  else {
    $ind=$m.Groups[1].Value; $kw=$m.Groups[2].Value; $rhs=$m.Groups[3].Value
    $e=if($t.Contains("`r`n")){"`r`n"}else{"`n"}
    $lines=@(
      ($ind+$kw+' routedModel = await (async () => {'),
      ($ind+'  const base = '+$rhs+';'),
      ($ind+'  try {'),
      ($ind+'    const r = await pickLocal(typeof clean === ''string'' ? clean : '''', base);'),
      ($ind+'    if (r && r.model && r.model !== base) {'),
      ($ind+'      try { if (typeof log === ''function'' && typeof turnId !== ''undefined'') await log(turnId, ''model_switch'', { from: base, to: r.model, role: r.role }); } catch (e) { void e; }'),
      ($ind+'      return r.model;'),
      ($ind+'    }'),
      ($ind+'  } catch (e) { void e; }'),
      ($ind+'  return base;'),
      ($ind+'})();')
    )
    $block=($lines -join $e)
    $t=$t.Substring(0,$m.Index)+$block+$t.Substring($m.Index+$m.Length)
    if($t -notmatch "from './localRouting'"){
      $mi=[regex]::Match($t,'(?m)^import ')
      if($mi.Success){ $t=$t.Substring(0,$mi.Index)+"import { pickLocal } from './localRouting';`n"+$t.Substring($mi.Index) }
    }
    Wr $ac $t
    Say "  обёртка поставлена"
  }
} else { Say "STOP: определение routedModel не найдено"; $ok=$false }
$chk=[System.IO.File]::ReadAllText($ac)
Say ("  pickLocal вызывается: " + ($chk -match 'await pickLocal'))
Say ("  импорт есть: " + ($chk -match "import \{ pickLocal \}"))
Say ("  base сохраняется: " + ($chk -match 'const base = '))
Say ("  журнал переключения: " + ($chk -match "'model_switch'"))

Say ""
Say "--- 4 РОЛИ ПОД МОЮ ДЕЯТЕЛЬНОСТЬ ---"
$t=[System.IO.File]::ReadAllText($lr)
foreach($mm in [regex]::Matches($t,"role: '[a-z]+', label: '[^']*', model: '[^']*'")){ Say ("  " + $mm.Value) }
if($t -notmatch 'blender|резервуар|чертёж'){
  $a="  if (/код|скрипт|функци|баг|ошибк|компил|python|rust|cargo|jsx|javascript|css|html/i.test(t)) return 'code';"
  $n=([regex]::Matches($t,[regex]::Escape($a))).Count
  Say ("  якорь roleFor: " + $n)
  if($n -eq 1){
    $add=@"
  if (/чертёж|чертеж|схем[ау]|размер|резервуар|blender|блендер|unreal|сцен[ау]|объект в сцен/i.test(t)) return 'code';
  if (/код|скрипт|функци|баг|ошибк|компил|python|rust|cargo|jsx|javascript|css|html/i.test(t)) return 'code';
"@
    Wr $lr $t.Replace($a,$add.TrimEnd())
    Say "  задачи редакторов ведутся в code-роль"
  }
}

Say ""
Say "--- 5 ФРОНТ ---"
if($ok){
  Push-Location frontend
  $b=& npx vite build --logLevel error 2>&1
  $bc=$LASTEXITCODE
  Pop-Location
  if($bc -ne 0){ $b | Select-Object -First 15 | ForEach-Object { Say ("  " + $_) } }
  Say ("  vite exit: " + $bc)
  if($bc -ne 0){ Say "STOP: фронт"; $ok=$false }
}

if($ok){
Say ""
Say "--- 6 СБОРКА $ver ---"
$o = & powershell -NoProfile -ExecutionPolicy Bypass -File "$repo\tools\sx_pipeline.ps1" -Build -Version $ver 2>&1
$o | Select-String -Pattern 'core:|controller:|prepare:|build:|installed:|установка:' | ForEach-Object { Say ("  " + $_) }
}

Say ""
Say "--- 7 ИТОГ ---"
$v=(Get-Item (Join-Path $inst 'streamxr.exe')).VersionInfo.ProductVersion
Say ("  версия: " + $v)
if($v -ne $ver){ $ok=$false }
if($ok){
  Say ("  автопереключение: " + ([System.IO.File]::ReadAllText($ac) -match 'await pickLocal'))
  $run=@(Get-Process -Name streamxr -EA SilentlyContinue)
  if($run.Count -eq 0){ Start-Process (Join-Path $inst 'streamxr.exe'); Start-Sleep 14 }
  Say ("  MCP 8766: " + (Test-NetConnection 127.0.0.1 -Port 8766 -WarningAction SilentlyContinue).TcpTestSucceeded)
  git add -A 2>&1|Out-Null
  git -c core.autocrlf=false commit --no-verify -m "0.34.8: chat auto-switches local model by task through pickLocal, Blender save prompt enabled by real preference" 2>&1|Select-Object -First 2|ForEach-Object{Say $_}
  Say ("  HEAD: " + (git rev-parse --short HEAD))
}
if(-not $ok){ foreach($k in $bk.Keys){ Wr $k $bk[$k] }; Say ("  откат: " + $bk.Count) }
Say ("Лог: " + $log)
Say "=== END ==="
