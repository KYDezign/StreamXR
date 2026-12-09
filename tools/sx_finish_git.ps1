$ErrorActionPreference='Continue'
[Console]::OutputEncoding=[System.Text.Encoding]::UTF8
$env:FILTER_BRANCH_SQUELCH_WARNING='1'
$repo='D:\XR\StreamXR'; Set-Location $repo
$log="$env:USERPROFILE\Desktop\sx_finish_git.txt"
function Say($s){ $t=[string]$s; Write-Host $t; Add-Content -Path $log -Value $t -Encoding UTF8 }
Set-Content -Path $log -Value ("=== SX FINISH GIT " + (Get-Date -f 'dd.MM HH:mm:ss') + " ===") -Encoding UTF8
$ok=$true

Say "--- 1 ЧТО НЕ ДОЕХАЛО ДО GITHUB ---"
git fetch origin --prune --tags 2>&1 | Out-Null
$local=@(git tag --list)
$remote=@(git ls-remote --tags origin 2>$null | ForEach-Object { (($_ -split '\s+')[1] -replace '^refs/tags/','') } | Where-Object { $_ -notmatch '\^\{\}$' })
$missing=@($local | Where-Object { $remote -notcontains $_ })
Say ("  тегов локально: " + $local.Count + "   на origin: " + $remote.Count)
Say ("  не доехало: " + $missing.Count)
$missing | ForEach-Object { Say ("    " + $_) }
Say "  worktree:"
git worktree list | ForEach-Object { Say ("    " + $_) }
Say ("  ветки локально: " + ((git branch --format="%(refname:short)") -join ', '))
Say ("  размер до: " + ((git count-objects -vH | Select-String 'size-pack') -replace '\s+',' '))

Say ""
Say "--- 2 СНИМАЮ СТАРЫЙ WORKTREE ---"
foreach($line in @(git worktree list --porcelain)){
  if($line -match '^worktree (.+)$'){
    $p=$Matches[1]
    if($p -ne $repo -and $p -match 'Temp'){
      Say ("  снимаю: " + $p)
      if(Test-Path -LiteralPath $p){ git worktree remove --force $p 2>&1 | Select-Object -First 2 | ForEach-Object { Say ("    " + $_) } }
      else { Say "    каталога нет — освобождаю запись" }
    }
  }
}
git worktree prune 2>&1 | Out-Null
Say "  worktree после:"
git worktree list | ForEach-Object { Say ("    " + $_) }

Say ""
Say "--- 3 КРУПНЫЕ ФАЙЛЫ В НЕОТПРАВЛЕННЫХ ТЕГАХ ---"
$paths=@()
foreach($t in $missing){
  $map=@{}
  foreach($l in @(git rev-list --objects $t ^origin/main 2>$null)){
    $p=$l.IndexOf(' ')
    if($p -gt 0){ $map[$l.Substring(0,$p)]=$l.Substring($p+1) }
  }
  Say ("  " + $t + " — своих объектов: " + $map.Count)
  if($map.Count -eq 0){ continue }
  foreach($l in @($map.Keys | git cat-file --batch-check='%(objectname) %(objecttype) %(objectsize)')){
    $p=$l -split ' '
    if($p.Count -ge 3 -and $p[1] -eq 'blob' -and [int64]$p[2] -gt 100MB){
      $fp=$map[$p[0]]
      Say ("    блокирует: " + [math]::Round([int64]$p[2]/1MB,1) + " MB  " + $fp)
      if($fp){ $paths+=$fp }
    }
  }
}
$paths=@($paths | Select-Object -Unique)
Say ("  путей к вычистке: " + $paths.Count)

Say ""
Say "--- 4 БЭКАП И ЧИСТКА ИСТОРИИ ТЕГОВ ---"
if($paths.Count -gt 0 -and $missing.Count -gt 0){
  $stamp=Get-Date -f 'yyyyMMdd_HHmmss'
  $bundle="D:\XR\_git_backup_tags_$stamp.bundle"
  git bundle create $bundle --all 2>&1 | Select-Object -Last 1 | ForEach-Object { Say ("  " + $_) }
  Say ("  бэкап: " + $bundle + "  " + [math]::Round((Get-Item $bundle -EA SilentlyContinue).Length/1MB,1) + " MB")
  if(Test-Path -LiteralPath $bundle){
    $quoted=($paths | ForEach-Object { '"' + $_ + '"' }) -join ' '
    $filter='git rm --cached --ignore-unmatch -- '+$quoted
    $revs=@($missing) + @('^origin/main')
    $fb=& git filter-branch --force --index-filter $filter --tag-name-filter cat -- @revs 2>&1
    $fb | Select-Object -Last 6 | ForEach-Object { Say ("  " + $_) }
    Say ("  filter-branch exit: " + $LASTEXITCODE)
  } else { Say "STOP: бэкап не создан"; $ok=$false }
} else { Say "  чистка не нужна" }

Say ""
Say "--- 5 ОТПРАВЛЯЮ НЕДОСТАЮЩИЕ ТЕГИ ---"
if($ok){
  $local2=@(git tag --list)
  $remote2=@(git ls-remote --tags origin 2>$null | ForEach-Object { (($_ -split '\s+')[1] -replace '^refs/tags/','') } | Where-Object { $_ -notmatch '\^\{\}$' })
  $still=@($local2 | Where-Object { $remote2 -notcontains $_ })
  Say ("  к отправке: " + $still.Count)
  foreach($t in $still){
    $p=git push origin ("refs/tags/"+$t) 2>&1
    $e=$LASTEXITCODE
    Say ("  " + $t + " exit=" + $e)
    if($e -ne 0){ $p | Select-String -Pattern 'error|rejected|MB' | Select-Object -First 3 | ForEach-Object { Say ("    " + $_) } }
  }
}

Say ""
Say "--- 6 УБИРАЮ ПОСЛЕДНЮЮ ЛИШНЮЮ ВЕТКУ ---"
$remote3=@(git ls-remote --tags origin 2>$null | ForEach-Object { (($_ -split '\s+')[1] -replace '^refs/tags/','') })
foreach($b in @(git branch --format="%(refname:short)" | Where-Object { $_ -ne 'main' })){
  $tag='archive/' + ($b -replace '[^A-Za-z0-9._-]','-')
  if($remote3 -contains $tag){
    git branch -D $b 2>&1 | Select-Object -First 1 | ForEach-Object { Say ("  " + $_) }
  } else { Say ("  ПРОПУСК (тег не на origin): " + $b) }
}

Say ""
Say "--- 7 СЖИМАЮ ЛОКАЛЬНОЕ ХРАНИЛИЩЕ ---"
if($ok){
  git reflog expire --expire=now --all 2>&1 | Out-Null
  git gc --prune=now 2>&1 | Select-Object -Last 2 | ForEach-Object { Say ("  " + $_) }
  Say ("  размер после: " + ((git count-objects -vH | Select-String 'size-pack') -replace '\s+',' '))
}

Say ""
Say "--- 8 ИТОГ ---"
Say ("  ветка: " + (git rev-parse --abbrev-ref HEAD) + "   HEAD: " + (git rev-parse --short HEAD))
Say ("  впереди origin/main: " + (git rev-list --count origin/main..HEAD))
Say ("  ветки локально: " + ((git branch --format="%(refname:short)") -join ', '))
Say ("  ветки на origin: " + ((git branch -r --format="%(refname:short)" | Where-Object { $_ -match '^origin/' }) -join ', '))
$rf=@(git ls-remote --tags origin 2>$null | ForEach-Object { (($_ -split '\s+')[1] -replace '^refs/tags/','') } | Where-Object { $_ -notmatch '\^\{\}$' })
$lf=@(git tag --list)
Say ("  тегов локально: " + $lf.Count + "   на origin: " + $rf.Count)
$left=@($lf | Where-Object { $rf -notcontains $_ })
Say ("  не доехало: " + $left.Count)
$left | ForEach-Object { Say ("    " + $_) }
Say ("  версий на origin: " + @($rf | Where-Object { $_ -match '^v0\.' }).Count)
Say ("  архивных на origin: " + @($rf | Where-Object { $_ -match '^archive/' }).Count)
Say ("  версия: " + (Get-Content "$repo\VERSION" -Raw).Trim())
Say ("Лог: " + $log)
Say "=== END ==="
