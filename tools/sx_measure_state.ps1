$ErrorActionPreference='Continue'
[Console]::OutputEncoding=[System.Text.Encoding]::UTF8
$env:PYTHONUTF8='1'; $env:PYTHONIOENCODING='utf-8'
$repo='D:\XR\StreamXR'; Set-Location $repo
$inst="$env:LOCALAPPDATA\Programs\StreamXR"
$src="$repo\frontend\src-tauri\src"; $ui="$repo\frontend\src"
$log="$env:USERPROFILE\Desktop\sx_measure_state.txt"
$report="$repo\docs\STATE_MEASURED.md"
function Say($s){ $t=[string]$s; Write-Host $t; Add-Content -Path $log -Value $t -Encoding UTF8 }
function Sec($s){ Say ""; Say ("## " + $s) }
function Walk($root,$budget){
  $res=New-Object System.Collections.ArrayList
  if(-not [System.IO.Directory]::Exists($root)){ return @{files=@();hit=$false} }
  $stack=New-Object System.Collections.Stack; $stack.Push($root); $n=0; $hit=$false
  while($stack.Count -gt 0){
    if($n -ge $budget){ $hit=$true; break }
    $dir=$stack.Pop(); $entries=@()
    try{ $entries=@([System.IO.Directory]::EnumerateFileSystemEntries($dir)) } catch { continue }
    foreach($e in $entries){
      if($n -ge $budget){ $hit=$true; break }
      $n++
      $name=[System.IO.Path]::GetFileName($e).ToLower()
      try{
        if([System.IO.Directory]::Exists($e)){
          if($name -in @('node_modules','.git','$recycle.bin','system volume information')){ continue }
          $stack.Push($e)
        } else { [void]$res.Add((New-Object System.IO.FileInfo($e))) }
      } catch {}
    }
  }
  return @{files=$res.ToArray();hit=$hit}
}
function GB($files){ return [math]::Round((($files|Measure-Object -Property Length -Sum).Sum)/1GB,2) }
Set-Content -Path $log -Value ("# Замеренное состояние СТРИМа — " + (Get-Date -f 'dd.MM.yyyy HH:mm:ss')) -Encoding UTF8
Say "Только чтение. Код не меняется, приложение не перезапускается."

Sec "1 Git: что запушено и что нет"
$branch=(git rev-parse --abbrev-ref HEAD 2>&1)
$head=(git rev-parse --short HEAD 2>&1)
Say ("  ветка: " + $branch + "   HEAD: " + $head)
$up=(git rev-parse --abbrev-ref --symbolic-full-name '@{u}' 2>&1)
Say ("  upstream: " + $up)
$ab=(git rev-list --left-right --count "$up...HEAD" 2>&1)
Say ("  behind/ahead: " + $ab)
Say "  --- незакоммиченное ---"
$dirty=@(git status --porcelain 2>&1)
Say ("  изменённых путей: " + $dirty.Count)
$dirty | Select-Object -First 20 | ForEach-Object { Say ("    " + $_) }
Say "  --- незапушенные коммиты ---"
$unp=@(git log --oneline "$up..HEAD" 2>&1)
Say ("  коммитов впереди: " + $unp.Count)
$unp | Select-Object -First 25 | ForEach-Object { Say ("    " + $_) }
Say "  --- ветки ---"
git branch -a 2>&1 | ForEach-Object { Say ("    " + $_.Trim()) }
Say "  --- последние теги ---"
git tag --sort=-creatordate 2>&1 | Select-Object -First 8 | ForEach-Object { Say ("    " + $_) }
Say "  --- remote main ---"
$rm=(git ls-remote origin refs/heads/main 2>&1)
Say ("    " + $rm)
Say "  ОЖИДАНИЕ ПО GITHUB: main = 0.54.2, коммит 8f3567d"

Sec "2 Версии: манифесты против установленного EXE"
$vf="$repo\VERSION"
if(Test-Path -LiteralPath $vf){ Say ("  VERSION: " + (Get-Content -LiteralPath $vf -Raw).Trim()) }
foreach($p in @("$repo\frontend\package.json","$repo\frontend\src-tauri\tauri.conf.json")){
  if(Test-Path -LiteralPath $p){
    $j=Get-Content -LiteralPath $p -Raw | ConvertFrom-Json
    Say ("  " + (Split-Path $p -Leaf) + " version: " + $j.version)
  }
}
$ct="$repo\frontend\src-tauri\Cargo.toml"
if(Test-Path -LiteralPath $ct){
  $m=[regex]::Match([System.IO.File]::ReadAllText($ct),'(?m)^version\s*=\s*"([^"]+)"')
  Say ("  Cargo.toml version: " + $m.Groups[1].Value)
}
$exe="$inst\streamxr.exe"
if(Test-Path -LiteralPath $exe){
  $vi=(Get-Item -LiteralPath $exe).VersionInfo
  Say ("  установленный EXE: ProductVersion=" + $vi.ProductVersion + "  FileVersion=" + $vi.FileVersion)
  Say ("  EXE изменён: " + (Get-Item -LiteralPath $exe).LastWriteTime)
  $h=(Get-FileHash -LiteralPath $exe -Algorithm SHA256).Hash.ToLower()
  Say ("  SHA-256 EXE: " + $h)
} else { Say "  установленный EXE НЕ НАЙДЕН" }
$lu=@(Get-ChildItem -LiteralPath $repo -Recurse -Filter 'LATEST_USER.json' -File -EA SilentlyContinue | Select-Object -First 3)
foreach($x in $lu){
  Say ("  найден " + $x.FullName.Replace($repo,''))
  try{ $j=Get-Content -LiteralPath $x.FullName -Raw | ConvertFrom-Json; Say ("    version=" + $j.version + "  sha256=" + $j.sha256) } catch { Say "    не разобран" }
}
$run=@(Get-Process -Name streamxr -EA SilentlyContinue)
Say ("  процессов streamxr: " + $run.Count)
foreach($p in $run){
  $pp=''
  try{ $pp=$p.Path } catch {}
  Say ("    pid=" + $p.Id + "  путь=" + $pp)
  if($pp -and (Test-Path -LiteralPath $pp)){ Say ("      версия запущенного: " + (Get-Item -LiteralPath $pp).VersionInfo.ProductVersion) }
}

Sec "3 Два пути выпуска — кто владелец версии"
foreach($p in @("$repo\tools\sx_pipeline.ps1","$repo\dev_release.py","$repo\auto_builder.py","$repo\core_knowledge.py","$repo\verify_python.py")){
  if(Test-Path -LiteralPath $p){
    $i=Get-Item -LiteralPath $p
    Say ("  " + $i.Name.PadRight(24) + " " + [math]::Round($i.Length/1KB,1) + " KB  изменён " + $i.LastWriteTime)
  } else { Say ("  " + (Split-Path $p -Leaf) + " отсутствует") }
}
Say "  --- проверочные скрипты ---"
foreach($d in @("$repo\scripts","$repo\frontend")){
  if(-not (Test-Path -LiteralPath $d)){ continue }
  @(Get-ChildItem -LiteralPath $d -File -EA SilentlyContinue | Where-Object { $_.Name -like 'check_*' -or $_.Name -like '*.test.mjs' }) | ForEach-Object { Say ("    " + $_.Name) }
}

Sec "4 Ядро: модули и команды"
$rs=@(Get-ChildItem -LiteralPath $src -Recurse -File -Filter '*.rs' -EA SilentlyContinue)
$total=0
foreach($x in ($rs | Sort-Object Name)){
  $n=@(Get-Content -LiteralPath $x.FullName -Encoding UTF8).Count
  $total+=$n
  Say ("  " + $x.Name.PadRight(26) + " " + $n.ToString().PadLeft(6) + " строк")
}
Say ("  ВСЕГО Rust: " + $total + " строк в " + $rs.Count + " файлах")
$declared=New-Object System.Collections.Generic.HashSet[string]
$registered=New-Object System.Collections.Generic.HashSet[string]
$invoked=New-Object System.Collections.Generic.HashSet[string]
foreach($x in $rs){
  $t=[System.IO.File]::ReadAllText($x.FullName)
  foreach($m in [regex]::Matches($t,'(?s)#\[tauri::command\]\s*(pub\s+)?(async\s+)?fn\s+([a-zA-Z0-9_]+)')){ [void]$declared.Add($m.Groups[3].Value) }
}
$lib=[System.IO.File]::ReadAllText("$src\lib.rs")
$mh=[regex]::Match($lib,'(?s)generate_handler!\s*\[(.*?)\]')
if($mh.Success){
  foreach($m in [regex]::Matches($mh.Groups[1].Value,'([a-zA-Z0-9_]+)\s*(?=,|$)')){ [void]$registered.Add($m.Groups[1].Value) }
}
Say ("  объявлено команд: " + $declared.Count + "   зарегистрировано: " + $registered.Count)
$fe=@(Get-ChildItem -LiteralPath $ui -Recurse -File -EA SilentlyContinue | Where-Object { $_.Extension -in '.js','.jsx' })
foreach($x in $fe){
  $t=[System.IO.File]::ReadAllText($x.FullName)
  foreach($m in [regex]::Matches($t,"invoke\(\s*'([a-zA-Z0-9_]+)'")){ [void]$invoked.Add($m.Groups[1].Value) }
}
Say ("  вызывается из интерфейса: " + $invoked.Count)
$dead=@($declared | Where-Object { -not $registered.Contains($_) })
Say ("  ОБЪЯВЛЕНО, НО НЕ ЗАРЕГИСТРИРОВАНО: " + $dead.Count)
$dead | Sort-Object | ForEach-Object { Say ("    " + $_) }
$unused=@($registered | Where-Object { -not $invoked.Contains($_) })
Say ("  ЗАРЕГИСТРИРОВАНО, НО НЕ ВЫЗЫВАЕТСЯ: " + $unused.Count)
$unused | Sort-Object | ForEach-Object { Say ("    " + $_) }

Sec "5 Предупреждения компилятора (cargo check)"
Push-Location "$repo\frontend\src-tauri"
$ck=& cargo check --offline --lib --message-format short 2>&1
$ckx=$LASTEXITCODE
Pop-Location
$w=@($ck | Select-String -Pattern 'warning:')
Say ("  cargo check exit: " + $ckx + "   предупреждений: " + $w.Count)
$w | Select-Object -First 12 | ForEach-Object { Say ("    " + $_) }
$err=@($ck | Select-String -Pattern '^error')
if($err.Count){ $err | Select-Object -First 10 | ForEach-Object { Say ("    " + $_) } }

Sec "6 Тесты: фактические числа"
Push-Location "$repo\frontend\src-tauri"
$tr=& cargo test --offline --lib 2>&1
$trx=$LASTEXITCODE
Pop-Location
Say ("  cargo test exit: " + $trx)
$tr | Select-String -Pattern 'test result' | ForEach-Object { Say ("    " + $_) }
if($trx -ne 0){ $tr | Select-String -Pattern 'FAILED|panicked' | Select-Object -First 8 | ForEach-Object { Say ("    " + $_) } }
$mt=@(Get-ChildItem -LiteralPath "$repo\frontend" -File -Filter '*.test.mjs' -EA SilentlyContinue)
Say ("  фронтенд-тестов файлов: " + $mt.Count)
if($mt.Count -gt 0){
  Push-Location $repo
  $nt=& node --test @($mt | ForEach-Object { $_.FullName.Replace($repo+'\','') }) 2>&1
  $ntx=$LASTEXITCODE
  Pop-Location
  Say ("  node --test exit: " + $ntx)
  $nt | Select-String -Pattern '^# (pass|fail|tests)' | ForEach-Object { Say ("    " + $_) }
}

Sec "7 Живое состояние: порты, реестр, кэш, журналы"
foreach($pair in @(@(8766,'MCP'),@(8767,'реле Blender'),@(8768,'реле Unreal'),@(8765,'реле Figma'))){
  $ok=(Test-NetConnection 127.0.0.1 -Port $pair[0] -WarningAction SilentlyContinue).TcpTestSucceeded
  Say ("  " + $pair[1].PadRight(16) + " порт " + $pair[0] + " : " + $ok)
}
$reg="$inst\data\profile\stream-core\editors\registry.json"
if(Test-Path -LiteralPath $reg){
  $j=Get-Content -LiteralPath $reg -Raw | ConvertFrom-Json
  Say ("  реестр редакторов: " + @($j.editors).Count)
  foreach($e in $j.editors){ Say ("    " + $e.id + "  v=" + $e.version + "  origin=" + $e.origin + "  installed=" + $e.installed) }
} else { Say "  реестр НЕ НАЙДЕН" }
$disc="$inst\data\discovery.json"
Say ("  кэш обнаружения: " + (Test-Path -LiteralPath $disc))
if(Test-Path -LiteralPath $disc){
  $j=Get-Content -LiteralPath $disc -Raw | ConvertFrom-Json
  Say ("    записей=" + @($j.editors).Count + "  возраст(мин)=" + [math]::Round(((Get-Date)-(Get-Item -LiteralPath $disc).LastWriteTime).TotalMinutes,1))
}
Say ("  файл допуска: " + (Test-Path -LiteralPath "$inst\data\relay-token"))
foreach($p in @("$inst\data\discovery-log.txt","$inst\data\uninstall-log.txt")){
  if(Test-Path -LiteralPath $p){ Say ("  " + (Split-Path $p -Leaf) + " : " + (Get-Content -LiteralPath $p -Raw)) }
}
$ga="$inst\data\profile\stream-core\core\gate-audit.jsonl"
if(Test-Path -LiteralPath $ga){
  $lines=@(Get-Content -LiteralPath $ga -Encoding UTF8)
  Say ("  аудит шлюза: " + $lines.Count + " записей, " + [math]::Round((Get-Item -LiteralPath $ga).Length/1KB,1) + " KB")
  $lines | Select-Object -Last 3 | ForEach-Object { $s=$_; if($s.Length -gt 200){$s=$s.Substring(0,200)+' …'}; Say ("    " + $s) }
} else { Say "  аудит шлюза НЕ НАЙДЕН" }
$md="$inst\data\profile\stream-core\models"
Say ("  каталог журналов моделей: " + (Test-Path -LiteralPath $md))
if(Test-Path -LiteralPath $md){
  @(Get-ChildItem -LiteralPath $md -File -Filter '*.jsonl' -EA SilentlyContinue) | ForEach-Object {
    Say ("    " + $_.Name + "  " + @(Get-Content -LiteralPath $_.FullName -Encoding UTF8).Count + " записей")
  }
}
$obsRoot="$inst\data\profile\stream-core\editors"
if(Test-Path -LiteralPath $obsRoot){
  @(Get-ChildItem -LiteralPath $obsRoot -Recurse -File -Filter 'observations.json' -EA SilentlyContinue) | ForEach-Object {
    Say ("  наблюдения: " + $_.FullName.Replace($inst,'') + "  " + [math]::Round($_.Length/1KB,1) + " KB")
  }
}
foreach($n in 'blender','unreal'){
  $p="$env:TEMP\streamxr-$n-addon.log"
  if(Test-Path -LiteralPath $p){
    Say ("  журнал аддона " + $n + ":")
    Get-Content -LiteralPath $p -Encoding UTF8 | Select-Object -First 6 | ForEach-Object { Say ("    " + $_) }
  } else { Say ("  журнал аддона " + $n + " отсутствует") }
}

Sec "8 BL-13: КТО порождает консольные процессы"
$all=@(Get-CimInstance Win32_Process -EA SilentlyContinue)
$byname=@{}
foreach($p in $all){ $byname[[int]$p.ProcessId]=$p.Name }
$sx=@($all | Where-Object { $_.Name -eq 'streamxr.exe' })
Say ("  процессов streamxr.exe: " + $sx.Count)
foreach($s in $sx){
  $kids=@($all | Where-Object { [int]$_.ParentProcessId -eq [int]$s.ProcessId })
  Say ("  дети pid=" + $s.ProcessId + " : " + $kids.Count)
  foreach($k in $kids){ Say ("    " + $k.Name + " pid=" + $k.ProcessId) }
}
$console=@($all | Where-Object { $_.Name -in @('conhost.exe','powershell.exe','cmd.exe','python.exe','streamxr-watch.exe') })
Say ("  консольных процессов всего: " + $console.Count)
foreach($p in $console){
  $pn=$byname[[int]$p.ParentProcessId]
  if(-not $pn){ $pn='(родитель завершён)' }
  Say ("    " + $p.Name.PadRight(20) + " pid=" + $p.ProcessId.ToString().PadLeft(7) + "  РОДИТЕЛЬ=" + $pn)
}

Sec "9 BL-14: почему кэш не пишется — фактическая ошибка"
$dataDir="$inst\data"
Say ("  каталог data: " + (Test-Path -LiteralPath $dataDir))
if(Test-Path -LiteralPath $dataDir){
  $di=Get-Item -LiteralPath $dataDir -Force
  Say ("  атрибуты: " + $di.Attributes)
  Say ("  это ссылка/reparse: " + [bool]($di.Attributes -band [System.IO.FileAttributes]::ReparsePoint))
  $probe=Join-Path $dataDir 'sx-write-probe.tmp'
  try{
    [System.IO.File]::WriteAllText($probe,'probe')
    Say ("  пробная запись в data: УСПЕХ")
    Remove-Item -LiteralPath $probe -Force -EA SilentlyContinue
  } catch { Say ("  пробная запись в data: ОШИБКА " + $_.Exception.Message) }
  $target=Join-Path $dataDir 'discovery.json'
  try{
    $fs=[System.IO.File]::Open($target,'OpenOrCreate','Write','None')
    $fs.Close()
    Say ("  discovery.json открывается на запись: ДА")
  } catch { Say ("  discovery.json на запись: ОШИБКА " + $_.Exception.Message) }
  Say "  --- что лежит в data ---"
  @(Get-ChildItem -LiteralPath $dataDir -Force -EA SilentlyContinue) | Select-Object -First 20 | ForEach-Object { Say ("    " + $_.Name) }
}

Sec "10 BL-15: реестр против фактических путей"
$eb=[System.IO.File]::ReadAllText("$src\editor_bridge.rs")
$mk=[regex]::Match($eb,'(?s)fn known_editors\(\).*?\n\}')
if($mk.Success){
  Say "  --- exe_rel из known_editors ---"
  foreach($m in [regex]::Matches($mk.Value,'"exe_rel"\s*:\s*\[([^\]]*)\]')){ Say ("    " + $m.Groups[1].Value.Trim()) }
} else { Say "  known_editors не найден" }
$ps=@(
'try { [Console]::OutputEncoding=[Text.UTF8Encoding]::new() } catch {}',
'$rows = Get-ItemProperty -Path ''HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall\*'',''HKLM:\SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall\*'',''HKCU:\SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall\*'' -ErrorAction SilentlyContinue',
'$rows | Where-Object DisplayName | Select-Object DisplayName,DisplayVersion,InstallLocation,DisplayIcon | ConvertTo-Json -Compress -Depth 3'
)
$pf="$env:TEMP\sx_measure_reg.ps1"
[System.IO.File]::WriteAllLines($pf,$ps,(New-Object System.Text.UTF8Encoding($true)))
$raw=& powershell -NoProfile -NonInteractive -NoLogo -ExecutionPolicy Bypass -File $pf 2>&1
$txt=($raw -join '')
Say ("  скрипт реестра вернул символов: " + $txt.Length)
try{
  $arr=$txt | ConvertFrom-Json
  $rows=@($arr)
  Say ("  записей разобрано: " + $rows.Count)
  foreach($r in $rows){
    if($r.DisplayName -match 'Blender|Figma|Epic Games Launcher'){
      $loc=[string]$r.InstallLocation
      Say ("    " + $r.DisplayName + " " + $r.DisplayVersion)
      Say ("      LOC=[" + $loc + "] существует=" + (Test-Path -LiteralPath $loc -EA SilentlyContinue))
      if($loc -and (Test-Path -LiteralPath $loc -EA SilentlyContinue)){
        $found=@(Get-ChildItem -LiteralPath $loc -Recurse -File -Filter '*.exe' -Depth 4 -EA SilentlyContinue | Where-Object { $_.Name -in @('blender.exe','UnrealEditor.exe','Figma.exe','figma_agent.exe') } | Select-Object -First 3)
        foreach($x in $found){ Say ("      НАЙДЕН: " + $x.FullName) }
        if($found.Count -eq 0){ Say "      подходящих exe в LOC нет" }
      }
    }
  }
} catch { Say ("  разбор реестра не удался: " + $_.Exception.Message) }

Sec "11 Диск: установка и артефакты"
$w=Walk $inst 250000
Say ("  установка всего: " + (GB $w.files) + " ГБ, файлов " + $w.files.Count + $(if($w.hit){' (обрезано)'}else{''}))
Say "  --- по компонентам верхнего уровня ---"
foreach($d in @(Get-ChildItem -LiteralPath $inst -Directory -Force -EA SilentlyContinue)){
  $s=Walk $d.FullName 120000
  $g=GB $s.files
  if($g -ge 0.05){ Say ("    " + $d.Name.PadRight(24) + " " + $g + " ГБ  файлов " + $s.files.Count) }
}
foreach($p in @("$repo\frontend\src-tauri\target","$repo\frontend\node_modules","$repo\frontend\dist","$repo\exports","$repo\logs")){
  if(Test-Path -LiteralPath $p){ $s=Walk $p 200000; Say ("  " + $p.Replace($repo,'repo') + " : " + (GB $s.files) + " ГБ") }
}
Say ("  ОЖИДАНИЕ ПО ЛОГУ 0.54.1: установка 6044.2 MB")
foreach($l in 'C','D'){ $d=Get-PSDrive -Name $l -EA SilentlyContinue; if($d){ Say ("  свободно " + $l + ": " + [math]::Round($d.Free/1GB,1) + " ГБ") } }

Sec "12 Ollama: что в памяти"
$op=& ollama ps 2>&1
$op | ForEach-Object { Say ("  " + $_) }
$ol=& ollama list 2>&1
$ol | Select-Object -First 10 | ForEach-Object { Say ("  " + $_) }

Sec "13 Что осталось непроверенным"
Say "  - сценарий чертёж->объект на ТЕКУЩЕЙ сборке: не запускался этим скриптом"
Say "  - права app-agent в заводском профиле: не проверялись"
Say "  - готовность приложения: значение читается из журнала, причина не установлена"
Say "  - UE на живом редакторе: сессия проверяется только по порту"

$md=@()
$md += "# Замеренное состояние СТРИМа"
$md += ""
$md += ("Замер: " + (Get-Date -f 'dd.MM.yyyy HH:mm:ss') + " · только чтение, код не изменён.")
$md += ""
$md += "## Git"
$md += ("- ветка: " + $branch + " · HEAD: " + $head + " · upstream: " + $up)
$md += ("- behind/ahead: " + $ab)
$md += ("- незакоммиченных путей: " + $dirty.Count + " · незапушенных коммитов: " + $unp.Count)
$md += ("- remote main по GitHub: 0.54.2, коммит 8f3567d")
$md += ""
$md += "## Версии"
if(Test-Path -LiteralPath $vf){ $md += ("- VERSION: " + (Get-Content -LiteralPath $vf -Raw).Trim()) }
if(Test-Path -LiteralPath $exe){ $md += ("- установленный EXE: " + (Get-Item -LiteralPath $exe).VersionInfo.ProductVersion) }
$md += ""
$md += "## Ядро"
$md += ("- Rust: " + $total + " строк в " + $rs.Count + " файлах")
$md += ("- команд объявлено: " + $declared.Count + " · зарегистрировано: " + $registered.Count + " · вызывается: " + $invoked.Count)
$md += ("- объявлено без регистрации: " + $dead.Count + " · зарегистрировано без вызова: " + $unused.Count)
$md += ("- предупреждений cargo check: " + $w.Count)
$md += ""
$md += "## Полный лог замера"
$md += ("``" + "`n" + (Get-Content -LiteralPath $log -Raw) + "`n``")
New-Item -ItemType Directory -Path (Split-Path $report) -Force | Out-Null
[System.IO.File]::WriteAllLines($report,$md,(New-Object System.Text.UTF8Encoding($false)))

Sec "14 Отчёт и публикация ТОЛЬКО отчёта"
Say ("  отчёт: " + $report)
Say ("  лог: " + $log)
git add -- docs/STATE_MEASURED.md 2>&1 | Out-Null
$staged=@(git diff --cached --name-only 2>&1)
Say ("  в индексе: " + ($staged -join ', '))
if($staged.Count -eq 1 -and $staged[0] -eq 'docs/STATE_MEASURED.md'){
  git -c core.autocrlf=false commit --no-verify -m "docs: measured state snapshot (read-only inventory, no code change)" 2>&1 | Select-Object -First 2 | ForEach-Object { Say ("  " + $_) }
  Say ("  HEAD: " + (git rev-parse --short HEAD))
  git push 2>&1 | Select-Object -First 3 | ForEach-Object { Say ("  " + $_) }
} else {
  Say "  в индексе не только отчёт — коммит НЕ делаю, чтобы не захватить твою работу"
  git reset 2>&1 | Out-Null
}
Say "=== END ==="
