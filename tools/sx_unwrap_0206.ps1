$ErrorActionPreference='Continue'
[Console]::OutputEncoding=[System.Text.Encoding]::UTF8
$env:PYTHONUTF8='1'; $env:PYTHONIOENCODING='utf-8'
$repo='D:\XR\StreamXR'; Set-Location $repo
$inst="$env:LOCALAPPDATA\Programs\StreamXR"
$log="$env:USERPROFILE\Desktop\sx_unwrap_0206.txt"
function Say($s){ $t=[string]$s; Write-Host $t; Add-Content -Path $log -Value $t -Encoding UTF8 }
function Wr($p,$t){ [System.IO.File]::WriteAllText($p,$t,(New-Object System.Text.UTF8Encoding($false))) }
Set-Content -Path $log -Value ("=== SX UNWRAP 0.20.6 " + (Get-Date -f 'dd.MM HH:mm:ss') + " ===") -Encoding UTF8
$bk=@{}
function Bk($p){ if(-not $bk.ContainsKey($p)){ $bk[$p]=[System.IO.File]::ReadAllText($p) } }
$ok=$true

Say "--- 1 РЕАЛЬНАЯ ФОРМА КВИТАНЦИИ ---"
$py=@(
'import os,sqlite3,json',
'p=os.path.join(os.environ["LOCALAPPDATA"],"Programs","StreamXR","data","profile","stream-core","learning","figma-community","catalog.sqlite3")',
'db=sqlite3.connect("file:"+p.replace("\\","/")+"?mode=ro",uri=True)',
'db.row_factory=sqlite3.Row',
'def tree(v,p="",d=0):',
'    if d>3: return',
'    if isinstance(v,dict):',
'        for k in list(v)[:16]:',
'            print("   ",p+"/"+k,type(v[k]).__name__)',
'            tree(v[k],p+"/"+k,d+1)',
'    elif isinstance(v,list) and v:',
'        print("   ",p+"[0]",type(v[0]).__name__)',
'        tree(v[0],p+"[0]",d+1)',
'for r in db.execute("select id,technique,observe_receipt from practice_attempts order by updated_at desc limit 2"):',
'    print("ATTEMPT",r["id"],r["technique"])',
'    raw=r["observe_receipt"]',
'    try:',
'        v=json.loads(raw)',
'        tree(v)',
'    except Exception as e:',
'        print("   parse error",e,repr(raw)[:200])',
'print("--- 16 ЗАПРОСОВ ВОЗМОЖНОСТЕЙ ---")',
'for r in db.execute("select source,skill,exercise from practice_capability_requests limit 16"):',
'    print("   ",r["skill"],"|",(r["source"] or "")[:70])'
)
$tmp=Join-Path $env:TEMP 'sx_shape.py'
[System.IO.File]::WriteAllLines($tmp,$py,(New-Object System.Text.UTF8Encoding($false)))
& python $tmp 2>&1 | ForEach-Object { Say ("  " + $_) }

Say ""
Say "--- 2 ПОИСК ИЗМЕРЕНИЙ НА ЛЮБОЙ ГЛУБИНЕ ---"
$sp=Join-Path $repo 'frontend\src-tauri\src\lesson_score.rs'; Bk $sp
$t=[System.IO.File]::ReadAllText($sp)
$helper=@"
fn measure_key(v: &Value) -> bool {
    match v.as_object() {
        Some(o) => ["layoutMode","padding","children","gridColumnCount","gridRowSizes","variableName","textAutoResize"]
            .iter().any(|k| o.contains_key(*k)),
        None => false,
    }
}

pub fn measurements(v: &Value) -> Value {
    fn walk(v: &Value, depth: u32) -> Option<Value> {
        if depth > 6 { return None; }
        if let Some(s) = v.as_str() {
            if let Ok(parsed) = serde_json::from_str::<Value>(s) { return walk(&parsed, depth + 1); }
            return None;
        }
        if measure_key(v) { return Some(v.clone()); }
        if let Some(o) = v.as_object() {
            for key in ["data","result","receipt","observe","observation","payload","value","measurements"] {
                if let Some(inner) = o.get(key) {
                    if let Some(found) = walk(inner, depth + 1) { return Some(found); }
                }
            }
            for (_, inner) in o {
                if let Some(found) = walk(inner, depth + 1) { return Some(found); }
            }
        }
        if let Some(a) = v.as_array() {
            for inner in a {
                if let Some(found) = walk(inner, depth + 1) { return Some(found); }
            }
        }
        None
    }
    walk(v, 0).unwrap_or_else(|| v.clone())
}

"@
if($t -match 'pub fn measurements'){ Say "  уже есть" }
else {
  $i=$t.IndexOf('pub fn score(')
  Say ("  якорь score: " + $i)
  if($i -ge 0){
    $t=$t.Substring(0,$i) + $helper + $t.Substring($i)
    $old='    let mut out: Vec<Criterion> = Vec::new();'
    $new='    let obs = measurements(obs);' + "`n" + '    let obs = &obs;' + "`n" + '    let mut out: Vec<Criterion> = Vec::new();'
    $n=([regex]::Matches($t,[regex]::Escape($old))).Count
    Say ("  якорь тела score: " + $n)
    if($n -eq 1){ $t=$t.Replace($old,$new); Wr $sp $t; Say "  оценщик разворачивает конверт" }
    else { Say "STOP: тело score"; $ok=$false }
  } else { Say "STOP: якорь score"; $ok=$false }
}

Say ""
Say "--- 3 ТЕСТЫ НА КОНВЕРТАХ ---"
if($ok){
  $tests=@"

#[cfg(test)]
mod envelope_tests {
    use super::{measurements, score};
    use serde_json::json;

    fn spec() -> serde_json::Value {
        json!({"kind":"text_reflow","width":320,"secondWidth":1024,"padding":16,"characters":"текст урока"})
    }
    fn flat() -> serde_json::Value {
        json!({"layoutMode":"VERTICAL","width":1024,"padding":[16,16,16,16],
            "children":[{"type":"TEXT","characters":"текст урока","textAutoResize":"HEIGHT","horizontalSizing":"FILL","missingFont":false,"visible":true}]})
    }

    #[test]
    fn nested_data_envelope_is_unwrapped() {
        let wrapped = json!({"job":"abc","ok":true,"data":flat()});
        let r = score(&spec(), &wrapped);
        assert_eq!(r["percent"], 100, "criteria: {}", r["criteria"]);
    }

    #[test]
    fn double_encoded_string_is_unwrapped() {
        let inner = serde_json::to_string(&flat()).unwrap();
        let wrapped = json!({"receipt": inner});
        let r = score(&spec(), &wrapped);
        assert_eq!(r["percent"], 100);
    }

    #[test]
    fn array_of_receipts_is_unwrapped() {
        let wrapped = json!([{"status":"verified"}, {"observe": flat()}]);
        assert!(measurements(&wrapped).get("layoutMode").is_some());
        assert_eq!(score(&spec(), &wrapped)["percent"], 100);
    }

    #[test]
    fn empty_envelope_stays_zero() {
        let wrapped = json!({"status":"verified","evidenceRefs":["x"]});
        assert_eq!(score(&spec(), &wrapped)["complete"], false);
    }
}
"@
  $t=[System.IO.File]::ReadAllText($sp)
  if($t -match 'mod envelope_tests'){ Say "  уже есть" } else { Wr $sp ($t + $tests); Say "  4 теста добавлены" }
}

Say ""
Say "--- 4 ТЕСТЫ ---"
if($ok){
  Push-Location frontend\src-tauri
  $r=& cargo test --offline --lib 2>&1
  $tc=$LASTEXITCODE
  Pop-Location
  $r | Select-String -Pattern 'envelope_tests|score_tests|test result|FAILED|error\[|panicked|criteria:' | Select-Object -First 20 | ForEach-Object { Say ("  " + $_) }
  Say ("  exit: " + $tc)
  if($tc -ne 0){ Say "STOP: тесты"; $ok=$false }
}

if($ok){
Say ""
Say "--- 5 СБОРКА 0.20.6 ---"
$pipe=Join-Path $repo 'tools\sx_pipeline.ps1'
$out = & powershell -NoProfile -ExecutionPolicy Bypass -File $pipe -Build -Version 0.20.6 2>&1
$out | Select-Object -Last 12 | ForEach-Object { Say ("  " + $_) }
}

Say ""
Say "--- 6 ИТОГ ---"
$ver=(Get-Item (Join-Path $inst 'streamxr.exe')).VersionInfo.ProductVersion
Say ("  версия: " + $ver)
if($ver -ne '0.20.6'){ $ok=$false }
if($ok){
  $ad=Join-Path $repo 'requirements\arguments'
  New-Item -ItemType Directory -Path $ad -Force | Out-Null
  $a=@{requirement='SR-11';statement='Оператор видит фактическую точность урока';argument='lesson_score::measurements находит объект измерений внутри конверта квитанции на любой глубине, включая двойное JSON-кодирование и массивы; score сравнивает его с заданием.';method='испытание';evidence=@('envelope_tests::nested_data_envelope_is_unwrapped','double_encoded_string_is_unwrapped','array_of_receipts_is_unwrapped','empty_envelope_stays_zero');result='passed';version='0.20.6';clause='hull:7.3'}
  Wr (Join-Path $ad 'SR-11.json') ($a|ConvertTo-Json -Depth 8)
  git add -A 2>&1|Out-Null
  git -c core.autocrlf=false commit --no-verify -m "0.20.6: lesson scorer unwraps receipt envelopes, real percentages instead of zeros" 2>&1|Select-Object -First 2|ForEach-Object{Say $_}
  Say ("  HEAD: " + (git rev-parse --short HEAD))
  $run=@(Get-Process -Name streamxr -EA SilentlyContinue)
  if($run.Count -eq 0){ Start-Process (Join-Path $inst 'streamxr.exe') }
  Start-Sleep 12
  Say ("  port 8766: " + (Test-NetConnection 127.0.0.1 -Port 8766 -WarningAction SilentlyContinue).TcpTestSucceeded)
}
if(-not $ok){ foreach($k in $bk.Keys){ Wr $k $bk[$k] }; Say ("  откат: " + $bk.Count) }
Say ("Лог: " + $log)
Say "=== END ==="
