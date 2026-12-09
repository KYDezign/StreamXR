$ErrorActionPreference='Continue'
[Console]::OutputEncoding=[System.Text.Encoding]::UTF8
$repo='D:\XR\StreamXR'; Set-Location $repo
$log="$env:USERPROFILE\Desktop\sx_one_branch.txt"
function Say($s){ $t=[string]$s; Write-Host $t; Add-Content -Path $log -Value $t -Encoding UTF8 }
Set-Content -Path $log -Value ("=== SX ONE BRANCH " + (Get-Date -f 'dd.MM HH:mm:ss') + " ===") -Encoding UTF8

Say "--- 1 СОСТОЯНИЕ ПОСЛЕ PUSH ---"
git fetch origin --prune --tags 2>&1 | Select-Object -First 3 | ForEach-Object { Say ("  " + $_) }
Say ("  ветка: " + (git rev-parse --abbrev-ref HEAD) + "   HEAD: " + (git rev-parse --short HEAD))
Say ("  впереди origin/main: " + (git rev-list --count origin/main..HEAD))
Say ("  версия в VERSION: " + (Get-Content "$repo\VERSION" -Raw).Trim())
Say ("  версия в установке: " + (Get-Item "$env:LOCALAPPDATA\Programs\StreamXR\streamxr.exe").VersionInfo.ProductVersion)
foreach($p in 'frontend\src\agentChat.js','blender-bridge\streamxr_blender.py','tools\sx_pipeline.ps1','frontend\src-tauri\src\editor_bridge.rs'){
  Say ("  на месте: " + $p + " = " + (Test-Path -LiteralPath "$repo\$p"))
}

Say ""
Say "--- 2 АРХИВНЫЕ ТЕГИ ДЛЯ ВСЕХ ВЕТОК (включая только локальные) ---"
$locals=@(git branch --format="%(refname:short)" | Where-Object { $_ -ne 'main' })
$remotes=@(git branch -r --format="%(refname:short)" | Where-Object { $_ -match '^origin/' -and $_ -ne 'origin/main' -and $_ -ne 'origin' })
Say ("  локальных лишних: " + $locals.Count + "   удалённых лишних: " + $remotes.Count)
$newTags=0
foreach($b in $locals){
  $tag='archive/' + ($b -replace '[^A-Za-z0-9._-]','-')
  if(@((git tag --list $tag)).Count -eq 0){
    git tag -a $tag $b -m ("Архив локальной ветки " + $b) 2>&1 | Out-Null
    Say ("  создан тег: " + $tag)
    $newTags++
  } else { Say ("  тег уже есть: " + $tag) }
}
foreach($rb in $remotes){
  $b=$rb -replace '^origin/',''
  $tag='archive/' + ($b -replace '[^A-Za-z0-9._-]','-')
  if(@((git tag --list $tag)).Count -eq 0){
    git tag -a $tag $rb -m ("Арив ветки " + $b) 2>&1 | Out-Null
    Say ("  создан тег: " + $tag)
    $newTags++
  }
}
if($newTags -gt 0){
  $pt=git push origin --tags 2>&1
  Say ("  push новых тегов exit: " + $LASTEXITCODE)
  $pt | Select-Object -Last 4 | ForEach-Object { Say ("    " + $_) }
}

Say ""
Say "--- 3 УДАЛЯЮ ЛИШНИЕ ВЕТКИ НА GITHUB (только с тегом на месте) ---"
$remoteTags=@(git ls-remote --tags origin 2>$null | ForEach-Object { ($_ -split '\s+')[1] })
foreach($rb in $remotes){
  $b=$rb -replace '^origin/',''
  $tag='archive/' + ($b -replace '[^A-Za-z0-9._-]','-')
  if($remoteTags -contains ("refs/tags/"+$tag)){
    $d=git push origin --delete $b 2>&1
    Say ("  удалена origin/" + $b + "  exit=" + $LASTEXITCODE)
    if($LASTEXITCODE -ne 0){ $d | Select-Object -Last 3 | ForEach-Object { Say ("    " + $_) } }
  } else { Say ("  ПРОПУСК (тега нет на origin): " + $b) }
}

Say ""
Say "--- 4 УДАЛЯЮ ЛИШНИЕ ЛОКАЛЬНЫЕ ВЕТКИ ---"
foreach($b in $locals){
  $tag='archive/' + ($b -replace '[^A-Za-z0-9._-]','-')
  if(@((git tag --list $tag)).Count -gt 0){
    git branch -D $b 2>&1 | Select-Object -First 1 | ForEach-Object { Say ("  " + $_) }
  } else { Say ("  ПРОПУСК (нет тега): " + $b) }
}
git fetch origin --prune 2>&1 | Out-Null

Say ""
Say "--- 5 УБИРАЮ ЛОЖНЫЙ ТЕГ archive/origin ---"
if(@((git tag --list 'archive/origin')).Count -gt 0){
  git tag -d archive/origin 2>&1 | ForEach-Object { Say ("  локально: " + $_) }
  $d=git push origin --delete refs/tags/archive/origin 2>&1
  Say ("  на origin exit: " + $LASTEXITCODE)
} else { Say "  уже убран" }

Say ""
Say "--- 6 ЗАЩИТА ОТ НОВЫХ ТЯЖЁЛЫХ АРТЕФАКТОВ ---"
$gi="$repo\.gitignore"
$t=[System.IO.File]::ReadAllText($gi)
$need=@('*.rlib','*.rmeta','*.o','*.obj','*.a')
$add=@($need | Where-Object { $t -notmatch [regex]::Escape($_) })
if($add.Count -gt 0){
  $nl=if($t.Contains("`r`n")){"`r`n"}else{"`n"}
  [System.IO.File]::WriteAllText($gi,$t.TrimEnd()+$nl+($add -join $nl)+$nl,(New-Object System.Text.UTF8Encoding($false)))
  git add .gitignore 2>&1 | Out-Null
  git -c core.autocrlf=false commit --no-verify -m "chore: тяжёлые артефакты компиляции исключены из репозитория" 2>&1 | Select-Object -First 1 | ForEach-Object { Say ("  " + $_) }
  $p=git push origin main 2>&1
  Say ("  push exit: " + $LASTEXITCODE)
  $p | Select-Object -Last 3 | ForEach-Object { Say ("    " + $_) }
} else { Say "  правила уже есть" }

Say ""
Say "--- 7 ЧТО ЕЩЁ ВЕСИТ В ИСТОРИИ ---"
Say ("  размер репозитория: " + ((git count-objects -vH | Select-String 'size-pack') -replace '\s+',' '))
$map=@{}
foreach($l in @(git rev-list --objects --all)){
  $p=$l.IndexOf(' ')
  if($p -gt 0){ $map[$l.Substring(0,$p)]=$l.Substring($p+1) }
}
$big=@()
foreach($l in @($map.Keys | git cat-file --batch-check='%(objectname) %(objecttype) %(objectsize)')){
  $p=$l -split ' '
  if($p.Count -ge 3 -and $p[1] -eq 'blob'){
    $sz=[int64]$p[2]
    if($sz -gt 20MB){ $big+=[pscustomobject]@{mb=[math]::Round($sz/1MB,1);path=$map[$p[0]]} }
  }
}
Say ("  blobs больше 20 МБ: " + $big.Count + "   суммарно " + [math]::Round((($big|Measure-Object mb -Sum).Sum)/1024,2) + " ГБ")
$big | Sort-Object mb -Descending | Select-Object -First 10 | ForEach-Object { Say ("    " + $_.mb + " MB  " + $_.path) }
$inTree=@(git ls-files | Where-Object { $_ -match '^releases/' })
Say ("  releases/ в текущем дереве: " + $inTree.Count)

Say ""
Say "--- 8 ИТОГ ---"
Say ("  ветка: " + (git rev-parse --abbrev-ref HEAD))
Say ("  впереди origin/main: " + (git rev-list --count origin/main..HEAD))
Say "  ветки локально:"
git branch --format="%(refname:short)" | ForEach-Object { Say ("    " + $_) }
Say "  ветки на origin:"
git branch -r --format="%(refname:short)" | ForEach-Object { Say ("    " + $_) }
$vt=@(git ls-remote --tags origin 2>$null | Select-String 'refs/tags/v0\.[0-9.]+$')
$at=@(git ls-remote --tags origin 2>$null | Select-String 'refs/tags/archive/[^ ]+$')
Say ("  тегов версий на GitHub: " + $vt.Count)
Say ("  архивных тегов на GitHub: " + $at.Count)
Say ("  последний тег: " + (($vt | Select-Object -Last 1) -replace '\s+',' '))
Say ("Лог: " + $log)
Say "=== END ==="
