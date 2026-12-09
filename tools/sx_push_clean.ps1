$ErrorActionPreference='Continue'
[Console]::OutputEncoding=[System.Text.Encoding]::UTF8
$env:FILTER_BRANCH_SQUELCH_WARNING='1'
$repo='D:\XR\StreamXR'; Set-Location $repo
$log="$env:USERPROFILE\Desktop\sx_push_clean.txt"
function Say($s){ $t=[string]$s; Write-Host $t; Add-Content -Path $log -Value $t -Encoding UTF8 }
Set-Content -Path $log -Value ("=== SX PUSH CLEAN " + (Get-Date -f 'dd.MM HH:mm:ss') + " ===") -Encoding UTF8
$ok=$true

Say "--- 1 ЧТО ИМЕННО НЕ ПУСКАЕТ GITHUB ---"
$br=(git rev-parse --abbrev-ref HEAD)
Say ("  ветка: " + $br + "   HEAD: " + (git rev-parse --short HEAD))
Say ("  впереди origin/main: " + (git rev-list --count origin/main..HEAD))
$work='streamxr/design-system-20261203'
$workSha=(git rev-parse $work 2>$null)
Say ("  рабочая ветка ещё есть: " + [bool]$workSha)
$map=@{}
foreach($l in @(git rev-list --objects HEAD ^origin/main)){
  $p=$l.IndexOf(' ')
  if($p -gt 0){ $map[$l.Substring(0,$p)]=$l.Substring($p+1) } else { $map[$l]='' }
}
Say ("  новых объектов: " + $map.Count)
$big=@(); $warn=@()
foreach($l in @($map.Keys | git cat-file --batch-check='%(objectname) %(objecttype) %(objectsize)')){
  $p=$l -split ' '
  if($p.Count -ge 3 -and $p[1] -eq 'blob'){
    $sz=[int64]$p[2]
    if($sz -gt 100MB){ $big+=[pscustomobject]@{mb=[math]::Round($sz/1MB,1);path=$map[$p[0]]} }
    elseif($sz -gt 50MB){ $warn+=[pscustomobject]@{mb=[math]::Round($sz/1MB,1);path=$map[$p[0]]} }
  }
}
Say ("  больше 100 МБ (блокируют push): " + $big.Count)
$big | Sort-Object mb -Descending | Select-Object -First 15 | ForEach-Object { Say ("    " + $_.mb + " MB  " + $_.path) }
Say ("  от 50 до 100 МБ (пройдут, но тяжёлые): " + $warn.Count)
$warn | Sort-Object mb -Descending | Select-Object -First 6 | ForEach-Object { Say ("    " + $_.mb + " MB  " + $_.path) }
$paths=@($big | Where-Object { $_.path } | Select-Object -ExpandProperty path -Unique)
Say ("  путей к вычистке: " + $paths.Count)

Say ""
Say "--- 2 СВЕЖИЙ БЭКАП ПЕРЕД ПЕРЕПИСЫВАНИЕМ ---"
$stamp=Get-Date -f 'yyyyMMdd_HHmmss'
$bundle="D:\XR\_git_backup_preclean_$stamp.bundle"
git bundle create $bundle --all 2>&1 | Select-Object -Last 2 | ForEach-Object { Say ("  " + $_) }
Say ("  бэкап: " + $bundle + "  " + [math]::Round((Get-Item $bundle -EA SilentlyContinue).Length/1MB,1) + " MB")
if(-not (Test-Path -LiteralPath $bundle)){ Say "STOP: бэкап не создан"; $ok=$false }

Say ""
Say "--- 3 ВЫЧИЩАЮ КРУПНЫЕ БИНАРНИКИ ИЗ НЕОПУБЛИКОВАННЫХ КОММИТОВ ---"
if($ok -and $paths.Count -gt 0){
  $quoted=($paths | ForEach-Object { '"' + $_ + '"' }) -join ' '
  $filter='git rm --cached --ignore-unmatch -- '+$quoted
  Say ("  фильтр: " + $filter.Substring(0,[Math]::Min(180,$filter.Length)))
  $fb=git filter-branch --force --index-filter $filter --tag-name-filter cat -- origin/main..HEAD 2>&1
  $fb | Select-Object -Last 8 | ForEach-Object { Say ("  " + $_) }
  Say ("  filter-branch exit: " + $LASTEXITCODE)
  if($LASTEXITCODE -ne 0){ Say "STOP: переписывание не удалось"; $ok=$false }
} elseif($ok){ Say "  крупных файлов нет — переписывание не нужно" }

Say ""
Say "--- 4 ПРОВЕРКА ПОСЛЕ ЧИСТКИ ---"
if($ok){
  $map2=@{}
  foreach($l in @(git rev-list --objects HEAD ^origin/main)){
    $p=$l.IndexOf(' ')
    if($p -gt 0){ $map2[$l.Substring(0,$p)]=$l.Substring($p+1) } else { $map2[$l]='' }
  }
  $still=0
  foreach($l in @($map2.Keys | git cat-file --batch-check='%(objectname) %(objecttype) %(objectsize)')){
    $p=$l -split ' '
    if($p.Count -ge 3 -and $p[1] -eq 'blob' -and [int64]$p[2] -gt 100MB){ $still++; Say ("  ОСТАЛСЯ: " + $map2[$p[0]]) }
  }
  Say ("  файлов больше 100 МБ осталось: " + $still)
  if($still -gt 0){ $ok=$false }
  Say ("  HEAD: " + (git rev-parse --short HEAD))
  Say ("  тегов версий: " + @(git tag --list 'v0.*').Count)
  Say ("  архивных тегов: " + @(git tag --list 'archive/*').Count)
  if($workSha){
    $d=@(git diff --name-only HEAD $work)
    Say ("  расхождений с рабочей веткой: " + $d.Count)
    $d | Select-Object -First 8 | ForEach-Object { Say ("    " + $_) }
  }
}

Say ""
Say "--- 5 ЗАЩИТА ОТ ПОВТОРА ---"
if($ok){
  $gi="$repo\.gitignore"
  $t=if(Test-Path -LiteralPath $gi){ [System.IO.File]::ReadAllText($gi) } else { '' }
  $need=@('releases/','*.lib','*.pdb','*.exp','*.ilk')
  $add=@($need | Where-Object { $t -notmatch [regex]::Escape($_) })
  if($add.Count -gt 0){
    $nl=if($t.Contains("`r`n")){"`r`n"}else{"`n"}
    [System.IO.File]::WriteAllText($gi,$t.TrimEnd()+$nl+$nl+'# крупные артефакты сборок не идут в репозиторий'+$nl+($add -join $nl)+$nl,(New-Object System.Text.UTF8Encoding($false)))
    git add .gitignore 2>&1 | Out-Null
    git -c core.autocrlf=false commit --no-verify -m "chore: крупные артефакты сборок исключены из репозитория" 2>&1 | Select-Object -First 1 | ForEach-Object { Say ("  " + $_) }
    Say ("  добавлено правил: " + $add.Count)
  } else { Say "  правила уже есть" }
}

Say ""
Say "--- 6 ОТПРАВКА ---"
if($ok){
  $p=git push -u origin main 2>&1
  $e=$LASTEXITCODE
  Say ("  push main exit: " + $e)
  $p | Select-Object -Last 10 | ForEach-Object { Say ("    " + $_) }
  if($e -eq 0){
    $pt=git push origin --tags 2>&1
    Say ("  push тегов exit: " + $LASTEXITCODE)
    $pt | Select-Object -Last 8 | ForEach-Object { Say ("    " + $_) }
  }
}

Say ""
Say "--- 7 ИТОГ ---"
Say ("  ветка: " + (git rev-parse --abbrev-ref HEAD))
Say ("  HEAD: " + (git rev-parse --short HEAD))
Say ("  впереди origin/main: " + (git rev-list --count origin/main..HEAD 2>$null))
$rt=@(git ls-remote --tags origin 2>$null | Select-String 'refs/tags/v0\.')
Say ("  тегов версий на GitHub: " + $rt.Count)
$ra=@(git ls-remote --tags origin 2>$null | Select-String 'refs/tags/archive/')
Say ("  архивных тегов на GitHub: " + $ra.Count)
Say ("  ветки на origin:")
git branch -r --format="%(refname:short)" | ForEach-Object { Say ("    " + $_) }
Say ("  бэкап: " + $bundle)
Say ("Лог: " + $log)
Say "=== END ==="
