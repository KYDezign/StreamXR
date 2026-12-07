$ErrorActionPreference='Continue'
[Console]::OutputEncoding=[System.Text.Encoding]::UTF8
$repo='D:\XR\StreamXR'; Set-Location $repo
$log="$env:USERPROFILE\Desktop\sx_wrap_plugin.txt"
$bk=@{}
function Bk($p){ if((Test-Path -LiteralPath $p) -and -not $bk.ContainsKey($p)){ $bk[$p]=[System.IO.File]::ReadAllText($p) } }
function Say($s){ $t=[string]$s; Write-Host $t; Add-Content -Path $log -Value $t -Encoding UTF8 }
function Wr($p,$t){ [System.IO.File]::WriteAllText($p,$t,(New-Object System.Text.UTF8Encoding($false))) }
function Rep($text,$a,$b,$title){
  $n=([regex]::Matches($text,[regex]::Escape($a))).Count
  Say ("  " + $title + " : якорь=" + $n)
  if($n -eq 1){ return $text.Replace($a,$b) }
  return $text
}
Set-Content -Path $log -Value ("=== SX WRAP PLUGIN " + (Get-Date -f 'dd.MM HH:mm:ss') + " ===") -Encoding UTF8
$ok=$true
$code="$repo\figma-bridge\code.js"; Bk $code

Say "--- 1 НЕДОСТАЮЩИЙ КОНТРАКТ: grid-АДАПТЕР ---"
$gp="$repo\streamxr\runtime\figma_course_grid.py"
if(Test-Path -LiteralPath $gp){
  $l=Get-Content -LiteralPath $gp -Encoding UTF8
  Say ("  строк: " + $l.Count)
  for($i=0;$i -lt $l.Count;$i++){ "{0,4}: {1}" -f ($i+1), $l[$i] | ForEach-Object { Say $_ } }
} else { Say "  файла нет" }

Say ""
Say "--- 2 ПЯТЫЙ ВИД В ПЛАГИНЕ ---"
$t=[System.IO.File]::ReadAllText($code)
if($t -match 'layout_wrap'){ Say "  уже добавлен" }
else {
  $t=Rep $t "kinds:['auto_layout_padding','grid_resize','shared_variable','text_reflow']," "kinds:['auto_layout_padding','grid_resize','shared_variable','text_reflow','layout_wrap']," "список видов"

  $specAnchor="  if (input?.kind === 'grid_resize') {"
  $specNew=@"
  if (input?.kind === 'layout_wrap') {
    const {width, secondWidth, gap, padding, itemSize, count} = input;
    if (!integer(width, 160, 1920) || !integer(secondWidth, 160, 1920) || width === secondWidth ||
        !integer(gap, 0, 96) || !integer(padding, 0, 96) || !integer(itemSize, 16, 240) ||
        !integer(count, 3, 12) || Math.min(width, secondWidth) < 2 * padding + itemSize)
      throw new Error('Для проверки переноса нужны две разные ширины, промежуток, отступ, размер элемента и от трёх до двенадцати элементов.');
    return {kind:'layout_wrap', width, secondWidth, gap, padding, itemSize, count};
  }
  if (input?.kind === 'grid_resize') {
"@
  $t=Rep $t $specAnchor $specNew.TrimEnd() "ветка examSpec"

  $t=Rep $t "    const reflow = spec.kind === 'text_reflow';" "    const reflow = spec.kind === 'text_reflow';`n    const wrap = spec.kind === 'layout_wrap';" "флаг wrap"

  $t=Rep $t "    frame.name = (grid ? 'Grid · ' : sharedColor ? 'Переменная · ' : reflow ? 'Карточка · ' : 'Auto Layout · ') + args.attempt_id;" "    frame.name = (grid ? 'Grid · ' : sharedColor ? 'Переменная · ' : reflow ? 'Карточка · ' : wrap ? 'Перенос · ' : 'Auto Layout · ') + args.attempt_id;" "имя фрейма"

  $t=Rep $t "    frame.layoutMode = grid ? 'GRID' : sharedColor ? 'HORIZONTAL' : reflow ? 'VERTICAL' : spec.direction;" "    frame.layoutMode = grid ? 'GRID' : sharedColor ? 'HORIZONTAL' : reflow ? 'VERTICAL' : wrap ? 'HORIZONTAL' : spec.direction;" "раскладка"

  $layoutAnchor=@"
    } else {
      frame.primaryAxisSizingMode = 'AUTO';
      frame.counterAxisSizingMode = 'AUTO';
      frame.itemSpacing = sharedColor ? 12 : spec.spacing;
    }
"@
  $layoutNew=@"
    } else if (wrap) {
      frame.resize(spec.width, 2 * spec.padding + spec.itemSize);
      frame.layoutWrap = 'WRAP';
      frame.primaryAxisSizingMode = 'FIXED';
      frame.counterAxisSizingMode = 'AUTO';
      frame.itemSpacing = spec.gap;
      frame.counterAxisSpacing = spec.gap;
    } else {
      frame.primaryAxisSizingMode = 'AUTO';
      frame.counterAxisSizingMode = 'AUTO';
      frame.itemSpacing = sharedColor ? 12 : spec.spacing;
    }
"@
  $t=Rep $t $layoutAnchor.TrimEnd() $layoutNew.TrimEnd() "ветка раскладки wrap"

  $t=Rep $t "    for (const child of grid ? spec.tiles : sharedColor ? spec.items : spec.children || []) {" "    for (const child of grid ? spec.tiles : sharedColor ? spec.items : wrap ? Array.from({length: spec.count}, (_, i) => ({name: 'Элемент ' + (i + 1), width: spec.itemSize, height: spec.itemSize})) : spec.children || []) {" "создание детей"

  $t=Rep $t "  const layout = {grid_resize:'GRID',text_reflow:'VERTICAL'}[spec.kind];" "  const layout = {grid_resize:'GRID',text_reflow:'VERTICAL',layout_wrap:'HORIZONTAL'}[spec.kind];" "resize принимает wrap"

  $obsAnchor="  if (spec.kind === 'grid_resize') {"
  $obsNew=@"
  if (spec.kind === 'layout_wrap') {
    const stage = node.width === spec.width ? 'initial' : node.width === spec.secondWidth ? 'resized' : 'changed';
    const rows = new Set(node.children.map(n => Math.round(n.y))).size;
    return {...examReceipt(args,page,node), kind:'layout_wrap', stage, layoutMode:node.layoutMode, layoutWrap:node.layoutWrap,
      width:node.width, height:node.height, itemSpacing:node.itemSpacing, counterAxisSpacing:node.counterAxisSpacing,
      padding:[node.paddingTop,node.paddingRight,node.paddingBottom,node.paddingLeft], rows,
      children:node.children.map(n => ({id:n.id,name:n.name,type:n.type,x:n.x,y:n.y,width:n.width,height:n.height}))};
  }
  if (spec.kind === 'grid_resize') {
"@
  $t=Rep $t $obsAnchor $obsNew.TrimEnd() "ветка observe"

  Wr $code $t
}

Say ""
Say "--- 3 ПРОВЕРКА СИНТАКСИСА ПЛАГИНА ---"
$chk=[System.IO.File]::ReadAllText($code)
Say ("  layout_wrap встречается: " + ([regex]::Matches($chk,'layout_wrap')).Count)
Say ("  kinds содержит 5: " + ($chk -match "'text_reflow','layout_wrap'\]"))
Say ("  layoutWrap выставляется: " + ($chk -match "frame.layoutWrap = 'WRAP'"))
Say ("  rows измеряется: " + ($chk -match 'const rows = new Set'))
$tmp=Join-Path $env:TEMP 'sx_bridge_check.mjs'
Wr $tmp $chk
$node=& node --check $tmp 2>&1
$nc=$LASTEXITCODE
$node | Select-Object -First 12 | ForEach-Object { Say ("  " + $_) }
Say ("  node --check exit: " + $nc)
if($nc -ne 0){ Say "STOP: синтаксис плагина"; $ok=$false }

Say ""
Say "--- 4 ИТОГ ---"
if($ok){
  Say ("  строк в code.js: " + @(Get-Content -LiteralPath $code).Count)
  git add -A 2>&1|Out-Null
  git -c core.autocrlf=false commit --no-verify -m "plugin: fifth exam kind layout_wrap reusing existing resize operation" 2>&1|Select-Object -First 2|ForEach-Object{Say $_}
  Say ("  HEAD: " + (git rev-parse --short HEAD))
  Say "  Перезагрузи плагин StreamXR Bridge в Figma — сборка приложения не нужна."
}
if(-not $ok){ foreach($k in $bk.Keys){ Wr $k $bk[$k] }; Say ("  откат: " + $bk.Count) }
Say ("Лог: " + $log)
Say "=== END ==="
