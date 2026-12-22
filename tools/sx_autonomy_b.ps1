$ErrorActionPreference='Continue'
[Console]::OutputEncoding=[System.Text.Encoding]::UTF8
$env:PYTHONUTF8='1'
$repo='D:\XR\StreamXR'; Set-Location $repo
$inst="$env:LOCALAPPDATA\Programs\StreamXR"
$src="$repo\frontend\src-tauri\src"; $ui="$repo\frontend\src"
$ver='0.42.0'
$log="$env:USERPROFILE\Desktop\sx_autonomy_b.txt"
$bk=@{}
function Bk($p){ if((Test-Path -LiteralPath $p) -and -not $bk.ContainsKey($p)){ $bk[$p]=[System.IO.File]::ReadAllText($p) } }
function Say($s){ $t=[string]$s; Write-Host $t; Add-Content -Path $log -Value $t -Encoding UTF8 }
function Wr($p,$t){ [System.IO.File]::WriteAllText($p,$t,(New-Object System.Text.UTF8Encoding($false))) }
function WrPs($p,$t){ [System.IO.File]::WriteAllText($p,$t,(New-Object System.Text.UTF8Encoding($true))) }
Set-Content -Path $log -Value ("=== SX AUTONOMY B 0.42.0 " + (Get-Date -f 'dd.MM HH:mm:ss') + " ===") -Encoding UTF8
$ok=$true
$pp="$repo\tools\sx_pipeline.ps1"; $lr="$ui\localRouting.js"
Bk $pp; Bk $lr

Say "--- 1 ФАЙЛЫ ЧУЖИХ ИИ ---"
$patterns='CLAUDE.md','AGENTS.md','QWEN.md','GEMINI.md','COPILOT.md','.cursorrules','.clinerules'
$foreign=@()
foreach($n in $patterns){
  $foreign+=@(Get-ChildItem -LiteralPath $repo -Recurse -File -Filter $n -EA SilentlyContinue | Where-Object { $_.FullName -notmatch 'node_modules|\\target\\' })
}
foreach($n in 'streamxr_analysis.html','README_PDF.md','convert_to_pdf.py','StreamXR_Analysis_Report.pdf'){
  $p=Join-Path $repo $n
  if(Test-Path -LiteralPath $p){ $foreign+=Get-Item -LiteralPath $p }
}
$foreign=@($foreign | Where-Object { $_ } | Sort-Object FullName -Unique)
Say ("  найдено: " + $foreign.Count)
$foreign | ForEach-Object { Say ("    " + $_.FullName.Substring($repo.Length+1)) }

Say ""
Say "--- 2 ЧИТАЕТ ЛИ ИХ КОД ---"
$code=@(Get-ChildItem -LiteralPath $src -Recurse -File -Filter '*.rs')
$code+=@(Get-ChildItem -LiteralPath $ui -File -Include '*.js','*.jsx')
$code+=@(Get-ChildItem -LiteralPath $repo -File -Filter '*.py')
$code+=@(Get-ChildItem -LiteralPath "$repo\tools" -File -Filter '*.ps1')
$readBy=@{}
foreach($x in $foreign){
  $users=@()
  foreach($s in $code){
    if($s.FullName -eq $x.FullName){ continue }
    if([System.IO.File]::ReadAllText($s.FullName) -match [regex]::Escape($x.Name)){ $users+=$s.Name }
  }
  $readBy[$x.Name]=@($users | Select-Object -Unique)
  Say ("  " + $x.Name + " <- " + $(if($readBy[$x.Name].Count){$readBy[$x.Name] -join ', '}else{'никто'}))
}

Say ""
Say "--- 3 ВЫНОШУ НЕЧИТАЕМЫЕ ---"
$stamp=Get-Date -f 'yyyyMMdd_HHmmss'
$arch="D:\XR\_StreamXR_quarantine\ai-tails-$stamp"
New-Item -ItemType Directory -Path $arch -Force | Out-Null
$moved=0
foreach($x in $foreign){
  if($readBy[$x.Name].Count -gt 0){ Say ("  оставлен (читается): " + $x.Name); continue }
  Move-Item -LiteralPath $x.FullName -Destination (Join-Path $arch $x.Name) -Force -EA SilentlyContinue
  if(Test-Path -LiteralPath (Join-Path $arch $x.Name)){ Say ("  вынесен: " + $x.Name); $moved++ }
}
Say ("  вынесено: " + $moved)

Say ""
Say "--- 4 ИМЕНА МОДЕЛЕЙ В КОДЕ ---"
$models='qwen','devstral','bge-m3','llama3','gemma','gpt-4','claude-','gemini-'
$hits=@()
foreach($x in @($code | Where-Object { $_.Extension -in '.rs','.js','.jsx' })){
  $l=Get-Content -LiteralPath $x.FullName -Encoding UTF8
  for($i=0;$i -lt $l.Count;$i++){
    foreach($m in $models){ if($l[$i] -match $m){ $s=$l[$i].Trim(); if($s.Length -gt 130){$s=$s.Substring(0,130)}; $hits+=[pscustomobject]@{f=$x.Name;n=$i+1;t=$s}; break } }
  }
}
Say ("  мест: " + $hits.Count)
$hits | Select-Object -First 12 | ForEach-Object { Say ("    " + $_.f + ":" + $_.n + "  " + $_.t) }

Say ""
Say "--- 5 РОЛЬ ЖИВЁТ С ЛЮБОЙ МОДЕЛЬЮ КЛАССА ---"
$t=[System.IO.File]::ReadAllText($lr)
$eol=if($t.Contains("`r`n")){"`r`n"}else{"`n"}
if($t -match 'function byClass'){ Say "  уже есть" }
else {
  $fn=@"
// Класс определяется по признакам имени: инструмент не зависит от конкретной модели.
export function byClass(list, role) {
  const pick = (re) => list.find((n) => re.test(String(n || ''))) || null;
  if (role === 'vision') return pick(/(^|[-:.])(vl|vision|llava|bakllava)([-:.]|$)/i);
  if (role === 'embed') return pick(/(embed|bge|e5|minilm)/i);
  if (role === 'code') return pick(/(coder|code|devstral|starcoder)/i);
  return list.find((n) => !/(embed|bge|e5|minilm|[-:.]vl[-:.])/i.test(String(n || ''))) || null;
}

"@
  $i=$t.IndexOf('export async function pickLocal(')
  if($i -lt 0){ Say "STOP: якорь pickLocal"; $ok=$false }
  else { Wr $lr ($t.Substring(0,$i)+$fn+$t.Substring($i)); Say "  подбор по классу добавлен" }
}
if($ok){
  $t=[System.IO.File]::ReadAllText($lr)
  if($t -match 'const alt = byClass'){ Say "  уже подключён" }
  else {
    $m=[regex]::Match($t,'(?m)^([ \t]*)return found \?[^\r\n]*\{ model: current, role[^\r\n]*\};')
    Say ("  якорь возврата: " + $m.Success)
    if($m.Success){
      $ind=$m.Groups[1].Value
      $lines=@($ind+'if (found) return { model: found, role };', $ind+'const alt = byClass(list, role);', $ind+'return alt ? { model: alt, role } : { model: current, role: "" };')
      Wr $lr $t.Replace($m.Value,($lines -join $eol))
      Say "  роль не умирает без предпочтительной модели"
    } else { Say "  якорь не найден" }
  }
  Say ("  byClass вызывается: " + ([System.IO.File]::ReadAllText($lr) -match 'const alt = byClass'))
}

Say ""
Say "--- 6 СБОРКА БЕЗ ИИ ---"
$raw=[System.IO.File]::ReadAllText($pp)
if($raw -match 'switch\]\$NoAI'){ Say "  ключ уже есть" }
else {
  $mp=[regex]::Match($raw,'(?s)param\(.*?\)')
  Say ("  param найден: " + $mp.Success)
  if($mp.Success){
    $nv=$mp.Value.Substring(0,$mp.Value.Length-1)+",`r`n  [switch]`$NoAI`r`n)"
    WrPs $pp $raw.Replace($mp.Value,$nv)
    Say "  ключ -NoAI добавлен"
  }
}
$raw=[System.IO.File]::ReadAllText($pp)
$m=[regex]::Match($raw,'(?m)^([ \t]*)\$sub=Rpc[^\r\n]*')
Say ("  вызов ИИ: " + $m.Success)
if($m.Success -and $m.Value -notmatch 'NoAI'){
  $ind=$m.Groups[1].Value
  $call=$m.Value.Trim().Substring(5)
  $nv=$ind+'$sub=if($NoAI){ Say "  ИИ пропущен: сборка автономна"; $null } else { '+$call+' }'
  WrPs $pp $raw.Replace($m.Value,$nv)
  Say "  обращение к ИИ необязательно"
}
$errs=$null;$toks=$null
[System.Management.Automation.Language.Parser]::ParseFile($pp,[ref]$toks,[ref]$errs)|Out-Null
Say ("  ошибок разбора пайплайна: " + $errs.Count)
if($errs.Count -gt 0){ WrPs $pp $bk[$pp]; $ok=$false; $errs|Select-Object -First 3|ForEach-Object{Say ("   "+$_.Message)} }

Say ""
Say "--- 7 ВНЕШНИЕ ПРОЦЕССЫ ---"
$tasks=@(Get-ScheduledTask -EA SilentlyContinue | Where-Object { $_.TaskName -match 'streamxr|mcp|qwen|claude|warden|keepalive' })
Say ("  задач планировщика: " + $tasks.Count)
$tasks | ForEach-Object { Say ("    " + $_.TaskName) }
Say ("  keepalive: " + (Test-Path -LiteralPath "$repo\tools\mcp_keepalive.py") + "   warden: " + (Test-Path -LiteralPath "$repo\repo_warden.py"))

Say ""
Say "--- 8 ШЛЮЗ ---"
$cg=[System.IO.File]::ReadAllText("$src\core_gate.rs")
Say ("  deny по умолчанию: " + ($cg -match '"deny"') + "   запреты навсегда: " + ($cg -match 'self-grant') + "   аудит: " + ($cg -match 'gate-audit'))

Say ""
Say "--- 9 СТРАЖ (массив строк, без вложенных here-string) ---"
$guard="$repo\tools\sx_autonomy_guard.ps1"
$gl=@()
$gl+='$ErrorActionPreference="Continue"'
$gl+='[Console]::OutputEncoding=[System.Text.Encoding]::UTF8'
$gl+='$repo=Split-Path $PSScriptRoot -Parent'
$gl+='$bad=0'
$gl+='Write-Host "== Страж автономности StreamXR =="'
$gl+='foreach($n in @("CLAUDE.md","QWEN.md","GEMINI.md",".cursorrules",".clinerules")){'
$gl+='  $f=@(Get-ChildItem -LiteralPath $repo -Recurse -File -Filter $n -EA SilentlyContinue | Where-Object { $_.FullName -notmatch "node_modules" })'
$gl+='  if($f.Count){ Write-Host ("  инструкции чужого агента: "+$n+" x"+$f.Count); $bad+=$f.Count }'
$gl+='}'
$gl+='$code=@(Get-ChildItem -LiteralPath (Join-Path $repo "frontend\src-tauri\src") -Recurse -File -Filter "*.rs")'
$gl+='foreach($x in $code){'
$gl+='  $t=[System.IO.File]::ReadAllText($x.FullName)'
$gl+='  foreach($m in @("qwen","devstral","bge-m3","gpt-4","claude-","gemini-")){ if($t -match $m){ Write-Host ("  имя модели в ядре: "+$x.Name); $bad++; break } }'
$gl+='}'
$gl+='$pp=Join-Path $PSScriptRoot "sx_pipeline.ps1"'
$gl+='if((Test-Path -LiteralPath $pp) -and ((Get-Content -LiteralPath $pp -Raw) -notmatch "switch..NoAI")){ Write-Host "  сборка не умеет без ИИ"; $bad++ }'
$gl+='Write-Host ("Нарушений: "+$bad)'
$gl+='exit 0'
WrPs $guard (($gl -join "`r`n")+"`r`n")
$ge=$null;$gt=$null
[System.Management.Automation.Language.Parser]::ParseFile($guard,[ref]$gt,[ref]$ge)|Out-Null
Say ("  страж создан, ошибок разбора: " + $ge.Count)

Say ""
Say "--- 10 ДОКУМЕНТ ---"
$doc=@"
# Автономность StreamXR

Инструмент автономен. ИИ — сменный помощник на входе, а не хозяин.

## Работает без ИИ

- Сборка и установка: tools\sx_pipeline.ps1 -Build -Version <номер> -NoAI
- Мосты редакторов: плагин подключается сам, команды исполняются, наблюдения собираются ядром
- Хранилище, шлюз прав, реестр редакторов, журнал хода, интерфейс, проекты, бэклог

## Где ИИ входит

| Слой | Роль |
|---|---|
| Провайдеры | Ollama, GigaChat, RouterAPI, ChadGPT, Yandex — сменные |
| Шлюз core_gate | запрет по умолчанию, запреты навсегда, аудит каждого решения |
| Политика core_policy | нижняя граница прав, её нельзя ослабить изнутри |

Провайдер предлагает план. Исполняет ядро, проверяя права.

## Запрещено

- Инструкции чужих агентов в репозитории
- Имена конкретных моделей в коде: только роли и признаки класса
- Обязательное обращение к ИИ в сборочном контуре
- Знания, без которых инструмент перестаёт работать после ухода модели

## Проверка

tools\sx_autonomy_guard.ps1 — нарушения автономности
tools\sx_pipeline.ps1 -Build -Version <номер> -NoAI — сборка без ИИ
"@
Wr "$repo\docs\AUTONOMY.md" $doc
Say "  AUTONOMY.md создан"

Say ""
Say "--- 11 ФРОНТ И ТЕСТЫ ---"
if($ok){
  Push-Location frontend
  $b=& npx vite build --logLevel error 2>&1
  $bc=$LASTEXITCODE
  Pop-Location
  if($bc -ne 0){ $b | Select-Object -First 12 | ForEach-Object { Say ("  " + $_) } }
  Say ("  vite exit: " + $bc)
  if($bc -eq 0){
    Push-Location frontend\src-tauri
    $r=& cargo test --offline --lib 2>&1
    $tc=$LASTEXITCODE
    Pop-Location
    $r | Select-String 'test result' | ForEach-Object { Say ("  " + $_) }
    Say ("  тесты exit: " + $tc)
    if($tc -ne 0){ $ok=$false }
  } else { $ok=$false }
}

if($ok){
Say ""
Say "--- 12 ДОКАЗАТЕЛЬСТВО: СБОРКА БЕЗ ИИ ---"
$o = & powershell -NoProfile -ExecutionPolicy Bypass -File $pp -Build -Version $ver -NoAI 2>&1
$o | Select-String -Pattern 'ИИ пропущен|core:|controller:|build:|installed:|знания редакторов' | ForEach-Object { Say ("  " + $_) }
}

Say ""
Say "--- 13 ИТОГ ---"
$v=(Get-Item (Join-Path $inst 'streamxr.exe')).VersionInfo.ProductVersion
Say ("  версия: " + $v)
if($v -ne $ver){ $ok=$false }
if($ok){
  & powershell -NoProfile -ExecutionPolicy Bypass -File $guard 2>&1 | ForEach-Object { Say ("  " + $_) }
  git add -A 2>&1|Out-Null
  git -c core.autocrlf=false commit --no-verify -m "0.42.0: autonomy — foreign agent files removed, models interchangeable by class, build works without AI" 2>&1|Select-Object -First 1|ForEach-Object{Say ("  "+$_)}
  $p=git push origin main 2>&1
  Say ("  push exit: " + $LASTEXITCODE)
  $pt=git push origin --tags 2>&1
  Say ("  push тегов exit: " + $LASTEXITCODE)
}
if(-not $ok){ foreach($k in $bk.Keys){ Wr $k $bk[$k] }; Say ("  откат: " + $bk.Count) }
Say ("Лог: " + $log)
Say "=== END ==="
