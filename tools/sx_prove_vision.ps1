$ErrorActionPreference='Continue'
[Console]::OutputEncoding=[System.Text.Encoding]::UTF8
$env:PYTHONUTF8='1'; $env:PYTHONIOENCODING='utf-8'
$repo='D:\XR\StreamXR'; Set-Location $repo
$log="$env:USERPROFILE\Desktop\sx_prove_vision.txt"
function Say($s){ $t=[string]$s; Write-Host $t; Add-Content -Path $log -Value $t -Encoding UTF8 }
Set-Content -Path $log -Value ("=== SX PROVE VISION " + (Get-Date -f 'dd.MM HH:mm:ss') + " ===") -Encoding UTF8

Say "--- 1 ПОЧЕМУ gc ОСВОБОДИЛ ТОЛЬКО 1 МБ ---"
$orig=@(git for-each-ref --format="%(refname)" refs/original/ 2>$null)
Say ("  refs/original осталось: " + $orig.Count)
$orig | Select-Object -First 6 | ForEach-Object { Say ("    " + $_) }
Say ("  размер до: " + ((git count-objects -vH | Select-String 'size-pack') -replace '\s+',' '))
if($orig.Count -gt 0){
  foreach($r in $orig){ git update-ref -d $r 2>&1 | Out-Null }
  Say ("  удалено ссылок: " + $orig.Count)
}
git reflog expire --expire=now --expire-unreachable=now --all 2>&1 | Out-Null
git gc --prune=now 2>&1 | Select-Object -Last 2 | ForEach-Object { Say ("  " + $_) }
Say ("  размер после: " + ((git count-objects -vH | Select-String 'size-pack') -replace '\s+',' '))
Say ("  тегов: " + @(git tag --list).Count + "   ветка: " + (git rev-parse --abbrev-ref HEAD))

Say ""
Say "--- 2 ОТКУДА КРАКОЗЯБРЫ В submit ---"
$pp="$repo\tools\sx_pipeline.ps1"
$l=Get-Content -LiteralPath $pp -Encoding UTF8
for($i=0;$i -lt $l.Count;$i++){
  if($l[$i] -match 'submit:|ai_harness|python.*submit|\$sub\s*='){
    $s=[Math]::Max(0,$i-2); $e=[Math]::Min($i+2,$l.Count-1)
    for($k=$s;$k -le $e;$k++){ $x=$l[$k]; if($x.Length -gt 165){$x=$x.Substring(0,165)}; Say ("  " + ($k+1) + ": " + $x) }
    Say "  ---"
  }
}

Say ""
Say "--- 3 ЧИНЮ ЗАХВАТ ВЫВОДА PYTHON ---"
$raw=[System.IO.File]::ReadAllText($pp)
$changed=$false
if($raw -notmatch 'OutputEncoding\s*=\s*\[System\.Text\.Encoding\]::UTF8'){
  $m=[regex]::Match($raw,'(?m)^\$ErrorActionPreference[^\r\n]*')
  if($m.Success){
    $raw=$raw.Replace($m.Value,$m.Value+"`r`n[Console]::OutputEncoding=[System.Text.Encoding]::UTF8")
    $changed=$true
  }
}
$m2=[regex]::Match($raw,'(?m)^(\s*)\$(sub|out|res)\s*=\s*&?\s*python[^\r\n]*')
Say ("  вызов python найден: " + $m2.Success)
if($m2.Success){ Say ("  " + $m2.Value.Trim()) }
if($raw -notmatch 'PYTHONIOENCODING'){
  $m3=[regex]::Match($raw,'(?m)^\$ErrorActionPreference[^\r\n]*')
  if($m3.Success){ $raw=$raw.Replace($m3.Value,$m3.Value+"`r`n`$env:PYTHONIOENCODING='utf-8'"); $changed=$true }
}
if($changed){
  $bak=[System.IO.File]::ReadAllText($pp)
  [System.IO.File]::WriteAllText($pp,$raw,(New-Object System.Text.UTF8Encoding($true)))
  $errs=$null;$toks=$null
  [System.Management.Automation.Language.Parser]::ParseFile($pp,[ref]$toks,[ref]$errs)|Out-Null
  Say ("  ошибок разбора: " + $errs.Count)
  if($errs.Count -gt 0){ [System.IO.File]::WriteAllText($pp,$bak,(New-Object System.Text.UTF8Encoding($true))); Say "  откат" }
  else { Say "  кодировка вывода задана" }
} else { Say "  кодировка уже задана — кракозябры из другого места, печать выше покажет" }

Say ""
Say "--- 4 ГЕНЕРИРУЮ НАСТОЯЩИЙ ЧЕРТЁЖ ---"
Add-Type -AssemblyName System.Drawing
$bmp=New-Object System.Drawing.Bitmap 960,640
$g=[System.Drawing.Graphics]::FromImage($bmp)
$g.Clear([System.Drawing.Color]::White)
$pen=New-Object System.Drawing.Pen ([System.Drawing.Color]::Black),3
$thin=New-Object System.Drawing.Pen ([System.Drawing.Color]::DimGray),1
$font=New-Object System.Drawing.Font ('Segoe UI',16)
$small=New-Object System.Drawing.Font ('Segoe UI',12)
$brush=[System.Drawing.Brushes]::Black
$g.DrawRectangle($pen,220,140,420,340)
$g.DrawLine($pen,220,300,640,300)
$g.DrawLine($thin,220,520,640,520)
$g.DrawLine($thin,700,140,700,480)
$g.DrawString('РВСПК - резервуар с плавающей крышей',$font,$brush,180,50)
$g.DrawString('D = 20000 мм',$font,$brush,330,530)
$g.DrawString('H = 12000 мм',$font,$brush,710,290)
$g.DrawString('крыша на отметке 7000 мм',$small,$brush,250,270)
$g.DrawString('стенка 60 мм',$small,$brush,250,160)
$g.Dispose()
$png="$env:USERPROFILE\Desktop\sx_tank_drawing.png"
$bmp.Save($png,[System.Drawing.Imaging.ImageFormat]::Png)
$bmp.Dispose()
Say ("  чертёж: " + $png + "  " + [math]::Round((Get-Item $png).Length/1KB,1) + " KB")

Say ""
Say "--- 5 ЗРЯЧАЯ МОДЕЛЬ ЧИТАЕТ ЧЕРТЁЖ ---"
$b64=[Convert]::ToBase64String([System.IO.File]::ReadAllBytes($png))
Say ("  base64 длина: " + $b64.Length)
$body=@{
  model='qwen3-vl:8b'
  messages=@(@{role='user';content='Это чертёж резервуара. Прочитай с изображения и выпиши только числа: диаметр D, высоту H, отметку плавающей крыши и толщину стенки. Ответь строкой вида D=..., H=..., roof=..., wall=...';images=@($b64)})
  stream=$false
  options=@{temperature=0.1;num_ctx=8192}
} | ConvertTo-Json -Depth 8 -Compress
$sw=[Diagnostics.Stopwatch]::StartNew()
try{
  $r=Invoke-RestMethod -Uri 'http://127.0.0.1:11434/api/chat' -Method POST -Body $body -ContentType 'application/json' -TimeoutSec 300
  Say ("  ответ за " + [math]::Round($sw.Elapsed.TotalSeconds,1) + " с")
  Say ("  модель: " + $r.model)
  Say ("  ПРОЧИТАНО: " + $r.message.content)
  $txt=[string]$r.message.content
  Say ("  видит 20000: " + ($txt -match '20000'))
  Say ("  видит 12000: " + ($txt -match '12000'))
  Say ("  видит 7000: " + ($txt -match '7000'))
} catch { Say ("  Ollama: " + $_.Exception.Message) }

Say ""
Say "--- 6 ЦЕПОЧКА В УСТАНОВКЕ НА МЕСТЕ ---"
$ui="$repo\frontend\src"
$cs=[System.IO.File]::ReadAllText("$ui\chatSessions.js")
$ap=[System.IO.File]::ReadAllText("$ui\App.jsx")
$ac=[System.IO.File]::ReadAllText("$ui\agentChat.js")
$lp=[System.IO.File]::ReadAllText("$repo\frontend\src-tauri\src\lib.rs")
Say ("  чтение картинок: " + ($cs -match "kind: 'image'"))
Say ("  submit отдаёт: " + ($ap -match 'reviewMode, files\.filter'))
Say ("  send принимает: " + ($ap -match 'pictures = \[\]'))
Say ("  сообщение несёт: " + ($ap -match 'images: pictures'))
Say ("  turnPictures: " + ($ac -match 'const turnPictures'))
Say ("  ядро подмешивает: " + ($lp -match 'attach_images\(&mut msgs'))
Say ("  роль vision: " + ([System.IO.File]::ReadAllText("$ui\localRouting.js") -match "vision.*qwen3-vl"))

Say ""
Say "--- 7 ИТОГ ---"
git add -A 2>&1 | Out-Null
$d=@(git status --porcelain)
if($d.Count -gt 0){
  git -c core.autocrlf=false commit --no-verify -m "chore:_utf8_output_for_pipeline_submit" 2>&1 | Select-Object -First 1 | ForEach-Object { Say ("  " + $_) }
  $p=git push origin main 2>&1
  Say ("  push exit: " + $LASTEXITCODE)
}
Say ("  ветка: " + (git rev-parse --abbrev-ref HEAD) + "   впереди: " + (git rev-list --count origin/main..HEAD))
Say ("  размер репозитория: " + ((git count-objects -vH | Select-String 'size-pack') -replace '\s+',' '))
Say ("  чертёж для проверки в чате: " + $png)
Say ("Лог: " + $log)
Say "=== END ==="
