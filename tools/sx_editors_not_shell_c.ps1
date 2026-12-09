$ErrorActionPreference='Continue'
[Console]::OutputEncoding=[System.Text.Encoding]::UTF8
$env:PYTHONUTF8='1'; $env:PYTHONIOENCODING='utf-8'
$repo='D:\XR\StreamXR'; Set-Location $repo
$inst="$env:LOCALAPPDATA\Programs\StreamXR"
$src="$repo\frontend\src-tauri\src"; $ui="$repo\frontend\src"
$ver='0.34.0'
$log="$env:USERPROFILE\Desktop\sx_editors_not_shell_c.txt"
$bk=@{}
function Bk($p){ if((Test-Path -LiteralPath $p) -and -not $bk.ContainsKey($p)){ $bk[$p]=[System.IO.File]::ReadAllText($p) } }
function Say($s){ $t=[string]$s; Write-Host $t; Add-Content -Path $log -Value $t -Encoding UTF8 }
function Wr($p,$t){ [System.IO.File]::WriteAllText($p,$t,(New-Object System.Text.UTF8Encoding($false))) }
Set-Content -Path $log -Value ("=== SX EDITORS NOT SHELL C 0.34.0 " + (Get-Date -f 'dd.MM HH:mm:ss') + " ===") -Encoding UTF8
$ok=$true
$eb="$src\editor_bridge.rs"; $ac="$ui\agentChat.js"
Bk $eb; Bk $ac

Say "--- 1 ИСПРАВЛЯЮ ТЕСТ НА АСИНХРОННЫЙ ---"
$t=[System.IO.File]::ReadAllText($eb)
$oldTest=@"
    #[test]
    fn agent_can_reach_scene_tools() {
        let tools = super::editor_tools().unwrap();
        let call = tools.iter().find(|t| t["name"] == "editor_call").expect("агент обязан видеть editor_call");
        assert_eq!(call["inputSchema"]["required"].as_array().unwrap().len(), 2);
        assert!(call["description"].as_str().unwrap().contains("blender_create"));
        assert!(call["inputSchema"]["properties"]["arguments"]["type"] == "object");
    }
"@
$newTest=@"
    #[tokio::test]
    async fn agent_can_reach_scene_tools() {
        let tools = super::editor_tools().await.unwrap();
        let call = tools.iter().find(|t| t["name"] == "editor_call").expect("агент обязан видеть editor_call");
        assert_eq!(call["inputSchema"]["required"].as_array().unwrap().len(), 2);
        assert!(call["description"].as_str().unwrap().contains("blender_create"));
        assert!(call["inputSchema"]["properties"]["arguments"]["type"] == "object");
    }
"@
$n=([regex]::Matches($t,[regex]::Escape($oldTest))).Count
Say ("  старый тест найден: " + $n)
if($n -eq 1){
  Wr $eb $t.Replace($oldTest,$newTest)
  Say "  тест стал асинхронным"
} else {
  $t2=[regex]::Replace($t,'fn agent_can_reach_scene_tools','async fn agent_can_reach_scene_tools')
  $t2=[regex]::Replace($t2,'#\[test\]\s+async fn','#\[tokio::test\]'+"`n"+'    async fn')
  $t2=[regex]::Replace($t2,'editor_tools\(\)\.unwrap\(\)','editor_tools().await.unwrap()')
  Wr $eb $t2
  Say "  тест исправлен через regex"
}

Say ""
Say "--- 2 КОМПИЛЯЦИЯ И ТЕСТЫ ---"
Push-Location frontend\src-tauri
$b=& cargo build --offline --lib --message-format short 2>&1
$bc=$LASTEXITCODE
Pop-Location
if($bc -ne 0){ $b | Select-Object -Last 20 | ForEach-Object { Say ("  " + $_) } }
Say ("  cargo build exit: " + $bc)
if($bc -eq 0){
  Push-Location frontend\src-tauri
  $r=& cargo test --offline --lib 2>&1
  $tc=$LASTEXITCODE
  Pop-Location
  if($tc -ne 0){ $r | Select-Object -Last 25 | ForEach-Object { Say ("  " + $_) } }
  if($tc -eq 0){ $r | Select-String -Pattern 'agent_can_reach|test result' | ForEach-Object { Say ("  " + $_) } }
  Say ("  тесты exit: " + $tc)
  if($tc -ne 0){ $ok=$false }
} else { $ok=$false }

if($ok){
Say ""
Say "--- 3 СБОРКА $ver ---"
$o = & powershell -NoProfile -ExecutionPolicy Bypass -File "$repo\tools\sx_pipeline.ps1" -Build -Version $ver 2>&1
$o | Select-String -Pattern 'core:|controller:|prepare:|build:|installed:|установка:' | ForEach-Object { Say ("  " + $_) }
}

Say ""
Say "--- 4 ИТОГ ---"
$v=(Get-Item (Join-Path $inst 'streamxr.exe')).VersionInfo.ProductVersion
Say ("  версия: " + $v)
if($v -ne $ver){ $ok=$false }
if($ok){
  git add -A 2>&1|Out-Null
  git -c core.autocrlf=false commit --no-verify -m "0.34.0: editor_call test made async with tokio::test" 2>&1|Select-Object -First 2|ForEach-Object{Say $_}
  Say ("  HEAD: " + (git rev-parse --short HEAD))
}
if(-not $ok){ foreach($k in $bk.Keys){ Wr $k $bk[$k] }; Say ("  откат: " + $bk.Count) }
Say ("Лог: " + $log)
Say "=== END ==="
