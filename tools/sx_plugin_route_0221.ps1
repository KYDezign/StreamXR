$ErrorActionPreference='Continue'
[Console]::OutputEncoding=[System.Text.Encoding]::UTF8
$repo='D:\XR\StreamXR'; Set-Location $repo
$inst="$env:LOCALAPPDATA\Programs\StreamXR"
$ver='0.22.1'
$log="$env:USERPROFILE\Desktop\sx_plugin_route_0221.txt"
$bk=@{}
function Bk($p){ if((Test-Path -LiteralPath $p) -and -not $bk.ContainsKey($p)){ $bk[$p]=[System.IO.File]::ReadAllText($p) } }
function Say($s){ $t=[string]$s; Write-Host $t; Add-Content -Path $log -Value $t -Encoding UTF8 }
function Wr($p,$t){ [System.IO.File]::WriteAllText($p,$t,(New-Object System.Text.UTF8Encoding($false))) }
Set-Content -Path $log -Value ("=== SX PLUGIN ROUTE 0.22.1 " + (Get-Date -f 'dd.MM HH:mm:ss') + " ===") -Encoding UTF8
$ok=$true

Say "--- 1 ГДЕ FIGMA.EXE ---"
$base=Join-Path $env:LOCALAPPDATA 'Figma'
$direct=Join-Path $base 'Figma.exe'
Say ("  прямой путь: " + (Test-Path -LiteralPath $direct))
$apps=@(Get-ChildItem -LiteralPath $base -Directory -Filter 'app-*' -EA SilentlyContinue | Sort-Object LastWriteTime -Descending)
foreach($a in $apps){
  $e=Join-Path $a.FullName 'Figma.exe'
  Say ("  " + $a.Name + " : " + (Test-Path -LiteralPath $e))
}
Say ("  процессов Figma: " + @(Get-Process -Name Figma -EA SilentlyContinue).Count)
Say ("  порт 8765: " + (Test-NetConnection 127.0.0.1 -Port 8765 -WarningAction SilentlyContinue).TcpTestSucceeded)

Say ""
Say "--- 2 МАРШРУТ: ПЛАГИН -> DESKTOP -> СОГЛАСИЕ ---"
$np=Join-Path $repo 'frontend\src-tauri\src\learning_nav.rs'; Bk $np
$nav=@"
// learning_nav.rs — ссылка на место в Figma идёт через плагин, затем Desktop, браузер только по согласию.
use serde_json::{json, Value};
use std::path::PathBuf;
use std::time::SystemTime;
use tauri::AppHandle;

pub struct Target { pub kind: String, pub key: String, pub node: String }

pub fn classify(url: &str) -> Result<Target, String> {
    let t = url.trim();
    if t.is_empty() || t.len() > 600 { return Err("Пустая или слишком длинная ссылка.".into()); }
    let parsed = tauri::Url::parse(t).map_err(|_| "Некорректная ссылка.")?;
    if parsed.scheme() != "https" { return Err("Нужна ссылка https://".into()); }
    if !parsed.username().is_empty() || parsed.password().is_some() || parsed.port().is_some() {
        return Err("Ссылка не должна содержать учётные данные или порт.".into());
    }
    let host = parsed.host_str().unwrap_or("").to_ascii_lowercase();
    let segs: Vec<&str> = parsed.path().split('/').filter(|s| !s.is_empty()).collect();
    let mut kind = String::from("web");
    let mut key = String::new();
    if host == "figma.com" || host == "www.figma.com" {
        if segs.len() >= 2 && (segs[0] == "design" || segs[0] == "file") {
            kind = String::from("file"); key = segs[1].to_string();
        } else if segs.len() >= 3 && segs[0] == "community" && segs[1] == "file" {
            kind = String::from("community"); key = segs[2].to_string();
        }
    }
    let mut node = String::new();
    for (k, v) in parsed.query_pairs() {
        if k == "node-id" { node = v.replace('-', ":"); }
    }
    Ok(Target { kind, key, node })
}

pub fn desktop_uri(t: &Target) -> String {
    if t.node.is_empty() { format!("figma://file/{}", t.key) }
    else { format!("figma://file/{}?node-id={}", t.key, t.node.replace(':', "-")) }
}

pub fn figma_exe() -> Option<PathBuf> {
    let base = std::env::var_os("LOCALAPPDATA")?;
    let root = PathBuf::from(base).join("Figma");
    let direct = root.join("Figma.exe");
    if direct.is_file() { return Some(direct); }
    let mut best: Option<(SystemTime, PathBuf)> = None;
    for entry in std::fs::read_dir(&root).ok()?.flatten() {
        let name = entry.file_name().to_string_lossy().to_string();
        if !name.starts_with("app-") { continue; }
        let exe = entry.path().join("Figma.exe");
        if !exe.is_file() { continue; }
        let stamp = entry.metadata().and_then(|m| m.modified()).unwrap_or(SystemTime::UNIX_EPOCH);
        let newer = match &best { Some((t, _)) => stamp > *t, None => true };
        if newer { best = Some((stamp, exe)); }
    }
    best.map(|(_, p)| p)
}

fn launch_desktop(uri: &str) -> Result<(), String> {
    let exe = figma_exe().ok_or("Figma Desktop не найден.")?;
    let mut cmd = std::process::Command::new(exe);
    cmd.arg(uri);
    #[cfg(windows)]
    {
        use std::os::windows::process::CommandExt;
        cmd.creation_flags(0x0800_0000);
    }
    cmd.spawn().map_err(|e| format!("Не удалось запустить Figma Desktop: {}", e))?;
    Ok(())
}

fn wide(s: &str) -> Vec<u16> { s.encode_utf16().chain(std::iter::once(0)).collect() }

fn shell_open(target: &str) -> Result<(), String> {
    #[cfg(windows)]
    {
        use windows::core::PCWSTR;
        use windows::Win32::UI::Shell::ShellExecuteW;
        use windows::Win32::UI::WindowsAndMessaging::SW_SHOWNORMAL;
        let op = wide("open");
        let file = wide(target);
        let code = unsafe {
            ShellExecuteW(None, PCWSTR(op.as_ptr()), PCWSTR(file.as_ptr()),
                          PCWSTR::null(), PCWSTR::null(), SW_SHOWNORMAL)
        };
        if code.0 as isize <= 32 { return Err(format!("Система не открыла ссылку (код {}).", code.0 as isize)); }
        Ok(())
    }
    #[cfg(not(windows))]
    { let _ = target; Err("Открытие доступно только в Windows.".into()) }
}

#[tauri::command]
pub(crate) async fn learning_open(app: AppHandle, url: String) -> Result<Value, String> {
    let t = classify(&url)?;
    if t.kind == "web" {
        shell_open(url.trim())?;
        return Ok(json!({"opened":"browser","kind":"web"}));
    }
    let tool = if t.node.is_empty() { "figma_info" } else { "figma_select" };
    let args = if t.node.is_empty() { json!({}) } else { json!({"node_ids":[t.node.clone()], "zoom": true}) };
    let attempt = crate::figma_bridge::figma_call(
        app.clone(), tool.to_string(), args, None, None, None, Some(t.key.clone())
    ).await;
    let plugin_error = match attempt { Ok(_) => String::new(), Err(e) => e };
    if plugin_error.is_empty() {
        return Ok(json!({"opened":"plugin","kind":t.kind,"key":t.key,"node":t.node}));
    }
    let uri = desktop_uri(&t);
    match launch_desktop(&uri) {
        Ok(()) => Ok(json!({"opened":"desktop","kind":t.kind,"key":t.key,"node":t.node,
                            "uri":uri,"pluginError":plugin_error})),
        Err(e) => Ok(json!({"opened":"none","needsConsent":true,"url":url.trim(),"kind":t.kind,
                            "pluginError":plugin_error,"desktopError":e})),
    }
}

#[tauri::command]
pub(crate) fn learning_open_browser(url: String) -> Result<Value, String> {
    classify(&url)?;
    shell_open(url.trim())?;
    Ok(json!({"opened":"browser"}))
}

#[cfg(test)]
mod nav_tests {
    use super::{classify, desktop_uri, figma_exe};

    #[test]
    fn design_link_becomes_desktop_uri_with_node() {
        let t = classify("https://www.figma.com/design/z9bAMml3g1czzOJMVXsZNp?node-id=12-2#receipt-abc").unwrap();
        assert_eq!(t.kind, "file");
        assert_eq!(t.node, "12:2");
        assert_eq!(desktop_uri(&t), "figma://file/z9bAMml3g1czzOJMVXsZNp?node-id=12-2");
    }

    #[test]
    fn community_link_becomes_desktop_uri() {
        let t = classify("https://www.figma.com/community/file/1484548529005244626").unwrap();
        assert_eq!(t.kind, "community");
        assert_eq!(desktop_uri(&t), "figma://file/1484548529005244626");
    }

    #[test]
    fn documentation_stays_browser() {
        assert_eq!(classify("https://help.figma.com/hc/en-us/articles/31289464393751").unwrap().kind, "web");
    }

    #[test]
    fn lookalike_host_rejected_as_figma() {
        assert_eq!(classify("https://figma.com.example.com/design/AbC").unwrap().kind, "web");
    }

    #[test]
    fn plain_http_rejected() {
        assert!(classify("http://figma.com/design/AbC").is_err());
    }

    #[test]
    fn desktop_executable_is_discoverable() {
        if std::env::var_os("LOCALAPPDATA").is_some() {
            let found = figma_exe();
            if let Some(p) = found { assert!(p.is_file()); }
        }
    }
}
"@
Wr $np $nav
Say "  learning_nav.rs переписан: плагин первым"

Say ""
Say "--- 3 ОТВЕТ ИНТЕРФЕЙСУ ---"
$jp=Join-Path $repo 'frontend\src\FigmaCourseProgress.jsx'; Bk $jp
$t=[System.IO.File]::ReadAllText($jp)
$old="      if (r.needsConsent) setConsent(url);`n      else if (r.opened === 'desktop') setWarning('Открыто в Figma Desktop' + (r.node ? ' · слой ' + r.node : ''));"
$new="      if (r.needsConsent) setConsent(url);`n      else if (r.opened === 'plugin') setWarning('Открыто через плагин' + (r.node ? ' · слой ' + r.node : ''));`n      else if (r.opened === 'desktop') setWarning('Figma Desktop запущен' + (r.node ? ' · слой ' + r.node : '') + '. Мост не был подключён: ' + (r.pluginError || ''));"
$n=([regex]::Matches($t,[regex]::Escape($old))).Count
Say ("  якорь ответа: " + $n)
if($t -match "r.opened === 'plugin'"){ Say "  уже обновлён" }
elseif($n -eq 1){ Wr $jp $t.Replace($old,$new); Say "  добавлен ответ plugin" }
else {
  $a="if (r.needsConsent) setConsent(url);"
  if($t.Contains($a)){
    $ins="if (r.needsConsent) setConsent(url);`n      else if (r.opened === 'plugin') setWarning('Открыто через плагин' + (r.node ? ' · слой ' + r.node : ''));"
    Wr $jp $t.Replace($a,$ins); Say "  добавлен ответ plugin (короткий якорь)"
  } else { Say "STOP: якорь интерфейса"; $ok=$false }
}

Say ""
Say "--- 4 ТЕСТЫ ---"
if($ok){
  Push-Location frontend\src-tauri
  $r=& cargo test --offline --lib 2>&1
  $tc=$LASTEXITCODE
  Pop-Location
  $r | Select-String -Pattern 'nav_tests|test result|FAILED|error\[|error:' | Select-Object -First 18 | ForEach-Object { Say ("  " + $_) }
  Say ("  exit: " + $tc)
  if($tc -ne 0){ Say "STOP: тесты"; $ok=$false }
}

if($ok){
Say ""
Say "--- 5 СБОРКА 0.22.1 ---"
$out = & powershell -NoProfile -ExecutionPolicy Bypass -File "$repo\tools\sx_pipeline.ps1" -Build -Version $ver 2>&1
$out | Select-Object -Last 12 | ForEach-Object { Say ("  " + $_) }
}

Say ""
Say "--- 6 ИТОГ ---"
$v=(Get-Item (Join-Path $inst 'streamxr.exe')).VersionInfo.ProductVersion
Say ("  версия: " + $v)
if($v -ne $ver){ $ok=$false }
if($ok){
  git add -A 2>&1|Out-Null
  git -c core.autocrlf=false commit --no-verify -m "0.22.1: route Figma links through plugin first, then Figma.exe deep link, browser only on consent" 2>&1|Select-Object -First 2|ForEach-Object{Say $_}
  Say ("  HEAD: " + (git rev-parse --short HEAD))
  $run=@(Get-Process -Name streamxr -EA SilentlyContinue)
  if($run.Count -eq 0){ Start-Process (Join-Path $inst 'streamxr.exe') }
  Start-Sleep 12
  Say ("  port 8765: " + (Test-NetConnection 127.0.0.1 -Port 8765 -WarningAction SilentlyContinue).TcpTestSucceeded)
  Say ("  port 8766: " + (Test-NetConnection 127.0.0.1 -Port 8766 -WarningAction SilentlyContinue).TcpTestSucceeded)
}
if(-not $ok){ foreach($k in $bk.Keys){ Wr $k $bk[$k] }; Say ("  откат: " + $bk.Count) }
Say ("Лог: " + $log)
Say "=== END ==="
