$ErrorActionPreference='Continue'
[Console]::OutputEncoding=[System.Text.Encoding]::UTF8
$repo='D:\XR\StreamXR'
$inst="$env:LOCALAPPDATA\Programs\StreamXR"
$log="$env:USERPROFILE\Desktop\sx_map_audit.txt"
function Say($s){ $t=[string]$s; Write-Host $t; Add-Content -Path $log -Value $t -Encoding UTF8 }
Set-Content -Path $log -Value ("=== SX MAP AUDIT " + (Get-Date -f 'dd.MM HH:mm:ss') + " ===") -Encoding UTF8
function MB($b){ [math]::Round($b/1MB,1) }
function Tree($p){
  if(-not(Test-Path -LiteralPath $p)){ return @{files=0;bytes=0} }
  $all=@(Get-ChildItem -LiteralPath $p -Recurse -File -Force -EA SilentlyContinue)
  $sum=0; foreach($x in $all){ $sum+=$x.Length }
  return @{files=$all.Count;bytes=$sum}
}
Say "--- 1 УСТАНОВКА: КАРТА ---"
$t=Tree $inst
Say ("  ВСЕГО: " + $t.files + " файлов, " + (MB $t.bytes) + " MB")
foreach($d in @(Get-ChildItem -LiteralPath $inst -Directory -Force -EA SilentlyContinue)){
  $x=Tree $d.FullName
  Say ("  " + $d.Name + "\   " + $x.files + " ф  " + (MB $x.bytes) + " MB")
}
foreach($x in @(Get-ChildItem -LiteralPath $inst -File -Force -EA SilentlyContinue)){ Say ("  " + $x.Name + "  " + (MB $x.Length) + " MB") }
Say ""
Say "--- 2 ПЛАГИН В УСТАНОВКЕ ---"
$pd=Join-Path $inst 'resources\plugins\figma'
foreach($x in @(Get-ChildItem -LiteralPath $pd -Recurse -File -Force -EA SilentlyContinue)){ Say ("  " + $x.FullName.Replace($pd,'') + "  " + $x.Length + " b") }
Say ""
Say "--- 3 КОМПЛЕКТ КУРСА: СОСТАВ ---"
$cd=Join-Path $inst 'resources\figma-course'
foreach($d in @(Get-ChildItem -LiteralPath $cd -Force -EA SilentlyContinue)){
  if($d.PSIsContainer){ $x=Tree $d.FullName; Say ("  " + $d.Name + "\  " + $x.files + " ф  " + (MB $x.bytes) + " MB") }
  else { Say ("  " + $d.Name + "  " + $d.Length + " b") }
}
Say ""
Say "--- 4 МУСОР В УСТАНОВКЕ ---"
$junk=@(Get-ChildItem -LiteralPath $inst -Recurse -Force -EA SilentlyContinue | Where-Object { $_.Name -match '\.bak_|^_nested_' })
Say ("  найдено: " + $junk.Count)
$junk | Select-Object -First 12 | ForEach-Object { Say ("  " + $_.FullName.Replace($inst,'')) }
Say ""
Say "--- 5 РЕПО: КАРТА ---"
foreach($d in @(Get-ChildItem -LiteralPath $repo -Directory -Force -EA SilentlyContinue)){
  $x=Tree $d.FullName
  Say ("  " + $d.Name + "\   " + $x.files + " ф  " + (MB $x.bytes) + " MB")
}
Say ""
Say "--- 6 ИСТОЧНИК ПЛАГИНА ---"
$fb=Join-Path $repo 'figma-bridge'
foreach($x in @(Get-ChildItem -LiteralPath $fb -Recurse -File -Force -EA SilentlyContinue)){ Say ("  " + $x.FullName.Replace($fb,'') + "  " + $x.Length + " b") }
$vj=Join-Path $fb 'versions.json'
if(Test-Path -LiteralPath $vj){
  $j=Get-Content -LiteralPath $vj -Raw -Encoding UTF8 | ConvertFrom-Json
  Say ("  версий в реестре: " + @($j.PSObject.Properties).Count)
  @($j.PSObject.Properties.Name) | Select-Object -Last 6 | ForEach-Object { Say ("    " + $_) }
}
Say ""
Say "--- 7 СВЕРКА РЕСУРСОВ ---"
$conf=Get-Content (Join-Path $repo 'frontend\src-tauri\tauri.conf.json') -Raw -Encoding UTF8 | ConvertFrom-Json
$map=@()
foreach($p in $conf.bundle.resources.PSObject.Properties){
  $s=Join-Path (Join-Path $repo 'frontend\src-tauri') $p.Name
  $d=Join-Path $inst $p.Value
  $ok='НЕТ'
  if((Test-Path -LiteralPath $s) -and (Test-Path -LiteralPath $d)){
    if((Get-Item -LiteralPath $s).PSIsContainer){
      $a=Tree $s; $b=Tree $d
      $ok=if($a.files -eq $b.files){'РАВНО '+$a.files+'ф'}else{'РАЗНО '+$a.files+'/'+$b.files}
    } else {
      $ok=if((Get-FileHash -LiteralPath $s).Hash -eq (Get-FileHash -LiteralPath $d).Hash){'ХЕШ OK'}else{'ХЕШ РАЗНЫЙ'}
    }
  }
  Say ("  " + $p.Name + "  ->  " + $p.Value + "   " + $ok)
  $map+=@{source=$p.Name;target=$p.Value;state=$ok}
}
Say ""
Say "--- 8 ВЕРСИИ ---"
$ev=(Get-Item (Join-Path $inst 'streamxr.exe')).VersionInfo.ProductVersion
$rv=(Get-Content (Join-Path $repo 'VERSION') -Raw).Trim()
$tv=$conf.version
$bt=[System.IO.File]::ReadAllText((Join-Path $fb 'code.js'))
$ut=[System.IO.File]::ReadAllText((Join-Path $fb 'ui.html'))
$br=[regex]::Match($bt,"(?m)^const BRIDGE_RELEASE = '([^']+)';").Groups[1].Value
$ur=[regex]::Match($ut,"(?m)^const UI_RELEASE = '([^']+)';").Groups[1].Value
Say ("  exe установленный: " + $ev)
Say ("  VERSION в репо:    " + $rv)
Say ("  tauri.conf:        " + $tv)
Say ("  BRIDGE_RELEASE:    " + $br)
Say ("  UI_RELEASE:        " + $ur)
Say ""
Say "--- 9 ПРОФИЛЬ ---"
$core=Join-Path $inst 'data\profile\stream-core'
foreach($d in @(Get-ChildItem -LiteralPath $core -Force -EA SilentlyContinue)){
  if($d.PSIsContainer){ $x=Tree $d.FullName; Say ("  " + $d.Name + "\  " + $x.files + " ф") }
  else { Say ("  " + $d.Name + "  " + [int]($d.Length/1KB) + " KB") }
}
$rt=Join-Path $inst 'data\profile\runtime\figma-course'
Say ("  генераций курса: " + @(Get-ChildItem -LiteralPath $rt -Directory -EA SilentlyContinue).Count)
Say ""
Say "--- 10 ГЕНЕРАЦИЯ КАРТЫ ---"
$doc=@()
$doc+='# StreamXR — карта пайплайна'
$doc+=''
$doc+=('Сгенерировано: ' + (Get-Date -f 'dd.MM.yyyy HH:mm'))
$doc+=''
$doc+='## Источники истины (репо)'
$doc+=('- Репозиторий: `' + $repo + '`, ветка `streamxr/design-system-20261203`')
$doc+=('- Плагин Figma: `figma-bridge/{code.js,ui.html,manifest.json}` + реестр `versions.json`')
$doc+=('- Комплект курса: собирается в `frontend/src-tauri/target/figma-course/`, манифест `course-files.json`')
$doc+=('- Ядро знаний: `core_knowledge.py build` -> `frontend/src-tauri/src/knowledge_seed.factory.json`')
$doc+=''
$doc+='## Установка (артефакты, не править руками)'
$doc+=('- `' + $inst + '`')
$doc+=('- Профиль: `data\profile\stream-core\{agents.json,skills.json,knowledge\,skills\,projects\}`')
$doc+=('- Runtime курса: `data\profile\runtime\figma-course\<SHA256>\`')
$doc+=''
$doc+='## Контракты (нарушение = отказ сборки/запуска)'
$doc+=('- `BRIDGE_RELEASE` в code.js == `UI_RELEASE` в ui.html; версия строго новее всех в versions.json')
$doc+=('- После правки плагина: `python scripts/stream_release.py register-bridge`')
$doc+=('- `STREAMXR_BRIDGE_VERSION` и `STREAMXR_COURSE_SHA256` вшиваются при компиляции (stream_release.py native)')
$doc+=('- Манифест курса в установке обязан совпадать по SHA-256 с вшитым, иначе курс не стартует')
$doc+=''
$doc+='## Порядок сборки (обязательный)'
$doc+='1. Синхронизировать версию: tauri.conf.json, Cargo.toml, package.json, package-lock.json (2 поля), VERSION'
$doc+='2. `cargo update -p streamxr --offline` (Cargo.lock)'
$doc+='3. `python core_knowledge.py build` — ПОСЛЕ версии, сид включает её'
$doc+='4. `python core_knowledge.py verify`'
$doc+='5. `python verify_python.py`'
$doc+='6. `python scripts/stream_release.py prepare`'
$doc+='7. `npm run tauri -- build --no-bundle` (NSIS не собирается)'
$doc+='8. Установка копией exe + ресурсы; для КАТАЛОГОВ копировать содержимое (`-Path src\*`), не сам каталог'
$doc+=''
$doc+='## Порты'
$doc+='- 8765 — relay моста Figma (плагин общается только с ним)'
$doc+='- 8766 — MCP `streamxr 2.0.0`, 14 инструментов sx_*'
$doc+=''
$doc+='## Текущие версии'
$doc+=('- Приложение установлено: ' + $ev)
$doc+=('- VERSION репо: ' + $rv)
$doc+=('- Мост: ' + $br)
$doc+=''
$doc+='##_known issues'
$doc+='- Наблюдения разбора живут в figma.clientStorage (данные Figma Desktop), не в ядре'
$doc+='- Шаблон ссылки в studySelection принимает только community/file/<digits>, не design/<key>'
$doc+='- Кнопка обучения стартует включённой; нет поля ввода источника'
$doc+='- NSIS: Plugin not found, установщик не собирается'
$mapPath=Join-Path $repo 'AI_MAP.md'
[System.IO.File]::WriteAllLines($mapPath,$doc,(New-Object System.Text.UTF8Encoding($false)))
Say ("  записан: " + $mapPath)
$json=@{generated=(Get-Date -f 's');repo=$repo;install=$inst;appVersion=$ev;repoVersion=$rv;bridgeVersion=$br;resources=$map}
$jp=Join-Path $repo 'ai_map.json'
[System.IO.File]::WriteAllText($jp,($json|ConvertTo-Json -Depth 6),(New-Object System.Text.UTF8Encoding($false)))
Say ("  записан: " + $jp)
Say ("Лог: " + $log)
Say "=== END ==="
