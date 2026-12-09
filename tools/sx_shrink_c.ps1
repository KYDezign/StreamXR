$ErrorActionPreference='Continue'
[Console]::OutputEncoding=[System.Text.Encoding]::UTF8
$env:PYTHONUTF8='1'; $env:FILTER_BRANCH_SQUELCH_WARNING='1'
$repo='D:\XR\StreamXR'; Set-Location $repo
$inst="$env:LOCALAPPDATA\Programs\StreamXR"
$src="$repo\frontend\src-tauri\src"
$ver='0.41.0'
$log="$env:USERPROFILE\Desktop\sx_shrink_c.txt"
$bk=@{}
function Bk($p){ if((Test-Path -LiteralPath $p) -and -not $bk.ContainsKey($p)){ $bk[$p]=[System.IO.File]::ReadAllText($p) } }
function Say($s){ $t=[string]$s; Write-Host $t; Add-Content -Path $log -Value $t -Encoding UTF8 }
function Wr($p,$t){ [System.IO.File]::WriteAllText($p,$t,(New-Object System.Text.UTF8Encoding($false))) }
function WrPs($p,$t){ [System.IO.File]::WriteAllText($p,$t,(New-Object System.Text.UTF8Encoding($true))) }
function CloseBrace($t,$open){ $d=0;$j=$open; while($j -lt $t.Length){ if($t[$j] -eq '{'){$d++}; if($t[$j] -eq '}'){$d--; if($d -eq 0){return $j}}; $j++ }; return -1 }
Set-Content -Path $log -Value ("=== SX SHRINK C 0.41.0 " + (Get-Date -f 'dd.MM HH:mm:ss') + " ===") -Encoding UTF8
$ok=$true
$lp="$src\lib.rs"; $cs="$src\core_store.rs"; $pp="$repo\tools\sx_pipeline.ps1"
Bk $lp; Bk $cs; Bk $pp

Say "--- 1 ПОРТИРУЕМЫЕ ПУТИ ---"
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
if($t -match 'pub fn app_root'){ Say "  уже есть" }
else {
  $i=$t.IndexOf('const RELEASE_DIR')
  if($i -lt 0){ Say "STOP: якорь RELEASE_DIR"; $ok=$false } else { Wr $lp ($t.Substring(0,$i)+$helpers+$t.Substring($i)); Say "  добавлены" }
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
  Say ("  харкода в lib.rs: " + ([regex]::Matches($t,'D:\\+XR')).Count)
  $u=[System.IO.File]::ReadAllText($cs)
  $u=[regex]::Replace($u,'crate::RELEASE_DIR','crate::release_dir_str()')
  $u=[regex]::Replace($u,'(?<!crate::)\bRELEASE_DIR\b','crate::release_dir_str()')
  Wr $cs $u
  Say ("  ссылок RELEASE_DIR в core_store: " + ([regex]::Matches($u,'\bRELEASE_DIR\b')).Count)
}

Say ""
Say "--- 2 УЗНАВАНИЕ ПО КОРНЮ, ПЕРЕМЕННАЯ normalized ---"
if($ok){
  $t=[System.IO.File]::ReadAllText($cs)
  $bad=[regex]::Match($t,'(?m)^[ \t]*let main_root = crate::repo_root\(\);\r?\n[ \t]*if std::path::Path::new\(path\)[^\r\n]*\r?\n')
  if($bad.Success){ $t=$t.Replace($bad.Value,''); Wr $cs $t; Say "  прошлая ошибочная вставка убрана" }
  if($t -match 'let root_norm = crate::repo_root'){ Say "  узнавание уже есть" }
  else {
    $m=[regex]::Match($t,'(?m)^([ \t]*)let normalized = [^\r\n]*\r?\n')
    Say ("  якорь normalized: " + $m.Success)
    if($m.Success){
      $ind=$m.Groups[1].Value
      $e=if($t.Contains("`r`n")){"`r`n"}else{"`n"}
      $ins=$ind+'let root_norm = crate::repo_root().to_string_lossy().replace(''\\'', "/").trim_end_matches(''/'').to_lowercase();'+$e+$ind+'if normalized == root_norm { return "streamxr".into(); }'+$e
      Wr $cs ($t.Substring(0,$m.Index+$m.Length)+$ins+$t.Substring($m.Index+$m.Length))
      Say "  узнавание по нормализованному корню добавлено"
    } else { Say "STOP: якорь normalized"; $ok=$false }
  }
  $chk=[System.IO.File]::ReadAllText($cs)
  Say ("  ссылкок на несуществующий path: " + ([regex]::Matches($chk,'Path::new\(path\)')).Count)
  $i=$chk.IndexOf('fn project_key(')
  $b=$chk.IndexOf('{',$i); $en=CloseBrace $chk $b
  foreach($l in ($chk.Substring($i,$en-$i+1) -split "`n")){ Say ("  " + $l.TrimEnd()) }
}

Say ""
Say "--- 3 ТЕСТ ПОРТИРУЕМЫЙ ---"
if($ok){
  $t=[System.IO.File]::ReadAllText($cs)
  $i=$t.IndexOf('fn project_identity_preserves_main_and_distinguishes_independent_roots()')
  Say ("  тест найден: " + ($i -ge 0))
  if($i -ge 0){
    $b=$t.IndexOf('{',$i); $en=CloseBrace $t $b
    if($en -gt $b){
      $new=@"
fn project_identity_preserves_main_and_distinguishes_independent_roots() {
        assert_eq!(project_key("project:streamxr"), "streamxr");
        let main = crate::repo_root();
        let main_str = main.to_string_lossy().to_string();
        assert_eq!(project_key(main_str.as_str()), "streamxr", "главный проект сохраняет постоянный ключ");
        let other = main.join("independent-root");
        let k2 = project_key(other.to_string_lossy().as_ref());
        assert_ne!(k2, "streamxr", "независимый корень получает свой ключ");
        assert_eq!(k2.len(), 64, "ключ независимого корня — хеш пути");
        assert_eq!(k2, project_key(other.to_string_lossy().to_lowercase().as_str()), "регистр не меняет ключ");
    }
"@
      $eol=if($t.Contains("`r`n")){"`r`n"}else{"`n"}
      Wr $cs ($t.Substring(0,$i)+((($new -replace "`r`n","`n") -replace "`n",$eol).TrimEnd())+$t.Substring($en+1))
      Say "  тест переписан"
    } else { Say "STOP: границы теста"; $ok=$false }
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
  if($bc -ne 0){ $b | Select-Object -Last 18 | ForEach-Object { Say ("  " + $_) } }
  else { $b | Select-String 'warning: ' | Select-Object -First 3 | ForEach-Object { Say ("  " + $_) } }
  Say ("  cargo build exit: " + $bc)
  if($bc -eq 0){
    Push-Location frontend\src-tauri
    $r=& cargo test --offline --lib 2>&1
    $tc=$LASTEXITCODE
    Pop-Location
    if($tc -ne 0){ $r | Select-Object -Last 18 | ForEach-Object { Say ("  " + $_) } }
    if($tc -eq 0){ $r | Select-String 'project_identity|test result' | ForEach-Object { Say ("  " + $_) } }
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
if($v -ne $ver){ $ok=$false; $o | Select-Object -Last 14 | ForEach-Object { Say ("  " + [string]$_) } }
}

Say ""
Say "--- 7 ИМПУЛЬС ЦЕЛ, ЧИСТКА 620 МБ ---"
if($ok){
  $imp=@(git ls-files | Where-Object { $_ -match '(?i)impuls' })
  Say ("  файлов Impuls: " + $imp.Count)
  $imp | ForEach-Object { Say ("    " + $_) }
  $tracked=@(git ls-files)
  $remove=@()
  foreach($d in 'releases','.quarantine','work'){
    if(@($tracked | Where-Object { $_ -like "$d/*" }).Count -eq 0){ $remove+=$d } else { Say ("  ПРОПУСК (в дереве): " + $d) }
  }
  Say ("  к удалению: " + ($remove -join ', '))
  Say ("  размер до: " + ((git count-objects -vH | Select-String 'size-pack') -replace '\s+',' '))
  if($remove.Count -gt 0){
    $stamp=Get-Date -f 'yyyyMMdd_HHmmss'
    $bundle="D:\XR\_git_backup_shrink_$stamp.bundle"
    git bundle create $bundle --all 2>&1 | Select-Object -Last 1 | ForEach-Object { Say ("  " + $_) }
    Say ("  бэкап: " + $bundle + "  " + [math]::Round((Get-Item $bundle -EA SilentlyContinue).Length/1MB,1) + " МБ")
    if(Test-Path -LiteralPath $bundle){
      $rm=($remove | ForEach-Object { '"' + $_ + '"' }) -join ' '
      $fb=git filter-branch --force --index-filter ('git rm -r --cached --ignore-unmatch -- '+$rm) --tag-name-filter cat -- --all 2>&1
      $fb | Select-Object -Last 3 | ForEach-Object { Say ("  " + $_) }
      Say ("  filter-branch exit: " + $LASTEXITCODE)
      foreach($r in @(git for-each-ref --format="%(refname)" refs/original/)){ git update-ref -d $r 2>&1 | Out-Null }
      git reflog expire --expire=now --expire-unreachable=now --all 2>&1 | Out-Null
      git gc --prune=now 2>&1 | Select-Object -Last 1 | ForEach-Object { Say ("  " + $_) }
      Say ("  размер после: " + ((git count-objects -vH | Select-String 'size-pack') -replace '\s+',' '))
    } else { Say "STOP: бэкап"; $ok=$false }
  }
}

Say ""
Say "--- 8 ОТПРАВКА ---"
if($ok){
  $p=git push --force-with-lease origin main 2>&1
  $e=$LASTEXITCODE
  Say ("  push main exit: " + $e)
  $p | Select-Object -Last 5 | ForEach-Object { Say ("    " + $_) }
  if($e -eq 0){
    $pt=git push --force origin --tags 2>&1
    Say ("  push тегов exit: " + $LASTEXITCODE)
    $pt | Select-Object -Last 3 | ForEach-Object { Say ("    " + $_) }
  }
}

Say ""
Say "--- 9 ГОТОВНОСТЬ РЕПОЗИТОРИЯ ---"
Say ("  версия: " + (Get-Item (Join-Path $inst 'streamxr.exe')).VersionInfo.ProductVersion)
Say ("  ветка: " + (git rev-parse --abbrev-ref HEAD) + "  впереди: " + (git rev-list --count origin/main..HEAD 2>$null))
Say ("  размер: " + ((git count-objects -vH | Select-String 'size-pack') -replace '\s+',' '))
$hard=0
foreach($x in @(Get-ChildItem -LiteralPath $src -Recurse -File -Filter '*.rs')){
  foreach($mm in [regex]::Matches([System.IO.File]::ReadAllText($x.FullName),'(?m)^.*D:\\+XR.*$')){ if($mm.Value -notmatch 'assert|test'){ $hard++ } }
}
Say ("  харкода в рабочем коде: " + $hard)
Say ("  Impuls под git: " + @(git ls-files | Where-Object { $_ -match '(?i)impuls' }).Count)
Say ("  knowledge_seed в дереве: " + @(git ls-files | Where-Object { $_ -match 'knowledge_seed' }).Count)
Say ("  LICENSE: " + (Test-Path -LiteralPath "$repo\LICENSE"))
Say ("  CI: " + (Test-Path -LiteralPath "$repo\.github\workflows\ci.yml"))
Say ("  VERIFIED: " + (Test-Path -LiteralPath "$repo\docs\VERIFIED.md"))
Say ("  RESTORE: " + (Test-Path -LiteralPath "$repo\docs\RESTORE.md"))
Say ("  скриптов в tools: " + @(Get-ChildItem -LiteralPath "$repo\tools" -File -Filter '*.ps1').Count)
Say ("  тегов версий: " + @(git tag --list 'v0.*').Count)
$big=@()
$map=@{}
foreach($l in @(git rev-list --objects --all)){ $p=$l.IndexOf(' '); if($p -gt 0){ $map[$l.Substring(0,$p)]=$l.Substring($p+1) } }
foreach($l in @($map.Keys | git cat-file --batch-check='%(objectname) %(objecttype) %(objectsize)')){
  $p=$l -split ' '
  if($p.Count -ge 3 -and $p[0] -ne '' -and $p[1] -eq 'blob' -and [int64]$p[2] -gt 40MB){ $big+=([math]::Round([int64]$p[2]/1MB,1).ToString()+' MB  '+$map[$p[0]]) }
}
Say ("  блобов больше 40 МБ: " + $big.Count)
$big | ForEach-Object { Say ("    " + $_) }
if(-not $ok){ foreach($k in $bk.Keys){ Wr $k $bk[$k] }; Say ("  откат: " + $bk.Count) }
Say ("Лог: " + $log)
Say "=== END ==="
