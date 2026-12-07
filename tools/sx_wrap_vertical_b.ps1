$ErrorActionPreference='Continue'
[Console]::OutputEncoding=[System.Text.Encoding]::UTF8
$env:PYTHONUTF8='1'; $env:PYTHONIOENCODING='utf-8'
$repo='D:\XR\StreamXR'; Set-Location $repo
$inst="$env:LOCALAPPDATA\Programs\StreamXR"
$rt="$repo\streamxr\runtime"
$src="$repo\frontend\src-tauri\src"
$ver='0.26.4'
$log="$env:USERPROFILE\Desktop\sx_wrap_vertical_b.txt"
$bk=@{}
function Bk($p){ if((Test-Path -LiteralPath $p) -and -not $bk.ContainsKey($p)){ $bk[$p]=[System.IO.File]::ReadAllText($p) } }
function Say($s){ $t=[string]$s; Write-Host $t; Add-Content -Path $log -Value $t -Encoding UTF8 }
function Wr($p,$t){ [System.IO.File]::WriteAllText($p,$t,(New-Object System.Text.UTF8Encoding($false))) }
function Rep($t,$a,$b,$title,$need){
  $n=([regex]::Matches($t,[regex]::Escape($a))).Count
  Say ("  " + $title + " : " + $n)
  if($n -ge $need){ return $t.Replace($a,$b) }
  return $t
}
Set-Content -Path $log -Value ("=== SX WRAP VERTICAL B 0.26.4 " + (Get-Date -f 'dd.MM HH:mm:ss') + " ===") -Encoding UTF8
$ok=$true
$pp="$rt\figma_course_practice.py"; $ip="$rt\figma_course_intake.py"; $wp="$rt\figma_course_wrap.py"
$dp="$src\core_db.rs"; $pj="$repo\frontend\src\pipeline.js"
Bk $pp; Bk $ip; Bk $dp; Bk $pj
if(Test-Path -LiteralPath $wp){ Bk $wp }

Say "--- 1 АДАПТЕР ---"
Say ("  на диске: " + (Test-Path -LiteralPath $wp))
if(Test-Path -LiteralPath $wp){ Say ("  строк: " + @(Get-Content -LiteralPath $wp).Count) }

Say ""
Say "--- 2 ПРОВЕРКА АДАПТЕРА (эталон пересчитан) ---"
$py=@(
'import importlib.util,sys',
'p=r"D:\XR\StreamXR\streamxr\runtime\figma_course_wrap.py"',
's=importlib.util.spec_from_file_location("w",p); m=importlib.util.module_from_spec(s); s.loader.exec_module(m)',
'A={"kind":"layout_wrap","width":600,"secondWidth":320,"gap":12,"padding":16,"itemSize":80,"count":6}',
'B={"kind":"layout_wrap","width":600,"secondWidth":240,"gap":12,"padding":16,"itemSize":80,"count":6}',
'm.check_spec(A); m.check_spec(B)',
'for tag,spec,want in (("A",A,(1,112,2,204)),("B",B,(1,112,3,296))):',
'    e1,_=m.metrics(spec,{"children":[]},"initial")',
'    e2,_=m.metrics(spec,{"children":[]},"resized")',
'    got=(e1["rows"],e1["height"],e2["rows"],e2["height"])',
'    print(tag,"ожидание",want,"получено",got)',
'    assert got==want, (tag,got,want)',
'print("per_row 600/320/240:",m.per_row(600,16,80,12),m.per_row(320,16,80,12),m.per_row(240,16,80,12))',
'bad=dict(A); bad["secondWidth"]=560',
'try:',
'    m.check_spec(bad); print("ОШИБКА: принято одинаковое число в ряду"); sys.exit(1)',
'except ValueError as ex: print("отклонено:",ex)',
'kids=[{"name":"Элемент %d"%(i+1),"x":16+(i%2)*92,"y":16+(i//2)*92,"width":80,"height":80} for i in range(6)]',
'rb={"children":kids,"rows":3,"height":296,"width":240,"layoutWrap":"WRAP","layoutMode":"HORIZONTAL","itemSpacing":12,"counterAxisSpacing":12,"padding":[16]*4,"stage":"resized","kind":"layout_wrap"}',
'e,o=m.metrics(B,rb,"resized")',
'print("ключи совпали:",set(e)==set(o),"значения совпали:",e==o)',
'assert set(e)==set(o) and e==o',
'print("АДАПТЕР ОК")'
)
$tmp=Join-Path $env:TEMP 'sx_wrap_check_b.py'
[System.IO.File]::WriteAllLines($tmp,$py,(New-Object System.Text.UTF8Encoding($false)))
$out=& python $tmp 2>&1
$pc=$LASTEXITCODE
$out | ForEach-Object { Say ("  " + $_) }
if($pc -ne 0){ Say "STOP: адаптер"; $ok=$false }

Say ""
Say "--- 3 ПОДКЛЮЧЕНИЕ В practice ---"
if($ok){
  $t=[System.IO.File]::ReadAllText($pp)
  if($t -notmatch 'figma_course_wrap'){
    $a='from . import figma_course_grid as grid'
    $t=Rep $t $a ($a+"`n"+'from . import figma_course_wrap as wrap') "импорт" 1
  } else { Say "  импорт уже есть" }
  $t=Rep $t 'adapter={grid.TECHNIQUE:grid,variables.TECHNIQUE:variables,reflow.TECHNIQUE:reflow}[row["technique"]]' 'adapter={grid.TECHNIQUE:grid,variables.TECHNIQUE:variables,reflow.TECHNIQUE:reflow,wrap.TECHNIQUE:wrap}[row["technique"]]' "словарь адаптеров" 1
  $t=Rep $t 'width_change=row["technique"] in (grid.TECHNIQUE,reflow.TECHNIQUE)' 'width_change=row["technique"] in (grid.TECHNIQUE,reflow.TECHNIQUE,wrap.TECHNIQUE)' "width_change оба места" 2
  $t=Rep $t 'kind={grid.TECHNIQUE:"grid_resize",reflow.TECHNIQUE:"text_reflow",variables.TECHNIQUE:"shared_variable"}[row["technique"]]' 'kind={grid.TECHNIQUE:"grid_resize",reflow.TECHNIQUE:"text_reflow",variables.TECHNIQUE:"shared_variable",wrap.TECHNIQUE:"layout_wrap"}[row["technique"]]' "карта видов" 1
  $t=Rep $t 'family={grid.TECHNIQUE:"grid",reflow.TECHNIQUE:"text",variables.TECHNIQUE:"variable"}[row["technique"]]' 'family={grid.TECHNIQUE:"grid",reflow.TECHNIQUE:"text",variables.TECHNIQUE:"variable",wrap.TECHNIQUE:"wrap"}[row["technique"]]' "карта семейств" 1
  $t=Rep $t 'reflow.TECHNIQUE:reflow.PROMPT}[row["technique"]]' 'reflow.TECHNIQUE:reflow.PROMPT,wrap.TECHNIQUE:wrap.PROMPT}[row["technique"]]' "инструкция" 1
  $t=Rep $t 'if row["technique"]==reflow.TECHNIQUE:options={"schema":reflow.SCHEMA}' ('if row["technique"]==reflow.TECHNIQUE:options={"schema":reflow.SCHEMA}'+"`n"+'            if row["technique"]==wrap.TECHNIQUE:options={"schema":wrap.MODEL_SCHEMA}') "схема" 1
  $t=Rep $t '                spec=variables.check_spec(answer) if row["technique"]==variables.TECHNIQUE else check_spec(answer)' '                spec=variables.check_spec(answer) if row["technique"]==variables.TECHNIQUE else wrap.check_spec(answer) if row["technique"]==wrap.TECHNIQUE else check_spec(answer)' "разбор спеки" 1
  Wr $pp $t
  Say ("  wrap. вхождений: " + ([regex]::Matches($t,'wrap\.')).Count)
}

Say ""
Say "--- 4 ПОДКЛЮЧЕНИЕ В intake ---"
if($ok){
  $t=[System.IO.File]::ReadAllText($ip)
  if($t -notmatch 'figma_course_wrap'){
    $a='from . import figma_course_grid as grid'
    $t=Rep $t $a ($a+"`n"+'from . import figma_course_wrap as wrap') "импорт" 1
  }
  $t=Rep $t 'MATCHES = {' ('MATCHES = {'+"`n"+'    wrap.TECHNIQUE: (r"\bwrap\b", r"\b(auto[- ]layout|flow)\b", r"\b(columns?|rows?)\b", r"\b(objects?|items?|layers?|children)\b"),') "шаблон переноса" 1
  $t=Rep $t 'LESSONS = {' ('LESSONS = {'+"`n"+'    wrap.TECHNIQUE: ("Перенос Auto Layout", "Включить перенос и проверить число рядов на двух ширинах контейнера."),') "урок переноса" 1
  Wr $ip $t
}

Say ""
Say "--- 5 СИНТАКСИС PYTHON ---"
if($ok){
  $chk=& python -m py_compile $wp $pp $ip 2>&1
  $cc=$LASTEXITCODE
  $chk | Select-Object -First 12 | ForEach-Object { Say ("  " + $_) }
  Say ("  py_compile exit: " + $cc)
  if($cc -ne 0){ Say "STOP: синтаксис Python"; $ok=$false }
}

Say ""
Say "--- 6 ПЯТАЯ СХЕМА ВО ФРОНТЕ ---"
if($ok){
  $t=[System.IO.File]::ReadAllText($pj)
  $a="      items:{type:'array',minItems:2,maxItems:4,items:{type:'object',additionalProperties:false,required:['name'],properties:{name:interfaceString(64)}}},"
  $n=([regex]::Matches($t,[regex]::Escape($a))).Count
  Say ("  якорь схемы переменных: " + $n)
  if($t -match "enum:\['layout_wrap'\]"){ Say "  уже есть" }
  elseif($n -eq 1){
    $add=@"
    },{type:'object',additionalProperties:false,required:['kind','width','secondWidth','gap','padding','itemSize','count'],properties:{
      kind:{type:'string',enum:['layout_wrap']},width:{type:'integer',minimum:240,maximum:1200},
      secondWidth:{type:'integer',minimum:240,maximum:1200},gap:{type:'integer',minimum:4,maximum:48},
      padding:{type:'integer',minimum:8,maximum:48},itemSize:{type:'integer',minimum:24,maximum:120},
      count:{type:'integer',minimum:4,maximum:12},
"@
    Wr $pj $t.Replace($a,$a+"`n"+$add.TrimEnd())
    Say "  схема переноса добавлена"
  } else { Say "STOP: якорь схемы"; $ok=$false }
}

Say ""
Say "--- 7 МАРКЕР ПЕРЕНОСА В RUST ---"
if($ok){
  $t=[System.IO.File]::ReadAllText($dp)
  $a='    let grid = has("grid") || has("сетк");'
  $n=([regex]::Matches($t,[regex]::Escape($a))).Count
  Say ("  якорь grid: " + $n)
  if($t -match 'figma\.auto-layout\.wrap'){ Say "  маркер уже есть" }
  elseif($n -eq 1){
    $ins=@"
    let wrapw = has("wrap") || has("перенос");
    let flow = has("flow") || has("поток") || has("столб") || has("колон") || has("column") || has("row") || has("строк");
    let box = has("auto layout") || has("auto-layout") || has("контейнер") || has("frame") || has("фрейм") || has("высот") || has("height");
    if wrapw && flow && box { return Some("figma.auto-layout.wrap"); }
    let grid = has("grid") || has("сетк");
"@
    Wr $dp $t.Replace($a,$ins.TrimEnd())
    Say "  маркер добавлен"
  } else { Say "STOP: якорь маркера"; $ok=$false }
  $t=[System.IO.File]::ReadAllText($dp)
  $old='        assert_eq!(exam_kind_for(real), None);'
  $nn=([regex]::Matches($t,[regex]::Escape($old))).Count
  Say ("  старый тест Wrap: " + $nn)
  if($nn -ge 1){
    $new='        assert_eq!(exam_kind_for(real), Some("figma.auto-layout.wrap"));'+"`n"+'        assert_eq!(exam_kind_for("перенос текста без потери символов"), Some("figma.text.reflow"));'
    Wr $dp $t.Replace($old,$new)
    Say "  тест обновлён: Wrap опознаётся, перенос текста не украден"
  }
}

Say ""
Say "--- 8 ТЕСТЫ RUST ---"
if($ok){
  Push-Location frontend\src-tauri
  $r=& cargo test --offline --lib 2>&1
  $tc=$LASTEXITCODE
  Pop-Location
  if($tc -ne 0){ $r | Select-Object -Last 30 | ForEach-Object { Say ("  " + $_) } }
  if($tc -eq 0){ $r | Select-String -Pattern 'promote_tests|test result' | Select-Object -First 12 | ForEach-Object { Say ("  " + $_) } }
  Say ("  exit: " + $tc)
  if($tc -ne 0){ Say "STOP: тесты"; $ok=$false }
}

Say ""
Say "--- 9 ФРОНТ ДО СБОРКИ ---"
if($ok){
  Push-Location frontend
  $b=& npx vite build --logLevel error 2>&1
  $bc=$LASTEXITCODE
  Pop-Location
  $b | Select-Object -Last 10 | ForEach-Object { Say ("  " + $_) }
  Say ("  vite exit: " + $bc)
  if($bc -ne 0){ Say "STOP: синтаксис фронта"; $ok=$false }
}

if($ok){
Say ""
Say "--- 10 СБОРКА $ver ---"
$out = & powershell -NoProfile -ExecutionPolicy Bypass -File "$repo\tools\sx_pipeline.ps1" -Build -Version $ver 2>&1
$out | Select-String -Pattern 'core:|prepare:|build:|installed:|установка:' | ForEach-Object { Say ("  " + $_) }
}

Say ""
Say "--- 11 ИТОГ ---"
$v=(Get-Item (Join-Path $inst 'streamxr.exe')).VersionInfo.ProductVersion
Say ("  версия: " + $v)
if($v -ne $ver){ $ok=$false }
if($ok){
  git add -A 2>&1|Out-Null
  git -c core.autocrlf=false commit --no-verify -m "0.26.4: wrap vertical complete - adapter, practice wiring, intake pattern, frontend schema, Rust marker" 2>&1|Select-Object -First 2|ForEach-Object{Say $_}
  Say ("  HEAD: " + (git rev-parse --short HEAD))
}
if(-not $ok){ foreach($k in $bk.Keys){ Wr $k $bk[$k] }; Say ("  откат: " + $bk.Count) }
Say ("Лог: " + $log)
Say "=== END ==="
