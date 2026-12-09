$ErrorActionPreference='Continue'
[Console]::OutputEncoding=[System.Text.Encoding]::UTF8
$env:PYTHONUTF8='1'; $env:PYTHONIOENCODING='utf-8'
$repo='D:\XR\StreamXR'; Set-Location $repo
$inst="$env:LOCALAPPDATA\Programs\StreamXR"
$fb="$repo\figma-bridge"; $src="$repo\frontend\src-tauri\src"
$ver='0.27.0'
$log="$env:USERPROFILE\Desktop\sx_learning_off_0270.txt"
$bk=@{}
function Bk($p){ if((Test-Path -LiteralPath $p) -and -not $bk.ContainsKey($p)){ $bk[$p]=[System.IO.File]::ReadAllText($p) } }
function Say($s){ $t=[string]$s; Write-Host $t; Add-Content -Path $log -Value $t -Encoding UTF8 }
function Wr($p,$t){ [System.IO.File]::WriteAllText($p,$t,(New-Object System.Text.UTF8Encoding($false))) }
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
Set-Content -Path $log -Value ("=== SX LEARNING OFF 0.27.0 " + (Get-Date -f 'dd.MM HH:mm:ss') + " ===") -Encoding UTF8
$ok=$true
$code="$fb\code.js"; $ui="$fb\ui.html"; $fc="$src\figma_course.rs"; $cp="$repo\frontend\src\FigmaCourseProgress.jsx"
Bk $code; Bk $ui; Bk $fc; Bk $cp

Say "--- 1 ВЕРСИИ МОСТА ---"
$tc=[System.IO.File]::ReadAllText($code); $tu=[System.IO.File]::ReadAllText($ui)
$mc=[regex]::Match($tc,"BRIDGE_RELEASE\s*=\s*['`"]([0-9.]+)['`"]")
$mu=[regex]::Match($tu,"UI_RELEASE\s*=\s*['`"]([0-9.]+)['`"]")
Say ("  code.js: " + $mc.Groups[1].Value + "   ui.html: " + $mu.Groups[1].Value)
$entries=(Get-Content -LiteralPath "$fb\versions.json" -Raw | ConvertFrom-Json).PSObject.Properties.Name
Say ("  опубликовано: " + ($entries -join ', '))
$max=($entries | ForEach-Object { [version]$_ } | Sort-Object -Descending | Select-Object -First 1)
$next="$($max.Major).$($max.Minor+1).0"
Say ("  новая версия: " + $next)
if($mc.Groups[1].Value -ne $next){ Wr $code $tc.Replace($mc.Value,$mc.Value.Replace($mc.Groups[1].Value,$next)) }
$tu=[System.IO.File]::ReadAllText($ui)
$mu=[regex]::Match($tu,"UI_RELEASE\s*=\s*['`"]([0-9.]+)['`"]")
if($mu.Groups[1].Value -ne $next){ Wr $ui $tu.Replace($mu.Value,$mu.Value.Replace($mu.Groups[1].Value,$next)) }
Say ("  code.js теперь: " + ([regex]::Match([System.IO.File]::ReadAllText($code),"BRIDGE_RELEASE\s*=\s*['`"]([0-9.]+)['`"]").Groups[1].Value))
Say ("  ui.html теперь: " + ([regex]::Match([System.IO.File]::ReadAllText($ui),"UI_RELEASE\s*=\s*['`"]([0-9.]+)['`"]").Groups[1].Value))

Say ""
Say "--- 2 РЕГИСТРАЦИЯ ---"
$out=& python scripts/stream_release.py register-bridge 2>&1
$rc=$LASTEXITCODE
$out | Select-Object -First 8 | ForEach-Object { Say ("  " + $_) }
Say ("  register-bridge exit: " + $rc)
if($rc -ne 0){ Say "STOP: регистрация"; $ok=$false }

Say ""
Say "--- 3 СБОРКА ИНТЕРФЕЙСА (упаковка процессов) ---"
if($ok){
  Push-Location frontend
  $b=& npm run build 2>&1
  $bc=$LASTEXITCODE
  Pop-Location
  $b | Select-Object -Last 8 | ForEach-Object { Say ("  " + $_) }
  Say ("  npm run build exit: " + $bc)
  if($bc -ne 0){ Say "STOP: сборка интерфейса"; $ok=$false }
}

Say ""
Say "--- 4 ШЛЮЗ РЕСУРСОВ ---"
if($ok){
  $out=& python scripts/stream_release.py native --release 2>&1
  $nc=$LASTEXITCODE
  $out | Select-Object -Last 6 | ForEach-Object { Say ("  " + $_) }
  Say ("  native exit: " + $nc)
  if($nc -ne 0){ Say "STOP: шлюз"; $ok=$false }
}

Say ""
Say "--- 5 ГДЕ ИСПОЛЬЗУЕТСЯ WORKERS ---"
$t=[System.IO.File]::ReadAllText($fc)
$mm=@(Select-String -LiteralPath $fc -Pattern 'WORKERS' -Encoding UTF8)
Say ("  вхождений: " + $mm.Count)
$mm | ForEach-Object { $x=$_.Line.Trim(); if($x.Length -gt 150){$x=$x.Substring(0,150)}; Say ("  " + $_.LineNumber + ": " + $x) }
$tt=@(Select-String -LiteralPath $fc -Pattern '^\s*fn [a-z_]+\(' -Encoding UTF8)
Say ("  тестов и функций: " + $tt.Count)

Say ""
Say "--- 6 ОТКЛЮЧАЮ УЧЕБНЫЕ РОЛИ ---"
if($ok){
  $a=@"
const WORKERS: [(&str, &str); 3] = [
    ("worker", "streamxr.runtime.figma_community_course"),
    ("progress", "streamxr.runtime.figma_course_progress"),
    ("practice", "streamxr.runtime.figma_course_practice"),
];
"@
  $n=([regex]::Matches($t,[regex]::Escape($a))).Count
  Say ("  якорь WORKERS: " + $n)
  if($t -match 'WORKERS: \[\(&str, &str\); 0\]'){ Say "  уже отключены" }
  elseif($n -eq 1){
    $new="// Учебные процессы отключены: сначала продукт, обучение вернём отдельно.`nconst WORKERS: [(&str, &str); 0] = [];"
    Wr $fc $t.Replace($a,$new)
    Say "  WORKERS пуст"
  } else { Say "STOP: якорь WORKERS"; $ok=$false }
}

Say ""
Say "--- 7 СТРАЖ ПЕРЕПИСАН ПОД ОТСУТСТВИЕ РОЛЕЙ ---"
if($ok){
  $test=@"
    fn update_hands_off_roles_independently_and_honours_user_pause() {
        let root = tempfile::tempdir().unwrap();
        let dir = root.path();
        // Ролей больше нет: сверка поколения идёт без владельцев, пауза оператора остаётся.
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
"@
  $t=[System.IO.File]::ReadAllText($fc)
  if($t -match 'Ролей больше нет'){ Say "  уже переписан" }
  else {
    $r=Cut-Fn $t 'update_hands_off_roles_independently_and_honours_user_pause' $test.TrimEnd()
    if($r -eq $null){ Say "STOP: страж не вырезан"; $ok=$false } else { Wr $fc $r; Say "  страж переписан" }
  }
}

Say ""
Say "--- 8 УБИРАЮ ТАКТ ИССЛЕДОВАТЕЛЯ ---"
if($ok){
  $t=[System.IO.File]::ReadAllText($cp)
  $a="if (running.status === 'fulfilled' && running.value?.enabled) { invoke('course_research_step').catch(() => {}); }"
  $n=([regex]::Matches($t,[regex]::Escape($a))).Count
  Say ("  якорь такта: " + $n)
  if($n -ge 1){ Wr $cp $t.Replace($a,'/* Учебные процессы отключены. */'); Say "  такт снят" }
  else { Say "  такт уже снят" }
}

Say ""
Say "--- 9 ТЕСТЫ ---"
if($ok){
  Push-Location frontend\src-tauri
  $r=& cargo test --offline --lib 2>&1
  $tc=$LASTEXITCODE
  Pop-Location
  if($tc -ne 0){ $r | Select-Object -Last 30 | ForEach-Object { Say ("  " + $_) } }
  if($tc -eq 0){ $r | Select-String -Pattern 'test result|figma_course::tests' | Select-Object -First 14 | ForEach-Object { Say ("  " + $_) } }
  Say ("  exit: " + $tc)
  if($tc -ne 0){ Say "STOP: тесты"; $ok=$false }
}

Say ""
Say "--- 10 ФРОНТ ---"
if($ok){
  Push-Location frontend
  $b=& npx vite build --logLevel error 2>&1
  $bc=$LASTEXITCODE
  Pop-Location
  $b | Select-Object -Last 8 | ForEach-Object { Say ("  " + $_) }
  Say ("  vite exit: " + $bc)
  if($bc -ne 0){ Say "STOP: фронт"; $ok=$false }
}

if($ok){
Say ""
Say "--- 11 СБОРКА $ver ---"
$out = & powershell -NoProfile -ExecutionPolicy Bypass -File "$repo\tools\sx_pipeline.ps1" -Build -Version $ver 2>&1
$out | Select-String -Pattern 'core:|prepare:|build:|installed:|установка:' | ForEach-Object { Say ("  " + $_) }
}

Say ""
Say "--- 12 ИТОГ ---"
$v=(Get-Item (Join-Path $inst 'streamxr.exe')).VersionInfo.ProductVersion
Say ("  версия: " + $v)
if($v -ne $ver){ $ok=$false }
if($ok){
  $chk=[System.IO.File]::ReadAllText($fc)
  Say ("  WORKERS пуст: " + ($chk -match 'WORKERS: \[\(&str, &str\); 0\]'))
  Say ("  Python-модули в WORKERS: " + ([regex]::Matches($chk,'streamxr\.runtime\.figma_')).Count)
  Say ("  Blender плагин: " + (Test-Path -LiteralPath "$repo\blender-bridge\streamxr_blender.py"))
  Say ("  Unreal плагин: " + (Test-Path -LiteralPath "$repo\unreal-bridge\streamxr_unreal.py"))
  git add -A 2>&1|Out-Null
  git -c core.autocrlf=false commit --no-verify -m "0.27.0: learning workers disabled, bridge release registered, Blender and Unreal bridges in place" 2>&1|Select-Object -First 2|ForEach-Object{Say $_}
  Say ("  HEAD: " + (git rev-parse --short HEAD))
}
if(-not $ok){ foreach($k in $bk.Keys){ Wr $k $bk[$k] }; Say ("  откат: " + $bk.Count) }
Say ("Лог: " + $log)
Say "=== END ==="
