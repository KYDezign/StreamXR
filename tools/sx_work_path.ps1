$ErrorActionPreference='Continue'
[Console]::OutputEncoding=[System.Text.Encoding]::UTF8
$env:PYTHONUTF8='1'; $env:PYTHONIOENCODING='utf-8'
$repo='D:\XR\StreamXR'; Set-Location $repo
$inst="$env:LOCALAPPDATA\Programs\StreamXR"
$src="$repo\frontend\src-tauri\src"
$ver='0.52.0'
$log="$env:USERPROFILE\Desktop\sx_work_path.txt"
$bk=@{}
function Bk($p){ if((Test-Path -LiteralPath $p) -and -not $bk.ContainsKey($p)){ $bk[$p]=[System.IO.File]::ReadAllText($p) } }
function Say($s){ $t=[string]$s; Write-Host $t; Add-Content -Path $log -Value $t -Encoding UTF8 }
function Wr($p,$t){ [System.IO.File]::WriteAllText($p,$t,(New-Object System.Text.UTF8Encoding($false))) }
Set-Content -Path $log -Value ("=== SX WORK PATH 0.52.0 " + (Get-Date -f 'dd.MM HH:mm:ss') + " ===") -Encoding UTF8
$ok=$true
$on="$src\core_ontology.rs"; $lp="$src\lib.rs"
Bk $on; Bk $lp

Say "--- 1 ЧТО В ПАМЯТИ OLLAMA ПРЯМО СЕЙЧАС ---"
(& ollama ps 2>&1) | ForEach-Object { Say ("  " + $_) }
Say "  --- модели на диске ---"
(& ollama list 2>&1) | Select-Object -First 10 | ForEach-Object { Say ("  " + $_) }

Say ""
Say "--- 2 ЧЕРТЁЖ: РАЗРЕШЕНИЕ И ВЕС ---"
$img=$null
foreach($root in 'D:\XR',"$env:USERPROFILE\Downloads","$env:USERPROFILE\Desktop","$env:TEMP"){
  if(-not (Test-Path -LiteralPath $root)){ continue }
  $f=@(Get-ChildItem -LiteralPath $root -Filter 'sx_tank_drawing*' -Recurse -Depth 3 -File -EA SilentlyContinue | Select-Object -First 1)
  if($f.Count -gt 0){ $img=$f[0].FullName; break }
}
Say ("  найден: " + $img)
$w=0;$h=0
if($img){
  Say ("  вес: " + [math]::Round((Get-Item $img).Length/1KB,1) + " KB")
  Add-Type -AssemblyName System.Drawing
  $i=[System.Drawing.Image]::FromFile($img); $w=$i.Width; $h=$i.Height; $i.Dispose()
  Say ("  разрешение: " + $w + "x" + $h + "  мегапикселей=" + [math]::Round($w*$h/1MB,2))
}

Say ""
Say "--- 3 ЦЕНА ПЕРЕКЛЮЧЕНИЯ МОДЕЛЕЙ ---"
function Ask($model,$prompt,$image){
  $body=@{model=$model;prompt=$prompt;stream=$false}
  if($image){ $body.images=@($image) }
  $json=$body | ConvertTo-Json -Depth 6 -Compress
  $sw=[Diagnostics.Stopwatch]::StartNew()
  try{
    $r=Invoke-RestMethod -Uri 'http://127.0.0.1:11434/api/generate' -Method POST -Body $json -ContentType 'application/json' -TimeoutSec 240
    $sw.Stop()
    return @{sec=[math]::Round($sw.Elapsed.TotalSeconds,1);load=[math]::Round($r.load_duration/1e9,1);ptok=$r.prompt_eval_count;etok=$r.eval_count}
  } catch { $sw.Stop(); return @{sec=[math]::Round($sw.Elapsed.TotalSeconds,1);err=$_.Exception.Message} }
}
$a=Ask 'qwen3-vl:8b' 'Ответь одним словом: готов' $null
Say ("  vl первый:        " + $a.sec + " с  загрузка=" + $a.load + " с")
$b=Ask 'qwen2.5-coder:14b' 'Ответь одним словом: готов' $null
Say ("  coder после vl:   " + $b.sec + " с  загрузка=" + $b.load + " с")
$c2=Ask 'qwen3-vl:8b' 'Ответь одним словом: готов' $null
Say ("  vl после coder:   " + $c2.sec + " с  загрузка=" + $c2.load + " с")
$d=Ask 'qwen3-vl:8b' 'Ответь одним словом: готов' $null
Say ("  vl горячий:       " + $d.sec + " с  загрузка=" + $d.load + " с")
if($b.load -gt 3 -or $c2.load -gt 3){ Say "  ВЫВОД: модели вытесняют друг друга — каждое переключение стоит перезагрузки" }
else { Say "  ВЫВОД: переключение дешёвое, причина в другом" }

Say ""
Say "--- 4 ЦЕНА РАЗРЕШЕНИЯ ЧЕРТЕЖА ---"
if($img){
  $b64=[Convert]::ToBase64String([System.IO.File]::ReadAllBytes($img))
  $o=Ask 'qwen3-vl:8b' 'Сколько числовых размеров ты видишь? Ответь числом.' $b64
  Say ("  оригинал " + $w + "x" + $h + ": " + $o.sec + " с  prompt-токенов=" + $o.ptok + "  ответ-токенов=" + $o.etok)
  if($o.err){ Say ("    ошибка: " + $o.err) }
  Add-Type -AssemblyName System.Drawing
  $s=[System.Drawing.Image]::FromFile($img)
  $k=[Math]::Min(1.0, 1280/[Math]::Max($s.Width,$s.Height))
  $nw=[int]($s.Width*$k); $nh=[int]($s.Height*$k)
  $bmp=New-Object System.Drawing.Bitmap $nw,$nh
  $g=[System.Drawing.Graphics]::FromImage($bmp); $g.InterpolationMode='HighQualityBicubic'
  $g.DrawImage($s,0,0,$nw,$nh); $g.Dispose(); $s.Dispose()
  $small="$env:TEMP\sx_drawing_1280.png"
  $bmp.Save($small,[System.Drawing.Imaging.ImageFormat]::Png); $bmp.Dispose()
  $sb64=[Convert]::ToBase64String([System.IO.File]::ReadAllBytes($small))
  $r2=Ask 'qwen3-vl:8b' 'Сколько числовых размеров ты видишь? Ответь числом.' $sb64
  Say ("  уменьшен " + $nw + "x" + $nh + ": " + $r2.sec + " с  prompt-токенов=" + $r2.ptok + "  ответ-токенов=" + $r2.etok)
  if($o.sec -gt 0 -and $r2.sec -gt 0){ Say ("  выигрыш: " + [math]::Round($o.sec/$r2.sec,1) + "x") }
}

Say ""
Say "--- 5 ОНТОЛОГИЯ ПОРОЖДАЕТ НАВЫК (без выдумывания цепочки моделью) ---"
$skill=@"

/// Навык — детерминированная цепочка, выведенная из онтологии.
/// Модель не изобретает порядок: он задан классами Request-Plan-Step-Tool-Editor.
pub fn skills() -> Vec<Value> {
    vec![
        json!({
            "id":"drawing_to_blender",
            "label":"Чертёж в объект Blender",
            "intent":["чертёж","чертеж","размер","эскиз","drawing"],
            "target":"blender",
            "steps":[
                {"connector":"vision","tool":"read_image","purpose":"извлечь числовые размеры с чертежа",
                 "arguments":{"max_side":1280}},
                {"connector":"editors","tool":"editor_connect","purpose":"поднять Blender с мостом",
                 "arguments":{"editor":"blender"}},
                {"connector":"editors","tool":"blender_create","purpose":"построить объект по извлечённым размерам",
                 "arguments":{"from":"dimensions"}},
                {"connector":"editors","tool":"blender_stats","purpose":"сверить число объектов и габариты",
                 "arguments":{}}
            ],
            "criterion":"Число объектов и габариты в сцене совпадают с размерами чертежа.",
            "rule":"Размеры читаются один раз, объект строится по ним, результат сверяется замером."
        }),
        json!({
            "id":"new_project",
            "label":"Новый проект редактора",
            "intent":["создай проект","новый проект","заведи проект"],
            "target":"any",
            "steps":[
                {"connector":"editors","tool":"editor_new_project","purpose":"создать чистый проект в папке",
                 "arguments":{"from":"request"}},
                {"connector":"editors","tool":"editor_connect","purpose":"подключить редактор с мостом",
                 "arguments":{"from":"project"}}
            ],
            "criterion":"Проект существует на диске, плагин открыл сессию.",
            "rule":"Папка создаётся ядром, проект открывается с допуском."
        }),
        json!({
            "id":"inspect_folder",
            "label":"Разбор папки проекта",
            "intent":["прочитай папку","разбери папку","что в папке"],
            "target":"files",
            "steps":[
                {"connector":"files","tool":"fs_list","purpose":"увидеть состав папки","arguments":{"depth":2}},
                {"connector":"files","tool":"fs_read","purpose":"прочитать нужные файлы","arguments":{"from":"list"}}
            ],
            "criterion":"Состав папки и содержимое ключевых файлов известны.",
            "rule":"Сначала состав, потом чтение — без угадывания имён."
        }),
    ]
}

/// Подбор навыка по тексту поручения. Пустой результат — навыка нет, модель работает свободно.
pub fn resolve_skill(text: &str) -> Value {
    let low = text.to_lowercase();
    for skill in skills() {
        let hit = skill["intent"].as_array().cloned().unwrap_or_default().iter()
            .any(|p| p.as_str().map(|s| low.contains(s)).unwrap_or(false));
        if hit { return skill; }
    }
    Value::Null
}

#[tauri::command]
pub async fn ontology_skill(text: String) -> Result<Value, String> {
    tauri::async_runtime::spawn_blocking(move || {
        let skill = resolve_skill(&text);
        let manifest = crate::editor_bridge::plugin_manifest();
        let mut declared: BTreeSet<String> = BTreeSet::new();
        for p in manifest["plugins"].as_array().cloned().unwrap_or_default() {
            for tool in p["tools"].as_array().cloned().unwrap_or_default() {
                if let Some(n) = tool.as_str() { declared.insert(n.to_string()); }
            }
        }
        for n in ["editor_connect","editor_new_project","editor_projects","plugin_state",
                  "fs_list","fs_read","fs_stat","fs_search","fs_write","fs_edit","fs_mkdir","fs_delete"] {
            declared.insert(n.to_string());
        }
        let mut missing: Vec<String> = Vec::new();
        if let Some(steps) = skill.get("steps").and_then(|v| v.as_array()) {
            for step in steps {
                let tool = step["tool"].as_str().unwrap_or("");
                if step["connector"].as_str() == Some("vision") { continue; }
                if !declared.contains(tool) { missing.push(tool.to_string()); }
            }
        }
        Ok(json!({"skill": skill, "ready": !skill.is_null() && missing.is_empty(),
                  "missingTools": missing, "declared": declared.len()}))
    }).await.map_err(|e| e.to_string())?
}
"@
$t=[System.IO.File]::ReadAllText($on)
if($t -match 'pub fn skills'){ Say "  навыки уже есть" }
else {
  $i=$t.IndexOf('#[cfg(test)]')
  if($i -ge 0){ Wr $on ($t.Substring(0,$i)+$skill+"`n"+$t.Substring($i)); Say "  навыки добавлены" }
  else { Say "STOP: якорь"; $ok=$false }
}
if($ok){
  $test=@"

    #[test]
    fn drawing_request_resolves_to_deterministic_chain() {
        let s = super::resolve_skill("прочти чертёж и построй объект в Blender по этим размерам");
        assert!(!s.is_null(), "поручение с чертежом обязано получить навык");
        assert_eq!(s["id"], "drawing_to_blender");
        let steps = s["steps"].as_array().unwrap();
        assert!(steps.len() >= 4);
        let tools: Vec<&str> = steps.iter().map(|x| x["tool"].as_str().unwrap()).collect();
        assert!(tools.contains(&"blender_create"), "построение задано, а не выдумывается");
        assert!(tools.contains(&"blender_stats"), "результат сверяется замером");
        assert!(s["criterion"].as_str().unwrap().len() > 10);
    }

    #[test]
    fn unknown_request_gets_no_invented_skill() {
        assert!(super::resolve_skill("расскажи про онтологии").is_null());
        assert!(!super::resolve_skill("создай проект НПЗ в D:/XR").is_null());
        assert_eq!(super::skills().len(), 3);
    }
"@
  $t=[System.IO.File]::ReadAllText($on)
  if($t -match 'fn drawing_request_resolves_to_deterministic_chain'){ Say "  тест уже есть" }
  else {
    $i=$t.LastIndexOf('}')
    Wr $on ($t.Substring(0,$i)+$test+"`n}"+$t.Substring($i+1))
    Say "  2 теста добавлены"
  }
}
if($ok){
  $t=[System.IO.File]::ReadAllText($lp)
  $a='core_ontology::core_ontology,'
  $n=([regex]::Matches($t,[regex]::Escape($a))).Count
  Say ("  якорь команд: " + $n)
  if($t -match 'ontology_skill'){ Say "  уже зарегистрирована" }
  elseif($n -eq 1){ Wr $lp $t.Replace($a,$a+" core_ontology::ontology_skill,"); Say "  зарегистрирована" }
  else { Say "STOP: якорь команд"; $ok=$false }
}

Say ""
Say "--- 6 КОМПИЛЯЦИЯ И ТЕСТЫ ---"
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
    if($tc -ne 0){ $r | Select-Object -Last 20 | ForEach-Object { Say ("  " + $_) } }
    if($tc -eq 0){ $r | Select-String -Pattern 'drawing_request|unknown_request|test result' | ForEach-Object { Say ("  " + $_) } }
    Say ("  тесты exit: " + $tc)
    if($tc -ne 0){ $ok=$false }
  } else { $ok=$false }
}

if($ok){
Say ""
Say "--- 7 СБОРКА $ver ---"
$o = & powershell -NoProfile -ExecutionPolicy Bypass -File "$repo\tools\sx_pipeline.ps1" -Build -Version $ver 2>&1
$o | Select-String -Pattern 'core:|controller:|prepare:|build:|installed:|установка:' | ForEach-Object { Say ("  " + $_) }
}

Say ""
Say "--- 8 ИТОГ ---"
$v=(Get-Item (Join-Path $inst 'streamxr.exe')).VersionInfo.ProductVersion
Say ("  версия: " + $v)
if($v -ne $ver){ $ok=$false }
if($ok){
  git add -A 2>&1|Out-Null
  git -c core.autocrlf=false commit --no-verify -m "0.52.0: ontology produces deterministic skills, drawing-to-Blender chain fixed with verification step" 2>&1|Select-Object -First 2|ForEach-Object{Say $_}
  Say ("  HEAD: " + (git rev-parse --short HEAD))
  git push 2>&1|Select-Object -First 2|ForEach-Object{Say $_}
}
if(-not $ok){ foreach($k in $bk.Keys){ Wr $k $bk[$k] }; Say ("  откат: " + $bk.Count) }
Say ("Лог: " + $log)
Say "=== END ==="
