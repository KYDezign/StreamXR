import { invoke } from '@tauri-apps/api/core';
import { readApprovedProgress, readCurrentApprovedWork, readDb } from './backlogLive';
import { extractFigmaOutputPages, sameFigmaDocumentName, sourcePageRole, toolArgumentsError } from './pipeline';
import { jsonObject, prepareFigmaWrite, stepCriterion, stepDestinations, verifyFigmaWrite } from './workGuard';

const fontCatalog=new Map();
const READ_TOOLS = new Set(['figma_inspect', 'figma_session', 'figma_tree', 'figma_components', 'figma_study_notes', 'figma_shot', 'figma_capabilities', 'figma_design_context', 'figma_token_snapshot', 'figma_read_text']);
const REGION_NAMES = {
  sidebar: 'Навигация', toolbar: 'Панель режима и модели', content: 'Содержимое',
  section: 'Раздел', conversation: 'Рабочая область', 'message-list': 'Область сообщений',
  composer: 'Ввод запроса', 'project-panel': 'Панель проекта',
};

function cssPaint(value) {
  if (/^#[\da-f]{6}(?:[\da-f]{2})?$/iu.test(value || '')) return value;
  const match = String(value || '').match(/^rgba?\(\s*(\d+),\s*(\d+),\s*(\d+)(?:,\s*([\d.]+))?\s*\)$/u);
  if (!match || match[4] === '0') return null;
  const hex = (n) => Math.min(255, Math.max(0, Math.round(n))).toString(16).padStart(2, '0');
  return '#' + match.slice(1, 4).map(hex).join('') + (match[4] ? hex(Number(match[4]) * 255) : '');
}

function editableFont(css, weight, fonts) {
  const bold=Number(weight)>=600;
  let fallback;
  for (const name of (css || '').split(',').map(f => f.trim().replace(/["']/gu, ''))) {
    const font = fonts.find(f => f.family.toLowerCase() === name.toLowerCase());
    if (!font) continue;
    const wanted = Number(weight) >= 700 ? ['Bold','Semibold'] : Number(weight) >= 600 ? ['Semibold','Bold','Medium'] : Number(weight) >= 500 ? ['Medium','Regular'] : ['Regular'];
    const styles = [...font.styles].sort((a,b)=>Number(/display/iu.test(a))-Number(/display/iu.test(b)));
    const style = wanted.map(w=>styles.find(s=>s.toLowerCase().replace(/\s/gu,'')===w.toLowerCase().replace(/\s/gu,'')) ||
      styles.find(s=>s.toLowerCase().endsWith(' '+w.toLowerCase()))).find(Boolean);
    if (style) return {fontFamily:font.family,fontStyle:style};
    const normal=styles.find(s=>/^(regular|normal|text)$/iu.test(s));
    if (normal) {
      const face={fontFamily:font.family,fontStyle:normal};
      if (!bold) return face;
      fallback ||= face;
    }
  }
  return fallback || { fontFamily: 'Inter', fontStyle: bold ? 'Semi Bold' : 'Regular' };
}

// CSS задаёт направление в пикселях, Figma применяет матрицу градиента в единичном квадрате.
function fitCssGradient(frame) {
  const fill = frame.fills;
  if (fill?.type !== 'GRADIENT_LINEAR' || Math.abs(fill.angle % 90) < 0.001) return frame;
  const rad = fill.angle * Math.PI / 180;
  const c = Math.cos(rad), s = Math.sin(rad);
  const w = frame.width * Math.abs(c) + frame.height * Math.abs(s);
  const h = frame.width * Math.abs(s) + frame.height * Math.abs(c);
  const a=frame.width*c/w, b=frame.height*s/w, d=-frame.width*s/h, e=frame.height*c/h;
  return {...frame,fills:{...fill,gradientTransform:[[a,b,(1-a-b)/2],[d,e,(1-d-e)/2]]}};
}

// Каждый CSS-блик остаётся отдельной редактируемой радиальной заливкой.
function radialBackground(layout) {
  const [width,height] = layout.viewport;
  const layers = [];
  const source = layout.rootGradient || '';
  const pattern = /radial-gradient\((?:ellipse\s+)?([\d.]+)(%|px)\s+([\d.]+)(%|px)\s+at\s+(-?[\d.]+)%\s+(-?[\d.]+)%,\s*(rgba?\([^)]+\)),\s*(?:rgba?\([^)]+\)|transparent)\s+([\d.]+)%\)/gu;
  for (const match of source.matchAll(pattern)) {
    const [,rx,ux,ry,uy,cx,cy,start,stop] = match;
    const color = cssPaint(start);
    if (!color || Number(stop)>100) continue;
    const w = 2*Number(rx)*(ux==='%'?width/100:1), h = 2*Number(ry)*(uy==='%'?height/100:1);
    if (!w || !h) continue;
    layers.push({type:'GRADIENT_RADIAL',gradientTransform:[[width/w,0,0.5-width*Number(cx)/100/w],[0,height/h,0.5-height*Number(cy)/100/h]],
      stops:[[color,0],[color.slice(0,7)+'00',Number(stop)/100]]});
  }
  return layers.reverse();
}

function editableDecoration(d,style) {
  if (d.color) return [{type:'ELLIPSE',name:d.name,x:d.x,y:d.y,width:d.w,height:d.h,fills:cssPaint(d.color)}];
  const color=cssPaint(style.color) || '#ECECEE';
  return [-1,1].map((side,i)=>({type:'RECTANGLE',name:d.name+' '+(i+1),
    x:d.x+(side<0?1:4.5),y:d.y+(side<0?3:6.5),width:5.5,height:1.5,rotation:side*45,fills:color}));
}

function renderedAsIsFrame(layout, name, left, fonts) {
  const [width, height] = layout.viewport;
  const position = ([x, y, w, h], [ox, oy] = [0, 0]) => ({ x: x - ox, y: y - oy, width: w, height: h });
  const paint = (a) => {
    const stroke = cssPaint(a.border);
    const effect = a.shadow?.match(/^(rgba?\([^)]+\))\s+(-?[\d.]+)px\s+(-?[\d.]+)px\s+([\d.]+)px\s+(-?[\d.]+)px$/u);
    const shadow = effect && cssPaint(effect[1]) ? { color:cssPaint(effect[1]),x:+effect[2],y:+effect[3],blur:+effect[4],spread:+effect[5] } : null;
    const radius = Number.parseFloat(a.radius) || 0;
    const gradient = a.gradient?.match(/^linear-gradient\((?:(\d+(?:\.\d+)?)deg,\s*)?(.+)\)$/u);
    const pairs = gradient && [...gradient[2].matchAll(/(rgba?\([^)]+\))(?:\s+(\d+(?:\.\d+)?)%)?/gu)];
    const stops = pairs?.length > 1 ? pairs.map(([, value, pct], i) => [
      cssPaint(value), pct === undefined ? i / (pairs.length - 1) : Number(pct) / 100,
    ]) : null;
    return { fills: stops?.length >= 2 && stops.every(([color, position], index) => color && position >= 0 && position <= 1
      && (index === 0 || position >= stops[index - 1][1]))
      ? { type: 'GRADIENT_LINEAR', angle: Number(gradient[1] || 180) - 90, stops } : cssPaint(a.fill),
    ...(shadow ? {shadow} : {}), ...(stroke ? { stroke, strokeWeight: a.borderWidth || 1, strokeAlign: 'INSIDE' } : {}), ...(radius ? { cornerRadius: radius } : {}) };
  };
  return {
    type: 'FRAME', name, x: left, y: 0, width, height, fills: [cssPaint(layout.rootFill) || cssPaint(layout.fill) || '#0A0A0B',...radialBackground(layout)], clipsContent: true,
    children: layout.regions.filter(({ box }) => box[2] > 0 && box[3] > 0).map(({ id, box, appearance, controls }) => fitCssGradient({
      type: 'FRAME', name: REGION_NAMES[id] || id, ...position(box), ...paint(appearance), clipsContent: true,
      children: controls.filter(({ box: area }) => area[2] > 0 && area[3] > 0).map(({ label, kind, box: area, appearance: style, textOffset, fragments, svgSource, decoration = [] }, i) => {
        if(svgSource)return {type:'FRAME',name:label,...position(area,box),...paint(style),clipsContent:true,
          children:[{type:'FRAME',name:'Векторная геометрия',x:0,y:0,width:area[2],height:area[3],svgSource}]};
        const isCentered = style.align === 'center' || kind === 'button' && style.align !== 'left';
        const fs = Math.min(48, Math.max(8, style.px || 12));
        const pad = isCentered ? 0 : Math.min(style.paddingLeft || 0, Math.max(0, area[2] - 1));
        return fitCssGradient({ type: 'FRAME', name: id === 'toolbar' ? 'Элемент ' + (i + 1) + ' · ' + kind : (i + 1) + ' · ' + label.slice(0, 48), ...position(area, box),
          ...paint(style), ...(style.opacity < 1 ? { opacity: style.opacity } : {}), clipsContent: true,
          children: [...decoration.flatMap(d => editableDecoration(d,style)), ...(kind === 'box' ? [] : (fragments || [{ text: label.slice(0, 80), x: textOffset?.[0] ?? pad,
            y: textOffset?.[1] ?? Math.max(0, Math.round((area[3] - fs * 1.2) / 2)), width: area[2] - (textOffset?.[0] ?? pad) }])
            .map((part, index) => ({
            type: 'TEXT', name: 'Текст' + (fragments ? ' ' + (index + 1) : ''), characters: (style.transform === 'uppercase' ? part.text.toUpperCase() : part.text),
            x: part.x, y: part.y, width: Math.max(1, part.width + (fragments ? 2 : 0)),
            ...(style.vertical ? { rotation: -90, x: area[2] / 2 + fs / 2, y: fs * 0.7, width: Math.max(1, area[3] - fs), textAutoResize: 'HEIGHT' } : {}),
            color: cssPaint(style.color) || '#ECECEE', ...editableFont(style.font, style.weight, fonts), fontSize: fs, letterSpacing: style.spacing || 0,
            ...(style.line ? { lineHeight: style.line } : {}),
            textAlign: isCentered && !textOffset ? 'CENTER' : 'LEFT',
          }))) ] });
      }).concat(appearance.bottomEdge?.width > 0 ? [{ type:'RECTANGLE',name:'Нижняя граница',x:0,y:box[3]-appearance.bottomEdge.width,
        width:box[2],height:appearance.bottomEdge.width,fills:cssPaint(appearance.bottomEdge.color) }] : []),
    })), // регионы окна
  };
}

// Ограничиваем ремонт собственными узлами панели внутри уже подтверждённого фрейма.
async function reconcileToolbar(frame, frameId, scope, session, read, schemas) {
  const expected = frame.children.find(n => n.name === REGION_NAMES.toolbar);
  const tree = await read(frameId, 2);
  const bars = tree.node?.children?.filter(n => n.name === expected?.name);
  if (!expected || bars?.length !== 1) throw new Error('Панель не найдена однозначно.');
  const bar = (await read(bars[0].id, 4)).node;
  const offsets = verifiedTextOffsets(frameId);
  const updates = [], additions = [];
  function walk(parent, specs) {
    for (const wanted of specs) {
      const named = parent.children?.filter(n => n.name === wanted.name);
      if (!named?.length) { additions.push({ parent_id: parent.id, nodes: [wanted] }); continue; }
      const node = named[0];
      if (named.length !== 1 || node.type !== wanted.type) throw new Error('Неоднозначный слой: ' + wanted.name);
      const offset = offsets[node.id];
      if (wanted.type === 'TEXT' && offset?.signature === textSignature(wanted) && node.text === wanted.characters) {
        wanted.x = offset.x;
        wanted.y = offset.y;
      }
      const changed = ['x','y','width','height'].some(k => Number.isFinite(wanted[k]) && Math.abs(wanted[k] - node[({width:'w',height:'h'})[k] || k]) > 1)
        || (wanted.characters !== undefined && wanted.characters !== node.text);
      if (changed) {
        const { type, children, ...props } = wanted;
        updates.push({node_id: node.id, props});
      }
      if (wanted.children?.length) walk(node, wanted.children);
    }
  }
  walk(bar, expected.children);
  const apply = async (tool, args) => {
    const schema = schemas.find(t => t.name === tool)?.inputSchema;
    const checked = await prepareFigmaWrite({ tool, args, schema, scope, session, read, asIsFrame: frame.name });
    await callFigma(tool, checked.args);
  };
  if (updates.length) await apply('figma_update', { updates });
  for (const addition of additions) await apply('figma_create', addition);
  return updates.length + additions.length;
}

export async function atlasFrameInventory(destination,owner){
  const session=await callFigma('figma_session');
  if(session.file!==destination.file)throw new Error('Изменился документ атласа.');
  const index=await callFigma('figma_tree',{depth:0}),page=index.pages.find(p=>p.name===destination.page);
  const tree=await callFigma('figma_tree',{node_id:page.id,depth:1});
  if(tree.rootPage?.outputOwner!==owner)throw new Error('Изменился владелец страницы атласа.');
  return tree.node?.children || tree.nodes || [];
}

export async function migrateAsIsGradients(project){
  const output=await ownedAsIsPage(project.name),session=await callFigma('figma_session');
  if(session.file!==output.file)throw new Error('Сменился файл Figma.');
  const journal=await invoke('journal_read',{limit:100000});
  const verified=[...new Set(journal.filter(e=>e.type==='verification' && e.source==='rendered-webview' && e.page===output.page && e.status==='ok').flatMap(e=>e.ids || []))];
  return callFigma('figma_local_gradients',{verified,output_scope:{session:session.session,owner:project.name,name:output.page,allowed_names:[output.page]}});
}

export async function ownedAsIsPage(owner) {
  const session = await callFigma('figma_session');
  const index = await callFigma('figma_tree', { depth: 0 });
  const pages = [];
  for (const p of index.pages.filter(p => /^AS[- ]IS\b/iu.test(p.name))) {
    const tree = await callFigma('figma_tree', { node_id:p.id, depth:0 });
    if (tree.file === session.file && tree.rootPage?.id === p.id && tree.rootPage.outputOwner === owner) pages.push(p.name);
  }
  if (!session.session || pages.length !== 1) throw new Error('Не удалось однозначно определить страницу AS-IS проекта.');
  return { file:session.file, page:pages[0] };
}

async function captureAsIs(args, project, session, schema, snapshot) {
  const { ui, layout } = snapshot || {};
  if (!project?.name || session.outputScope !== 3 || !ui?.asIsFrame || !ui.runningVersion
      || layout?.source !== 'rendered-webview' || !layout.regions?.length
      || !layout.viewport?.every((n) => Number.isInteger(n) && n > 0) || !/^AS[- ]IS\b/iu.test(args.page)) {
    throw new Error('Рабочий экран, совместимый мост и страница AS-IS должны быть доступны одновременно.');
  }
  const { db } = await readDb(project.path || 'project:' + project.name);
  const receipt = db.approvedWork?.findLast((row) => row.outputPages?.includes(args.page) && /\bas[- ]is\b/iu.test(row.prompt));
  if (!receipt) throw new Error('В проекте нет согласования для этой страницы AS-IS.');
  const tool = 'figma_create';
  const read = (nodeId, depth = 1) => callFigma('figma_tree', { ...(nodeId ? { node_id: nodeId } : {}), depth });
  const index = await read();
  const pages = index.pages?.filter(({ name }) => name === args.page);
  if (pages?.length !== 1) throw new Error('Согласованная страница AS-IS не найдена однозначно.');
  const pageTree = await read(pages[0].id);
  const content = pageTree.node?.children || pageTree.nodes;
  if (pageTree.rootPage?.outputOwner !== project.name || !Array.isArray(content) || pageTree.more || pageTree.node?.more) {
    throw new Error('Невозможно подтвердить владельца и состав страницы AS-IS.');
  }
  if (!session.stableAsIs) throw new Error('Для обновления одного фрейма на размер нужен актуальный StreamXR Bridge.');
  if(!['1920×1080','2560×1440'].includes(layout.viewport.join('×')) && !project.customAsIsSize?.every((n,i)=>n===layout.viewport[i]))throw new Error('Для AS-IS требуется Full HD или QHD. Открой стандартный размер перед отрисовкой.');
  const name = ui.asIsFrame + ' · ' + layout.viewport.join('×');
  const existing = content.find((node) => node.name === name);
  const left = existing?.x ?? (content.length ? Math.max(...content.map(({ x, w }) => x + w)) + 96 : 0);
  const families = [...new Set(layout.regions.flatMap(r => r.controls.flatMap(c => c.appearance.font.split(',').map(s => s.trim().replace(/["']/gu, ''))))
    .filter(f => f && !['sans-serif','serif','monospace','system-ui','ui-monospace'].includes(f)))];
  const fonts = [];
  for (const family of families) {
    const key=session.session+'/'+family;
    if (!fontCatalog.has(key)) fontCatalog.set(key,(await callFigma('figma_info',{fonts:family})).fonts || []);
    fonts.push(...fontCatalog.get(key));
  }
  const frame = renderedAsIsFrame(layout, name, left, fonts);
  for(const area of layout.scrollAreas || []){
    const [x,y,width,height]=area.box;
    const strips=area.parts.map(part=>{
      const inner=renderedAsIsFrame({...layout,regions:part.regions},'Содержимое',-part.clip[0],fonts);
      inner.y=-part.clip[1];
      return {type:'FRAME',name:'Участок '+part.top,x:0,y:part.top,width,height:part.count,clipsContent:true,children:[inner]};
    });
    frame.children.push({type:'FRAME',name:'Прокрутка · '+area.label,x,y,width,height,clipsContent:true,overflowDirection:'VERTICAL',children:strips});
  }
  frame.y = existing?.y ?? 0;
  const scope = { owner: project.name, name: args.page, session: session.session, allowed_names: [args.page], source_pages: [] };
  const publicArgs = { page_name: args.page, nodes: [frame] };
  const checked = await prepareFigmaWrite({ tool, args: publicArgs, schema, scope, session, read, asIsFrame: name });
  const audit = (type, values) => invoke('journal_append', { event: {
    type, t: Date.now(), connector: 'figma_bridge', tool, page: args.page, source: 'rendered-webview',
    workKey: receipt.key, uiState: ui.uiState, ...values,
  } });
  const repairs = checked.existingFrame?.asisRevision===ui.runningVersion && args.cacheRun ? await reconcileToolbar(frame, checked.existingFrame.id, scope, session, read, await invoke('figma_tools')) : 0;
  if (repairs) await audit('figma_repair', { status: 'applied', repairs });
  if (!checked.existingFrame) await audit('figma_dispatch', { status: 'pending' });
  let result;
  {
    const hash=[...new Uint8Array(await crypto.subtle.digest('SHA-256',new TextEncoder().encode(JSON.stringify({layoutRevision:2,frame:{...frame,x:0,y:0}}))))].map(b=>b.toString(16).padStart(2,'0')).join('');
    try { result = await callFigma('figma_render_asis',{output_scope:scope,page_id:pages[0].id,base:ui.asIsFrame,frame,hash,revision:ui.runningVersion}); }
    catch (error) {
      if (!/не вернул результат/iu.test(String(error))) throw error;
      const live=await callFigma('figma_session');
      if (live.session!==session.session || live.file!==session.file) throw error;
      const actual=await read(pages[0].id,1);
      const frames=(actual.node?.children || actual.nodes || []).filter(n=>n.type==='FRAME' && n.name===name && n.w===layout.viewport[0] && n.h===layout.viewport[1]);
      if (actual.rootPage?.outputOwner!==project.name || frames.length!==1) throw error;
      result={existing:[{id:frames[0].id,name}]};
    }
  }
  const proof = await verifyFigmaWrite(tool, publicArgs, JSON.stringify(result), { scope, session }, read, { observablesOnly: true });
  const artifact = proof.ok ? await callFigma('figma_shot', { node_id: proof.confirmed[0], scale: 1 }, project.path,args.cacheRun,true) : '';
  await audit('verification', { status: proof.ok ? 'ok' : 'unverified', ids: proof.confirmed, result: proof.detail, artifact });
  return { ...proof, file: session.file, page: args.page, frame: name, size: layout.viewport.join('×'),
    regions: frame.children.length, export: artifact, repairs, reused: Boolean(checked.existingFrame) };
}

async function callFigma(tool, args = {}, projectRoot, cacheRun, temporary = false, targetFile) {
  let result;
  try{result=await invoke('figma_call', { tool, arguments: args, projectRoot,cacheRun,temporary,targetFile });}
  catch(error){throw new Error(tool+' · '+String(error));}
  if (tool === 'figma_shot') return result;
  const parsed = jsonObject(result);
  if (!parsed) throw new Error('Мост Figma вернул неполный ответ.');
  return parsed;
}

export async function checkFigmaAction() {
  const session = await callFigma('figma_session');
  if (!session.canonicalStreamDS || !session.independentTextRead) throw new Error('Откройте оригинал Stream DS с обновлённым Bridge.');
  const scope = {file_key: session.fileKey, session: session.session, page_id: session.page};
  const target = await callFigma('figma_practice_target', {...scope, action: 'open'});
  const readText = (args) => callFigma('figma_read_text', args);
  try {
    const initial = await readText({...scope, node_ids: [target.id]});
    const edit = {...scope, node_id: target.id, before: 'Проверка начата', after: 'Результат подтверждён'};
    if (initial.rows?.[0]?.characters !== edit.before) throw new Error('Исходный текст изменился.');
    const result = await callFigma('figma_ds_text', edit);
    const verify = receipt => verifyFigmaWrite('figma_ds_text', edit, JSON.stringify(receipt), {page: {id: scope.page_id}}, null, {readText});
    if (!result.changed || !(await verify(result)).ok) throw new Error('Правка не подтверждена повторным чтением.');
    const repeat = await callFigma('figma_ds_text', edit);
    if (repeat.changed || !(await verify(repeat)).ok) throw new Error('Повтор изменил результат.');
    return 'Текст слоя ' + target.id + ' проверен. Повтор сохранил результат. Учебный слой удалён.';
  } finally {
    await callFigma('figma_practice_target', {...scope, action: 'close', node_id: target.id});
  }
}

export async function pruneAsIsCopies(project, destination, base, evidence) {
  const session=await callFigma('figma_session');
  if (!session.stableAsIs || session.file!==destination.file) throw new Error('Сменился документ AS-IS.');
  const page=(await callFigma('figma_tree',{depth:0})).pages.find(p=>p.name===destination.page);
  const read=()=>callFigma('figma_tree',{node_id:page.id,depth:1});
  const tree=await read();
  const nodes=tree.node?.children || tree.nodes;
  if (!nodes || tree.rootPage?.outputOwner!==project.name || nodes.length>=100 || tree.node?.more) throw new Error('Неполная страница AS-IS.');
  const journal=await invoke('journal_read',{limit:100000});
  const owned=new Set(journal.filter(e=>e.type==='verification' && e.source==='rendered-webview' && e.page===destination.page && e.status==='ok').flatMap(e=>e.ids || []));
  const exact=new Set(journal.filter(e=>e.tool==='toolbar_review').flatMap(e=>{try{const r=JSON.parse(e.result);return r.exact?[r.frame]:[]}catch{return []}}));
  if(Array.isArray(base)){
    const removed=[],preserved=[];
    for(const screen of new Set(base)){
      if(!nodes.some(n=>n.name.startsWith(screen+' · ') && / · \d+\.\d+\.\d+$/u.test(n.name) && owned.has(n.id)))continue;
      const result=await pruneAsIsCopies(project,destination,screen,evidence);
      removed.push(...result.removed);preserved.push(...result.preserved);
    }
    return {removed,preserved};
  }
  const groups=[];
  const stem=base+' · ';
  const sizes=new Map();
  for(const node of nodes) {
    if(node.type!=='FRAME' || !owned.has(node.id) || !node.name.startsWith(stem))continue;
    const suffix=node.name.slice(stem.length);
    const size=node.w+'×'+node.h;
    if (!(suffix===size && node.asisRevision) && !/^(?:\d+×\d+ · )?\d+\.\d+\.\d+$/u.test(suffix))continue;
    if(!sizes.has(size))sizes.set(size,[]);sizes.get(size).push(node);
  }
  for(const [size,list] of sizes) {
    const stable=list.find(n=>n.name===stem+size && n.asisRevision);
    const keep=stable || list.find(n=>exact.has(n.id)) || [...list].sort((a,b)=>b.name.split(' · ').pop().localeCompare(a.name.split(' · ').pop(),'en',{numeric:true}))[0];
    if(stable && !evidence.includes(stable.id)) continue;
    const old=list.filter(n=>n.id!==keep.id && !exact.has(n.id)).map(n=>({id:n.id,name:n.name}));
    if(old.length)groups.push({keep:keep.id,name:keep.name,old});
  }
  if(!groups.length)return {removed:[],preserved:[]};
  const out=await callFigma('figma_prune_asis',{output_scope:{session:session.session,owner:project.name,name:page.name,allowed_names:[page.name]},page_id:page.id,base,groups});
  const after=await read(), ids=new Set((after.node?.children||after.nodes||[]).map(n=>n.id));
  if(groups.some(g=>!ids.has(g.keep)) || out.removed.some(id=>ids.has(id)))throw new Error('Уборка фреймов не подтверждена перечитыванием.');
  return out;
}

export async function findAsIsFrame(ui, owner) {
  const session = await callFigma('figma_session');
  if (!owner || !session.session || !ui.asIsFrame) throw new Error('Нужны открытые проект, экран и сеанс Figma.');
  const read = (args) => callFigma('figma_tree', args);
  const index = await read({ depth: 0 });
  const matches = [];
  const prefix = ui.asIsFrame + ' · ';
  for (const page of index.pages.filter(p => /^AS[- ]IS\b/iu.test(p.name))) {
    const tree = await read({ node_id: page.id, depth: 1 });
    if (tree.file !== session.file || tree.rootPage?.id !== page.id) throw new Error('Страница Figma изменилась.');
    if (tree.rootPage.outputOwner !== owner) continue;
    const children = tree.node?.children || tree.nodes;
    if (!children || tree.node?.more || tree.nodes?.length >= 100) throw new Error('Неполное дерево страницы AS-IS.');
    for (const frame of children) {
      if (frame.type !== 'FRAME' || !frame.name.startsWith(prefix)) continue;
      if (frame.w !== ui.viewport[0] || frame.h !== ui.viewport[1]) continue;
      const stable = frame.name===prefix+ui.viewport.join('×') && !!frame.asisRevision;
      const version = stable ? frame.asisRevision : frame.name.slice(prefix.length).replace(/^\d+×\d+ · /u, '');
      if (/^\d+\.\d+\.\d+$/u.test(version) && version.localeCompare(ui.runningVersion, 'en', { numeric: true }) <= 0)
        matches.push({ page: page.name, pageId: page.id, frameId: frame.id, frame: frame.name, version, stable });
    }
  }
  matches.sort((a, b) => Number(b.stable)-Number(a.stable) || b.version.localeCompare(a.version, 'en', { numeric: true }));
  const best = matches[0];
  if (!best || (best.stable===matches[1]?.stable && best.version === matches[1]?.version)) throw new Error('Для состояния ' + ui.uiState + ' нет однозначного фрейма.');
  const tree = await read({ node_id: best.frameId, depth: 4 });
  const end = await callFigma('figma_session');
  if (end.session !== session.session || tree.file !== session.file || tree.rootPage?.id !== best.pageId
      || tree.node?.name !== best.frame || !tree.node.children?.length) throw new Error('Состав редактируемого фрейма не подтверждён.');
  const bar=tree.node.children.find(n=>n.name===REGION_NAMES.toolbar);
  let toolbar=bar;
  if (bar && session.inspectAppearance===1) {
    const details=await read({node_id:bar.id,depth:2,appearance:true});
    if (details.rootPage?.id!==best.pageId || details.node?.id!==bar.id || details.file!==session.file) throw new Error('Изменилась панель Figma.');
    toolbar=details.node;
  }
  function layerText(node) {
    const texts = [], pending = [node];
    let complete = true;
    while (pending.length) {
      const item = pending.pop();
      if (item.more || item.childCount || item.text?.length >= 80) complete = false;
      if (item.text) texts.push(item.text);
      pending.push(...[...(item.children || [])].reverse());
    }
    return { texts, complete };
  }
  return { ...best, document: session.file, session: session.session, view: ui.view, state: ui.uiState, runningVersion: ui.runningVersion,
    width: tree.node.w, height: tree.node.h, toolbarId:toolbar?.id, inspectAppearance:!!toolbar?.style, toolbarItems: (toolbar?.children || []).filter(n => n.type === 'FRAME').map(n => ({ id:n.id, name: n.name, box: n.box || [n.x,n.y,n.w,n.h], style:n.style, textNodes:(n.children || []).filter(t => t.type === 'TEXT' && t.name.startsWith('Текст')).map(t => ({ id:t.id,name:t.name,characters:t.text,x:t.box?.[0] ?? t.x,y:t.box?.[1] ?? t.y,style:t.style })), ...layerText(n) })),
    layers: tree.node.children.map(n => ({ name: n.name, type: n.type, box: [n.x, n.y, n.w, n.h], controls: n.children?.length ?? n.childCount, ...layerText(n) })) };
}

// ID узла и исходные метрики защищают сохранённое выравнивание от переноса на другое состояние.
function verifiedTextOffsets(frameId) {
  return JSON.parse(localStorage.getItem('streamxr.asis.text.' + frameId) || '{}');
}
function textSignature(text) {
  return JSON.stringify([text.characters,text.x,text.y,text.width,text.fontSize,text.lineHeight,text.letterSpacing,text.textAlign]);
}

export async function refineToolbar(report, layout, project, cacheRun) {
  const found = report.found;
  const panel = renderedAsIsFrame(layout, found.frame, 0, []).children.find(n => n.name === REGION_NAMES.toolbar);
  const ratio = report.reference.width / found.width;
  const changes = [], restore = [], groups = new Map(), signatures = new Map();
  for (const layer of found.toolbarItems) {
    const metrics = report.difference.byRegion?.find(r => r.region === 'toolbar/' + layer.name);
    const spec = panel?.children.find(n => n.name === layer.name);
    if (!metrics?.textShift || !spec || !layer.textNodes.length) continue;
    for (const text of layer.textNodes) {
      const original = spec.children.find(n => n.name === text.name && n.type === 'TEXT');
      if (!original || Math.abs(text.x-original.x)>0.51 || Math.abs(text.y-original.y)>0.51) continue;
      restore.push({node_id:text.id,props:{x:original.x,y:original.y}});
      changes.push({node_id:text.id,props:{x:original.x+metrics.textShift[0]/ratio,y:original.y+metrics.textShift[1]/ratio}});
      groups.set(text.id,layer.name);
      signatures.set(text.id,textSignature(original));
    }
  }
  const background=report.difference.toolbarBackground;
  const canFit=found.toolbarId && background?.length===2 && panel?.fills?.type==='GRADIENT_LINEAR' && panel.fills.angle===90;
  if (!changes.length && !canFit && !found.inspectAppearance) return { ...report, adjusted:0 };
  const read=(nodeId,depth=1)=>callFigma('figma_tree',{...(nodeId?{node_id:nodeId}:{}),depth});
  const session=await callFigma('figma_session');
  if (session.session !== found.session || session.file !== found.document) throw new Error('Сеанс Figma изменился.');
  const scope={owner:project.name,name:found.page,session:session.session,allowed_names:[found.page],source_pages:[]};
  const schema=(await invoke('figma_tools')).find(t=>t.name==='figma_update').inputSchema;
  const apply=async updates=>{
    const checked=await prepareFigmaWrite({tool:'figma_update',args:{updates},schema,scope,session,read,asIsFrame:found.frame});
    await callFigma('figma_update',checked.args);
  };
  const measure=async()=>{
    const candidate=await exportAsIsFrame(found,project.path,ratio,cacheRun);
    const difference=await invoke('asis_compare',{reference:report.reference.file,candidate,projectRoot:project.path,regions:report.regionsPx});
    return {...report,candidate,difference};
  };
  const count=(r,name)=>r.difference.byRegion.find(entry=>entry.region===name)?.changed;
  let keep=false, tested, appliedItems=[];
  if (changes.length) try {
    await apply(changes);
    tested=await measure();
    const improved=name=>count(tested,name)<count(report,name);
    appliedItems=[...new Set(groups.values())].filter(name=>improved('toolbar/'+name));
    const rejected=restore.filter(u=>!appliedItems.includes(groups.get(u.node_id)));
    if (rejected.length && appliedItems.length) {
      await apply(rejected);
      tested=await measure();
    }
    keep=appliedItems.length>0 && tested.difference.changedPixels<report.difference.changedPixels
      && improved('toolbar') && appliedItems.every(name=>improved('toolbar/'+name));
  } finally { if (!keep) await apply(restore); }
  if (keep) {
    const offsets=verifiedTextOffsets(found.frameId);
    for (const change of changes) if (appliedItems.includes(groups.get(change.node_id))) {
      offsets[change.node_id]={signature:signatures.get(change.node_id),...change.props};
    }
    localStorage.setItem('streamxr.asis.text.' + found.frameId,JSON.stringify(offsets));
  }
  let final=changes.length ? (keep ? tested : await measure()) : report;
  const textResult=final;
  let backgroundApplied=false;
  if (canFit) {
    const key='streamxr.asis.fill.'+found.frameId;
    const previous=JSON.parse(localStorage.getItem(key) || 'null') || panel.fills;
    const fills={type:'GRADIENT_LINEAR',angle:90,stops:[[background[0],0],[background[1],1]]};
    if (JSON.stringify(previous)!==JSON.stringify(fills)) {
      const change=async fill=>apply([{node_id:found.toolbarId,props:{fills:fill}}]);
      try {
        await change(fills);
        const trial=await measure();
        if (trial.difference.changedPixels<final.difference.changedPixels && count(trial,'toolbar')<count(final,'toolbar')) {
          localStorage.setItem(key,JSON.stringify(fills));
          backgroundApplied=true;
          final=trial;
        }
      } finally { if (!backgroundApplied) await change(previous); }
      if (!backgroundApplied) final=await measure();
    }
  }
  let badgeTrial;
  const badge=found.toolbarItems.find(layer=>layer.textNodes.some(n=>n.characters==='👍') && layer.textNodes.some(n=>n.characters==='👎'));
  if (badge?.style) {
    const region='toolbar/'+badge.name;
    const row=(proof,name)=>proof.difference.byRegion.find(r=>r.region==='badge/'+name);
    const snapshot=proof=>({changed:count(proof,region),up:row(proof,'👍')?.changed,down:row(proof,'👎')?.changed});
    badgeTrial={name:badge.name,before:snapshot(final),steps:[]};
    const attempt=async(label,changes,undo,eligible=()=>true)=>{
      const start=final;
      const step={label,before:snapshot(start),accepted:false};
      try {
        await apply(changes);
        const trial=await measure();
        step.measured=snapshot(trial);
        if (step.measured.changed<step.before.changed && eligible(step) && trial.difference.changedPixels<start.difference.changedPixels) {
          final=trial;
          step.accepted=true;
        }
      } catch(error) {step.reason=String(error).slice(0,220);}
      finally { if (!step.accepted) {await apply(undo); final=await measure();} }
      badgeTrial.steps.push(step);
    };
    const calibrated={},original={};
    for (const [part,styleKey,property] of [['fill','fills','fills'],['border','strokes','stroke']]) {
      const sample=row(final,part);
      const paint=badge.style[styleKey]?.[0];
      if (paint?.type!=='SOLID' || paint.opacity!==1 || !sample?.palette || sample.palette.votes*5<sample.pixels) continue;
      const {reference,candidate}=sample.palette;
      const rgb=['r','g','b'].map(c=>Math.round(paint.color[c]*255));
      const next=rgb.map((v,i)=>Math.max(0,Math.min(255,v+Math.round((reference[i]-candidate[i])/badge.style.opacity))));
      const hex=values=>'#'+values.map(v=>v.toString(16).padStart(2,'0')).join('');
      if (hex(next)!==hex(rgb)) {calibrated[property]=hex(next);original[property]=hex(rgb);}
      badgeTrial[part]={reference,candidate};
    }
    if (Object.keys(calibrated).length) await attempt('Цвет заливки и обводки',[{node_id:badge.id,props:calibrated}],[{node_id:badge.id,props:original}]);
    if (badge.style.opacity<0.999 && badgeTrial.fill && badgeTrial.border && badge.style.fills?.[0]?.type==='SOLID' && badge.style.strokes?.[0]?.type==='SOLID') {
      const hex=rgb=>'#'+rgb.map(v=>Math.round(v).toString(16).padStart(2,'0')).join('');
      const source=key=>hex(['r','g','b'].map(c=>badge.style[key][0].color[c]*255));
      const restored=badgeTrial.steps[0]?.accepted?calibrated:{};
      const updates=[{node_id:badge.id,props:{opacity:1,fills:hex(badgeTrial.fill.reference),stroke:hex(badgeTrial.border.reference)}}];
      const undo=[{node_id:badge.id,props:{opacity:badge.style.opacity,fills:restored.fills || source('fills'),stroke:restored.stroke || source('strokes')}}];
      for(const node of badge.textNodes){
        updates.push({node_id:node.id,props:{opacity:(node.style?.opacity ?? 1)*badge.style.opacity}});
        undo.push({node_id:node.id,props:{opacity:node.style?.opacity ?? 1}});
      }
      await attempt('Цвет после наложения на фон Windows',updates,undo);
    }
    const emojiFont=(await callFigma('figma_info',{fonts:'Segoe UI Emoji'})).fonts?.find(f=>f.family==='Segoe UI Emoji' && f.styles.includes('Regular'));
    if (emojiFont) {
      const glyphs=badge.textNodes.filter(n=>/^[👍👎]\uFE0F?$/u.test(n.characters) && n.style?.font && n.style.font.family!==emojiFont.family);
      for (const glyph of glyphs) {
        const old=glyph.style.font;
        const key=glyph.characters.startsWith('👍')?'up':'down';
        await attempt(glyph.characters+' · '+emojiFont.family,[{node_id:glyph.id,props:{fontFamily:emojiFont.family,fontStyle:'Regular'}}],
          [{node_id:glyph.id,props:{fontFamily:old.family,fontStyle:old.style,...(old.variationSettings?{fontAxes:old.variationSettings}:{})}}],
          s=>s.measured[key]<s.before[key]);
      }
    }
    badgeTrial.after=snapshot(final);
  }
  let fontTrial;
  const styles=found.toolbarItems.flatMap(layer=>layer.textNodes.map(text=>text.style?.font).filter(Boolean));
  const control=report.toolbarItems.find(item=>Number(item.cssWeight)>=700 && item.name.endsWith('button'));
  const text=found.toolbarItems.find(layer=>layer.name===control?.name)?.textNodes[0];
  const original=text?.style?.font;
  const primary=control?.cssFont.split(',')[0].trim().replace(/["']/gu,'');
  const variable=styles.find(font=>font.family===primary && Number.isFinite(font.variationSettings?.wght));
  if (session.variableFaces && original && variable && (original.family!==primary || original.variationSettings?.wght!==Number(control.cssWeight))) {
    const region='toolbar/'+control.name;
    const fontProps=font=>({fontFamily:font.family,fontStyle:font.style,...(font.variationSettings?{fontAxes:font.variationSettings}:{})});
    const proposed={...variable,variationSettings:{...variable.variationSettings,wght:Number(control.cssWeight)}};
    const setFont=font=>apply([{node_id:text.id,props:fontProps(font)}]);
    let accepted=false;
    fontTrial={label:control.label,old:original,requested:proposed,before:count(final,region)};
    try {
      await setFont(proposed);
      const observed=await callFigma('figma_tree',{node_id:text.id,depth:0,appearance:true});
      fontTrial.actual=observed.node?.style?.font;
      if (observed.rootPage?.id!==found.pageId || observed.node?.id!==text.id || fontTrial.actual?.family!==primary || fontTrial.actual.variationSettings?.wght!==Number(control.cssWeight)) throw new Error('Фактическое начертание кнопки не подтверждено.');
      const trial=await measure();
      fontTrial.after=count(trial,region);
      if (fontTrial.after<fontTrial.before && count(trial,'toolbar')<count(final,'toolbar') && trial.difference.changedPixels<final.difference.changedPixels) {
        accepted=true;
        final=trial;
        final.toolbarItems=final.toolbarItems.map(item=>item.name===control.name?{...item,figmaFonts:[fontTrial.actual]}:item);
      }
    } catch (error) { fontTrial.reason=String(error).slice(0,250); }
    finally { if (!accepted) await setFont(original); }
    fontTrial.accepted=accepted;
    if (!accepted) final=await measure();
  }
  return {...final,fontTrial,badgeTrial,adjusted:keep?appliedItems.length:0,appliedItems:keep?appliedItems:[],attempted:new Set(groups.values()).size,
    backgroundApplied, beforeBackground:count(textResult,'toolbar'),baseline:report.difference.changedPixels,baselinePanel:count(report,'toolbar'),tested:tested?.difference.changedPixels};
}

export async function exportAsIsFrame(found, projectRoot, scale = 1, cacheRun) {
  const session = await callFigma('figma_session');
  if (session.file !== found.document || session.session !== found.session) throw new Error('Сменился документ Figma.');
  const output = await callFigma('figma_shot', { node_id: found.frameId, scale }, projectRoot,cacheRun,true);
  const file = String(output).match(/[^\\/:*?"<>|]+\.png(?=\s*\(|$)/iu)?.[0]?.trim();
  if (!file) throw new Error('Мост не подтвердил экспорт PNG.');
  return file;
}

function instanceTextUpdates(root, labels) {
  const updates = [];
  const seen = new Set();
  for (const { path, before, value } of labels) {
    let node = root;
    let insideInstance = false;
    for (const name of path) {
      const matches = node?.children?.filter((child) => child.name === name) || [];
      if (matches.length !== 1) throw new Error('Подпись не найдена однозначно: ' + path.join(' / '));
      [node] = matches;
      insideInstance ||= node.type === 'INSTANCE';
    }
    if (!insideInstance || node.type !== 'TEXT' || seen.has(node.id)
        || (node.text !== before && node.text !== value)) {
      throw new Error('Исходный текст экземпляра изменился: ' + path.join(' / '));
    }
    seen.add(node.id);
    if (node.text !== value) updates.push({ node_id: node.id, props: { characters: value } });
  }
  return updates;
}

export async function runFigmaAction(action, args, project, snapshot) {
  const creatingPage = action === 'figma_page_approved';
  const linking = action === 'figma_link_approved';
  const tool = action === 'figma_read' ? args.tool : linking ? 'figma_update' : 'figma_create';
  if (action === 'figma_read' && !READ_TOOLS.has(tool)) throw new Error('Инструмент записи недоступен для чтения.');
  const session = await callFigma('figma_session', {}, undefined, undefined, false, action === 'figma_read' ? args.file : undefined);
  if (!session.session || !sameFigmaDocumentName(args.file, session.file)) {
    throw new Error('В Figma открыт другой документ или не подтверждена связь с плагином.');
  }
  if (action !== 'figma_read' && /^stream ds$/iu.test(args.file.trim()) && !session.canonicalStreamDS) {
    throw new Error('Bridge должен подтвердить оригинал Stream DS. Откройте его и проверьте версию плагина.');
  }
  const tools = await invoke('figma_tools');
  const schema = tools.find(({ name }) => name === tool)?.inputSchema;
  if (!schema) throw new Error('Инструмент Figma недоступен.');
  if (action === 'figma_capture_asis') return captureAsIs(args, project, session, schema, snapshot);
  if (action === 'figma_read') {
    const invalid = toolArgumentsError(schema, args.arguments, true);
    if (invalid) throw new Error(invalid);
    return tool === 'figma_session' ? session : callFigma(tool, args.arguments, project?.path, undefined, false, 'session:' + session.session);
  }

  if (!project?.name || session.outputScope !== 3) {
    throw new Error('Требуются активный проект и StreamXR Bridge с областью записи.');
  }
  if (!creatingPage && !linking && (args.frame.type !== 'FRAME' || !args.frame.name?.trim())) {
    throw new Error('Укажите один верхнеуровневый фрейм с именем.');
  }
  const root = project.path || 'project:' + project.name;
  const approved = await readCurrentApprovedWork(root);
  const receipt = approved?.receipt;
  const progress = receipt && await readApprovedProgress(receipt, root);
  const step = progress?.find(({ id }) => id === args.task);
  const pages = receipt?.outputPages?.length ? receipt.outputPages : extractFigmaOutputPages(receipt?.prompt);
  const criterion = step && stepCriterion(receipt, step);
  const ownPage = criterion && (stepDestinations(criterion, pages).includes(args.page)
    || (pages.length === 1 && criterion.includes('«' + args.page + '»')));
  if (!step || approved.current.id !== step.id || !['todo', 'doing'].includes(step.status) || step.waiting.length
      || !pages.includes(args.page) || !ownPage
      || !/figma|фигм/iu.test(criterion)
      || !(creatingPage ? /страниц/iu : linking ? /переход|клик|навигац/iu : /фрейм|макет|экран/iu).test(criterion)) {
    throw new Error('Активный согласованный шаг не разрешает эту операцию на указанной странице.');
  }
  const read = (nodeId, depth = 1) => callFigma('figma_tree', { ...(nodeId ? { node_id: nodeId } : {}), depth });
  const index = await read();
  const scope = {
    owner: project.name, name: args.page, session: session.session, allowed_names: [args.page],
    ...(session.canonicalStreamDS ? { file_key: session.fileKey } : {}),
    source_pages: (index.pages || []).filter(({ name }) => sourcePageRole(name, project.name) === 'library'
      && (!/streamxr|стрим/iu.test(project.name) || /стрим|stream/iu.test(name)))
      .map(({ id }) => id),
  };
  if (receipt.binding) {
    const b=receipt.binding;
    if(b.id!==step.id || b.fileKey!==session.fileKey || b.page!==args.page || !session.canonicalStreamDS ||
       index.pages?.filter(p=>p.name===args.page).length!==1 || !index.pages.some(p=>p.id===b.pageId && p.name===args.page))
      throw Error('Привязка страницы изменилась.');
    if(creatingPage) scope.adopt_id=b.pageId;
  }
  if (creatingPage) {
    const target = 'session:' + session.session;
    const result = await callFigma('figma_page', {
      action: 'create', name: args.page, output_scope: scope,
    }, project.path, undefined, false, target);
    const after = await callFigma('figma_inspect', { operation: 'pages' }, project.path, undefined, false, target);
    const matches = after.pages.filter(p => p.name === args.page);
    if (matches.length !== 1 || matches[0].id !== result.current_id || after.current !== result.current_id) {
      throw new Error('Страница требует проверки по ID перед повтором.');
    }
    return { page: matches[0], created: result.created, verified: true };
  }
  const publicArgs = linking
    ? { page_name: args.page, updates: args.links.map(({ node_id, destination_id }) => ({
      node_id, props: { prototypeTargetId: destination_id },
    })) }
    : { page_name: args.page, nodes: [args.frame] };
  const checked = await prepareFigmaWrite({ tool, args: publicArgs, schema, scope, session, read });
  if (!checked.page) throw new Error('Сначала создай согласованную страницу через СТРИМ.');
  const target = await read(checked.page.id);
  const topLevel = target.nodes || target.node?.children;
  if (!Array.isArray(topLevel) || target.more || target.node?.more) {
    throw new Error('Не удалось подтвердить верхнеуровневые слои страницы.');
  }
  const audit = (type, values) => invoke('journal_append', { event: {
    type, t: Date.now(), connector: 'figma_bridge', tool, workTask: step.id, page: args.page, source: 'external_mcp', ...values,
  } });
  if (linking) {
    const sourceIds = new Set(args.links.map(({ node_id }) => node_id));
    if (sourceIds.size !== args.links.length || args.links.some(({ node_id, destination_id }) =>
      topLevel.some(({ id }) => id === node_id) || !topLevel.some(({ id, type }) => id === destination_id && type === 'FRAME'))) {
      throw new Error('Каждому вложенному элементу нужен один переход к фрейму верхнего уровня на той же странице.');
    }
    await audit('figma_dispatch', { status: 'pending' });
    try {
      const result = await callFigma(tool, checked.args);
      const proof = await verifyFigmaWrite(tool, publicArgs, JSON.stringify(result), { scope, session }, read);
      await audit('verification', { status: proof.ok ? 'ok' : 'unverified', ids: proof.confirmed, result: proof.detail });
      return { ...proof, file: session.file, page: args.page, task: step.id };
    } catch (error) {
      await audit('figma_delivery', { status: 'error', result: String(error).slice(0, 600) });
      throw error;
    }
  }
  const occupied = topLevel.filter(({ name }) => name === args.frame.name);
  if (occupied.length > 1 || occupied.some(({ type }) => type !== 'FRAME')) {
    throw new Error('Имя нового фрейма занято неоднозначным объектом.');
  }
  await audit('figma_dispatch', { status: 'pending' });
  try {
    const result = occupied.length
      ? { existing: [{ id: occupied[0].id, name: occupied[0].name }] }
      : await callFigma(tool, checked.args);
    const proof = await verifyFigmaWrite(tool, publicArgs, JSON.stringify(result), { scope, session }, read, { observablesOnly: true });
    await audit('verification', { status: proof.ok ? 'ok' : 'unverified', ids: proof.confirmed, result: proof.detail });
    let labelsVerified = 0;
    if (proof.ok && args.labels?.length) {
      const frameId = proof.confirmed[0];
      const updates = instanceTextUpdates(await checked.readNode(frameId, checked.page.id, 4), args.labels);
      if (updates.length) {
        const updateTool = 'figma_update';
        const updateArgs = { page_name: args.page, updates };
        const updateSchema = tools.find(({ name }) => name === updateTool)?.inputSchema;
        if (!updateSchema) throw new Error('Мост не поддерживает изменение подписей.');
        const checkedUpdate = await prepareFigmaWrite({ tool: updateTool, args: updateArgs, schema: updateSchema, scope, session, read });
        await audit('figma_dispatch', { tool: updateTool, status: 'pending' });
        await callFigma(updateTool, checkedUpdate.args);
      }
      if (instanceTextUpdates(await checked.readNode(frameId, checked.page.id, 4), args.labels).length) {
        throw new Error('Figma не подтвердила новые подписи экземпляров.');
      }
      labelsVerified = args.labels.length;
      await audit('verification', { tool: 'figma_update', status: 'ok', ids: [frameId], result: 'Подписи экземпляров перечитаны: ' + labelsVerified });
    }
    return { ...proof, labelsVerified, file: session.file, page: args.page, task: step.id, reused: Boolean(occupied.length) };
  } catch (error) {
    await audit('figma_delivery', { status: 'error', result: String(error).slice(0, 600) });
    throw error;
  }
}
