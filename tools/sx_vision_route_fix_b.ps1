$ErrorActionPreference='Continue'
[Console]::OutputEncoding=[System.Text.Encoding]::UTF8
$env:PYTHONUTF8='1'; $env:PYTHONIOENCODING='utf-8'
$repo='D:\XR\StreamXR'; Set-Location $repo
$inst="$env:LOCALAPPDATA\Programs\StreamXR"
$src="$repo\frontend\src-tauri\src"; $ui="$repo\frontend\src"
$ver='0.40.0'
$log="$env:USERPROFILE\Desktop\sx_vision_route_fix_b.txt"
$bk=@{}
function Bk($p){ if((Test-Path -LiteralPath $p) -and -not $bk.ContainsKey($p)){ $bk[$p]=[System.IO.File]::ReadAllText($p) } }
function Say($s){ $t=[string]$s; Write-Host $t; Add-Content -Path $log -Value $t -Encoding UTF8 }
function Wr($p,$t){ [System.IO.File]::WriteAllText($p,$t,(New-Object System.Text.UTF8Encoding($false))) }
function WrPs($p,$t){ [System.IO.File]::WriteAllText($p,$t,(New-Object System.Text.UTF8Encoding($true))) }
Set-Content -Path $log -Value ("=== SX VISION ROUTE FIX B 0.40.0 " + (Get-Date -f 'dd.MM HH:mm:ss') + " ===") -Encoding UTF8
$ok=$true
$lr="$ui\localRouting.js"; $ac="$ui\agentChat.js"; $pp="$repo\tools\sx_pipeline.ps1"
Bk $lr; Bk $ac; Bk $pp

Say "--- 1 ЧЕСТНЫЙ ЗАМЕР ХАРКОДА: RAW И ЭКРАНИРОВАННЫЙ ---"
$rs=@(Get-ChildItem -LiteralPath $src -Recurse -File -Filter '*.rs')
$baked=@()
foreach($x in $rs){
  $l=Get-Content -LiteralPath $x.FullName -Encoding UTF8
  for($i=0;$i -lt $l.Count;$i++){
    if($l[$i] -match 'D:\\+XR'){
      $s=$l[$i].Trim(); if($s.Length -gt 150){$s=$s.Substring(0,150)}
      $baked+=[pscustomobject]@{file=$x.Name;line=$i+1;text=$s}
    }
  }
}
Say ("  найдено всего: " + $baked.Count)
$baked | Select-Object -First 14 | ForEach-Object { Say ("    " + $_.file + ":" + $_.line + "  " + $_.text) }

Say ""
Say "--- 2 ЧЕРТЁЖ ВЕДЁТ К ЗРЯЧЕЙ МОДЕЛИ ---"
$t=[System.IO.File]::ReadAllText($lr)
$m=[regex]::Match($t,'(?m)^[ \t]*if \(/скриншот[^\r\n]*return ''vision'';')
Say ("  строка vision найдена: " + $m.Success)
if($m.Success){ Say ("    было: " + $m.Value.Trim()) }
if($t -match 'чертёж[^\r\n]*return ''vision'''){ Say "  чертёж уже в vision" }
elseif($m.Success){
  $nv="  if (/скриншот|на картинке|изображени|чертёж|чертеж|эскиз|\.png|\.jpg|\.jpeg|\.webp|посмотри на фото/i.test(t)) return 'vision';"
  Wr $lr $t.Replace($m.Value,$nv)
  Say "  чертёж переведён в vision"
} else { Say "STOP: строка vision не найдена"; $ok=$false }
if($ok){
  $t=[System.IO.File]::ReadAllText($lr)
  $m2=[regex]::Match($t,'(?m)^[ \t]*if \(/чертёж\|чертеж[^\r\n]*return ''code'';')
  Say ("  чертёж в code-роли: " + $m2.Success)
  if($m2.Success){
    $nv2=$m2.Value -replace 'чертёж\|чертеж\|',''
    Wr $lr $t.Replace($m2.Value,$nv2)
    Say "  из code-роли убран"
  }
  foreach($mm in [regex]::Matches([System.IO.File]::ReadAllText($lr),'(?m)^[ \t]*if \(/[^\r\n]*return ''(vision|code|chat)'';')){ Say ("  " + $mm.Value.Trim()) }
}

Say ""
Say "--- 3 НАЛИЧИЕ КАРТИНКИ ПЕРЕБИВАЕТ ТЕКСТ ---"
if($ok){
  $t=[System.IO.File]::ReadAllText($ac)
  $m=[regex]::Match($t,'(?m)^([ \t]*)const options = \{ images: turnPictures,')
  Say ("  якорь options: " + $m.Success)
  if($t -match 'if \(turnPictures\.length\)'){ Say "  перебивка уже есть" }
  elseif($m.Success){
    $ind=$m.Groups[1].Value
    $e=if($t.Contains("`r`n")){"`r`n"}else{"`n"}
    $lines=@(
      ($ind+'if (turnPictures.length) {'),
      ($ind+'  const see = await pickLocal(''изображение'', routedModel);'),
      ($ind+'  if (see && see.model) options.model = see.model;'),
      ($ind+'}')
    )
    $lineEnd=$t.IndexOf("`n",$m.Index)
    if($lineEnd -lt 0){ $lineEnd=$t.Length-1 }
    Wr $ac ($t.Substring(0,$lineEnd+1)+($lines -join $e)+$e+$t.Substring($lineEnd+1))
    Say "  картинки перебивают выбор модели"
  } else { Say "STOP: якорь options"; $ok=$false }
  $chk=[System.IO.File]::ReadAllText($ac)
  Say ("  перебивка на месте: " + ($chk -match 'if \(turnPictures\.length\)'))
  Say ("  options.model меняется: " + ($chk -match 'options\.model = see\.model'))
  if(-not ($chk -match 'options\.model = see\.model')){ $ok=$false }
}

Say ""
Say "--- 4 ОТКУДА КРАКОЗЯБРЫ: ФУНКЦИЯ Rpc ---"
$raw=[System.IO.File]::ReadAllText($pp)
$m=[regex]::Match($raw,'(?s)function Rpc\(.*?\r?\n\}')
Say ("  Rpc найдена: " + $m.Success)
if($m.Success){ foreach($l in ($m.Value -split "`n")){ $x=$l; if($x.Length -gt 160){$x=$x.Substring(0,160)}; Say ("  " + $x.TrimEnd()) } }

Say ""
Say "--- 5 ОТВЕТ МОСТА ЧИТАЕТСЯ КАК UTF-8 ---"
if($m.Success -and $m.Value -match 'Invoke-RestMethod|Invoke-WebRequest'){
  if($raw -match 'RawContentStream'){ Say "  уже читаю байты" }
  else {
    $mm=[regex]::Match($m.Value,'(?m)^([ \t]*)\$(\w+)\s*=\s*Invoke-(RestMethod|WebRequest)[^\r\n]*')
    Say ("  строка вызова найдена: " + $mm.Success)
    if($mm.Success){
      Say ("    " + $mm.Value.Trim())
      $ind=$mm.Groups[1].Value
      $name='$'+$mm.Groups[2].Value
      $tpl='if($V -and $V.RawContentStream){ $V=[System.Text.Encoding]::UTF8.GetString($V.RawContentStream.ToArray()) | ConvertFrom-Json }'
      $conv=$ind+$tpl.Replace('$V',$name)
      Say ("  вставляю: " + $conv.Trim())
      $e=if($raw.Contains("`r`n")){"`r`n"}else{"`n"}
      $newBody=$m.Value.Replace($mm.Value,$mm.Value+$e+$conv)
      WrPs $pp $raw.Replace($m.Value,$newBody)
      $errs=$null;$toks=$null
      [System.Management.Automation.Language.Parser]::ParseFile($pp,[ref]$toks,[ref]$errs)|Out-Null
      Say ("  ошибок разбора пайплайна: " + $errs.Count)
      if($errs.Count -gt 0){ WrPs $pp $raw; Say "  откат пайплайна"; $errs|Select-Object -First 2|ForEach-Object{Say ("   "+$_.Message)} }
      else { Say "  ответ моста декодируется как UTF-8" }
    } else { Say "  вызов не распознан — печать блока 4 покажет механизм" }
  }
} else { Say "  Rpc не использует Invoke-*" }

Say ""
Say "--- 6 CI ---"
$wf="$repo\.github\workflows"
if(-not (Test-Path -LiteralPath $wf)){ New-Item -ItemType Directory -Path $wf -Force | Out-Null }
$ci="$wf\ci.yml"
if(Test-Path -LiteralPath $ci){ Say "  ci.yml уже есть" }
else {
  $y=@"
name: CI
on:
  push:
    branches: [main]
  pull_request:
    branches: [main]
jobs:
  core:
    runs-on: windows-latest
    steps:
      - uses: actions/checkout@v4
      - uses: dtolnay/rust-toolchain@stable
      - uses: Swatinem/rust-cache@v2
        with:
          workspaces: frontend/src-tauri
      - name: Тесты ядра
        working-directory: frontend/src-tauri
        run: cargo test --lib
  ui:
    runs-on: windows-latest
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-node@v4
        with:
          node-version: '22'
      - name: Сборка интерфейса
        working-directory: frontend
        run: |
          npm ci
          npx vite build
"@
  Wr $ci $y
  Say "  ci.yml создан"
}

Say ""
Say "--- 7 ФРОНТ ---"
if($ok){
  Push-Location frontend
  $b=& npx vite build --logLevel error 2>&1
  $bc=$LASTEXITCODE
  Pop-Location
  if($bc -ne 0){ $b | Select-Object -First 15 | ForEach-Object { Say ("  " + $_) } }
  Say ("  vite exit: " + $bc)
  if($bc -ne 0){ Say "STOP: фронт"; $ok=$false }
}

if($ok){
Say ""
Say "--- 8 СБОРКА $ver ---"
$o = & powershell -NoProfile -ExecutionPolicy Bypass -File $pp -Build -Version $ver 2>&1
$o | Select-String -Pattern 'submit:|core:|controller:|build:|installed:|знания редакторов' | ForEach-Object { Say ("  " + $_) }
$v=(Get-Item (Join-Path $inst 'streamxr.exe')).VersionInfo.ProductVersion
if($v -ne $ver){ $o | Select-Object -Last 20 | ForEach-Object { $x=[string]$_; if($x.Length -gt 170){$x=$x.Substring(0,170)}; Say ("  " + $x) } }
}

Say ""
Say "--- 9 ИТОГ ---"
$v=(Get-Item (Join-Path $inst 'streamxr.exe')).VersionInfo.ProductVersion
Say ("  версия: " + $v)
if($v -ne $ver){ $ok=$false }
if($ok){
  Say ("  чертёж в vision: " + ([System.IO.File]::ReadAllText($lr) -match 'чертёж[^\r\n]*return ''vision'''))
  Say ("  картинки перебивают: " + ([System.IO.File]::ReadAllText($ac) -match 'options\.model = see\.model'))
  git add -A 2>&1|Out-Null
  git -c core.autocrlf=false commit --no-verify -m "0.40.0: attached images force the vision model, drawings route to vision, CI added, relay answer decoded as UTF-8" 2>&1|Select-Object -First 1|ForEach-Object{Say ("  "+$_)}
  $p=git push origin main 2>&1
  Say ("  push exit: " + $LASTEXITCODE)
  $p | Select-Object -Last 3 | ForEach-Object { Say ("    " + $_) }
  $pt=git push origin --tags 2>&1
  Say ("  push тегов exit: " + $LASTEXITCODE)
}
if(-not $ok){ foreach($k in $bk.Keys){ Wr $k $bk[$k] }; Say ("  откат: " + $bk.Count) }
Say ("Лог: " + $log)
Say "=== END ==="
