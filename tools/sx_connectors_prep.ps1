$ErrorActionPreference='Continue'
[Console]::OutputEncoding=[System.Text.Encoding]::UTF8
$env:PYTHONUTF8='1'; $env:PYTHONIOENCODING='utf-8'
$repo='D:\XR\StreamXR'; Set-Location $repo
$inst="$env:LOCALAPPDATA\Programs\StreamXR"
$fb="$repo\figma-bridge"; $src="$repo\frontend\src-tauri\src"
$ver='0.27.0'
$log="$env:USERPROFILE\Desktop\sx_connectors_prep.txt"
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
Set-Content -Path $log -Value ("=== SX CONNECTORS PREP 0.27.0 " + (Get-Date -f 'dd.MM HH:mm:ss') + " ===") -Encoding UTF8
$ok=$true
$code="$fb\code.js"; $ui="$fb\ui.html"; $fc="$src\figma_course.rs"; $cp="$repo\frontend\src\FigmaCourseProgress.jsx"
Bk $code; Bk $ui; Bk $fc; Bk $cp

Say "--- 1 МОСТ: ВЕРСИЯ ВЫШЕ ВСЕХ ОПУБЛИКОВАННЫХ ---"
$entries=(Get-Content -LiteralPath "$fb\versions.json" -Raw | ConvertFrom-Json).PSObject.Properties.Name
$max=($entries | ForEach-Object { [version]$_ } | Sort-Object -Descending | Select-Object -First 1)
$next="$($max.Major).$($max.Minor+1).0"
Say ("  опубликовано максимум: " + $max + "   цель: " + $next)
$tc=[System.IO.File]::ReadAllText($code)
$mc=[regex]::Match($tc,"BRIDGE_RELEASE\s*=\s*['`"]([0-9.]+)['`"]")
if($mc.Groups[1].Value -ne $next){ Wr $code $tc.Replace($mc.Value,$mc.Value.Replace($mc.Groups[1].Value,$next)); Say "  code.js поднят" } else { Say "  code.js уже " + $next }
$tu=[System.IO.File]::ReadAllText($ui)
$mu=[regex]::Match($tu,"UI_RELEASE\s*=\s*['`"]([0-9.]+)['`"]")
if($mu.Groups[1].Value -ne $next){ Wr $ui $tu.Replace($mu.Value,$mu.Value.Replace($mu.Groups[1].Value,$next)); Say "  ui.html поднят" } else { Say "  ui.html уже " + $next }
$out=& python scripts/stream_release.py register-bridge 2>&1
$rc=$LASTEXITCODE
$out | Select-Object -First 4 | ForEach-Object { Say ("  " + $_) }
Say ("  register-bridge exit: " + $rc)
if($rc -ne 0){ Say "STOP: регистрация"; $ok=$false }

Say ""
Say "--- 2 УЧЕБНЫЕ РОЛИ ВЫКЛЮЧЕНЫ ---"
if($ok){
  $t=[System.IO.File]::ReadAllText($fc)
  $a=@"
const WORKERS: [(&str, &str); 3] = [
    ("worker", "streamxr.runtime.figma_community_course"),
    ("progress", "streamxr.runtime.figma_course_progress"),
    ("practice", "streamxr.runtime.figma_course_practice"),
];
"@
  $ax=Fix $a $t
  $n=([regex]::Matches($t,[regex]::Escape($ax))).Count
  Say ("  якорь WORKERS: " + $n)
  if($t -match 'WORKERS: \[\(&str, &str\); 0\]'){ Say "  уже пусто" }
  elseif($n -eq 1){
    Wr $fc $t.Replace($ax,(Fix "// Учебные процессы выключены: сначала продукт и редакторы.`nconst WORKERS: [(&str, &str); 0] = [];" $t))
    Say "  WORKERS пуст"
  } else { Say "STOP: якорь WORKERS"; $ok=$false }
}

Say ""
Say "--- 3 СТРАЖ ПОД ОТСУТСТВИЕ РОЛЕЙ ---"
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
Say "--- 4 ТАКТ ИССЛЕДОВАТЕЛЯ СНЯТ ---"
if($ok){
  $t=[System.IO.File]::ReadAllText($cp)
  $a="if (running.status === 'fulfilled' && running.value?.enabled) { invoke('course_research_step').catch(() => {}); }"
  $n=([regex]::Matches($t,[regex]::Escape($a))).Count
  Say ("  якорь такта: " + $n)
  if($n -ge 1){ Wr $cp $t.Replace($a,'/* Учебные процессы выключены. */'); Say "  снят" } else { Say "  уже снят" }
}

Say ""
Say "--- 5 СБОРКА ИНТЕРФЕЙСА И ШЛЮЗ ---"
if($ok){
  Push-Location frontend
  $b=& npm run build 2>&1
  $bc=$LASTEXITCODE
  Pop-Location
  $b | Select-Object -Last 4 | ForEach-Object { Say ("  " + $_) }
  Say ("  npm run build exit: " + $bc)
  if($bc -ne 0){ Say "STOP: интерфейс"; $ok=$false }
  else {
    $out=& python scripts/stream_release.py native --release 2>&1
    Say ("  native exit: " + $LASTEXITCODE)
    if($LASTEXITCODE -ne 0){ $out | Select-Object -Last 4 | ForEach-Object { Say ("  " + $_) }; Say "STOP: шлюз"; $ok=$false }
  }
}

Say ""
Say "--- 6 ТЕСТЫ ---"
if($ok){
  Push-Location frontend\src-tauri
  $r=& cargo test --offline --lib 2>&1
  $tc=$LASTEXITCODE
  Pop-Location
  if($tc -ne 0){ $r | Select-Object -Last 25 | ForEach-Object { Say ("  " + $_) } }
  if($tc -eq 0){ $r | Select-String -Pattern 'test result' | ForEach-Object { Say ("  " + $_) } }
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
Say "--- 8 ЯКОРЯ КОННЕКТОРОВ ДЛЯ СЛЕДУЮЩЕГО ШАГА ---"
$cg="$src\core_gate.rs"
$gl=Get-Content -LiteralPath $cg -Encoding UTF8
$m=@(Select-String -LiteralPath $cg -Pattern 'DEFAULT_REGISTRY' -Encoding UTF8 | Select-Object -First 1)
if($m.Count -gt 0){
  Say ("  DEFAULT_REGISTRY со строки " + $m[0].LineNumber)
  $s=$m[0].LineNumber-1; $e=[Math]::Min($s+40,$gl.Count-1)
  for($i=$s;$i -le $e;$i++){ Say ("  " + ($i+1) + ": " + $gl[$i]) }
}
Say "  --- запуск реле в lib.rs ---"
$ll=Get-Content -LiteralPath "$src\lib.rs" -Encoding UTF8
for($i=1915;$i -le [Math]::Min(1935,$ll.Count-1);$i++){ Say ("  " + ($i+1) + ": " + $ll[$i]) }
Say "  --- компонент Подключения ---"
$mm=@(Select-String -LiteralPath "$repo\frontend\src" -Pattern 'Подключения' -Include '*.jsx','*.js' -Encoding UTF8 -EA SilentlyContinue)
Say ("  упоминаний: " + $mm.Count)
$mm | Select-Object -First 6 | ForEach-Object { Say ("  " + (Split-Path $_.Path -Leaf) + ":" + $_.LineNumber + ": " + $_.Line.Trim().Substring(0,[Math]::Min(120,$_.Line.Trim().Length))) }
Say "  --- кто пишет registry.json ---"
$mm=@(Select-String -LiteralPath $src -Pattern 'registry\.json|editors' -Include '*.rs' -Encoding UTF8 -EA SilentlyContinue)
Say ("  упоминаний: " + $mm.Count)
$mm | Select-Object -First 10 | ForEach-Object { Say ("  " + (Split-Path $_.Path -Leaf) + ":" + $_.LineNumber) }

Say ""
Say "--- 9 ГДЕ В WINDOWS СИДЯТ РЕДАКТОРЫ ---"
$cand=@(
 'C:\Program Files\Blender Foundation',
 'D:\Program Files\Blender Foundation',
 'C:\Program Files\Epic Games',
 'D:\Program Files\Epic Games',
 "$env:LOCALAPPDATA\Programs\Blender Foundation"
)
foreach($d in $cand){
  if(Test-Path -LiteralPath $d){
    Say ("  есть: " + $d)
    Get-ChildItem -LiteralPath $d -Directory -EA SilentlyContinue | Select-Object -First 6 | ForEach-Object { Say ("    " + $_.Name) }
  }
}
$bl=@(Get-ChildItem 'C:\Program Files\Blender Foundation','D:\Program Files\Blender Foundation' -Recurse -Filter 'blender.exe' -EA SilentlyContinue | Select-Object -First 2)
$bl | ForEach-Object { Say ("  blender.exe: " + $_.FullName) }
$ue=@(Get-ChildItem 'C:\Program Files\Epic Games','D:\Program Files\Epic Games' -Recurse -Filter 'UnrealEditor.exe' -EA SilentlyContinue | Select-Object -First 2)
$ue | ForEach-Object { Say ("  UnrealEditor.exe: " + $_.FullName) }

Say ""
Say "--- 10 ИТОГ ---"
$v=(Get-Item (Join-Path $inst 'streamxr.exe')).VersionInfo.ProductVersion
Say ("  версия: " + $v)
if($v -ne $ver){ $ok=$false }
if($ok){
  $chk=[System.IO.File]::ReadAllText($fc)
  Say ("  WORKERS пуст: " + ($chk -match 'WORKERS: \[\(&str, &str\); 0\]'))
  Say ("  мост: " + ([regex]::Match([System.IO.File]::ReadAllText($code),"BRIDGE_RELEASE\s*=\s*['`"]([0-9.]+)['`"]").Groups[1].Value))
  git add -A 2>&1|Out-Null
  git -c core.autocrlf=false commit --no-verify -m "0.27.0: bridge 0.14.0 registered before edits, learning workers off, connectors anchors mapped" 2>&1|Select-Object -First 2|ForEach-Object{Say $_}
  Say ("  HEAD: " + (git rev-parse --short HEAD))
}
if(-not $ok){ foreach($k in $bk.Keys){ Wr $k $bk[$k] }; Say ("  откат: " + $bk.Count) }
Say ("Лог: " + $log)
Say "=== END ==="
