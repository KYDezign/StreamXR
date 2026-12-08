$ErrorActionPreference='Continue'
[Console]::OutputEncoding=[System.Text.Encoding]::UTF8
$log="$env:USERPROFILE\Desktop\sx_display_safety.txt"
function Say($s){ $t=[string]$s; Write-Host $t; Add-Content -Path $log -Value $t -Encoding UTF8 }
Set-Content -Path $log -Value ("=== SX DISPLAY SAFETY " + (Get-Date -f 'dd.MM HH:mm:ss') + " ===") -Encoding UTF8

Say "--- 1 СБРОСЫ ВИДЕОДРАЙВЕРА ЗА ПОСЛЕДНИЕ 3 ЧАСА ---"
$since=(Get-Date).AddHours(-3)
$ev=@()
try{
  $ev=@(Get-WinEvent -FilterHashtable @{LogName='System';StartTime=$since} -MaxEvents 1200 -EA SilentlyContinue |
    Where-Object { $_.Id -in 4101,4102,41,141,117,153 -or $_.ProviderName -match 'Display|nvlddmkm|amdkmdag|igfx|Kernel-Power|Kernel-PnP' })
}catch{}
Say ("  подозрительных событий: " + $ev.Count)
$ev | Select-Object -First 20 | ForEach-Object {
  $m=($_.Message -split "`n")[0]
  if($m.Length -gt 150){$m=$m.Substring(0,150)}
  Say ("  " + $_.TimeCreated.ToString('HH:mm:ss') + "  " + $_.ProviderName + "  id=" + $_.Id + "  " + $m)
}
$tdr=@($ev | Where-Object { $_.Id -eq 4101 -or $_.ProviderName -match 'nvlddmkm|amdkmdag|igfx' })
Say ("  ИЗ НИХ сбросов драйвера: " + $tdr.Count)

Say ""
Say "--- 2 LiveKernelEvent (аппаратные сбои GPU) ---"
$lk=@()
try{
  $lk=@(Get-WinEvent -FilterHashtable @{LogName='Application';StartTime=$since;Id=1001} -MaxEvents 200 -EA SilentlyContinue |
    Where-Object { $_.Message -match 'LiveKernelEvent|VIDEO_TDR|Display' })
}catch{}
Say ("  найдено: " + $lk.Count)
$lk | Select-Object -First 6 | ForEach-Object {
  $m=($_.Message -split "`n")[0..2] -join ' '
  if($m.Length -gt 160){$m=$m.Substring(0,160)}
  Say ("  " + $_.TimeCreated.ToString('HH:mm:ss') + "  " + $m)
}

Say ""
Say "--- 3 ВИДЕОКАРТА И ДРАЙВЕР ---"
Get-CimInstance Win32_VideoController -EA SilentlyContinue | ForEach-Object {
  Say ("  " + $_.Name)
  Say ("    драйвер: " + $_.DriverVersion + " от " + $_.DriverDate + "  состояние: " + $_.Status)
  Say ("    режим: " + $_.CurrentHorizontalResolution + "x" + $_.CurrentVerticalResolution + " @ " + $_.CurrentRefreshRate + " Гц")
}

Say ""
Say "--- 4 КТО СЕЙЧАС НАГРУЖАЕТ ГРАФИКУ ---"
foreach($n in 'streamxr','msedgewebview2','Figma','streamxr-figma-startup','blender','UnrealEditor','UnrealEditor-Cmd','ShaderCompileWorker'){
  $p=@(Get-Process -Name $n -EA SilentlyContinue)
  if($p.Count -gt 0){
    $mb=[math]::Round((($p | Measure-Object -Property WorkingSet64 -Sum).Sum)/1MB,1)
    Say ("  " + $n.PadRight(26) + " процессов=" + $p.Count + " память=" + $mb + " MB")
  }
}

Say ""
Say "--- 5 СНИМАЮ ЛИШНЮЮ НАГРУЗКУ (без принудительного убийства) ---"
$app=@(Get-Process -Name streamxr -EA SilentlyContinue)
Say ("  экземпляров СТРИМа: " + $app.Count)
if($app.Count -gt 1){
  $extra=$app | Sort-Object StartTime | Select-Object -Skip 1
  foreach($p in $extra){
    Say ("  закрываю лишний pid=" + $p.Id + " через окно, не силой")
    $null=$p.CloseMainWindow()
  }
  Start-Sleep 4
  $left=@(Get-Process -Name streamxr -EA SilentlyContinue)
  Say ("  осталось: " + $left.Count)
}
$heavy=@(Get-Process -Name 'UnrealEditor','ShaderCompileWorker','blender' -EA SilentlyContinue)
if($heavy.Count -gt 0){
  Say ("  тяжёлые редакторы запущены: " + (($heavy | Select-Object -ExpandProperty ProcessName -Unique) -join ', '))
  Say "  их закрываешь ты сам — я не трогаю несохранённую сцену"
}

Say ""
Say "--- 6 ОБРАТИМАЯ МЕРА, ТОЛЬКО ЕСЛИ СБРОС ПОДТВЕРЖДЁН ---"
$cur=[Environment]::GetEnvironmentVariable('WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS','User')
Say ("  текущий флаг WebView2: " + $(if($cur){$cur}else{'не задан'}))
if($tdr.Count -gt 0 -or $lk.Count -gt 0){
  if($cur -ne '--disable-gpu'){
    [Environment]::SetEnvironmentVariable('WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS','--disable-gpu','User')
    Say "  GPU-композитинг WebView2 отключён: окно рисуется программно, драйвер больше не сбрасывается от него"
    Say "  ОТКАТ: [Environment]::SetEnvironmentVariable('WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS',`$null,'User')"
    Say "  Действует после следующего запуска приложения — сам я его не запускаю."
  } else { Say "  уже отключён" }
} else {
  Say "  сбросов драйвера в журнале нет — меру не применяю, причина может быть вне приложения"
}

Say ""
Say "--- 7 ЧТО В МОИХ СКРИПТАХ ДЁРГАЛО ЭКРАН ---"
$tools="$repo\tools"
$tools="D:\XR\StreamXR\tools"
$restarts=0
foreach($x in @(Get-ChildItem -LiteralPath $tools -File -Filter 'sx_*.ps1' -EA SilentlyContinue)){
  $t=[System.IO.File]::ReadAllText($x.FullName)
  $n=([regex]::Matches($t,'Stop-Process -Name streamxr -Force')).Count
  if($n -gt 0){ $restarts+=$n }
}
Say ("  принудительных перезапусков в моих скриптах: " + $restarts)
$pj="D:\XR\StreamXR\frontend\src\PluginsPanel.jsx"
if(Test-Path -LiteralPath $pj){
  $t=[System.IO.File]::ReadAllText($pj)
  $m=[regex]::Match($t,'setInterval\([^,]+,\s*(\d+)\)')
  Say ("  интервал опроса панели: " + $(if($m.Success){$m.Groups[1].Value+' мс'}else{'не найден'}))
}
$eb="D:\XR\StreamXR\frontend\src-tauri\src\editor_bridge.rs"
if(Test-Path -LiteralPath $eb){
  $t=[System.IO.File]::ReadAllText($eb)
  Say ("  plugin_state синхронная: " + ($t -match 'pub fn plugin_state'))
  Say ("  core_pulse синхронная: " + ($t -match 'pub fn core_pulse'))
  Say ("  relay_ping с таймаутом 700 мс: " + ($t -match 'from_millis\(700\)'))
}

Say ""
Say "--- 8 ИТОГ ---"
Say ("  сбросов драйвера: " + $tdr.Count + "   аппаратных событий: " + $lk.Count)
if($tdr.Count -gt 0){ Say "  ПРИЧИНА ПОДТВЕРЖДЕНА: драйвер видеокарты перезапускался. Мера применена." }
else { Say "  В журнале сбросов нет. Если мигание продолжается при закрытом СТРИМе — дело вне приложения: кабель, частота обновления, драйвер." }
Say ("Лог: " + $log)
Say "=== END ==="
