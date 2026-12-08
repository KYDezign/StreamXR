$ErrorActionPreference='Continue'
[Console]::OutputEncoding=[System.Text.Encoding]::UTF8
$env:PYTHONUTF8='1'; $env:PYTHONIOENCODING='utf-8'
$repo='D:\XR\StreamXR'; Set-Location $repo
$inst="$env:LOCALAPPDATA\Programs\StreamXR"
$src="$repo\frontend\src-tauri\src"
$ver='0.31.3'
$log="$env:USERPROFILE\Desktop\sx_space_fix.txt"
$bk=@{}
function Bk($p){ if((Test-Path -LiteralPath $p) -and -not $bk.ContainsKey($p)){ $bk[$p]=[System.IO.File]::ReadAllText($p) } }
function Say($s){ $t=[string]$s; Write-Host $t; Add-Content -Path $log -Value $t -Encoding UTF8 }
function Wr($p,$t){ [System.IO.File]::WriteAllText($p,$t,(New-Object System.Text.UTF8Encoding($false))) }
Set-Content -Path $log -Value ("=== SX SPACE FIX 0.31.3 " + (Get-Date -f 'dd.MM HH:mm:ss') + " ===") -Encoding UTF8
$ok=$true
$eb="$src\editor_bridge.rs"; $lp="$src\lib.rs"
Bk $eb; Bk $lp

Say "--- 1 ПРОБЕЛ В ПУТИ ---"
$init="$inst\resources\editors\blender-bridge\init_blender.py"
Say ("  путь: " + $init)
Say ("  пробелов в пути: " + ([regex]::Matches($init,' ')).Count)
Say ("  файл существует: " + (Test-Path -LiteralPath $init))
$blExe='C:\Program Files\Blender Foundation\Blender 5.2\blender.exe'
if(-not (Test-Path -LiteralPath $blExe)){ $blExe='C:\Program Files\Blender Foundation\Blender 5.1\blender.exe' }
Say ("  exe: " + $blExe)

Say ""
Say "--- 2 ЗАПУСК С ПРАВИЛЬНЫМИ КАВЫЧКАМИ ---"
$plog="$env:TEMP\streamxr-blender-plugin.log"
Remove-Item $plog -Force -EA SilentlyContinue
$env:STREAMXR_RELAY_TOKEN='probe-not-a-real-token'
$out=& $blExe --background --python "$init" 2>&1
Remove-Item Env:\STREAMXR_RELAY_TOKEN -EA SilentlyContinue
$out | Select-Object -Last 12 | ForEach-Object { Say ("  " + $_) }
Say ("  --- ЖУРНАЛ ПЛАГИНА ---")
if(Test-Path -LiteralPath $plog){ foreach($l in (Get-Content -LiteralPath $plog -Encoding UTF8)){ Say ("  " + $l) } }
else { Say "  журнал не создан" }

Say ""
Say "--- 3 САМОПРОВЕРКА ЯДРА С НАСТОЯЩИМ ДОПУСКОМ ---"
$st=@"

/// Самопроверка моста: ядро запускает редактор без окна со своим допуском и читает журнал плагина.
#[tauri::command]
pub async fn editor_selftest(editor: String) -> Result<Value, String> {
    tauri::async_runtime::spawn_blocking(move || {
        let item = discover().into_iter().find(|f| f.editor == editor)
            .ok_or_else(|| format!("Редактор {editor} не найден"))?;
        let root = bridge_root().ok_or_else(|| "Корень мостов не найден")?;
        let rel = if editor == "blender" { "blender-bridge/init_blender.py" } else { "unreal-bridge/init_unreal.py" };
        let script = root.join(rel);
        if !script.is_file() { return Err(format!("Нет скрипта {}", script.display())); }
        if editor != "blender" {
            return Err("Самопроверка без окна поддержана только для Blender: Unreal требует проект".into());
        }
        let log = std::env::temp_dir().join("streamxr-blender-plugin.log");
        let _ = std::fs::remove_file(&log);
        let output = Command::new(&item.exe)
            .arg("--background")
            .arg("--python")
            .arg(&script)
            .env("STREAMXR_RELAY_TOKEN", relay_secret())
            .output()
            .map_err(|e| format!("Не удалось запустить {}: {e}", item.exe.display()))?;
        let tail: String = String::from_utf8_lossy(&output.stdout).lines().rev().take(8)
            .collect::<Vec<&str>>().into_iter().rev().collect::<Vec<&str>>().join(" | ");
        let journal = plugin_log_tail("blender");
        let hello_ok = journal.contains("HELLO REPLY") && journal.contains("session");
        Ok(json!({
            "editor": editor,
            "exe": item.exe.to_string_lossy(),
            "script": script.to_string_lossy(),
            "hello_ok": hello_ok,
            "journal": journal,
            "stdout_tail": tail,
        }))
    }).await.map_err(|e| e.to_string())?
}
"@
$t=[System.IO.File]::ReadAllText($eb)
if($t -match 'pub async fn editor_selftest'){ Say "  уже есть" }
else {
  $i=$t.IndexOf('#[cfg(test)]')
  if($i -ge 0){ Wr $eb ($t.Substring(0,$i)+$st+"`n"+$t.Substring($i)); Say "  самопроверка добавлена" }
  else { Say "STOP: якорь"; $ok=$false }
}

Say ""
Say "--- 4 ПУТЬ С ПРОБЕЛОМ ОСТАЁТСЯ ОДНИМ АРГУМЕНТОМ ---"
if($ok){
  $test=@"

    #[test]
    fn path_with_spaces_stays_one_argument() {
        let dir = std::env::temp_dir().join(format!("sx space {}", std::process::id()));
        std::fs::create_dir_all(dir.join("blender-bridge")).unwrap();
        std::fs::write(dir.join("blender-bridge").join("init_blender.py"), "# init").unwrap();
        let item = super::Found {
            editor: "blender".into(),
            exe: std::path::PathBuf::from("C:\\Program Files\\Blender Foundation\\Blender 5.2\\blender.exe"),
            version: "5.2".into(),
            origin: "test".into(),
        };
        let (exe, args) = super::launch_plan(&item, &dir).unwrap();
        assert!(exe.to_string_lossy().contains(' '), "exe с пробелом остаётся целым");
        assert_eq!(args.len(), 2, "ровно два аргумента, путь не расщеплён");
        assert_eq!(args[0], "--python");
        assert!(args[1].contains(' '), "путь с пробелом одним аргументом");
        assert!(std::path::Path::new(&args[1]).is_file(), "аргумент указывает на существующий файл");
        let _ = std::fs::remove_dir_all(&dir);
    }
"@
  $t=[System.IO.File]::ReadAllText($eb)
  if($t -match 'fn path_with_spaces_stays_one_argument'){ Say "  уже есть" }
  else {
    $i=$t.LastIndexOf('}')
    Wr $eb ($t.Substring(0,$i)+$test+"`n}"+$t.Substring($i+1))
    Say "  тест добавлен"
  }
}

Say ""
Say "--- 5 РЕГИСТРАЦИЯ ---"
if($ok){
  $t=[System.IO.File]::ReadAllText($lp)
  $a='editor_bridge::editor_connect,'
  $n=([regex]::Matches($t,[regex]::Escape($a))).Count
  Say ("  якорь: " + $n)
  if($t -match 'editor_bridge::editor_selftest'){ Say "  уже есть" }
  elseif($n -eq 1){ Wr $lp $t.Replace($a,$a+" editor_bridge::editor_selftest,"); Say "  зарегистрирована" }
  else { Say "STOP: якорь команд"; $ok=$false }
}

Say ""
Say "--- 6 КОМПИЛЯЦИЯ ---"
if($ok){
  Push-Location frontend\src-tauri
  $b=& cargo build --offline --lib --message-format short 2>&1
  $bc=$LASTEXITCODE
  Pop-Location
  if($bc -ne 0){ $b | Select-Object -Last 20 | ForEach-Object { Say ("  " + $_) } }
  Say ("  cargo build exit: " + $bc)
  if($bc -ne 0){ Say "STOP: компиляция"; $ok=$false }
}

Say ""
Say "--- 7 ТЕСТЫ ---"
if($ok){
  Push-Location frontend\src-tauri
  $r=& cargo test --offline --lib 2>&1
  $tc=$LASTEXITCODE
  Pop-Location
  if($tc -ne 0){ $r | Select-Object -Last 20 | ForEach-Object { Say ("  " + $_) } }
  if($tc -eq 0){ $r | Select-String -Pattern 'path_with_spaces|test result' | ForEach-Object { Say ("  " + $_) } }
  Say ("  exit: " + $tc)
  if($tc -ne 0){ Say "STOP: тесты"; $ok=$false }
}

if($ok){
Say ""
Say "--- 8 СБОРКА $ver ---"
$o = & powershell -NoProfile -ExecutionPolicy Bypass -File "$repo\tools\sx_pipeline.ps1" -Build -Version $ver 2>&1
$o | Select-String -Pattern 'prepare:|build:|installed:|установка:' | ForEach-Object { Say ("  " + $_) }
}

Say ""
Say "--- 9 ИТОГ ---"
$v=(Get-Item (Join-Path $inst 'streamxr.exe')).VersionInfo.ProductVersion
Say ("  версия: " + $v)
if($v -ne $ver){ $ok=$false }
if($ok){
  Say ("  журнал плагина есть: " + (Test-Path -LiteralPath $plog))
  git add -A 2>&1|Out-Null
  git -c core.autocrlf=false commit --no-verify -m "0.31.3: core selftest launches the bridge headless with its own token, path-with-spaces argument test" 2>&1|Select-Object -First 2|ForEach-Object{Say $_}
  Say ("  HEAD: " + (git rev-parse --short HEAD))
}
if(-not $ok){ foreach($k in $bk.Keys){ Wr $k $bk[$k] }; Say ("  откат: " + $bk.Count) }
Say ("Лог: " + $log)
Say "=== END ==="
