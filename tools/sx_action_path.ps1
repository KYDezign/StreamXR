$ErrorActionPreference='Continue'
[Console]::OutputEncoding=[System.Text.Encoding]::UTF8
$repo='D:\XR\StreamXR'; Set-Location $repo
$inst="$env:LOCALAPPDATA\Programs\StreamXR"
$log="$env:USERPROFILE\Desktop\sx_action_path.txt"
function Say($s){ $t=[string]$s; Write-Host $t; Add-Content -Path $log -Value $t -Encoding UTF8 }
Set-Content -Path $log -Value ("=== SX ACTION PATH " + (Get-Date -f 'dd.MM HH:mm:ss') + " ===") -Encoding UTF8

Say "--- 1 ГДЕ ЗАСТРЯЛИ 8 ПОПЫТОК ---"
$py=@(
'import os,sqlite3',
'p=os.path.join(os.environ["LOCALAPPDATA"],"Programs","StreamXR","data","profile","stream-core","learning","figma-community","catalog.sqlite3")',
'db=sqlite3.connect("file:"+p.replace("\\","/")+"?mode=ro",uri=True)',
'db.row_factory=sqlite3.Row',
'for r in db.execute("select id,technique,state,capability_version,diagnostic,updated_at from practice_attempts order by updated_at desc"): print(dict(r))',
'print("--- последние события ---")',
'for r in db.execute("select attempt_id,state,detail,created_at from practice_events order by id desc limit 12"): print(dict(r))'
)
$tmp=Join-Path $env:TEMP 'sx_stall2.py'
[System.IO.File]::WriteAllLines($tmp,$py,(New-Object System.Text.UTF8Encoding($false)))
& python $tmp 2>&1 | ForEach-Object { Say ("  " + $_) }

Say ""
Say "--- 2 КАК sx_action ДОСТАВЛЯЕТСЯ ---"
$cjs=Join-Path $repo 'tools\streamxr_mcp_http.cjs'
Say ("  файл: " + (Test-Path -LiteralPath $cjs))
if(Test-Path -LiteralPath $cjs){
  $m=@(Select-String -LiteralPath $cjs -Pattern 'sx_action|inbox|dispatch|figma_call|action' -Encoding UTF8 -EA SilentlyContinue)
  $m | Select-Object -First 26 | ForEach-Object {
    $s=$_.Line.Trim(); if($s.Length -gt 190){$s=$s.Substring(0,190)}
    Say ("  " + $_.LineNumber + ": " + $s)
  }
}

Say ""
Say "--- 3 КТО ИСПОЛНЯЕТ ДЕЙСТВИЕ В ПРИЛОЖЕНИИ ---"
$js=@(Get-ChildItem (Join-Path $repo 'frontend\src') -Recurse -File -EA SilentlyContinue | Where-Object { $_.Extension -in '.js','.jsx' })
foreach($x in $js){
  $m=@(Select-String -LiteralPath $x.FullName -Pattern 'ui\.inspect|mcpAction|actionRequest|sx_action|drainActions' -Encoding UTF8 -EA SilentlyContinue)
  foreach($h in $m){
    $s=$h.Line.Trim(); if($s.Length -gt 180){$s=$s.Substring(0,180)}
    Say ("  " + $x.Name + ":" + $h.LineNumber + "  " + $s)
  }
}

Say ""
Say "--- 4 ОЧЕРЕДЬ MCP ---"
$q=Join-Path $inst 'data\profile\stream-core\mcp'
foreach($n in 'inbox','active','results'){
  $p=Join-Path $q $n
  if(Test-Path -LiteralPath $p){
    $c=@(Get-ChildItem -LiteralPath $p -File -EA SilentlyContinue).Count
    Say ("  $n : $c файлов")
    Get-ChildItem -LiteralPath $p -File -EA SilentlyContinue | Sort-Object LastWriteTime -Descending | Select-Object -First 3 | ForEach-Object { Say ("    " + $_.Name + "  " + $_.LastWriteTime) }
  } else { Say ("  $n : нет каталога") }
}
$dj=Join-Path $q 'desktop.json'
if(Test-Path -LiteralPath $dj){ Say ("  desktop.json: " + (Get-Content -LiteralPath $dj -Raw)) }

Say ""
Say "--- 5 ЖУРНАЛ ШЛЮЗА ---"
$ga=Join-Path $inst 'data\profile\stream-core\core\gate-audit.jsonl'
Say ("  существует: " + (Test-Path -LiteralPath $ga))
if(Test-Path -LiteralPath $ga){
  $l=@(Get-Content -LiteralPath $ga -Encoding UTF8 -EA SilentlyContinue)
  Say ("  записей: " + $l.Count)
  $l | Select-Object -Last 8 | ForEach-Object { Say ("  " + $_) }
}

Say ""
Say "--- 6 МОСТ СЕЙЧАС ---"
foreach($p in 8765,8766){ Say ("  $p : " + (Test-NetConnection 127.0.0.1 -Port $p -WarningAction SilentlyContinue).TcpTestSucceeded) }
Say ("  Figma запущена: " + (@(Get-Process -Name Figma -EA SilentlyContinue).Count -gt 0))
Say ("Лог: " + $log)
Say "=== END ==="
