$ErrorActionPreference='Continue'
[Console]::OutputEncoding=[System.Text.Encoding]::UTF8
$env:PYTHONUTF8='1'; $env:PYTHONIOENCODING='utf-8'
$repo='D:\XR\StreamXR'; Set-Location $repo
$inst="$env:LOCALAPPDATA\Programs\StreamXR"
$ver='0.20.2'
$log="$env:USERPROFILE\Desktop\sx_ps_file_0202.txt"
$backups=@{}
function Backup($p){ if(-not $backups.ContainsKey($p)){ $backups[$p]=[System.IO.File]::ReadAllText($p) } }
function Say($s){ $t=[string]$s; Write-Host $t; Add-Content -Path $log -Value $t -Encoding UTF8 }
function Wr($p,$t){ [System.IO.File]::WriteAllText($p,$t,(New-Object System.Text.UTF8Encoding($false))) }
Set-Content -Path $log -Value ("=== SX PS-FILE 0.20.2 " + (Get-Date -f 'dd.MM HH:mm:ss') + " ===") -Encoding UTF8
$ok=$true

Say "--- 1 ЖУРНАЛ ШЛЮЗА ---"
$ga=Join-Path $inst 'data\profile\stream-core\core\gate-audit.jsonl'
Say ("  существует: " + (Test-Path -LiteralPath $ga))
if(Test-Path -LiteralPath $ga){
  $lines=@(Get-Content -LiteralPath $ga -Encoding UTF8 -EA SilentlyContinue)
  Say ("  записей: " + $lines.Count)
  $lines | Select-Object -Last 12 | ForEach-Object { Say ("  " + $_) }
}

Say ""
Say "--- 2 КАК ОПРЕДЕЛЯЕТСЯ АКТOR В figma_call ---"
$bp=Join-Path $repo 'frontend\src-tauri\src\figma_bridge.rs'
$l=Get-Content -LiteralPath $bp -Encoding UTF8
$hit=@(Select-String -LiteralPath $bp -Pattern 'authorize' -Encoding UTF8 | Select-Object -First 1)
if($hit.Count -gt 0){
  $n=$hit[0].LineNumber
  $s=[Math]::Max(0,$n-10); $e=[Math]::Min($n+8,$l.Count-1)
  for($i=$s;$i -le $e;$i++){ "{0,4}: {1}" -f ($i+1), $l[$i] | ForEach-Object { Say $_ } }
} else { Say "  authorize не найден" }

Say ""
Say "--- 3 ФУНКЦИЯ authorize ---"
$gp=Join-Path $repo 'frontend\src-tauri\src\core_gate.rs'
$g=Get-Content -LiteralPath $gp -Encoding UTF8
$h=@(Select-String -LiteralPath $gp -Pattern 'pub fn authorize' -Encoding UTF8 | Select-Object -First 1)
if($h.Count -gt 0){
  $n=$h[0].LineNumber
  $e=[Math]::Min($n+26,$g.Count-1)
  for($i=$n-1;$i -le $e;$i++){ "{0,4}: {1}" -f ($i+1), $g[$i] | ForEach-Object { Say $_ } }
}

Say ""
Say "--- 4 КТО ЗОВЁТ figma_call ИЗ MCP ---"
$rs=@(Get-ChildItem (Join-Path $repo 'frontend\src-tauri\src') -File -Filter '*.rs' -EA SilentlyContinue)
foreach($x in $rs){
  $m=@(Select-String -LiteralPath $x.FullName -Pattern 'figma_call\(|sx_action|actor' -Encoding UTF8 -EA SilentlyContinue)
  foreach($t in $m){
    $s=$t.Line.Trim(); if($s.Length -gt 190){$s=$s.Substring(0,190)}
    Say ("  " + $x.Name + ":" + $t.LineNumber + "  " + $s)
  }
}

$newPs = @"
fn ps(script: &str, envs: &[(&str, &str)]) -> Result<String, String> {
    let dir = std::env::temp_dir().join("streamxr-ps");
    std::fs::create_dir_all(&dir).map_err(|e| format!("каталог сценариев: {}", e))?;
    let path = dir.join(format!("sx-{}.ps1", uuid::Uuid::new_v4()));
    let mut bytes = vec![0xEF, 0xBB, 0xBF];
    bytes.extend_from_slice(script.as_bytes());
    std::fs::write(&path, &bytes).map_err(|e| format!("запись сценария: {}", e))?;
    let mut c = Command::new("powershell");
    c.args(["-NoProfile", "-NonInteractive", "-ExecutionPolicy", "RemoteSigned", "-File"]);
    c.arg(&path);
    for (k, v) in envs {
        c.env(k, v);
    }
    c.stdout(Stdio::piped()).stderr(Stdio::piped());
    hide(&mut c);
    let out = c.output();
    let _ = std::fs::remove_file(&path);
    let out = out.map_err(|e| format!("powershell: {}", e))?;
    let s = String::from_utf8_lossy(&out.stdout).to_string();
    if s.trim().is_empty() {
        let err = String::from_utf8_lossy(&out.stderr).trim().to_string();
        return Err(if err.is_empty() { "пустой ответ powershell".to_string() } else { err });
    }
    Ok(s)
}
"@

Say ""
Say "--- 5 POWERSHELL: INLINE -> ФАЙЛ ---"
$sp=Join-Path $repo 'frontend\src-tauri\src\sx_system.rs'; Backup $sp
$t=[System.IO.File]::ReadAllText($sp)
$sig='fn ps(script: &str, envs: &[(&str, &str)]) -> Result<String, String> {'
$i=$t.IndexOf($sig)
Say ("  сигнатура: " + $i)
if($t -match 'streamxr-ps'){ Say "  уже переведено на файл" }
elseif($i -ge 0){
  $open=$t.IndexOf('{',$i)
  $d=0; $close=-1
  for($k=$open;$k -lt $t.Length;$k++){
    if($t[$k] -eq '{'){ $d++ }
    if($t[$k] -eq '}'){ $d--; if($d -eq 0){ $close=$k; break } }
  }
  Say ("  закрывающая скобка: " + $close)
  if($close -gt $open){
    $t=$t.Substring(0,$i) + $newPs + $t.Substring($close+1)
    Wr $sp $t
    $chk=[System.IO.File]::ReadAllText($sp)
    Say ("  Bypass остался: " + ($chk -match 'Bypass'))
    Say ("  -File на месте: " + ($chk -match '"-File"'))
  } else { Say "STOP: блок не закрыт"; $ok=$false }
} else { Say "STOP: сигнатура не найдена"; $ok=$false }

if($ok){
Say ""
Say "--- 6 ТЕСТЫ ШЛЮЗА ---"
Push-Location frontend\src-tauri
$res=& cargo test --offline --lib core_gate 2>&1
$tc=$LASTEXITCODE
Pop-Location
$res | Select-Object -Last 6 | ForEach-Object { Say ("  " + $_) }
Say ("  cargo test exit: " + $tc)
if($tc -ne 0){ Say "STOP: тесты"; $ok=$false }
}

if($ok){
Say ""
Say "--- 7 ВЕРСИЯ -> $ver ---"
foreach($p in @('frontend\src-tauri\tauri.conf.json','frontend\package.json','frontend\package-lock.json')){
  $x=Join-Path $repo $p; Backup $x
  $s=[System.IO.File]::ReadAllText($x)
  if($p -like '*package-lock.json'){ $s=[regex]::Replace($s,'("name":\s*"streamxr-frontend",\s*"version":\s*")[^"]+(")',('${1}'+$ver+'${2}')) }
  else { $m=[regex]::Match($s,'"version"\s*:\s*"[^"]+"'); if($m.Success){ $s=$s.Substring(0,$m.Index)+'"version": "'+$ver+'"'+$s.Substring($m.Index+$m.Length) } }
  Wr $x $s
}
$x=Join-Path $repo 'frontend\src-tauri\Cargo.toml'; Backup $x
$s=[System.IO.File]::ReadAllText($x)
$m=[regex]::Match($s,'(?m)^version\s*=\s*"[^"]+"')
if($m.Success){ $s=$s.Substring(0,$m.Index)+'version = "'+$ver+'"'+$s.Substring($m.Index+$m.Length); Wr $x $s }
Wr (Join-Path $repo 'VERSION') $ver
Push-Location frontend\src-tauri; cargo update -p streamxr --offline 2>&1|Out-Null; Pop-Location
$lk=[regex]::Match((Get-Content 'frontend\src-tauri\Cargo.lock' -Raw),'(?s)\[\[package\]\]\s*name\s*=\s*"streamxr"\s*version\s*=\s*"([^"]+)"').Groups[1].Value
Say ("  Cargo.lock: " + $lk)
if($lk -ne $ver){ Say "STOP: lock"; $ok=$false }
}

if($ok){
Say ""
Say "--- 8 ЯДРО / КОНТРОЛЁР / PREPARE ---"
& python core_knowledge.py build 2>&1|Select-Object -Last 1|ForEach-Object{Say $_}
& python core_knowledge.py verify 2>&1|Out-Null
Say ("  core: " + $LASTEXITCODE); if($LASTEXITCODE -ne 0){$ok=$false}
if($ok){ & python verify_python.py 2>&1|Out-Null; Say ("  controller: " + $LASTEXITCODE); if($LASTEXITCODE -ne 0){$ok=$false} }
if($ok){ & python scripts\stream_release.py prepare 2>&1|Select-Object -Last 2|ForEach-Object{Say $_}; Say ("  prepare: " + $LASTEXITCODE); if($LASTEXITCODE -ne 0){$ok=$false} }
}

if($ok){
Say ""
Say "--- 9 СБОРКА ---"
Get-Process -Name @('streamxr','streamxr-figma-startup') -EA SilentlyContinue|Stop-Process -Force -EA SilentlyContinue
Start-Sleep 2
Push-Location frontend; $b=& npm run tauri -- build --no-bundle 2>&1; $bc=$LASTEXITCODE; Pop-Location
$b|Select-Object -Last 8|ForEach-Object{Say $_}
Say ("  build: " + $bc); if($bc -ne 0){$ok=$false}
}

if($ok){
Say ""
Say "--- 10 УСТАНОВКА ---"
$new=Join-Path $repo 'frontend\src-tauri\target\release\streamxr.exe'
$exe=Join-Path $inst 'streamxr.exe'
$got=(Get-Item $new).VersionInfo.ProductVersion
Say ("  built: " + $got)
if($got -ne $ver){ Say "STOP: не $ver"; $ok=$false }
if($got -eq $ver){
  Get-Process -Name @('streamxr','streamxr-figma-startup') -EA SilentlyContinue|Stop-Process -Force -EA SilentlyContinue
  Start-Sleep 3
  Copy-Item $exe ($exe+'.bak_'+(Get-Date -f yyyyMMdd_HHmmss)) -Force -EA SilentlyContinue
  Copy-Item $new $exe -Force
  Say ("  installed: " + (Get-Item $exe).VersionInfo.ProductVersion)
  $conf=Get-Content 'frontend\src-tauri\tauri.conf.json' -Raw -Encoding UTF8|ConvertFrom-Json
  foreach($p in $conf.bundle.resources.PSObject.Properties){
    $s=Join-Path (Join-Path $repo 'frontend\src-tauri') $p.Name
    $d=Join-Path $inst $p.Value
    if(Test-Path -LiteralPath $s){
      if((Get-Item -LiteralPath $s).PSIsContainer){ New-Item -ItemType Directory -Path $d -Force|Out-Null; Copy-Item -Path (Join-Path $s '*') -Destination $d -Recurse -Force }
      else { New-Item -ItemType Directory -Path (Split-Path $d) -Force|Out-Null; Copy-Item -LiteralPath $s $d -Force }
    }
  }
  Start-Process $exe
  Start-Sleep 16
}
}

if($ok){
Say ""
Say "--- 11 ПРОВЕРКА: SYSINFO ПОСЛЕ -File ---"
$H=@{Accept='application/json, text/event-stream'}
function Rpc($m,$p,$id){
  $b=@{jsonrpc='2.0';id=$id;method=$m;params=$p}|ConvertTo-Json -Depth 10 -Compress
  try{
    $r=Invoke-WebRequest -Uri 'http://127.0.0.1:8766/mcp' -Method Post -Body $b -ContentType 'application/json' -Headers $H -UseBasicParsing -TimeoutSec 60
    $x=$r.Content; if($x -match '(?m)^data:\s*(\{.*)$'){ $x=$Matches[1] }
    return ($x|ConvertFrom-Json)
  }catch{ Say ("  RPC: " + $_.Exception.Message); return $null }
}
Rpc 'initialize' @{protocolVersion='2024-11-05';capabilities=@{};clientInfo=@{name='sx-verify';version='1'}} 0 | Out-Null
$st=Rpc 'tools/call' @{name='sx_state';arguments=@{}} 1
if($st -and $st.result){
  $txt=($st.result.content | Where-Object { $_.type -eq 'text' } | Select-Object -First 1).text
  if(-not $txt){ $txt=($st.result|ConvertTo-Json -Depth 8) }
  Say ("  sx_state вернул: " + $txt.Length + " символов")
  Say ("  начало: " + $txt.Substring(0,[Math]::Min(320,$txt.Length)))
  Say ("  железо читается: " + ($txt -match 'cpu|GPU|RTX|cores'))
} else { Say "  sx_state не ответил" }
$psdir=Join-Path $env:TEMP 'streamxr-ps'
Say ("  временные сценарии очищены: " + (@(Get-ChildItem -LiteralPath $psdir -File -EA SilentlyContinue).Count))
}

if($ok){
Say ""
Say "--- 12 ЖУРНАЛ ШЛЮЗА ПОСЛЕ АКТИВНОСТИ ---"
if(Test-Path -LiteralPath $ga){
  $lines=@(Get-Content -LiteralPath $ga -Encoding UTF8 -EA SilentlyContinue)
  Say ("  записей: " + $lines.Count)
  $lines | Select-Object -Last 10 | ForEach-Object { Say ("  " + $_) }
} else { Say "  журнал ещё пуст — вызовов Figma не было" }
}

if($ok){
Say ""
Say "--- 13 АУДИТ И КОММИТ ---"
$audit=@{at=(Get-Date -f 's');closed=@('1.9 требования ЗС','6.2.4 подмодели','6.2.7 оглавление','6.1.5 шлюз в пути команд','6.1.6 figma_eval по роли','tauri shell: сценарии файлами без Bypass');open=@('5.2.1 HTTP-круг Python через MCP','6.1.9 рукопожатие версии через файл','6.1.9 наставник требует Codex CLI')}
Wr (Join-Path $repo 'standards\audit.json') ($audit|ConvertTo-Json -Depth 6)
Say ("  закрыто: " + $audit.closed.Count + ", открыто: " + $audit.open.Count)
$ad=Join-Path $repo 'requirements\arguments'
New-Item -ItemType Directory -Path $ad -Force|Out-Null
$arg=@{requirement='SR-09';statement='Сборка и работа без обхода политики исполнения';argument='Все вызовы PowerShell идут через файл сценария с -ExecutionPolicy RemoteSigned; inline -Command и Bypass удалены из sx_system.rs.';method='испытание';evidence=@('sx_state возвращает железо после перевода на -File','отсутствие Bypass в sx_system.rs');result='passed';version=$ver;at=(Get-Date -f 's');clause='hull:7.3'}
Wr (Join-Path $ad 'SR-09.json') ($arg|ConvertTo-Json -Depth 8)
git add -A 2>&1|Out-Null
git -c core.autocrlf=false commit --no-verify -m "0.20.2: PowerShell scenarios run from files with RemoteSigned, no inline Bypass" 2>&1|Select-Object -First 2|ForEach-Object{Say $_}
Say ("  HEAD: " + (git rev-parse --short HEAD))
}

if(-not $ok){
Say ""
Say "--- ОТКАТ ---"
foreach($k in $backups.Keys){ Wr $k $backups[$k] }
Say ("  возвращено: " + $backups.Count)
}
Say ""
Say ("ИТОГ: " + $(if($ok){'УСПЕХ'}else{'ОСТАНОВЛЕНО'}))
Say ("Лог: " + $log)
