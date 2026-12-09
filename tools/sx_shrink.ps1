$ErrorActionPreference='Continue'
[Console]::OutputEncoding=[System.Text.Encoding]::UTF8
$env:PYTHONUTF8='1'; $env:FILTER_BRANCH_SQUELCH_WARNING='1'
$repo='D:\XR\StreamXR'; Set-Location $repo
$inst="$env:LOCALAPPDATA\Programs\StreamXR"
$src="$repo\frontend\src-tauri\src"
$ver='0.41.0'
$log="$env:USERPROFILE\Desktop\sx_shrink.txt"
$bk=@{}
function Bk($p){ if((Test-Path -LiteralPath $p) -and -not $bk.ContainsKey($p)){ $bk[$p]=[System.IO.File]::ReadAllText($p) } }
function Say($s){ $t=[string]$s; Write-Host $t; Add-Content -Path $log -Value $t -Encoding UTF8 }
function Wr($p,$t){ [System.IO.File]::WriteAllText($p,$t,(New-Object System.Text.UTF8Encoding($false))) }
function WrPs($p,$t){ [System.IO.File]::WriteAllText($p,$t,(New-Object System.Text.UTF8Encoding($true))) }
Set-Content -Path $log -Value ("=== SX SHRINK 0.41.0 " + (Get-Date -f 'dd.MM HH:mm:ss') + " ===") -Encoding UTF8
$ok=$true
$lp="$src\lib.rs"; $cs="$src\core_store.rs"; $pp="$repo\tools\sx_pipeline.ps1"
Bk $lp; Bk $cs; Bk $pp

Say "--- 1 ЕСТЬ ЛИ ИМПУЛЬС В ТОМ, ЧТО УДАЛЯЕМ ---"
$tracked=@(git ls-files)
$imp=@($tracked | Where-Object { $_ -match '(?i)impuls' })
Say ("  файлов Impuls под git: " + $imp.Count)
$imp | Select-Object -First 10 | ForEach-Object { Say ("    " + $_) }
foreach($d in 'D:\XR\StreamXR_Projects','D:\XR'){
  $p=@(Get-ChildItem -LiteralPath $d -Directory -Filter '*Impuls*' -EA SilentlyContinue)
  foreach($x in $p){ Say ("  проект Impuls на диске: " + $x.FullName) }
}
Say "  --- что весит больше 20 МБ во всей истории ---"
$map=@{}
foreach($l in @(git rev-list --objects --all)){
  $p=$l.IndexOf(' ')
  if($p -gt 0){ $map[$l.Substring(0,$p)]=$l.Substring($p+1) }
}
$big=@()
foreach($l in @($map.Keys | git cat-file --batch-check='%(objectname) %(objecttype) %(objectsize)')){
  $p=$l -split ' '
  if($p.Count -ge 3 -and $p[1] -eq 'blob' -and [int64]$p[2] -gt 20MB){
    $big+=[pscustomobject]@{mb=[math]::Round([int64]$p[2]/1MB,1);path=$map[$p[0]]}
  }
}
$big | Sort-Object mb -Descending | ForEach-Object { Say ("    " + $_.mb + " MB  " + $_.path) }
$impHeavy=@($big | Where-Object { $_.path -match '(?i)impuls' })
Say ("  тяжёлых файлов Impuls: " + $impHeavy.Count)
if($impHeavy.Count -gt 0){ Say "STOP: Impuls в тяжёлых — не удаляю"; $ok=$false }

Say ""
Say "--- 2 ЧТО МОЖНО УДАЛИТЬ БЕЗ ПОТЕРИ НУЖНОГО ---"
$cands=@('releases','.quarantine','work')
$remove=@()
foreach($c in $cands){
  $inTree=@($tracked | Where-Object { $_ -like "$c/*" })
  $weight=($big | Where-Object { $_.path -like "$c/*" } | Measure-Object mb -Sum).Sum
  Say ("  " + $c + ": в текущем дереве " + $inTree.Count + " файлов, в истории " + [math]::Round($weight,1) + " МБ")
  if($inTree.Count -eq 0 -and $weight -gt 0){ $remove+=$c; Say ("    -> удаляю из истории") }
  elseif($inTree.Count -gt 0){ Say ("    -> ЕСТЬ в дереве, пропускаю") }
}
$seed=@($tracked | Where-Object { $_ -match 'knowledge_seed\.json' })
Say ("  knowledge_seed.json в дереве (нужен сборке): " + $seed.Count + " — не трогаю")
Say ("  к удалению: " + ($remove -join ', '))
Say ("  коммитов всего: " + (git rev-list --all --count))

Say ""
Say "--- 3 ПУТИ: ЧИНЮ И core_store.rs ---"
$t=[System.IO.File]::ReadAllText($lp)
$helpers=@"
/// Корень данных приложения: рядом с исполняемым файлом, а не на диске разработчика.
pub fn app_root() -> std::path::PathBuf {
    if let Ok(v) = std::env::var("STREAMXR_HOME") {
        if !v.trim().is_empty() { return std::path::PathBuf::from(v); }
    }
    if let Ok(exe) = std::env::current_exe() {
        if let Some(dir) = exe.parent() { return dir.to_path_buf(); }
    }
    std::path::PathBuf::from(".")
}

/// Корень репозитория: переменная, затем запись установки, затем данные приложения.
pub fn repo_root() -> std::path::PathBuf {
    if let Ok(v) = std::env::var("STREAMXR_REPO") {
        if !v.trim().is_empty() { return std::path::PathBuf::from(v); }
    }
    let note = app_root().join("data").join("repo-root.txt");
    if let Ok(v) = std::fs::read_to_string(&note) {
        let p = v.trim().to_string();
        if !p.is_empty() && std::path::Path::new(&p).is_dir() { return std::path::PathBuf::from(p); }
    }
    app_root()
}

/// Каталог релизов рядом с приложением.
pub fn release_dir_str() -> &'static str {
    static DIR: std::sync::OnceLock<String> = std::sync::OnceLock::new();
    DIR.get_or_init(|| app_root().join("release").to_string_lossy().to_string()).as_str()
}

"@
if($t -match 'pub fn app_root'){ Say "  помощники уже есть" }
else {
  $i=$t.IndexOf('const RELEASE_DIR')
  if($i -lt 0){ Say "STOP: якорь RELEASE_DIR"; $ok=$false }
  else { Wr $lp ($t.Substring(0,$i)+$helpers+$t.Substring($i)); Say "  помощники добавлены" }
}
if($ok){
  $t=[System.IO.File]::ReadAllText($lp)
  $t=$t.Replace('let path = std::path::Path::new(r"D:\XR\StreamXR\logs\agent_log.jsonl");','let path = &app_root().join("logs").join("agent_log.jsonl");')
  $t=$t.Replace('let root = std::path::Path::new(r"D:\XR\StreamXR");','let root_buf = repo_root(); let root = root_buf.as_path();')
  $t=$t.Replace('.current_dir(r"D:\XR\StreamXR")','.current_dir(repo_root())')
  $decl=[regex]::Match($t,'(?m)^const RELEASE_DIR[^\r\n]*\r?\n')
  if($decl.Success){ $t=$t.Replace($decl.Value,'') }
  $t=[regex]::Replace($t,'\bRELEASE_DIR\b','release_dir_str()')
  Wr $lp $t
  Say ("  в lib.rs харкода: " + ([regex]::Matches($t,'D:\\+XR')).Count)
  $u=[System.IO.File]::ReadAllText($cs)
  $n=([regex]::Matches($u,'RELEASE_DIR')).Count
  Say ("  ссылок в core_store.rs: " + $n)
  if($n -gt 0){
    $u=[regex]::Replace($u,'crate::RELEASE_DIR','crate::release_dir_str()')
    $u=[regex]::Replace($u,'(?<!crate::)\bRELEASE_DIR\b','crate::release_dir_str()')
    Wr $cs $u
    Say ("  осталось ссылок: " + ([regex]::Matches($u,'\bRELEASE_DIR\b')).Count)
  }
  foreach($x in @(Get-ChildItem -LiteralPath $src -Recurse -File -Filter '*.rs')){
    $tt=[System.IO.File]::ReadAllText($x.FullName)
    if($tt -match '\bRELEASE_DIR\b' -and $x.Name -ne 'lib.rs'){
      Say ("  ВНИМАНИЕ ссылка осталась в: " + $x.Name)
      $tt=[regex]::Replace($tt,'crate::RELEASE_DIR','crate::release_dir_str()')
      Wr $x.FullName $tt
    }
  }
}

Say ""
Say "--- 4 УСТАНОВКА ЗАПОМИНАЕТ КОРЕНЬ ---"
$raw=[System.IO.File]::ReadAllText($pp)
if($raw -notmatch 'repo-root\.txt'){
  $m=[regex]::Match($raw,'(?m)^\s*Say \("  installed:.*$')
  if($m.Success){
    $e=if($raw.Contains("`r`n")){"`r`n"}else{"`n"}
    $ins='  $rr=Join-Path $inst "data"; New-Item -ItemType Directory -Path $rr -Force | Out-Null; [System.IO.File]::WriteAllText((Join-Path $rr "repo-root.txt"),$repo,(New-Object System.Text.UTF8Encoding($false)))'
    WrPs $pp $raw.Replace($m.Value,$m.Value+$e+$ins)
    $errs=$null;$toks=$null
    [System.Management.Automation.Language.Parser]::ParseFile($pp,[ref]$toks,[ref]$errs)|Out-Null
    Say ("  ошибок разбора: " + $errs.Count)
    if($errs.Count -gt 0){ WrPs $pp $raw; Say "  откат пайплайна" } else { Say "  запись добавлена" }
  }
} else { Say "  уже пишет" }
New-Item -ItemType Directory -Path "$inst\data" -Force | Out-Null
Wr "$inst\data\repo-root.txt" $repo

Say ""
Say "--- 5 КОМПИЛЯЦИЯ И ТЕСТЫ ---"
if($ok){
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
    if($tc -ne 0){ $r | Select-Object -Last 18 | ForEach-Object { Say ("  " + $_) } }
    if($tc -eq 0){ $r | Select-String 'test result' | ForEach-Object { Say ("  " + $_) } }
    Say ("  тесты exit: " + $tc)
    if($tc -ne 0){ $ok=$false }
  } else { $ok=$false }
}

if($ok){
Say ""
Say "--- 6 СБОРКА $ver ---"
$o = & powershell -NoProfile -ExecutionPolicy Bypass -File $pp -Build -Version $ver 2>&1
$o | Select-String -Pattern 'core:|controller:|build:|installed:|знания редакторов' | ForEach-Object { Say ("  " + $_) }
$v=(Get-Item (Join-Path $inst 'streamxr.exe')).VersionInfo.ProductVersion
if($v -ne $ver){ $ok=$false; $o | Select-Object -Last 15 | ForEach-Object { Say ("  " + [string]$_) } }
}

Say ""
Say "--- 7 БЭКАП И ЧИСТКА ИСТОРИИ ---"
if($ok -and $remove.Count -gt 0){
  $stamp=Get-Date -f 'yyyyMMdd_HHmmss'
  $bundle="D:\XR\_git_backup_shrink_$stamp.bundle"
  git bundle create $bundle --all 2>&1 | Select-Object -Last 1 | ForEach-Object { Say ("  " + $_) }
  Say ("  бэкап: " + $bundle + "  " + [math]::Round((Get-Item $bundle -EA SilentlyContinue).Length/1MB,1) + " МБ")
  if(Test-Path -LiteralPath $bundle){
    Say ("  размер до: " + ((git count-objects -vH | Select-String 'size-pack') -replace '\s+',' '))
    $rm=($remove | ForEach-Object { '"' + $_ + '"' }) -join ' '
    $filter='git rm -r --cached --ignore-unmatch -- '+$rm
    Say ("  фильтр: " + $filter)
    $fb=git filter-branch --force --index-filter $filter --tag-name-filter cat -- --all 2>&1
    $fb | Select-Object -Last 5 | ForEach-Object { Say ("  " + $_) }
    Say ("  filter-branch exit: " + $LASTEXITCODE)
    foreach($r in @(git for-each-ref --format="%(refname)" refs/original/)){ git update-ref -d $r 2>&1 | Out-Null }
    git reflog expire --expire=now --expire-unreachable=now --all 2>&1 | Out-Null
    git gc --prune=now 2>&1 | Select-Object -Last 1 | ForEach-Object { Say ("  " + $_) }
    Say ("  размер после: " + ((git count-objects -vH | Select-String 'size-pack') -replace '\s+',' '))
    Say ("  knowledge_seed на месте: " + (Test-Path -LiteralPath "$src\knowledge_seed.json"))
    Say ("  ядро на месте: " + (Test-Path -LiteralPath "$src\editor_bridge.rs"))
  } else { Say "STOP: бэкап не создан"; $ok=$false }
}

Say ""
Say "--- 8 ОТПРАВКА С ПЕРЕЗАПИСЬЮ ---"
if($ok){
  $p=git push --force-with-lease origin main 2>&1
  $e=$LASTEXITCODE
  Say ("  push main exit: " + $e)
  $p | Select-Object -Last 6 | ForEach-Object { Say ("    " + $_) }
  if($e -eq 0){
    $pt=git push --force origin --tags 2>&1
    Say ("  push тегов exit: " + $LASTEXITCODE)
    $pt | Select-Object -Last 4 | ForEach-Object { Say ("    " + $_) }
  }
}

Say ""
Say "--- 9 ИТОГ ---"
Say ("  версия: " + (Get-Item (Join-Path $inst 'streamxr.exe')).VersionInfo.ProductVersion)
Say ("  ветка: " + (git rev-parse --abbrev-ref HEAD) + "  впереди: " + (git rev-list --count origin/main..HEAD 2>$null))
Say ("  размер: " + ((git count-objects -vH | Select-String 'size-pack') -replace '\s+',' '))
$hard=0
foreach($x in @(Get-ChildItem -LiteralPath $src -Recurse -File -Filter '*.rs')){
  foreach($mm in [regex]::Matches([System.IO.File]::ReadAllText($x.FullName),'(?m)^.*D:\\+XR.*$')){ if($mm.Value -notmatch 'assert|test'){ $hard++ } }
}
Say ("  харкода в рабочем коде: " + $hard)
Say ("  LICENSE: " + (Test-Path -LiteralPath "$repo\LICENSE"))
Say ("  скриптов в tools: " + @(Get-ChildItem -LiteralPath "$repo\tools" -File -Filter '*.ps1').Count)
Say ("  тегов версий: " + @(git tag --list 'v0.*').Count)
if(-not $ok){ foreach($k in $bk.Keys){ Wr $k $bk[$k] }; Say ("  откат: " + $bk.Count) }
Say ("Лог: " + $log)
Say "=== END ==="
