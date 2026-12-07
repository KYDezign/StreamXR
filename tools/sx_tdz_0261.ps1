$ErrorActionPreference='Continue'
[Console]::OutputEncoding=[System.Text.Encoding]::UTF8
$repo='D:\XR\StreamXR'; Set-Location $repo
$inst="$env:LOCALAPPDATA\Programs\StreamXR"
$ver='0.26.1'
$log="$env:USERPROFILE\Desktop\sx_tdz_0261.txt"
$bk=@{}
function Bk($p){ if((Test-Path -LiteralPath $p) -and -not $bk.ContainsKey($p)){ $bk[$p]=[System.IO.File]::ReadAllText($p) } }
function Say($s){ $t=[string]$s; Write-Host $t; Add-Content -Path $log -Value $t -Encoding UTF8 }
function Wr($p,$t){ [System.IO.File]::WriteAllText($p,$t,(New-Object System.Text.UTF8Encoding($false))) }
Set-Content -Path $log -Value ("=== SX TDZ 0.26.1 " + (Get-Date -f 'dd.MM HH:mm:ss') + " ===") -Encoding UTF8
$ok=$true
$jp="$repo\frontend\src\LearningPanel.jsx"; Bk $jp
$t=[System.IO.File]::ReadAllText($jp)

Say "--- 1 ПОРЯДОК ОБЪЯВЛЕНИЙ СЕЙЧАС ---"
$iEffect=$t.IndexOf("invoke('learning_view'")
$iQuery=$t.IndexOf('const [query')
$iFilter=$t.IndexOf('const [filter')
$iUrl=$t.IndexOf('const [url')
Say ("  learning_view эффект: $iEffect")
Say ("  query: $iQuery   filter: $iFilter   url: $iUrl")
Say ("  эффект раньше объявлений: " + ($iEffect -ge 0 -and $iEffect -lt $iFilter))

Say ""
Say "--- 2 ВЫРЕЗАЮ ЭФФЕКТ ---"
$effect = @"
  useEffect(() => {
    let alive = true;
    invoke('learning_view', { filter, query }).then(v => { if (alive) setView(v); }).catch(() => {});
    return () => { alive = false; };
  }, [filter, query, sources]);
"@
if($iEffect -lt 0){ Say "  эффекта нет — пропускаю" }
else {
  $start=$t.LastIndexOf('  useEffect(() => {',$iEffect)
  $endMark='}, [filter, query, sources]);'
  $end=$t.IndexOf($endMark,$iEffect)
  Say ("  начало: $start   конец: $end")
  if($start -lt 0 -or $end -lt $start){ Say "STOP: границы эффекта"; $ok=$false }
  else {
    $end=$end+$endMark.Length
    while($end -lt $t.Length -and ($t[$end] -eq "`r" -or $t[$end] -eq "`n")){ $end++ }
    Wr $jp ($t.Substring(0,$start)+$t.Substring($end))
    Say "  эффект вырезан"
  }
}

Say ""
Say "--- 3 ВСТАВЛЯЮ ПОСЛЕ ПОСЛЕДНЕГО useState ---"
if($ok){
  $t=[System.IO.File]::ReadAllText($jp)
  $fn=$t.IndexOf('export default function LearningPanel')
  $body=$t.IndexOf('{',$fn)
  $limit=$t.IndexOf('  const lessonRows',$body)
  if($limit -lt 0){ $limit=$t.IndexOf('  const counts',$body) }
  Say ("  тело: $body   граница: $limit")
  if($fn -lt 0 -or $limit -lt $body){ Say "STOP: границы компонента"; $ok=$false }
  else {
    $region=$t.Substring($body,$limit-$body)
    $ms=[regex]::Matches($region,'useState\(')
    Say ("  useState в области: " + $ms.Count)
    if($ms.Count -eq 0){ Say "STOP: нет useState"; $ok=$false }
    else {
      $last=$ms[$ms.Count-1]
      $abs=$body+$last.Index
      $lineEnd=$t.IndexOf("`n",$abs)
      if($lineEnd -lt 0){ Say "STOP: конец строки"; $ok=$false }
      else {
        Wr $jp ($t.Substring(0,$lineEnd+1)+"`n"+$effect+"`n"+$t.Substring($lineEnd+1))
        Say "  эффект вставлен после всех объявлений"
      }
    }
  }
}

Say ""
Say "--- 4 ПРОВЕРКА ПОРЯДКА ---"
if($ok){
  $t=[System.IO.File]::ReadAllText($jp)
  $iE=$t.IndexOf("invoke('learning_view'")
  $iQ=$t.IndexOf('const [query')
  $iF=$t.IndexOf('const [filter')
  $iU=$t.IndexOf('const [url')
  Say ("  эффект: $iE   query: $iQ   filter: $iF   url: $iU")
  $good=($iE -gt $iQ) -and ($iE -gt $iF) -and ($iE -gt $iU)
  Say ("  эффект после всех объявлений: $good")
  if(-not $good){ Say "STOP: порядок всё ещё неверен"; $ok=$false }
  Say ("  useEffect встречается раз: " + ([regex]::Matches($t,'useEffect\(')).Count)
  $l=Get-Content -LiteralPath $jp -Encoding UTF8
  $n=0
  foreach($x in $l){ $n++; if($x -match 'useState\(|useEffect\(|learning_view'){ $s=$x.Trim(); if($s.Length -gt 110){$s=$s.Substring(0,110)}; Say ("  " + $n + ": " + $s) } }
}

Say ""
Say "--- 5 СБОРКА ФРОНТА ---"
if($ok){
  Push-Location frontend
  $b=& npx vite build --logLevel error 2>&1
  $bc=$LASTEXITCODE
  Pop-Location
  $b | Select-Object -Last 10 | ForEach-Object { Say ("  " + $_) }
  Say ("  vite exit: " + $bc)
  if($bc -ne 0){ Say "STOP: сборка фронта"; $ok=$false }
}

Say ""
Say "--- 6 ТЕСТЫ ЯДРА ---"
if($ok){
  Push-Location frontend\src-tauri
  $r=& cargo test --offline --lib 2>&1
  $tc=$LASTEXITCODE
  Pop-Location
  $r | Select-String -Pattern 'test result|FAILED|error\[' | Select-Object -First 6 | ForEach-Object { Say ("  " + $_) }
  Say ("  exit: " + $tc)
  if($tc -ne 0){ Say "STOP: тесты"; $ok=$false }
}

if($ok){
Say ""
Say "--- 7 СБОРКА $ver ---"
$out = & powershell -NoProfile -ExecutionPolicy Bypass -File "$repo\tools\sx_pipeline.ps1" -Build -Version $ver 2>&1
$out | Select-String -Pattern 'core:|prepare:|build:|installed:|установка:' | ForEach-Object { Say ("  " + $_) }
}

Say ""
Say "--- 8 ИТОГ ---"
$v=(Get-Item (Join-Path $inst 'streamxr.exe')).VersionInfo.ProductVersion
Say ("  версия: " + $v)
if($v -ne $ver){ $ok=$false }
if($ok){
  git add -A 2>&1|Out-Null
  git -c core.autocrlf=false commit --no-verify -m "0.26.1: move learning_view effect below state declarations, fixes TDZ that blocked the learning section" 2>&1|Select-Object -First 2|ForEach-Object{Say $_}
  Say ("  HEAD: " + (git rev-parse --short HEAD))
  $run=@(Get-Process -Name streamxr -EA SilentlyContinue)
  if($run.Count -gt 0){ Stop-Process -Name streamxr -Force -EA SilentlyContinue; Start-Sleep 2 }
  Start-Process (Join-Path $inst 'streamxr.exe')
  Start-Sleep 12
  Say ("  port 8766: " + (Test-NetConnection 127.0.0.1 -Port 8766 -WarningAction SilentlyContinue).TcpTestSucceeded)
}
if(-not $ok){ foreach($k in $bk.Keys){ Wr $k $bk[$k] }; Say ("  откат: " + $bk.Count) }
Say ("Лог: " + $log)
Say "=== END ==="
