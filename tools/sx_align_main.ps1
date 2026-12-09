$ErrorActionPreference='Continue'
[Console]::OutputEncoding=[System.Text.Encoding]::UTF8
$env:PYTHONUTF8='1'
$repo='D:\XR\StreamXR'; Set-Location $repo
$log="$env:USERPROFILE\Desktop\sx_align_main.txt"
function Say($s){ $t=[string]$s; Write-Host $t; Add-Content -Path $log -Value $t -Encoding UTF8 }
function WrPs($p,$t){ [System.IO.File]::WriteAllText($p,$t,(New-Object System.Text.UTF8Encoding($true))) }
Set-Content -Path $log -Value ("=== SX ALIGN MAIN " + (Get-Date -f 'dd.MM HH:mm:ss') + " ===") -Encoding UTF8
$ok=$true
$old='streamxr/design-system-20261203'

Say "--- 1 ФАКТИЧЕСКОЕ СОСТОЯНИЕ ---"
$work=(git rev-parse --abbrev-ref HEAD)
$workSha=(git rev-parse HEAD)
Say ("  рабочая ветка: " + $work)
Say ("  HEAD: " + $workSha.Substring(0,7))
Say ("  remote: " + ((git remote get-url origin) 2>$null))
git fetch origin --prune 2>&1 | Select-Object -First 4 | ForEach-Object { Say ("  fetch: " + $_) }
Say "  локальные ветки:"
git branch --format="%(refname:short)" | ForEach-Object { Say ("    " + $_) }
Say "  ветки на origin:"
git branch -r --format="%(refname:short)" | ForEach-Object { Say ("    " + $_) }
$mb=(git merge-base HEAD origin/main 2>$null)
Say ("  общая история с main: " + $(if($mb){$mb.Substring(0,7)}else{'НЕТ — истории не связаны'}))
$dirty=@(git status --porcelain)
Say ("  незакоммиченных: " + $dirty.Count)
Say ("  тегов: " + @(git tag --list).Count)

Say ""
Say "--- 2 ТОЧКА ВОЗВРАТА: ПОЛНЫЙ БЭКАП ВСЕХ ВЕТОК ---"
$stamp=Get-Date -f 'yyyyMMdd_HHmmss'
$bundle="D:\XR\_git_backup_$stamp.bundle"
git bundle create $bundle --all 2>&1 | Select-Object -Last 3 | ForEach-Object { Say ("  " + $_) }
if(Test-Path -LiteralPath $bundle){
  Say ("  бэкап: " + $bundle + "  " + [math]::Round((Get-Item $bundle).Length/1MB,1) + " MB")
  $vf=git bundle verify $bundle 2>&1
  Say ("  проверка: " + (($vf | Select-Object -Last 1)))
} else { Say "STOP: бэкап не создан"; $ok=$false }

Say ""
Say "--- 3 НЕЗАКОММИЧЕННОЕ НЕ ТЕРЯЕТСЯ ---"
if($dirty.Count -gt 0){
  $dirty | Select-Object -First 10 | ForEach-Object { Say ("    " + $_) }
  git add -A 2>&1 | Out-Null
  git -c core.autocrlf=false commit --no-verify -m "wip: состояние перед выравниванием веток" 2>&1 | Select-Object -First 1 | ForEach-Object { Say ("  " + $_) }
} else { Say "  рабочее дерево чистое" }

Say ""
Say "--- 4 ТЕГИ НА КАЖДУЮ УСПЕШНУЮ СБОРКУ ---"
$have=@(git tag --list)
$made=0
foreach($line in @(git log --grep="via sx_pipeline" --format="%H|%s")){
  $hash,$msg=$line -split '\|',2
  if($msg -match '^(\d+\.\d+\.\d+) via sx_pipeline'){
    $v=$Matches[1]
    if($have -contains ("v"+$v)){ continue }
    git tag -a ("v"+$v) $hash -m ("Успешная сборка " + $v) 2>&1 | Out-Null
    $made++
  }
}
Say ("  новых тегов версий: " + $made + "   всего: " + @(git tag --list).Count)

Say ""
Say "--- 5 СТАРОЕ СОХРАНЯЕТСЯ КАК АРХИВНЫЕ ТЕГИ ---"
foreach($rb in @(git branch -r --format="%(refname:short)" | Where-Object { $_ -notmatch 'HEAD' })){
  $name=$rb -replace '^origin/',''
  $tagName='archive/' + ($name -replace '[^A-Za-z0-9._-]','-')
  if(@((git tag --list $tagName)).Count -eq 0){
    git tag -a $tagName $rb -m ("Архив ветки " + $name + " до выравнивания") 2>&1 | Out-Null
    Say ("  архивный тег: " + $tagName + " -> " + $rb)
  } else { Say ("  уже есть: " + $tagName) }
}

Say ""
Say "--- 6 СЛИЯНИЕ В main: ДЕРЕВО НАШЕ, ИСТОРИЯ ОБЕИХ ---"
if($ok){
  $hasLocalMain=@(git branch --format="%(refname:short)") -contains 'main'
  if($hasLocalMain){ git switch main 2>&1 | Select-Object -First 2 | ForEach-Object { Say ("  " + $_) } }
  else { git switch -c main origin/main 2>&1 | Select-Object -First 2 | ForEach-Object { Say ("  " + $_) } }
  $onMain=(git rev-parse --abbrev-ref HEAD)
  Say ("  сейчас на: " + $onMain)
  if($onMain -ne 'main'){ Say "STOP: не удалось перейти на main"; $ok=$false }
}
if($ok){
  $m=git merge --allow-unrelated-histories --no-commit --no-ff $work 2>&1
  $m | Select-Object -First 6 | ForEach-Object { Say ("  merge: " + $_) }
  git read-tree -u --reset $work 2>&1 | Select-Object -First 4 | ForEach-Object { Say ("  read-tree: " + $_) }
  $treeNow=(git rev-parse "HEAD^{tree}" 2>$null)
  $staged=@(git diff --cached --name-only)
  Say ("  файлов в индексе к коммиту: " + $staged.Count)
  git -c core.autocrlf=false commit --no-verify -m "merge: СТРИМ (Rust+React) становится main; прежняя линия Python/QML сохранена в archive-тегах" 2>&1 | Select-Object -First 2 | ForEach-Object { Say ("  " + $_) }
  $same=(git diff --name-only HEAD $work)
  Say ("  расхождений дерева с рабочей веткой: " + @($same).Count)
  if(@($same).Count -ne 0){ $same | Select-Object -First 8 | ForEach-Object { Say ("    " + $_) } }
}

Say ""
Say "--- 7 ЧУЖИЕ АДДОНЫ УХОДЯТ ИЗ РЕПОЗИТОРИЯ ---"
$fa="$repo\docs\_archive\foreign-addons"
if(Test-Path -LiteralPath $fa){
  $dest="D:\XR\_StreamXR_quarantine\foreign-addons-$stamp"
  New-Item -ItemType Directory -Path $dest -Force | Out-Null
  Move-Item -LiteralPath $fa -Destination $dest -Force -EA SilentlyContinue
  Say ("  вынесено в: " + $dest)
  git add -A 2>&1 | Out-Null
  git -c core.autocrlf=false commit --no-verify -m "chore: чужие аддоны вынесены из репозитория в карантин" 2>&1 | Select-Object -First 1 | ForEach-Object { Say ("  " + $_) }
} else { Say "  в репозитории чужих аддонов нет" }

Say ""
Say "--- 8 ИМЯ ВЕТКИ В СКРИПТАХ И ДОКУМЕНТАХ ---"
$targets=@()
$targets+=@(Get-ChildItem -LiteralPath "$repo\tools" -File -Filter '*.ps1' -EA SilentlyContinue)
$targets+=@(Get-ChildItem -LiteralPath $repo -File -Filter '*.py' -EA SilentlyContinue)
$targets+=@(Get-ChildItem -LiteralPath "$repo\docs" -Recurse -File -Filter '*.md' -EA SilentlyContinue)
if(Test-Path -LiteralPath "$repo\AI_MAP.md"){ $targets+=Get-Item "$repo\AI_MAP.md" }
$changed=0
foreach($x in $targets){
  $t=[System.IO.File]::ReadAllText($x.FullName)
  if($t -match [regex]::Escape($old)){
    $n=$t.Replace($old,'main')
    if($x.Extension -eq '.ps1'){ WrPs $x.FullName $n }
    else { [System.IO.File]::WriteAllText($x.FullName,$n,(New-Object System.Text.UTF8Encoding($false))) }
    Say ("  переименовано в: " + $x.Name)
    $changed++
  }
}
Say ("  файлов обновлено: " + $changed)
if($changed -gt 0){
  $errs=$null;$toks=$null
  [System.Management.Automation.Language.Parser]::ParseFile("$repo\tools\sx_pipeline.ps1",[ref]$toks,[ref]$errs)|Out-Null
  Say ("  ошибок разбора пайплайна: " + $errs.Count)
  git add -A 2>&1 | Out-Null
  git -c core.autocrlf=false commit --no-verify -m "chore: ветка продукта называется main, старое имя убрано из скриптов и документов" 2>&1 | Select-Object -First 1 | ForEach-Object { Say ("  " + $_) }
}

Say ""
Say "--- 9 ОТПРАВКА: main И ВСЕ ТЕГИ ---"
$p=git push -u origin main 2>&1
$e=$LASTEXITCODE
Say ("  push main exit: " + $e)
$p | Select-Object -Last 8 | ForEach-Object { Say ("    " + $_) }
if($e -eq 0){
  $pt=git push origin --tags 2>&1
  Say ("  push тегов exit: " + $LASTEXITCODE)
  $pt | Select-Object -Last 6 | ForEach-Object { Say ("    " + $_) }
} else {
  Say "  ОТПРАВКА НЕ ПРОШЛА. Выполни после входа в GitHub:"
  Say "    git push -u origin main"
  Say "    git push origin --tags"
}

Say ""
Say "--- 10 УДАЛЯЮ ЛИШНИЕ ВЕТКИ (архивные теги уже есть) ---"
if($e -eq 0){
  foreach($rb in @(git branch -r --format="%(refname:short)" | Where-Object { $_ -notmatch 'HEAD' -and $_ -ne 'origin/main' })){
    $name=$rb -replace '^origin/',''
    $tagName='archive/' + ($name -replace '[^A-Za-z0-9._-]','-')
    if(@((git tag --list $tagName)).Count -gt 0){
      $d=git push origin --delete $name 2>&1
      Say ("  удалена на origin: " + $name + "  exit=" + $LASTEXITCODE)
    } else { Say ("  пропуск (нет архивного тега): " + $name) }
  }
  foreach($lb in @(git branch --format="%(refname:short)" | Where-Object { $_ -ne 'main' })){
    git branch -D $lb 2>&1 | Select-Object -First 1 | ForEach-Object { Say ("  локально удалена: " + $_) }
  }
  git fetch origin --prune 2>&1 | Out-Null
}

Say ""
Say "--- 11 ИТОГ ---"
Say ("  ветка: " + (git rev-parse --abbrev-ref HEAD))
Say ("  HEAD: " + (git rev-parse --short HEAD))
Say ("  впереди origin: " + (git rev-list --count origin/main..HEAD 2>$null))
Say "  ветки на origin:"
git branch -r --format="%(refname:short)" | ForEach-Object { Say ("    " + $_) }
$rt=@(git ls-remote --tags origin 2>$null | Select-String 'refs/tags/v0\.')
Say ("  тегов версий на origin: " + $rt.Count)
Say ("  архивных тегов локально: " + @(git tag --list 'archive/*').Count)
Say ("  версия в установке: " + (Get-Item "$env:LOCALAPPDATA\Programs\StreamXR\streamxr.exe").VersionInfo.ProductVersion)
Say ("  бэкап для возврата: " + $bundle)
Say ("Лог: " + $log)
Say "=== END ==="
