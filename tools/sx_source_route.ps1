$ErrorActionPreference='Continue'
[Console]::OutputEncoding=[System.Text.Encoding]::UTF8
$repo='D:\XR\StreamXR'; Set-Location $repo
$inst="$env:LOCALAPPDATA\Programs\StreamXR"
$log="$env:USERPROFILE\Desktop\sx_source_route.txt"
function Say($s){ $t=[string]$s; Write-Host $t; Add-Content -Path $log -Value $t -Encoding UTF8 }
function Wr($p,$t){ [System.IO.File]::WriteAllText($p,$t,(New-Object System.Text.UTF8Encoding($false))) }
Set-Content -Path $log -Value ("=== SX SOURCE ROUTE " + (Get-Date -f 'dd.MM HH:mm:ss') + " ===") -Encoding UTF8

Say "--- 1 ЧТО ДЕЛАЕТ open_source СЕЙЧАС ---"
$fc=Join-Path $repo 'frontend\src-tauri\src\figma_course.rs'
$l=Get-Content -LiteralPath $fc -Encoding UTF8
$i=($l | Select-String -Pattern 'fn figma_course_open_source' | Select-Object -First 1).LineNumber
if($i){ for($k=$i-2;$k -le [Math]::Min($i+22,$l.Count-1);$k++){ "{0,4}: {1}" -f ($k+1), $l[$k] | ForEach-Object { Say $_ } } }

Say ""
Say "--- 2 КАК ОТКРЫВАЕТСЯ DESKTOP ---"
$rs=@(Get-ChildItem (Join-Path $repo 'frontend\src-tauri\src') -File -Filter '*.rs' -EA SilentlyContinue)
foreach($x in $rs){
  $m=@(Select-String -LiteralPath $x.FullName -Pattern 'figma://|open_figma|fn client_for_file|fn plugin_alive|open::that|shell\(\)\.open|explorer' -Encoding UTF8 -EA SilentlyContinue)
  foreach($h in $m){ $s=$h.Line.Trim(); if($s.Length -gt 170){$s=$s.Substring(0,170)}; Say ("  " + $x.Name + ":" + $h.LineNumber + "  " + $s) }
}

Say ""
Say "--- 3 ПАРСЕР ССЫЛОК ---"
$mod = @"
// source_link.rs — куда вести ссылку: плагин, Desktop или браузер.
use serde_json::{json, Value};

pub fn classify(url: &str) -> Value {
    let text = url.trim();
    let parsed = match tauri::Url::parse(text) {
        Ok(u) => u,
        Err(_) => return json!({"kind":"invalid","url":text,"reason":"Ссылка не разобрана"}),
    };
    if parsed.scheme() != "https" {
        return json!({"kind":"invalid","url":text,"reason":"Нужен https"});
    }
    let host = parsed.host_str().unwrap_or("").to_ascii_lowercase();
    let segments: Vec<String> = parsed.path_segments()
        .map(|s| s.map(|x| x.to_string()).collect()).unwrap_or_default();
    let node = parsed.query_pairs()
        .find(|(k, _)| k == "node-id")
        .map(|(_, v)| v.replace('-', ":"))
        .unwrap_or_default();
    if host != "figma.com" && host != "www.figma.com" {
        return json!({"kind":"web","url":text,"host":host,"reason":"Не файл Figma"});
    }
    if segments.len() >= 2 && (segments[0] == "design" || segments[0] == "file") {
        return json!({"kind":"file","url":text,"fileKey":segments[1],"nodeId":node});
    }
    if segments.len() >= 3 && segments[0] == "community" && segments[1] == "file" {
        return json!({"kind":"community","url":text,"communityId":segments[2],"nodeId":node});
    }
    json!({"kind":"web","url":text,"host":host,"reason":"Раздел Figma без файла"})
}

pub fn desktop_running() -> bool {
    #[cfg(windows)]
    {
        use std::os::windows::process::CommandExt;
        match std::process::Command::new("tasklist")
            .args(["/FI", "IMAGENAME eq Figma.exe", "/FO", "CSV", "/NH"])
            .creation_flags(0x0800_0000)
            .output()
        {
            Ok(o) => String::from_utf8_lossy(&o.stdout).to_lowercase().contains("figma.exe"),
            Err(_) => false,
        }
    }
    #[cfg(not(windows))]
    { false }
}

#[cfg(test)]
mod link_tests {
    use super::classify;

    #[test]
    fn design_link_goes_to_file_with_node() {
        let r = classify("https://www.figma.com/design/z9bAMml3g1czzOJMVXsZNp/Obuchenie?node-id=15-32&t=abc");
        assert_eq!(r["kind"], "file");
        assert_eq!(r["fileKey"], "z9bAMml3g1czzOJMVXsZNp");
        assert_eq!(r["nodeId"], "15:32");
    }

    #[test]
    fn receipt_fragment_does_not_break_node() {
        let r = classify("https://www.figma.com/design/z9bAMml3g1czzOJMVXsZNp?node-id=14-30#receipt-09a8b161");
        assert_eq!(r["kind"], "file");
        assert_eq!(r["nodeId"], "14:30");
    }

    #[test]
    fn legacy_file_link_is_supported() {
        let r = classify("https://figma.com/file/AbC123xyz/Name");
        assert_eq!(r["kind"], "file");
        assert_eq!(r["fileKey"], "AbC123xyz");
        assert_eq!(r["nodeId"], "");
    }

    #[test]
    fn community_link_is_separate_kind() {
        let r = classify("https://www.figma.com/community/file/1100581138025393004");
        assert_eq!(r["kind"], "community");
        assert_eq!(r["communityId"], "1100581138025393004");
    }

    #[test]
    fn documentation_stays_web() {
        let r = classify("https://help.figma.com/hc/en-us/articles/27378154668951");
        assert_eq!(r["kind"], "web");
    }

    #[test]
    fn lookalike_host_is_not_figma() {
        let r = classify("https://figma.com.example.org/design/AbC123");
        assert_eq!(r["kind"], "web");
    }

    #[test]
    fn plain_http_is_rejected() {
        let r = classify("http://www.figma.com/design/AbC123");
        assert_eq!(r["kind"], "invalid");
    }
}
"@
$sp=Join-Path $repo 'frontend\src-tauri\src\source_link.rs'
Wr $sp $mod
Say "  записан source_link.rs"
$lp=Join-Path $repo 'frontend\src-tauri\src\lib.rs'
$t=[System.IO.File]::ReadAllText($lp)
if($t -match '(?m)^mod source_link;'){ Say "  mod уже объявлен" }
else {
  $m=[regex]::Match($t,'(?m)^mod core_db;')
  if($m.Success){ Wr $lp ($t.Substring(0,$m.Index+$m.Length)+"`nmod source_link;"+$t.Substring($m.Index+$m.Length)); Say "  mod source_link; добавлен" }
  else { Say "STOP: якорь mod" }
}

Say ""
Say "--- 4 ТЕСТЫ ---"
Push-Location frontend\src-tauri
$r=& cargo test --offline --lib 2>&1
$tc=$LASTEXITCODE
Pop-Location
$r | Select-String -Pattern 'link_tests|test result|FAILED|error\[' | Select-Object -First 14 | ForEach-Object { Say ("  " + $_) }
Say ("  exit: " + $tc)

Say ""
Say "--- 5 DESKTOP ОБНАРУЖЕН ---"
$fig=@(Get-Process -Name Figma -EA SilentlyContinue)
Say ("  процессов Figma: " + $fig.Count)
Say ("  порт 8765: " + (Test-NetConnection 127.0.0.1 -Port 8765 -WarningAction SilentlyContinue).TcpTestSucceeded)
Say ("  порт 8766: " + (Test-NetConnection 127.0.0.1 -Port 8766 -WarningAction SilentlyContinue).TcpTestSucceeded)

Say ""
Say "--- 6 РЕАЛЬНЫЕ ССЫЛКИ ИЗ БАЗЫ ---"
$py=@(
'import os,sqlite3,json,re',
'p=os.path.join(os.environ["LOCALAPPDATA"],"Programs","StreamXR","data","profile","stream-core","learning","figma-community","catalog.sqlite3")',
'db=sqlite3.connect("file:"+p.replace("\\","/")+"?mode=ro",uri=True)',
'db.row_factory=sqlite3.Row',
'def kind(u):',
'    m=re.match(r"https://(?:www\.)?figma\.com/(design|file)/([^/?#]+)",u)',
'    if m: return "file:"+m.group(2)',
'    if re.match(r"https://(?:www\.)?figma\.com/community/file/\d+",u): return "community"',
'    return "web"',
'print("--- источники ---")',
'for r in db.execute("select url from sources limit 8"): print(" ",kind(r["url"]),r["url"][:80])',
'print("--- ссылки результатов ---")',
'for r in db.execute("select id,verdict from practice_attempts limit 4"):',
'    try:',
'        v=json.loads(r["verdict"] or "{}")',
'        for u in v.get("evidenceRefs",[])[:1]: print(" ",r["id"],kind(u),u[:100])',
'    except Exception as e: print(" ",r["id"],"parse",e)'
)
$tmp=Join-Path $env:TEMP 'sx_links.py'
[System.IO.File]::WriteAllLines($tmp,$py,(New-Object System.Text.UTF8Encoding($false)))
& python $tmp 2>&1 | ForEach-Object { Say ("  " + $_) }
Say ("Лог: " + $log)
Say "=== END ==="
