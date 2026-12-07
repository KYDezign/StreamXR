$ErrorActionPreference='Continue'
[Console]::OutputEncoding=[System.Text.Encoding]::UTF8
$repo='D:\XR\StreamXR'; Set-Location $repo
$inst="$env:LOCALAPPDATA\Programs\StreamXR"
$log="$env:USERPROFILE\Desktop\sx_persona_probe.txt"
function Say($s){ $t=[string]$s; Write-Host $t; Add-Content -Path $log -Value $t -Encoding UTF8 }
Set-Content -Path $log -Value ("=== SX PERSONA PROBE " + (Get-Date -f 'dd.MM HH:mm:ss') + " ===") -Encoding UTF8

Say "--- 1 ГДЕ ЖИВЁТ ШАБЛОННЫЙ ТЕКСТ ---"
$phrases=@('веду журнал опыта','ядро приложения StreamXR','Моя модель основана','ищу похожие случаи','развивал свои навыки')
$files=@(Get-ChildItem $repo -Recurse -File -EA SilentlyContinue | Where-Object {
  $_.Extension -in '.js','.jsx','.json','.rs','.py','.md','.ts' -and $_.Length -lt 6MB -and
  $_.FullName -notmatch '\\target\\|\\node_modules\\|\\.git\\|\\.venv\\|\\logs\\|\\_archive\\'
})
Say ("  файлов просмотрено: " + $files.Count)
foreach($p in $phrases){
  $hits=0
  foreach($x in $files){
    $m=@(Select-String -LiteralPath $x.FullName -Pattern $p -Encoding UTF8 -EA SilentlyContinue)
    foreach($h in $m){
      $hits++
      $s=$h.Line.Trim(); if($s.Length -gt 200){$s=$s.Substring(0,200)}
      Say ("  [" + $p + "] " + $x.FullName.Replace($repo,'') + ":" + $h.LineNumber)
      Say ("      " + $s)
    }
  }
  if($hits -eq 0){ Say ("  [" + $p + "] не найдено в репо") }
}

Say ""
Say "--- 2 ИНСТРУКЦИЯ АГЕНТА stream ---"
$py=@(
'import os,json',
'base=os.path.join(os.environ["LOCALAPPDATA"],"Programs","StreamXR","data","profile","stream-core")',
'p=os.path.join(base,"agents.json")',
'print("agents.json:",os.path.exists(p))',
'd=json.load(open(p,encoding="utf-8"))',
'items=d if isinstance(d,list) else d.get("agents",d.get("items",[]))',
'print("агентов:",len(items))',
'for a in items:',
'    aid=str(a.get("id",""))',
'    if aid in ("stream","analyst","stream-model"):',
'        print("=== ",aid," ===")',
'        for k in ("name","instruction","rules","enabled"):',
'            v=a.get(k)',
'            if isinstance(v,str) and len(v)>1200: v=v[:1200]+" ...[обрезано]"',
'            print(" ",k,"=",v)'
)
$tmp=Join-Path $env:TEMP 'sx_persona.py'
[System.IO.File]::WriteAllLines($tmp,$py,(New-Object System.Text.UTF8Encoding($false)))
& python $tmp 2>&1 | ForEach-Object { Say ("  " + $_) }

Say ""
Say "--- 3 ОБРАБОТЧИК core.arsenal ---"
$ac=Join-Path $repo 'frontend\src\agentChat.js'
$m=@(Select-String -LiteralPath $ac -Pattern "arsenal" -Encoding UTF8 -EA SilentlyContinue)
Say ("  вхождений arsenal: " + $m.Count)
$m | Select-Object -First 18 | ForEach-Object {
  $s=$_.Line.Trim(); if($s.Length -gt 200){$s=$s.Substring(0,200)}
  Say ("  " + $_.LineNumber + ": " + $s)
}

Say ""
Say "--- 4 КАК core_knowledge СЧИТАЕТ МАТЕРИАЛЫ ---"
$ck=Join-Path $repo 'core_knowledge.py'
Say ("  файл: " + (Test-Path -LiteralPath $ck))
if(Test-Path -LiteralPath $ck){
  $m=@(Select-String -LiteralPath $ck -Pattern 'knowledge|Материалов|rglob|glob|walk|materials|self' -Encoding UTF8 -EA SilentlyContinue)
  $m | Select-Object -First 26 | ForEach-Object {
    $s=$_.Line.Trim(); if($s.Length -gt 190){$s=$s.Substring(0,190)}
    Say ("  " + $_.LineNumber + ": " + $s)
  }
}

Say ""
Say "--- 5 ПОПАЛ ЛИ МАТЕРИАЛ О СЕБЕ В СИД ---"
$py2=@(
'import os,json',
'p=r"D:\XR\StreamXR\frontend\src-tauri\src\knowledge_seed.factory.json"',
'print("сид:",os.path.exists(p), os.path.getsize(p) if os.path.exists(p) else 0)',
'd=json.load(open(p,encoding="utf-8"))',
'print("ключи:",list(d)[:12] if isinstance(d,dict) else type(d).__name__)',
'txt=json.dumps(d,ensure_ascii=False)',
'for k in ("streamxr-self","knowledge/self","core_self","Tauri","rusqlite","core_gate"):',
'    print(k,"->",txt.count(k))',
'print("figma_ref ->",txt.count("figma_ref"))'
)
$tmp2=Join-Path $env:TEMP 'sx_seed.py'
[System.IO.File]::WriteAllLines($tmp2,$py2,(New-Object System.Text.UTF8Encoding($false)))
& python $tmp2 2>&1 | ForEach-Object { Say ("  " + $_) }
Say ("  файл материала: " + (Test-Path -LiteralPath (Join-Path $repo 'knowledge\self\streamxr-self.md')))

Say ""
Say "--- 6 ЕСТЬ ЛИ core_self В КАТАЛОГЕ АГЕНТА ---"
$m=@(Select-String -LiteralPath $ac -Pattern 'core_self|core\.self|core_architecture|toolsBy\.core|catalog\.core' -Encoding UTF8 -EA SilentlyContinue)
Say ("  вхождений: " + $m.Count)
$m | Select-Object -First 14 | ForEach-Object {
  $s=$_.Line.Trim(); if($s.Length -gt 200){$s=$s.Substring(0,200)}
  Say ("  " + $_.LineNumber + ": " + $s)
}
Say ("Лог: " + $log)
Say "=== END ==="
