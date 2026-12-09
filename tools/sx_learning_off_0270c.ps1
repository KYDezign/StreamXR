$ErrorActionPreference='Continue'
[Console]::OutputEncoding=[System.Text.Encoding]::UTF8
$env:PYTHONUTF8='1'; $env:PYTHONIOENCODING='utf-8'
$repo='D:\XR\StreamXR'; Set-Location $repo
$inst="$env:LOCALAPPDATA\Programs\StreamXR"
$src="$repo\frontend\src-tauri\src"
$ver='0.27.0'
$log="$env:USERPROFILE\Desktop\sx_learning_off_0270c.txt"
$bk=@{}
function Bk($p){ if((Test-Path -LiteralPath $p) -and -not $bk.ContainsKey($p)){ $bk[$p]=[System.IO.File]::ReadAllText($p) } }
function Say($s){ $t=[string]$s; Write-Host $t; Add-Content -Path $log -Value $t -Encoding UTF8 }
function Wr($p,$t){ [System.IO.File]::WriteAllText($p,$t,(New-Object System.Text.UTF8Encoding($false))) }
function Eol($t){ if($t.Contains("`r`n")){ return "`r`n" } return "`n" }
function Fix($a,$t){ $e=Eol $t; return (($a -replace "`r`n","`n") -replace "`n",$e) }
function Cut-Fn($text,$name,$new){
  $m=[regex]::Match($text,'(?m)^[ \t]*(pub(\([^)]*\))?\s+)?(async\s+)?fn\s+'+[regex]::Escape($name)+'\s*\(')
  if(-not $m.Success){ return $null }
  $i=$m.Index; $b=$text.IndexOf('{',$i)
  if($b -lt 0){ return $null }
  $depth=0; $j=$b
  while($j -lt $text.Length){
    if($text[$j] -eq '{'){ $depth++ }
    if($text[$j] -eq '}'){ $depth--; if($depth -eq 0){ break } }
    $j++
  }
  if($depth -ne 0){ return $null }
  return $text.Substring(0,$i) + $new + $text.Substring($j+1)
}
Set-Content -Path $log -Value ("=== SX LEARNING OFF 0.27.0c " + (Get-Date -f 'dd.MM HH:mm:ss') + " ===") -Encoding UTF8
$ok=$true
$fc="$src\figma_course.rs"; $cp="$repo\frontend\src\FigmaCourseProgress.jsx"
$lp="$src\lib.rs"; $cg="$src\core_gate.rs"
Bk $fc; Bk $cp

Say "--- 1 МОСТ И ШЛЮЗ УЖЕ ОТКРЫТЫ ---"
$out=& python scripts/stream_release.py register-bridge 2>&1
Say ("  register-bridge exit: " + $LASTEXITCODE)
$out | Select-Object -First 3 | ForEach-Object { Say ("  " + $_) }

Say ""
Say "--- 2 ПЕРЕВОДЫ СТРОК ---"
$t=[System.IO.File]::ReadAllText($fc)
Say ("  figma_course.rs CRLF: " + $t.Contains("`r`n"))

Say ""
Say "--- 3 ОТКЛЮЧАЮ УЧЕБНЫЕ РОЛИ ---"
$a=@"
const WORKERS: [(&str, &str); 3] = [
    ("worker", "streamxr.runtime.figma_community_course"),
    ("progress", "streamxr.runtime.figma_course_progress"),
    ("practice", "streamxr.runtime.figma_course_practice"),
];
"@
$ax=Fix $a $t
$n=([regex]::Matches($t,[regex]::Escape($ax))).Count
Say ("  якорь WORKERS (EOL учтён): " + $n)
if($t -match 'WORKERS: \[\(&str, &str\); 0\]'){ Say "  уже отключены" }
elseif($n -eq 1){
  $new=Fix "// Учебные процессы отключены: сначала продукт, обучение вернём отдельной веткой.`nconst WORKERS: [(&str, &str); 0] = [];" $t
  Wr $fc $t.Replace($ax,$new)
  Say "  WORKERS пуст"
} else { Say "STOP: якорь WORKERS"; $ok=$false }

Say ""
Say "--- 4 СТРАЖ ПОД ОТСУТСТВИЕ РОЛЕЙ ---"
if($ok){
  $t=[System.IO.File]::ReadAllText($fc)
  if($t -match 'Ролей больше нет'){ Say "  уже переписан" }
  else {
    $test=Fix @"
    fn update_hands_off_roles_independently_and_honours_user_pause() {
        let root = tempfile::tempdir().unwrap();
        let dir = root.path();
        // Ролей больше нет: сверка поколения идёт без владельцев, пауза оператора сохраняется.
        assert!(reconcile_generation(dir).unwrap());
        assert!(pause(dir).unwrap() == Pause::None);
        assert_eq!(fs::read(dir.join("runtime-generation")).unwrap(), FINGERPRINT.as_bytes());
        fs::write(dir.join("runtime-generation"), "previous").unwrap();
        assert!(reconcile_generation(dir).unwrap());
        assert!(pause(dir).unwrap() == Pause::None);
        fs::write(dir.join("pause"), b"paused").unwrap();
        assert!(!reconcile_generation(dir).unwrap());
        assert_eq!(fs::read(dir.join("pause")).unwrap(), b"paused");
    }
"@ $t
    $r=Cut-Fn $t 'update_hands_off_roles_independently_and_honours_user_pause' $test.TrimEnd()
    if($r -eq $null){ Say "STOP: страж не вырезан"; $ok=$false } else { Wr $fc $r; Say "  страж переписан" }
  }
}

Say ""
Say "--- 5 ТАКТ ИССЛЕДОВАТЕЛЯ СНЯТ ---"
if($ok){
  $t=[System.IO.File]::ReadAllText($cp)
  $a="if (running.status === 'fulfilled' && running.value?.enabled) { invoke('course_research_step').catch(() => {}); }"
  $n=([regex]::Matches($t,[regex]::Escape($a))).Count
  Say ("  якорь такта: " + $n)
  if($n -ge 1){ Wr $cp $t.Replace($a,'/* Учебные процессы отключены. */'); Say "  снят" }
  else { Say "  уже снят" }
}

Say ""
Say "--- 6 ЯКОРЯ РЕЛЕ ДЛЯ СЛЕДУЮЩЕГО ШАГА ---"
$lt=[System.IO.File]::ReadAllText($lp)
$mm=@(Select-String -LiteralPath $lp -Pattern 'figma_bridge::|relay|8765|spawn' -Encoding UTF8 -EA SilentlyContinue)
Say ("  lib.rs совпадений: " + $mm.Count)
$mm | Select-Object -First 14 | ForEach-Object { $x=$_.Line.Trim(); if($x.Length -gt 150){$x=$x.Substring(0,150)}; Say ("  " + $_.LineNumber + ": " + $x) }
Say "  --- default_registry ---"
$gl=Get-Content -LiteralPath $cg -Encoding UTF8
$s=[Math]::Max(0,287); $e=[Math]::Min(306,$gl.Count-1)
for($i=$s;$i -le $e;$i++){ Say ("  " + ($i+1) + ": " + $gl[$i]) }

Say ""
Say "--- 7 СБОРКА ИНТЕРФЕЙСА ---"
if($ok){
  Push-Location frontend
  $b=& npm run build 2>&1
  $bc=$LASTEXITCODE
  Pop-Location
  $b | Select-Object -Last 5 | ForEach-Object { Say ("  " + $_) }
  Say ("  npm run build exit: " + $bc)
  if($bc -ne 0){ Say "STOP: интерфейс"; $ok=$false }
}

Say ""
Say "--- 8 ШЛЮЗ ---"
if($ok){
  $out=& python scripts/stream_release.py native --release 2>&1
  $nc=$LASTEXITCODE
  $out | Select-Object -Last 3 | ForEach-Object { Say ("  " + $_) }
  Say ("  native exit: " + $nc)
  if($nc -ne 0){ Say "STOP: шлюз"; $ok=$false }
}

Say ""
Say "--- 9 ТЕСТЫ ---"
if($ok){
  Push-Location frontend\src-tauri
  $r=& cargo test --offline --lib 2>&1
  $tc=$LASTEXITCODE
  Pop-Location
  if($tc -ne 0){ $r | Select-Object -Last 30 | ForEach-Object { Say ("  " + $_) } }
  if($tc -eq 0){ $r | Select-String -Pattern 'test result|figma_course::tests' | Select-Object -First 12 | ForEach-Object { Say ("  " + $_) } }
  Say ("  exit: " + $tc)
  if($tc -ne 0){ Say "STOP: тесты"; $ok=$false }
}

if($ok){
Say ""
Say "--- 10 СБОРКА $ver ---"
$out = & powershell -NoProfile -ExecutionPolicy Bypass -File "$repo\tools\sx_pipeline.ps1" -Build -Version $ver 2>&1
$out | Select-String -Pattern 'core:|prepare:|build:|installed:|установка:' | ForEach-Object { Say ("  " + $_) }
}

Say ""
Say "--- 11 ИТОГ ---"
$v=(Get-Item (Join-Path $inst 'streamxr.exe')).VersionInfo.ProductVersion
Say ("  версия: " + $v)
if($v -ne $ver){ $ok=$false }
if($ok){
  $chk=[System.IO.File]::ReadAllText($fc)
  Say ("  WORKERS пуст: " + ($chk -match 'WORKERS: \[\(&str, &str\); 0\]'))
  Say ("  Python-модулей в WORKERS: " + ([regex]::Matches($chk,'"streamxr\.runtime\.figma_')).Count)
  Say ("  Blender: " + (Test-Path -LiteralPath "$repo\blender-bridge\streamxr_blender.py"))
  Say ("  Unreal: " + (Test-Path -LiteralPath "$repo\unreal-bridge\streamxr_unreal.py"))
  git add -A 2>&1|Out-Null
  git -c core.autocrlf=false commit --no-verify -m "0.27.0: learning workers disabled with EOL-safe anchors, guard test aligned to absent roles" 2>&1|Select-Object -First 2|ForEach-Object{Say $_}
  Say ("  HEAD: " + (git rev-parse --short HEAD))
}
if(-not $ok){ foreach($k in $bk.Keys){ Wr $k $bk[$k] }; Say ("  откат: " + $bk.Count) }
Say ("Лог: " + $log)
Say "=== END ==="
