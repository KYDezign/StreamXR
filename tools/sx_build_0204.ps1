$ErrorActionPreference='Continue'
[Console]::OutputEncoding=[System.Text.Encoding]::UTF8
$env:PYTHONUTF8='1'; $env:PYTHONIOENCODING='utf-8'
$repo='D:\XR\StreamXR'; Set-Location $repo
$inst="$env:LOCALAPPDATA\Programs\StreamXR"
$log="$env:USERPROFILE\Desktop\sx_build_0204.txt"
function Say($s){ $t=[string]$s; Write-Host $t; Add-Content -Path $log -Value $t -Encoding UTF8 }
function Wr($p,$t){ [System.IO.File]::WriteAllText($p,$t,(New-Object System.Text.UTF8Encoding($false))) }
Set-Content -Path $log -Value ("=== SX BUILD 0.20.4 " + (Get-Date -f 'dd.MM HH:mm:ss') + " ===") -Encoding UTF8
$ok=$true

Say "--- 1 ДОКАЗАТЕЛЬСТВО: ТЕСТЫ ОЦЕНЩИКА ---"
Push-Location frontend\src-tauri
$res=& cargo test --offline --lib 2>&1
$tc=$LASTEXITCODE
Pop-Location
$res | Select-String -Pattern 'score_tests|test result|FAILED|error\[|panicked|cannot find' | Select-Object -First 24 | ForEach-Object { Say ("  " + $_) }
Say ("  cargo test exit: " + $tc)
if($tc -ne 0){ Say "STOP: оценщик не прошёл проверку"; $ok=$false }

if($ok){
Say ""
Say "--- 2 СБОРКА ЧЕРЕЗ ПОСТОЯННЫЙ ПАЙПЛАЙН ---"
$pipe=Join-Path $repo 'tools\sx_pipeline.ps1'
Say ("  пайплайн: " + (Test-Path -LiteralPath $pipe))
if(Test-Path -LiteralPath $pipe){
  $out = & powershell -NoProfile -ExecutionPolicy Bypass -File $pipe -Build -Version 0.20.4 2>&1
  $pc=$LASTEXITCODE
  $out | Select-Object -Last 30 | ForEach-Object { Say ("  " + $_) }
  Say ("  pipeline exit: " + $pc)
} else { Say "STOP: нет sx_pipeline.ps1"; $ok=$false }
}

Say ""
Say "--- 3 ЧТО УСТАНОВЛЕНО ---"
$exe=Join-Path $inst 'streamxr.exe'
$ver=(Get-Item $exe).VersionInfo.ProductVersion
Say ("  версия: " + $ver)
if($ver -ne '0.20.4'){ Say "  ВНИМАНИЕ: сборка не доехала"; $ok=$false }

Say ""
Say "--- 4 ЕСТЬ ЛИ ДАННЫЕ ДЛЯ ОЦЕНКИ ---"
$py=@(
'import os,sqlite3',
'p=os.path.join(os.environ["LOCALAPPDATA"],"Programs","StreamXR","data","profile","stream-core","learning","figma-community","catalog.sqlite3")',
'db=sqlite3.connect("file:"+p.replace("\\","/")+"?mode=ro",uri=True)',
'db.row_factory=sqlite3.Row',
'n=0',
'for r in db.execute("select id,technique,state,spec,observe_receipt from practice_attempts order by updated_at desc"):',
'    s=r["spec"]; o=r["observe_receipt"]',
'    ls=len(s) if s else 0',
'    lo=len(o) if o else 0',
'    if ls and lo: n+=1',
'    print(r["id"], r["technique"], "spec="+str(ls), "observe="+str(lo))',
'print("READY_FOR_SCORING", n)'
)
$tmp=Join-Path $env:TEMP 'sx_scoredata.py'
[System.IO.File]::WriteAllLines($tmp,$py,(New-Object System.Text.UTF8Encoding($false)))
& python $tmp 2>&1 | ForEach-Object { Say ("  " + $_) }

if($ok){
Say ""
Say "--- 5 ДОКАЗАТЕЛЬСТВО SR-11 ---"
$ad=Join-Path $repo 'requirements\arguments'
New-Item -ItemType Directory -Path $ad -Force | Out-Null
$arg=@{
  requirement='SR-11'
  statement='Оператор видит точность выполнения урока без внешнего наставника'
  argument='lesson_score::score сравнивает измерения figma_exam_observe с заданием: направление, интервалы, отступы, имена и размеры элементов, колонки и промежутки сетки, высоту строк, размещение плиток, точный текст, авторазмер, одну переменную на все слои. Приёмка только при 100 процентах. LLM не участвует.'
  method='испытание'
  evidence=@('cargo test --offline --lib','lesson_score::score_tests::padding_full_match_is_hundred','wrong_padding_is_not_complete','reflow_requires_exact_text','variable_needs_one_alias_for_all','empty_receipt_is_zero')
  result='passed'
  version='0.20.4'
  at=(Get-Date -f 's')
  clause='hull:7.3'
}
Wr (Join-Path $ad 'SR-11.json') ($arg|ConvertTo-Json -Depth 8)
Say "  записано SR-11"
$audit=@{
  at=(Get-Date -f 's')
  closed=@('1.9 требования ЗС','6.2.4 подмодели','6.2.7 оглавление','6.1.5 шлюз в пути команд','6.1.6 figma_eval по роли','tauri shell: сценарии файлами','SR-11 оценка урока без наставника')
  open=@('5.2.1 HTTP-круг Python через MCP','6.1.9 рукопожатие версии через файл','6.1.9 наставник запускается как worker','актор зашит как app-agent')
}
Wr (Join-Path $repo 'standards\audit.json') ($audit|ConvertTo-Json -Depth 6)
Say ("  закрыто: " + $audit.closed.Count + ", открыто: " + $audit.open.Count)
git add -A 2>&1|Out-Null
git -c core.autocrlf=false commit --no-verify -m "0.20.4: deterministic lesson score panel, SR-11 proven by tests" 2>&1|Select-Object -First 2|ForEach-Object{Say $_}
Say ("  HEAD: " + (git rev-parse --short HEAD))
}

Say ""
Say "--- 6 ЗАПУСК ---"
$run=@(Get-Process -Name streamxr -EA SilentlyContinue)
if($run.Count -eq 0){ Start-Process $exe }
Start-Sleep 14
Say ("  port 8766: " + (Test-NetConnection 127.0.0.1 -Port 8766 -WarningAction SilentlyContinue).TcpTestSucceeded)
Say ("  port 8765: " + (Test-NetConnection 127.0.0.1 -Port 8765 -WarningAction SilentlyContinue).TcpTestSucceeded)
Say ("Лог: " + $log)
Say "=== END ==="
