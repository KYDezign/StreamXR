$ErrorActionPreference='Continue'
[Console]::OutputEncoding=[System.Text.Encoding]::UTF8
$repo='D:\XR\StreamXR'; Set-Location $repo
$inst="$env:LOCALAPPDATA\Programs\StreamXR"
$log="$env:USERPROFILE\Desktop\sx_toolresult_probe.txt"
function Say($s){ $t=[string]$s; Write-Host $t; Add-Content -Path $log -Value $t -Encoding UTF8 }
Set-Content -Path $log -Value ("=== SX TOOL RESULT PROBE " + (Get-Date -f 'dd.MM HH:mm:ss') + " ===") -Encoding UTF8
$ac=Join-Path $repo 'frontend\src\agentChat.js'
$l=Get-Content -LiteralPath $ac -Encoding UTF8

Say "--- 1 ФУНКЦИЯ ДИСПЕТЧЕРА ИНСТРУМЕНТОВ ---"
for($i=439;$i -le [Math]::Min(484,$l.Count-1);$i++){ "{0,5}: {1}" -f ($i+1), $l[$i] | ForEach-Object { Say $_ } }

Say ""
Say "--- 2 КТО КЛАДЁТ РЕЗУЛЬТАТ В СООБЩЕНИЯ ---"
$m=@(Select-String -LiteralPath $ac -Pattern "role: 'tool'" -Encoding UTF8 -EA SilentlyContinue)
Say ("  вхождений role tool: " + $m.Count)
foreach($h in $m){
  $n=$h.LineNumber
  $s=[Math]::Max(0,$n-4); $e=[Math]::Min($n+2,$l.Count-1)
  Say ("  --- вокруг строки " + $n + " ---")
  for($i=$s;$i -le $e;$i++){
    $t=$l[$i]; if($t.Length -gt 200){$t=$t.Substring(0,200)}
    Say ("  " + ($i+1) + ": " + $t.Trim())
  }
}

Say ""
Say "--- 3 ГДЕ ВЫЗЫВАЕТСЯ ДИСПЕТЧЕР ---"
$m=@(Select-String -LiteralPath $ac -Pattern 'executeTool|runTool|callTool|dispatchTool|await execute|const result = await' -Encoding UTF8 -EA SilentlyContinue)
Say ("  вхождений: " + $m.Count)
$m | Select-Object -First 20 | ForEach-Object {
  $t=$_.Line.Trim(); if($t.Length -gt 200){$t=$t.Substring(0,200)}
  Say ("  " + $_.LineNumber + ": " + $t)
}

Say ""
Say "--- 4 СЛУЖЕБНЫЕ СТРОКИ И ЭТАПЫ ---"
foreach($p in 'задача «','опыт найден локально','Выполняю план','Анализ запроса','Думаю'){
  $m=@(Select-String -LiteralPath $ac -Pattern $p -Encoding UTF8 -EA SilentlyContinue)
  Say ("  [" + $p + "] " + $m.Count)
  $m | Select-Object -First 3 | ForEach-Object {
    $t=$_.Line.Trim(); if($t.Length -gt 210){$t=$t.Substring(0,210)}
    Say ("    " + $_.LineNumber + ": " + $t)
  }
}

Say ""
Say "--- 5 РАЗМЕР ОТВЕТА core_self ---"
$aj=Join-Path $inst 'data\profile\stream-core\core\architecture.json'
Say ("  architecture.json: " + (Test-Path -LiteralPath $aj))
if(Test-Path -LiteralPath $aj){ Say ("  байт: " + (Get-Item -LiteralPath $aj).Length) }
$inv=Join-Path $repo 'frontend\src-tauri\src\core_inventory.rs'
if(Test-Path -LiteralPath $inv){
  $c=[System.IO.File]::ReadAllText($inv)
  Say ("  модулей в инвентаре: " + ([regex]::Matches($c,'\("')).Count)
}
$ss=Join-Path $repo 'STREAM_SELF.md'
if(Test-Path -LiteralPath $ss){ Say ("  STREAM_SELF.md байт: " + (Get-Item -LiteralPath $ss).Length) }

Say ""
Say "--- 6 ЕСТЬ ЛИ ПЛАН В ОЧЕРЕДИ ---"
$py=@(
'import os,json,glob',
'base=os.path.join(os.environ["LOCALAPPDATA"],"Programs","StreamXR","data","profile","stream-core")',
'for n in ("backlog.json","queue.json","plan.json"):',
'    p=os.path.join(base,n)',
'    print(n, os.path.exists(p), os.path.getsize(p) if os.path.exists(p) else 0)',
'd=os.path.join(base,"mcp")',
'for sub in ("inbox","active"):',
'    p=os.path.join(d,sub)',
'    print(sub, len(glob.glob(os.path.join(p,"*.json"))) if os.path.isdir(p) else "нет")'
)
$tmp=Join-Path $env:TEMP 'sx_plan.py'
[System.IO.File]::WriteAllLines($tmp,$py,(New-Object System.Text.UTF8Encoding($false)))
& python $tmp 2>&1 | ForEach-Object { Say ("  " + $_) }
Say ("Лог: " + $log)
Say "=== END ==="
