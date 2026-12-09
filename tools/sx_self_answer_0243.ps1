$ErrorActionPreference='Continue'
[Console]::OutputEncoding=[System.Text.Encoding]::UTF8
$repo='D:\XR\StreamXR'; Set-Location $repo
$inst="$env:LOCALAPPDATA\Programs\StreamXR"
$ver='0.24.3'
$log="$env:USERPROFILE\Desktop\sx_self_answer_0243.txt"
$bk=@{}
function Bk($p){ if((Test-Path -LiteralPath $p) -and -not $bk.ContainsKey($p)){ $bk[$p]=[System.IO.File]::ReadAllText($p) } }
function Say($s){ $t=[string]$s; Write-Host $t; Add-Content -Path $log -Value $t -Encoding UTF8 }
function Wr($p,$t){ [System.IO.File]::WriteAllText($p,$t,(New-Object System.Text.UTF8Encoding($false))) }
Set-Content -Path $log -Value ("=== SX SELF ANSWER 0.24.3 " + (Get-Date -f 'dd.MM HH:mm:ss') + " ===") -Encoding UTF8
$ok=$true
$ac="$repo\frontend\src\agentChat.js"; Bk $ac
$t=[System.IO.File]::ReadAllText($ac)

Say "--- 1 ЗАМЕР В ПРОМПТ ВМЕСТО ВЫЗОВА ---"
$i=$t.IndexOf('const selfRequest')
Say ("  якорь selfRequest: " + $i)
if($t -match 'ЗАМЕР САМОГО СЕБЯ'){ Say "  уже внедрено" }
elseif($i -ge 0){
  $k=$t.IndexOf('if (selfRequest)', $i)
  $j=$t.IndexOf("`n", $k)
  Say ("  конец блока: " + $j)
  if($k -gt $i -and $j -gt $k){
    $block=@"
const selfRequest = /архитектур|из чего (ты|вы|он) состо|на чем (ты|вы|он) (разработан|построен|сделан)|проанализируй себя|расскажи о себе|что ты умеешь|твои (навыки|инструменты)|самоанализ|состав системы/i.test(text || '');
  if (selfRequest) {
    try {
      const s = await invoke('core_self');
      const mods = (s.modules || []).slice().sort((a, b) => b.lines - a.lines).slice(0, 12)
        .map(m => m.module + '.rs — ' + m.lines).join('; ');
      const counts = JSON.stringify(s.catalogCounts || {});
      msgs.push({ role: 'system', content: 'ЗАМЕР САМОГО СЕБЯ (core_self). Отвечай только по этим данным, связным текстом, с числами. '
        + 'Продукт: ' + s.product + ', версия ' + s.version + '. Оболочка: ' + s.shell + '. '
        + 'Модулей Rust: ' + s.moduleCount + ', всего строк: ' + s.totalLines + '. Крупнейшие модули: ' + mods + '. '
        + 'Назначение: core_db — каталог обучения через rusqlite; core_gate — шлюз прав deny-by-default; lesson_score — детерминированная оценка урока без LLM; learning_nav — маршрут ссылки через плагин; figma_bridge — relay и очередь команд; figma_course — жизненный цикл курса; mcp — хост инструментов. '
        + 'Транспорты: MCP 8766 слушает ' + (s.transports && s.transports.mcp ? s.transports.mcp.listening : 'неизвестно') + '; relay 8765 слушает ' + (s.transports && s.transports.relay ? s.transports.relay.listening : 'неизвестно') + '. '
        + 'Хранилище: ' + (s.storage ? s.storage.engine : 'неизвестно') + '. Счётчики каталога: ' + counts + '. '
        + 'Процессов Figma: ' + s.figmaProcesses + '. Figma — инструмент интеграции, а не состав системы. '
        + 'Знания о дизайне из figma_ref относятся к предмету работы и к вопросу о себе не относятся. '
        + 'Не вызывай core.list и core.arsenal для этого вопроса и не пересказывай инструкции агентов. Дай ответ по замеру.' });
    } catch (e) {
      msgs.push({ role: 'system', content: 'Замер core_self недоступен: ' + String(e) + '. Прочитай STREAM_SELF.md через core.read и прямо скажи, что замер недоступен. Не выдумывай состав системы.' });
    }
  }
  
"@
    $t=$t.Substring(0,$i) + $block + $t.Substring($j+1)
    Wr $ac $t
    Say "  замер внедрён в промпт"
  } else { Say "STOP: границы блока"; $ok=$false }
} else { Say "STOP: якорь selfRequest"; $ok=$false }

Say ""
Say "--- 2 ЧЕСТНАЯ МЕТКА ЭТАПА ---"
if($ok){
  $t=[System.IO.File]::ReadAllText($ac)
  $a="live.phase('Выполняю план', routedModel);"
  $n=([regex]::Matches($t,[regex]::Escape($a))).Count
  Say ("  якорь метки: " + $n)
  if($t -match 'Разбираю запрос'){ Say "  уже исправлено" }
  elseif($n -eq 1){
    $new="live.phase(approvedReceipt || backlogTask ? 'Выполняю план' : 'Разбираю запрос', routedModel);"
    Wr $ac $t.Replace($a,$new)
    Say "  метка зависит от наличия плана"
  } else { Say "STOP: якорь метки"; $ok=$false }
}

Say ""
Say "--- 3 ПРОВЕРКА ---"
if($ok){
  $t=[System.IO.File]::ReadAllText($ac)
  Say ("  замер в промпте: " + ($t -match 'ЗАМЕР САМОГО СЕБЯ'))
  Say ("  вызов core_self: " + ($t -match "await invoke\('core_self'\)"))
  Say ("  честная метка: " + ($t -match 'Разбираю запрос'))
  Say ("  инструмент self остался: " + ($t -match "call.tool === 'self'"))
  Push-Location frontend
  $b=& npx vite build --logLevel error 2>&1
  $bc=$LASTEXITCODE
  Pop-Location
  $b | Select-Object -Last 8 | ForEach-Object { Say ("  " + $_) }
  Say ("  vite build exit: " + $bc)
  if($bc -ne 0){ Say "STOP: сборка интерфейса"; $ok=$false }
}

if($ok){
Say ""
Say "--- 4 СБОРКА $ver ---"
$out = & powershell -NoProfile -ExecutionPolicy Bypass -File "$repo\tools\sx_pipeline.ps1" -Build -Version $ver 2>&1
$out | Select-String -Pattern 'Материалов|core:|prepare:|build:|installed:' | ForEach-Object { Say ("  " + $_) }
}

Say ""
Say "--- 5 ИТОГ ---"
$v=(Get-Item (Join-Path $inst 'streamxr.exe')).VersionInfo.ProductVersion
Say ("  версия: " + $v)
if($v -ne $ver){ $ok=$false }
if($ok){
  git add -A 2>&1|Out-Null
  git -c core.autocrlf=false commit --no-verify -m "0.24.3: self-measurement injected into prompt, honest phase label without a plan" 2>&1|Select-Object -First 2|ForEach-Object{Say $_}
  Say ("  HEAD: " + (git rev-parse --short HEAD))
  $run=@(Get-Process -Name streamxr -EA SilentlyContinue)
  if($run.Count -eq 0){ Start-Process (Join-Path $inst 'streamxr.exe') }
  Start-Sleep 12
  Say ("  port 8766: " + (Test-NetConnection 127.0.0.1 -Port 8766 -WarningAction SilentlyContinue).TcpTestSucceeded)
}
if(-not $ok){ foreach($k in $bk.Keys){ Wr $k $bk[$k] }; Say ("  откат: " + $bk.Count) }
Say ("Лог: " + $log)
Say "=== END ==="
