// StreamXR Bridge v2 — выполняет команды моста внутри Figma.
const bridgeSession = Math.random().toString(36).slice(2) + Date.now().toString(36);
const BRIDGE_RELEASE = '0.14.4';
figma.showUI(__html__, { visible: true, width: 348, height: 355, title: 'StreamXR Bridge' });
const observedTools = {
  figma_tree: 'Чтение слоёв', figma_design_context: 'Проверка свойств слоя',
  figma_components: 'Поиск компонентов', figma_token_snapshot: 'Чтение токенов',
  figma_exam_apply: 'Учебная практика · создание фрейма',
  figma_exam_resize: 'Учебная практика · изменение ширины фрейма',
  figma_exam_update_variable: 'Учебная практика · изменение переменной',
  figma_exam_observe: 'Учебная практика · чтение фактических свойств',
  figma_read_text: 'Сверка подписей', figma_ds_text: 'Правка подписи оригинала', figma_shot: 'Снимок слоя', figma_create: 'Создание объектов', figma_update: 'Изменение объектов',
  figma_prototype: 'Связывание прототипа', figma_render_asis: 'Отрисовка экранов',
  figma_select: 'Выбор слоя', figma_styles: 'Работа со стилями', figma_vars: 'Работа с переменными',
  figma_page: 'Работа со страницами', figma_study_notes: 'Чтение учебных наблюдений'
};
const FOLLOW_SETTING = 'streamxr.followLayer.v1';
let followLayer = true;
const followReady = (async () => {
  try { followLayer = (await figma.clientStorage.getAsync(FOLLOW_SETTING)) !== false; }
  catch { /* Keep the initial setting if the preference store is unavailable. */ }
})();
let followSave = Promise.resolve();
let lastOperation = null;
function reportOperation() {
  figma.ui.postMessage({ session: bridgeSession, activity: lastOperation });
}
function reportExamStep(attempt, label, node) {
  if (!lastOperation || lastOperation.examAttempt !== attempt) return;
  const step = {label, time: Date.now()};
  lastOperation.steps = [...(lastOperation.steps || []), step];
  lastOperation.phase = label;
  if (node) Object.assign(lastOperation, {nodeId:node.id, layer:node.name, page:pageOf(node)?.name});
  reportOperation();
}
async function resolveLayer(id) {
  if (!id) return null;
  const node = await nodeById(id);
  return node.type !== 'DOCUMENT' && node.type !== 'PAGE' ? node : null;
}
async function showLastLayer(manual) {
  const operation = lastOperation;
  const node = await resolveLayer(operation && operation.nodeId);
  if (!node || operation !== lastOperation) return false;
  const page = pageOf(node);
  if (!page || (!manual && !followLayer)) return false;
  if (page.id !== figma.currentPage.id) await figma.setCurrentPageAsync(page);
  if (operation !== lastOperation || (!manual && !followLayer)) return false;
  figma.currentPage.selection = [node];
  figma.viewport.scrollAndZoomIntoView([node]);
  return true;
}

const studyKey='streamxr.designStudies.v1';
const studyNames={layout:'Auto Layout',variants:'Варианты компонентов',composition:'Вложенные компоненты',tokens:'Привязки к переменным',prototype:'Интерактивные переходы',scroll:'Прокрутка фреймов'};
async function studySelection(input){
  if(input.kind==='search'){
    const query=String(input.topic || '').trim().slice(0,160);
    if(!query)throw new Error('Введите тему поиска.');
    figma.openExternal('https://www.figma.com/community/search?query='+encodeURIComponent(query));return 'Открыт поиск Figma Community.';
  }
  const root=figma.currentPage.selection[0];
  if(!root || figma.currentPage.selection.length!==1)throw new Error('Выберите один компонент или фрейм.');
  const topic=input.topic;
  if(!Object.hasOwn(studyNames,topic))throw new Error('Выберите приём.');
  const spacing=new Set(),flows=new Set();
  const counts={layout:0,variants:0,composition:0,tokens:0,prototype:0,scroll:0};
  const stack=[root];let inspected=0;
  while(stack.length){
    const n=stack.pop();if(++inspected>16000)throw new Error('Выберите меньший компонент для разбора.');
    if(n.layoutMode && n.layoutMode!=='NONE'){counts.layout++;flows.add(n.layoutMode);if(Number.isFinite(n.itemSpacing))spacing.add(n.itemSpacing);}
    if(n.type==='COMPONENT_SET' && n.children.length>1)counts.variants++;
    if(n.type==='INSTANCE' && n!==root)counts.composition++;
    if(Object.values(n.boundVariables || {}).some(v=>Array.isArray(v)?v.length>0:!!v))counts.tokens++;
    if(n.reactions?.some(x=>x.actions?.length))counts.prototype++;
    if(n.overflowDirection && n.overflowDirection!=='NONE')counts.scroll++;
    for(const child of n.children || [])stack.push(child);
  }
  if(!counts[topic])throw new Error('Выбранный приём в этом объекте не обнаружен.');
  const records=await figma.clientStorage.getAsync(studyKey) || [];
  const location={file:figma.root.name,key:nativeFileKey() || '',page:figma.currentPage.id,node:root.id};
  const url=String(input.url || '').trim();
  if(!/^https:\/\/(?:www\.)?figma\.com\/(?:community\/file\/\d+|(?:design|file)\/[A-Za-z0-9_-]+)(?:\/[^?#\s]*)?(?:[?#][^\s]*)?$/iu.test(url))throw new Error('Нужна ссылка на Figma: community/file/<id>, design/<key> или file/<key>.');
  const cm=url.match(/\/community\/file\/(\d+)/u),dm=url.match(/\/(?:design|file)\/([A-Za-z0-9_-]+)/u);const source=cm?cm[1]:(dm?dm[1]:'');if(!source)throw new Error('Не разобрана ссылка на файл Figma.');const key=source+'/'+topic;
  let row=records.find(x=>x.key===key);
  if(input.kind==='example'){
    const author=String(input.author || '').trim().slice(0,150),license=String(input.license || '').trim().slice(0,180);
    if(!author || !license)throw new Error('Укажите автора и лицензию из карточки источника.');
    row={key,topic,source:url,author,license,example:location,count:counts[topic],metrics:{counts,spacing:[...spacing].slice(0,12),flows:[...flows]},status:'observed'};
  }else if(input.kind==='practice'){
    if(!row || figma.currentPage.getPluginData('streamxr.prototypePage')!=='StreamXR' || (row.example.page===location.page && row.example.node===root.id))throw new Error('Для проверки выберите другой объект на рабочей странице StreamXR после разбора примера.');
    row={...row,practice:location,practiceCount:counts[topic],status:'verified'};
  }else throw new Error('Неизвестное действие исследования.');
  await figma.clientStorage.setAsync(studyKey,[...records.filter(x=>x.key!==key),row]);
  return studyNames[topic]+' · найдено '+counts[topic]+'. '+(row.status==='verified'?'Проверено на объекте StreamXR.':'Наблюдение сохранено.');
}
figma.ui.onmessage = async function (msg) {
  if (msg?.session === bridgeSession && msg.closeForUpdate === true) {
    figma.closePlugin('СТРИМ открывает установленное обновление моста.');
    return;
  }
  if(msg?.studyPanel!==undefined){figma.ui.resize(348,msg.studyPanel?536:355);return;}
  if (msg?.session === bridgeSession && typeof msg.follow === 'boolean') {
    await followReady;
    followLayer = msg.follow;
    const setting = msg.follow;
    followSave = followSave.then(() => figma.clientStorage.setAsync(FOLLOW_SETTING, setting))
      .catch(() => figma.ui.postMessage({session:bridgeSession, notice:'Настройка действует до закрытия плагина. Сохранить её не удалось.'}));
    await followSave;
    return;
  }
  if (msg?.session === bridgeSession && msg.showLayer === true) {
    try { if (await showLastLayer(true)) return; } catch {}
    figma.ui.postMessage({session: bridgeSession, notice: 'Слой больше недоступен.'});
    return;
  }
  if(msg?.study){
    try{figma.ui.postMessage({studyResult:await studySelection(msg.study)});}catch(error){figma.ui.postMessage({studyResult:String(error.message || error)});}return;
  }
  if (typeof msg?.statusRequest === 'string') {
    await followReady;
    let routeKey = (await streamDSIdentity()).fileKey;
    if (!routeKey && await examAnchor()) routeKey = EXAM_FILE_KEY;
    figma.ui.postMessage({ nonce: msg.statusRequest, document: figma.root.name, routeKey, session: bridgeSession,
      bridgeVersion: BRIDGE_RELEASE, gridResize:true, follow:followLayer });
    return;
  }
  if (msg?.session !== bridgeSession || !Number.isSafeInteger(msg.id) || msg.id <= 0 || !msg.cmd) return;
  const tool = msg.cmd.tool;
  const args = msg.cmd.args || {};
  const operation = Object.prototype.hasOwnProperty.call(observedTools, tool) ? {
    id: msg.id, title: observedTools[tool], page: figma.currentPage.name, layer: '', nodeId: '', phase: 'В работе',
    ...(['figma_exam_apply','figma_exam_resize','figma_exam_update_variable','figma_exam_observe'].includes(tool) ? {
      examAttempt:args.attempt_id,
      steps:tool !== 'figma_exam_apply' && lastOperation?.examAttempt === args.attempt_id ? (lastOperation.steps || []).slice(-4) : [],
    } : {})
  } : null;
  if (operation) { lastOperation = operation; reportOperation(); }
  try {
    const target = args.node_id || args.edits?.[0]?.node_id || args.node_ids?.[0] || args.updates?.[0]?.node_id;
    let followed = false;
    if (operation && target && tool === 'figma_ds_text') {
      const layer = await resolveLayer(target);
      if (layer && lastOperation === operation) {
        Object.assign(operation, {nodeId: layer.id, layer: layer.name, page: pageOf(layer)?.name});
        reportOperation();
        if (followLayer) followed = await showLastLayer(false);
      }
    }
    const data = await run(tool, args);
    if (operation && lastOperation === operation) {
      const first = data?.updated?.find(item => item && item.id) || data?.created?.[0] || data?.existing?.[0];
      const id = first?.id || data?.rows?.[0]?.id || data?.node_id || target ||
        (tool === 'figma_shot' ? figma.currentPage.selection[0]?.id : '');
      let layer = null;
      try { layer = await resolveLayer(id); } catch {}
      if (lastOperation === operation) {
        Object.assign(operation, {page: pageOf(layer)?.name || figma.currentPage.name, layer: layer?.name || '', nodeId: layer?.id || '', phase: 'Выполнено'});
        reportOperation();
        if (layer && followLayer && !followed && !['figma_select','figma_read_text'].includes(tool)) { try { await showLastLayer(false); } catch {} }
      }
    }
    figma.ui.postMessage({ session: bridgeSession, id: msg.id, ok: true, data });
  } catch (e) {
    if (operation && lastOperation === operation) {
      Object.assign(operation, {phase: 'Ошибка', error: String(e.message || e).slice(0, 180)});
      reportOperation();
    }
    figma.ui.postMessage({ session: bridgeSession, id: msg.id, ok: false, data: String(e && e.message ? e.message : e) });
  }
};

const HELP = [
  'FIGMA_CREATE: nodes = массив спецификаций, у каждой поле type и свойства. children вкладывает узлы.',
  'type: FRAME, RECTANGLE, ELLIPSE, LINE, TEXT, COMPONENT, INSTANCE (component_id), CLONE (source_id).',
  'Общие: name, x, y, width, height, rotation, opacity, visible, cornerRadius (число или [tl,tr,br,bl]), clipsContent.',
  'Цвет: строка #RRGGBB или #RRGGBBAA. fills: цвет, массив цветов, null (без заливки), либо {type:"GRADIENT_LINEAR", angle:90, stops:[["#000000",0],["#FFFFFF",1]]}.',
  'Обводка: stroke (цвет), strokeWeight, strokeAlign (INSIDE|OUTSIDE|CENTER). Тень: shadow {x,y,blur,spread,color}.',
  'Авто-раскладка (FRAME, COMPONENT): layout "row"|"column"|"none", gap, padding (число или [верх,право,низ,лево]), primaryAlign и counterAlign (MIN|CENTER|MAX|SPACE_BETWEEN), wrap.',
  'Размер внутри авто-раскладки: layoutSizingHorizontal и layoutSizingVertical (FIXED|HUG|FILL). Без width/height рамка с раскладкой получает HUG.',
  'TEXT: characters (или text), fontSize, fontFamily (по умолчанию Inter), fontStyle ("Regular","Medium","Semi Bold","Bold") или fontWeight 400-700, color, textAlign (LEFT|CENTER|RIGHT), lineHeight (px), letterSpacing (px). Если задан width, высота подстраивается.',
  'Стили: fillStyle (id стиля заливки), textStyle (id текстового стиля).',
  'FRAME без fills создаётся прозрачным. Верхнеуровневые узлы без x ставятся правее существующих. Созданные узлы возвращаются по ID. Следование за слоем включается в панели.',
  'FIGMA_PROTOTYPE: собирает интерактивный вариант из существующего макета. Нужны source_page_id, target_page_id и frame_ids из FIGMA_TREE. Переиспользует экземпляры и возвращает ID, связи и стартовый кадр.',
  'FIGMA_UPDATE: props принимает те же свойства, плюс parent_id и index для переноса в другой фрейм. prototypeTargetId перенаправляет существующий клик на другой экран той же страницы. prototypeOutcome создаёт и связывает новое состояние из существующего экрана.',
  'Новые задачи: сначала figma_capabilities и figma_tree, затем figma_design_context по ID. Измерения и состояние узла перечитай после записи.',
  'FIGMA_TOKEN_SNAPSHOT: локальные переменные, режимы, значения и ссылки. Для продолжения используй next_offset.',
  'Шрифты: figma_info {fonts:"Inter"}. Используй команды с проверяемыми результатами.'
].join('\n');

async function nodeById(id) {
  if (typeof id !== 'string' || !id.trim() || /^(undefined|null)$/i.test(id)) throw new Error('Требуется ID узла из дерева Figma.');
  const n = figma.getNodeByIdAsync ? await figma.getNodeByIdAsync(String(id)) : figma.getNodeById(String(id));
  if (!n) throw new Error('Узел не найден: ' + id);
  return n;
}

function brief(n) {
  return {
    id: n.id, name: n?.name, type: n.type, asisRevision:n.type==='FRAME' ? n.getPluginData('streamxr.asisRevision') || undefined : undefined,
    x: Math.round(n.x || 0), y: Math.round(n.y || 0),
    w: Math.round(n.width || 0), h: Math.round(n.height || 0)
  };
}

function prototypeDestination(n) {
  const reactions = 'reactions' in n ? n.reactions : [];
  return reactions?.find((r) => r.trigger?.type === 'ON_CLICK' && r.actions?.some((a) => a.type === 'NODE'))
    ?.actions.find((a) => a.type === 'NODE')?.destinationId;
}

function pageOf(node) {
  let current = node;
  while (current && current.type !== 'PAGE') current = current.parent;
  return current;
}

async function retargetPrototype(node, id, allowNew = false) {
  let dest = await nodeById(id);
  if (allowNew && pageOf(node)?.id === pageOf(dest)?.id) {
    while (dest.parent && dest.parent.type !== 'PAGE') dest = dest.parent;
  }
  if (dest.type !== 'FRAME' || dest.parent?.type !== 'PAGE' || pageOf(node)?.id !== dest.parent.id) {
    throw new Error('Назначение должно быть экраном верхнего уровня на странице этого перехода.');
  }
  const reactions = node.reactions || [];
  const index = reactions.findIndex((r) => r.trigger?.type === 'ON_CLICK' && r.actions?.some((a) => a.type === 'NODE'));
  if (index < 0 && allowNew && node.setReactionsAsync) {
    await node.setReactionsAsync([...reactions, { trigger: { type: 'ON_CLICK' }, actions: [{
      type: 'NODE', destinationId: dest.id, navigation: 'NAVIGATE', transition: null, preserveScrollPosition: false,
    }] }]);
    return;
  }
  if (index < 0 || !node.setReactionsAsync) throw new Error('У узла нет поддерживаемого перехода по клику.');
  const firstRoute = reactions[index].actions.findIndex((action) => action.type === 'NODE');
  const updated = (reactions || []).map((reaction, i) => i !== index ? reaction : {
    ...reaction, actions: (reaction.actions || []).map((action, j) => j === firstRoute ? { ...action, destinationId: dest.id } : action),
  });
  await node.setReactionsAsync(updated);
}

function pathInFrame(node, frame) {
  const path = [];
  while (node && node.id !== frame.id && node.parent && node.parent.type !== 'PAGE') {
    path.unshift(node.parent.children.findIndex((child) => child.id === node.id));
    node = node.parent;
  }
  if (node?.id !== frame.id || !path.length) throw new Error('Узел должен находиться внутри исходного экрана.');
  return path;
}

async function copyPrototypeReactions(source, clone) {
  const pairs = new Map();
  function visit(original, copy) {
    pairs.set(original.id, [original, copy]);
    original.children?.forEach((child, index) => visit(child, copy.children[index]));
  }
  visit(source, clone);
  for (const [original, copy] of pairs.values()) {
    if (!original.reactions?.length || !copy.setReactionsAsync) continue;
    const reactions = (original.reactions || []).map((reaction) => ({
      ...reaction,
      actions: reaction.actions?.map((action) => {
        const internal = action.type === 'NODE' && pairs.get(action.destinationId);
        return internal ? { ...action, destinationId: internal[1].id } : action;
      }),
    }));
    if (JSON.stringify(copy.reactions) !== JSON.stringify(reactions)) await copy.setReactionsAsync(reactions);
  }
}

async function createPrototypeOutcome(trigger, spec) {
  const source = await nodeById(spec.source_id);
  const page = pageOf(trigger);
  if (!page || source.type !== 'FRAME' || source.parent?.id !== page.id || prototypeDestination(trigger) !== source.id) {
    throw new Error('Исходный маршрут изменился. Прочитайте страницу заново.');
  }
  const name = String(spec.name || '').trim();
  if (!name || page.children.some((node) => node?.name === name)) throw new Error('Укажите уникальный заголовок результата.');
  const exit = await nodeById(spec.exit_id);
  const exitPath = pathInFrame(exit, source);
  if (!spec.exit_before || prototypeDestination(exit) !== spec.exit_before) throw new Error('Исходная кнопка изменилась.');
  const textEdits = await Promise.all((spec.texts || []).map(async (edit) => {
    const text = await nodeById(edit.id);
    if (text.type !== 'TEXT' || text.characters.slice(0, 80) !== edit.before) throw new Error('Исходная подпись изменилась.');
    return { path: pathInFrame(text, source), value: String(edit.value) };
  }));
  const progress = spec.progress ? await nodeById(spec.progress.fill_id) : null;
  const progressPath = progress ? pathInFrame(progress, source) : null;
  const track = progress ? await nodeById(spec.progress.track_id) : null;
  if (track && (track.parent?.id !== progress.parent?.id || track.width <= progress.width)) {
    throw new Error('Размеры шкалы изменились. Прочитайте экран заново.');
  }
  const frame = source.clone();
  const at = (path) => path.reduce((node, index) => node.children[index], frame);
  try {
    if (frame.parent?.id !== page.id) page.appendChild(frame);
    frame.name = name;
    frame.x = Math.max(...page.children.filter((node) => node !== frame).map((node) => node.x + node.width)) + 96;
    frame.y = source.y;
    for (const { path, value } of textEdits) {
      const text = at(path);
      await loadNodeFonts(text);
      text.characters = value;
    }
    if (progressPath) {
      const fill = at(progressPath);
      fill.resize(track.width, fill.height);
    }
    await copyPrototypeReactions(source, frame);
    await retargetPrototype(at(exitPath), spec.destination_id);
    await retargetPrototype(trigger, frame.id);
    return brief(frame);
  } catch (error) {
    frame.remove();
    throw error;
  }
}

function tree(n, depth, appearance) {
  const o = brief(n);
  if(n.type==='FRAME' && n.overflowDirection==='VERTICAL')o.overflowDirection='VERTICAL';
  if (appearance && n.type !== 'PAGE') {
    o.box = [n.x,n.y,n.width,n.height];
    o.style = { opacity:n.opacity, fills:Array.isArray(n.fills) ? n.fills : undefined,
      strokes:Array.isArray(n.strokes) ? n.strokes : undefined, effects:n.effects };
    if (n.type === 'TEXT' && n.fontName !== figma.mixed) {
      o.style.font=n.fontName;
      o.style.fontSize=n.fontSize;
      o.style.lineHeight=n.lineHeight;
      o.style.letterSpacing=n.letterSpacing;
      o.style.align=n.textAlignHorizontal;
      o.style.autoResize=n.textAutoResize;
    }
  }
  const destination = prototypeDestination(n);
  if (destination) o.prototypeTargetId = destination;
  if (n.type === 'TEXT') o.text = String(n.characters || '').slice(0, 80);
  if ('children' in n) {
    if (depth > 0) {
      const limit=n.type==='PAGE'?100:240;
      o.children = n.children.slice(0, limit).map(function (c) { return tree(c, depth - 1, appearance); });
      if (n.children.length > limit) o.more = n.children.length - limit;
    } else {
      o.childCount = n.children.length;
    }
  }
  return o;
}

function hex(h) {
  let s = String(h).replace('#', '').trim();
  if (s.length === 3) s = s.split('').map(function (c) { return c + c; }).join('');
  if (s.length !== 6 && s.length !== 8) throw new Error('Цвет должен быть #RRGGBB или #RRGGBBAA: ' + h);
  const r = parseInt(s.slice(0, 2), 16) / 255;
  const g = parseInt(s.slice(2, 4), 16) / 255;
  const b = parseInt(s.slice(4, 6), 16) / 255;
  const a = s.length === 8 ? parseInt(s.slice(6, 8), 16) / 255 : 1;
  if (isNaN(r + g + b + a)) throw new Error('Неверный цвет: ' + h);
  return { color: { r: r, g: g, b: b }, a: a };
}

function paint(v) {
  if (v && typeof v === 'object' && v.type && String(v.type).indexOf('GRADIENT') === 0 && v.stops) {
    const ang = (Number(v.angle) || 0) * Math.PI / 180;
    const c = Math.cos(ang), s = Math.sin(ang);
    return {
      type: v.type,
      gradientTransform: v.gradientTransform || [[c, s, 0.5 - 0.5 * c - 0.5 * s], [-s, c, 0.5 + 0.5 * s - 0.5 * c]],
      gradientStops: (v.stops || []).map(function (st) {
        const col = hex(Array.isArray(st) ? st[0] : st.color);
        const pos = Array.isArray(st) ? st[1] : st.pos;
        return { position: Number(pos), color: { r: col.color.r, g: col.color.g, b: col.color.b, a: col.a } };
      })
    };
  }
  if (v && typeof v === 'object' && v.type === 'SOLID') return v;
  if (v && typeof v === 'object' && v.color) {
    const c = hex(v.color);
    return { type: 'SOLID', color: c.color, opacity: v.opacity !== undefined ? Number(v.opacity) : c.a };
  }
  const c2 = hex(v);
  return { type: 'SOLID', color: c2.color, opacity: c2.a };
}

function paints(v) {
  if (v === null || v === false) return [];
  return (Array.isArray(v) ? v : [v]).map(paint);
}

function up(v) { return String(v).toUpperCase(); }
function num(v, d) { return v === undefined || v === null ? d : Number(v); }

function trySet(n, k, v, ctx) {
  try { n[k] = v; } catch (e) { ctx.warn.push(k + ': ' + (e && e.message ? e.message : e)); }
}

function styleOf(p) {
  if (p.fontStyle) return String(p.fontStyle);
  if (p.fontWeight !== undefined) {
    const m = { 100: 'Thin', 200: 'Extra Light', 300: 'Light', 400: 'Regular', 500: 'Medium', 600: 'Semi Bold', 700: 'Bold', 800: 'Extra Bold', 900: 'Black' };
    return m[Number(p.fontWeight)] || 'Regular';
  }
  return null;
}

const loadedFonts=new Map();
function loadFace(font){
  const key=JSON.stringify(font);
  if(!loadedFonts.has(key)) loadedFonts.set(key,figma.loadFontAsync(font).catch(error=>{loadedFonts.delete(key);throw error;}));
  return loadedFonts.get(key);
}

async function loadNodeFonts(n) {
  if (n.fontName !== figma.mixed) { await loadFace(n.fontName); return; }
  const fonts = n.getRangeAllFontNames(0, n.characters.length);
  for (const f of fonts) await loadFace(f);
}

async function prepareText(n, p) {
  await loadNodeFonts(n);
  if (p.fontFamily || p.fontStyle || p.fontWeight !== undefined) {
    const cur = n.fontName === figma.mixed ? { family: 'Inter', style: 'Regular' } : n.fontName;
    const target = { family: p.fontFamily || cur.family, style: styleOf(p) || cur.style };
    try { await loadFace(target); }
    catch (e) { throw new Error('Шрифт недоступен: ' + target.family + ' ' + target.style + '. Проверьте имя через figma_info {fonts:"..."}'); }
    if (p.fontAxes !== undefined) {
      const axes=Object.entries(p.fontAxes || {});
      if (!axes.length || axes.length>12 || axes.some(([axis,value])=>!/^[a-zA-Z0-9]{4}$/.test(axis) || !Number.isFinite(value)))
        throw new Error('Некорректные оси шрифта.');
      target.variationSettings=Object.assign({},p.fontAxes);
      await loadFace(target); // переменные оси
    }
    n.fontName = target;
    if (p.fontAxes && Object.entries(p.fontAxes).some(([axis,value])=>Math.abs((n.fontName.variationSettings?.[axis] ?? -99999)-value)>0.01))
      throw new Error('Figma не подтвердила оси шрифта после записи.');
  }
}

function setPadding(n, p, ctx) {
  const pd = p.padding;
  if (typeof pd === 'number') {
    n.paddingTop = pd; n.paddingRight = pd; n.paddingBottom = pd; n.paddingLeft = pd;
  } else if (Array.isArray(pd) && pd.length === 4) {
    n.paddingTop = Number(pd[0]); n.paddingRight = Number(pd[1]); n.paddingBottom = Number(pd[2]); n.paddingLeft = Number(pd[3]);
  } else if (Array.isArray(pd) && pd.length === 2) {
    n.paddingTop = Number(pd[0]); n.paddingBottom = Number(pd[0]); n.paddingLeft = Number(pd[1]); n.paddingRight = Number(pd[1]);
  }
  if (p.paddingTop !== undefined) n.paddingTop = Number(p.paddingTop);
  if (p.paddingRight !== undefined) n.paddingRight = Number(p.paddingRight);
  if (p.paddingBottom !== undefined) n.paddingBottom = Number(p.paddingBottom);
  if (p.paddingLeft !== undefined) n.paddingLeft = Number(p.paddingLeft);
}

async function applyProps(n, p, ctx) {
  const isText = n.type === 'TEXT';
  if (isText) {
    await prepareText(n, p);
    if (p.characters !== undefined || p.text !== undefined) n.characters = String(p.characters !== undefined ? p.characters : p.text);
    if (p.fontSize !== undefined) n.fontSize = Number(p.fontSize);
    if (p.textAlign) n.textAlignHorizontal = up(p.textAlign);
    if (p.textAlignVertical) n.textAlignVertical = up(p.textAlignVertical);
    if (p.lineHeight !== undefined) n.lineHeight = p.lineHeight === 'auto' ? { unit: 'AUTO' } : { unit: 'PIXELS', value: Number(p.lineHeight) };
    if (p.letterSpacing !== undefined) n.letterSpacing = { unit: 'PIXELS', value: Number(p.letterSpacing) };
    if (p.textCase) n.textCase = up(p.textCase);
    if (p.textAutoResize) n.textAutoResize = up(p.textAutoResize);
    else if (ctx.create && p.width !== undefined) n.textAutoResize = 'HEIGHT';
    if (p.color !== undefined && p.fills === undefined) n.fills = paints(p.color);
  }
  if (p?.name !== undefined) n.name = String(p?.name);

  const lm = p.layoutMode !== undefined ? p.layoutMode : p.layout;
  if ('layoutMode' in n) {
    if (lm !== undefined) {
      const map = { row: 'HORIZONTAL', horizontal: 'HORIZONTAL', column: 'VERTICAL', vertical: 'VERTICAL', none: 'NONE' };
      n.layoutMode = map[String(lm).toLowerCase()] || up(lm);
    }
    if (p.gap !== undefined) n.itemSpacing = Number(p.gap);
    setPadding(n, p, ctx);
    if (p.primaryAlign) trySet(n, 'primaryAxisAlignItems', up(p.primaryAlign), ctx);
    if (p.counterAlign) trySet(n, 'counterAxisAlignItems', up(p.counterAlign), ctx);
    if (p.wrap !== undefined) trySet(n, 'layoutWrap', p.wrap ? 'WRAP' : 'NO_WRAP', ctx);
    if (p.clipsContent !== undefined) n.clipsContent = !!p.clipsContent;
  }

  if ((p.width !== undefined || p.height !== undefined) && 'resize' in n) {
    const w = p.width !== undefined ? Number(p.width) : n.width;
    const h = p.height !== undefined ? Number(p.height) : n.height;
    n.resize(Math.max(w, 0.01), Math.max(h, 0.01));
  }
  if (ctx.create && 'layoutMode' in n && n.layoutMode !== 'NONE') {
    if (p.width === undefined && p.layoutSizingHorizontal === undefined) trySet(n, 'layoutSizingHorizontal', 'HUG', ctx);
    if (p.height === undefined && p.layoutSizingVertical === undefined) trySet(n, 'layoutSizingVertical', 'HUG', ctx);
  }
  if(p.overflowDirection==='VERTICAL' && n.type==='FRAME')n.overflowDirection='VERTICAL';
  if (p.x !== undefined) trySet(n, 'x', Number(p.x), ctx);
  if (p.y !== undefined) trySet(n, 'y', Number(p.y), ctx);
  if (p.rotation !== undefined && 'rotation' in n) n.rotation = Number(p.rotation);

  if (p.visible !== undefined) n.visible = !!p.visible;
  if (p.opacity !== undefined && 'opacity' in n) n.opacity = Number(p.opacity);
  if (p.fills !== undefined && 'fills' in n) n.fills = paints(p.fills);
  if (p.stroke !== undefined && 'strokes' in n) n.strokes = paints(p.stroke);
  if (p.strokeWeight !== undefined && 'strokeWeight' in n) n.strokeWeight = Number(p.strokeWeight);
  if (p.strokeAlign !== undefined && 'strokeAlign' in n) trySet(n, 'strokeAlign', up(p.strokeAlign), ctx);
  if (p.cornerRadius !== undefined) {
    const cr = p.cornerRadius;
    if (Array.isArray(cr) && cr.length === 4 && 'topLeftRadius' in n) {
      n.topLeftRadius = Number(cr[0]); n.topRightRadius = Number(cr[1]);
      n.bottomRightRadius = Number(cr[2]); n.bottomLeftRadius = Number(cr[3]);
    } else if ('cornerRadius' in n) {
      n.cornerRadius = Number(Array.isArray(cr) ? cr[0] : cr);
    }
  }
  if (p.shadow && 'effects' in n) {
    const s = p.shadow;
    const c = hex(s.color || '#00000040');
    n.effects = [{
      type: 'DROP_SHADOW',
      color: { r: c.color.r, g: c.color.g, b: c.color.b, a: c.a },
      offset: { x: num(s.x, 0), y: num(s.y, 4) },
      radius: num(s.blur, 8), spread: num(s.spread, 0),
      visible: true, blendMode: 'NORMAL'
    }];
  }
  if (p.fillStyle && n.setFillStyleIdAsync) await n.setFillStyleIdAsync(String(p.fillStyle));
  if (p.textStyle && n.setTextStyleIdAsync) await n.setTextStyleIdAsync(String(p.textStyle));

  if (p.layoutSizingHorizontal) trySet(n, 'layoutSizingHorizontal', up(p.layoutSizingHorizontal), ctx);
  if (p.layoutSizingVertical) trySet(n, 'layoutSizingVertical', up(p.layoutSizingVertical), ctx);
  if (p.layoutGrow !== undefined) trySet(n, 'layoutGrow', Number(p.layoutGrow), ctx);
  if (p.layoutAlign) trySet(n, 'layoutAlign', up(p.layoutAlign), ctx);
}

function container(n) {
  if (!('appendChild' in n)) throw new Error('В узел ' + n.id + ' (' + n.type + ') нельзя вкладывать другие узлы');
  return n;
}

function validateNodeSpec(spec, path) {
  if (!spec || typeof spec !== 'object' || Array.isArray(spec)) throw new Error(path + ': ожидается объект узла');
  const type = up(spec.type || 'FRAME');
  for (const key of ['x', 'y', 'width', 'height']) {
    if (spec[key] !== undefined && !Number.isFinite(spec[key])) throw new Error(path + '.' + key + ': ожидается число');
  }
  const reference = type === 'INSTANCE' ? 'component_id' : type === 'CLONE' ? 'source_id' : '';
  if (reference && (typeof spec[reference] !== 'string' || !spec[reference].trim()
    || /^(undefined|null)$/i.test(spec[reference]))) {
    throw new Error(path + '.' + reference + ': укажи ID подходящего ' + (type === 'INSTANCE' ? 'компонента' : 'исходного узла') + ' из дерева Figma.');
  }
  if (spec.children === undefined) return;
  if (!Array.isArray(spec.children)) throw new Error(path + '.children: ожидается массив');
  if (spec.children.length && !['FRAME', 'COMPONENT'].includes(type)) {
    throw new Error(path + ': ' + type + ' не поддерживает children. Используй FRAME.');
  }
  spec.children.forEach(function (child, index) { validateNodeSpec(child, path + '.children[' + index + ']'); });
}

const outputOwnerKey = 'streamxr.prototypePage';
const outputNameKey = 'streamxr.outputPageName';

function getOutputPage(scope) {
  if (!scope || scope.session !== bridgeSession || typeof scope.owner !== 'string' || !scope.owner.trim()
      || typeof scope?.name !== 'string' || !scope?.name.trim()) {
    throw new Error('Сеанс или цель записи изменились. Подтвердите документ заново.');
  }
  if (Array.isArray(scope.allowed_names) && !scope.allowed_names.includes(scope?.name)) throw new Error('Страница вне согласованного плана.');
  const pages = figma.root.children.filter((page) => page.getPluginData(outputOwnerKey) === scope.owner
    && (page.getPluginData(outputNameKey) === scope?.name || (!page.getPluginData(outputNameKey)
      && (page?.name === scope?.name || page?.name.startsWith(scope?.name + ' (')))));
  if (pages.length > 1) throw new Error('Найдено несколько рабочих страниц СТРИМа. Нужна сверка документа.');
  return pages[0];
}

function makeOutputPage(scope) {
  const names = new Set((figma.root.children || []).map((page) => page?.name));
  let name = scope?.name;
  if ((nativeFileKey() === STREAM_DS_KEY || /^stream ds$/iu.test(figma.root.name)) && names.has(name)) {
    throw new Error('В Stream DS уже есть такая страница. Укажите ID существующего узла.');
  }
  for (let suffix = 2; names.has(name); suffix += 1) name = `${scope?.name} (${suffix})`;
  const page = figma.createPage();
  page.name = name;
  page.setPluginData(outputOwnerKey, scope.owner);
  page.setPluginData(outputNameKey, scope?.name);
  return page;
}

async function validateComponentRefs(spec, path, sources) {
  if (up(spec.type) === 'INSTANCE') {
    const component = await figma.getNodeByIdAsync(spec.component_id);
    if (component?.type !== 'COMPONENT') {
      throw new Error(`${path}.component_id: ${spec.component_id} не является компонентом. Возьми ID варианта с instanceReady=true из figma_components.`);
    }
    if (sources && !sources.includes(pageOf(component)?.id)) {
      throw new Error(`${path}.component_id: компонент вне согласованной библиотеки проекта.`);
    }
  }
  if (sources && up(spec.type) === 'CLONE' && !sources.includes(pageOf(await nodeById(spec.source_id))?.id)) {
    throw new Error(`${path}.source_id: исходный узел вне согласованной библиотеки проекта.`);
  }
  for (const [index, child] of (spec.children || []).entries()) {
    await validateComponentRefs(child, `${path}.children[${index}]`, sources);
  }
}

async function build(spec, parent, ctx) {
  const t = up(spec.type || 'FRAME');
  let n;
  if (spec.svgSource && ctx.asis===true && t==='FRAME') {
    const xml=String(spec.svgSource);
    if(xml.length>300000 || !/^<svg\b/u.test(xml) || /<\s*(?:script|image|foreignObject|iframe|use)\b|\son\w+\s*=|\s(?:xlink:)?href\s*=|<!DOCTYPE/iu.test(xml))throw new Error('Неверная локальная векторная диаграмма.');
    n=figma.createNodeFromSvg(xml);
  } else if (t === 'FRAME') { n = figma.createFrame(); n.fills = []; }
  else if (t === 'RECTANGLE' || t === 'RECT') n = figma.createRectangle();
  else if (t === 'ELLIPSE') n = figma.createEllipse();
  else if (t === 'LINE') n = figma.createLine();
  else if (t === 'TEXT') n = figma.createText();
  else if (t === 'COMPONENT') { n = figma.createComponent(); n.fills = []; }
  else if (t === 'INSTANCE') {
    const c = await nodeById(spec.component_id);
    if (c.type !== 'COMPONENT') throw new Error('component_id не указывает на компонент: ' + spec.component_id);
    n = c.createInstance();
  }
  else if (t === 'CLONE') n = (await nodeById(spec.source_id)).clone();
  else throw new Error('Неизвестный type: ' + spec.type);
  ctx.created.push(n);

  if (parent === figma.currentPage && spec.x === undefined && figma.currentPage.children.length) {
    let maxX = -1e9;
    figma.currentPage.children.forEach(function (c) { maxX = Math.max(maxX, c.x + c.width); });
    spec = Object.assign({}, spec, { x: maxX + 100, y: spec.y !== undefined ? spec.y : 0 });
  }
  container(parent).appendChild(n);
  await applyProps(n, spec, ctx);
  if (Array.isArray(spec.children)) {
    for (const ch of spec.children) await build(ch, n, ctx);
  }
  return n;
}

const prototypeSourceKey = 'streamxr.prototypeSource';

async function buildWorkspacePrototype(args) {
  const source = await nodeById(args.source_page_id);
  const target = await nodeById(args.target_page_id);
  const frameIds = args.frame_ids;
  if (source.type !== 'PAGE' || target.type !== 'PAGE' || source.id === target.id
    || !Array.isArray(frameIds) || frameIds.length < 2 || frameIds.length > 18
    || new Set(frameIds).size !== frameIds.length) {
    throw new Error('Нужны разные страницы и 2–18 экранов с уникальными ID.');
  }
  await source.loadAsync();
  await target.loadAsync();
  const originals = await Promise.all((frameIds || []).map(nodeById));
  if (originals.some((node) => node.type !== 'FRAME' || node.parent?.id !== source.id
    || node.findOne((child) => child.type === 'COMPONENT' || child.type === 'COMPONENT_SET'))) {
    throw new Error('Ожидаются экраны источника со связанными экземплярами компонентов, размещёнными в библиотеке.');
  }
  const existing = target.children.filter((node) => frameIds.includes(node.getPluginData(prototypeSourceKey)));
  if (existing.length && (existing.length !== originals.length
    || new Set((existing || []).map((node) => node.getPluginData(prototypeSourceKey))).size !== originals.length)) {
    throw new Error('На целевой странице найден неполный набор ранее созданных экранов. Нужна сверка файла.');
  }
  const existingBySource = new Map((existing || []).map((node) => [node.getPluginData(prototypeSourceKey), node]));
  const existingIds = new Set((existing || []).map((node) => node.id));
  if (target.children.some((node) => !existingIds.has(node.id) && originals.some((original) => original.name === node?.name))) {
    throw new Error('На целевой странице уже есть одноимённый кадр. Выберите его для доработки.');
  }
  const edits = args.text_edits || [];
  if (!Array.isArray(edits) || edits.length > 40 || new Set((edits || []).map((edit) => edit?.id)).size !== edits.length) {
    throw new Error('text_edits: ожидаются уникальные текстовые узлы, максимум 40.');
  }
  const titles = new Map();
  for (const edit of edits) {
    const node = await nodeById(edit.id);
    if (node.type !== 'TEXT' || node.characters.slice(0, 80) !== edit.before
      || typeof edit.value !== 'string' || !edit.value.trim() || edit.value.length > 100) {
      throw new Error('Исходный текст изменился или замена некорректна: ' + edit.id);
    }
    titles.set(node.id, edit.value);
  }
  const pairs = new Map();
  function pair(original, copy) {
    pairs.set(original.id, { original, copy });
    if ((original.children?.length || 0) !== (copy.children?.length || 0)) {
      throw new Error('Структура фрейма изменилась: ' + original.name);
    }
    original.children?.forEach((child, index) => pair(child, copy.children[index]));
  }
  const made = [];
  const clones = [];
  try {
    const offsetX = target.children.length ? Math.max(...target.children.map((node) => node.x + node.width)) + 100 : 0;
    const minX = Math.min(...originals.map((node) => node.x));
    const minY = Math.min(...originals.map((node) => node.y));
    for (const original of originals) {
      let copy = existingBySource.get(original.id);
      if (!copy) {
        copy = original.clone();
        made.push(copy);
        if (copy.parent?.id !== target.id) target.appendChild(copy);
        copy.x = offsetX + original.x - minX;
        copy.y = original.y - minY;
        copy.setPluginData(prototypeSourceKey, original.id);
      }
      clones.push(copy);
      pair(original, copy);
    }
    if ([...titles.keys()].some((id) => !pairs.has(id))) throw new Error('Текстовые правки выходят за границы выбранных экранов.');
    let instances = 0;
    let links = 0;
    for (const [id, { original, copy }] of pairs) {
      if (titles.has(id)) {
        if (made.length) {
          await loadNodeFonts(copy);
          copy.characters = titles.get(id);
        }
        if (copy.characters !== titles.get(id)) throw new Error('Текст прототипа был изменён: ' + copy.name);
      }
      if (original.type === 'INSTANCE') {
        const component = await original.getMainComponentAsync();
        const current = await copy.getMainComponentAsync();
        if (!component || component.id !== current?.id) throw new Error('Не удалось сохранить связь с компонентом: ' + original.name);
        instances += 1;
      }
      if (!original.reactions?.length || !copy.setReactionsAsync) continue;
      const reactions = original.reactions.flatMap((reaction) => {
        const actions = (reaction.actions || []).flatMap((action) => {
          if (action.type !== 'NODE') return [action];
          const destination = pairs.get(action.destinationId)?.copy;
          if (!destination) return [];
          links += 1;
          return [{ ...action, destinationId: destination.id }];
        });
        return actions.length ? [{ ...reaction, actions }] : [];
      });
      if (made.length && JSON.stringify(copy.reactions) !== JSON.stringify(reactions)) await copy.setReactionsAsync(reactions);
      const destinations = (items) => items.flatMap(({ actions }) => (actions || [])
        .filter((action) => action.type === 'NODE').map((action) => action.destinationId));
      if (JSON.stringify(destinations(copy.reactions || [])) !== JSON.stringify(destinations(reactions))) {
        throw new Error('Не подтверждены новые переходы: ' + copy.name);
      }
    }
    if (!links || !instances) throw new Error('Не подтверждены переиспользуемые компоненты и переходы.');
    const start = clones[0];
    if (made.length) {
      target.flowStartingPoints = [...target.flowStartingPoints, { nodeId: start.id, name: 'Рабочий сценарий СТРИМа' }];
      figma.commitUndo();
    }
    return { created: (made || []).map(brief), screens: (clones || []).map(brief), start: start.id, page: target.id,
      fileKey: nativeFileKey(), instances, links };
  } catch (error) {
    for (const node of made.reverse()) if (!node.removed) node.remove();
    throw error;
  }
}

function result(n) {
  const o = brief(n);
  if ('children' in n && n.children.length) o.children = (n.children || []).map(result);
  return o;
}

function plain(v) {
  if (v === undefined) return null;
  try { return JSON.parse(JSON.stringify(v)); } catch (e) { return String(v); }
}

const DESIGN_BRIDGE_VERSION = 1;

function boundedNumber(value, fallback, min, max) {
  return Number.isInteger(value) ? Math.min(max, Math.max(min, value)) : fallback;
}

function readProperties(node, keys) {
  return Object.fromEntries(keys.flatMap(key => {
    const value = node[key];
    return value == null ? [] : [[key, value === figma.mixed ? 'mixed' : plain(value)]];
  }));
}

async function designContext(args) {
  const depth = boundedNumber(args.depth, 1, 0, 3);
  const limit = boundedNumber(args.limit, 24, 1, 50);
  if (args.node_ids !== undefined) {
    const ids = args.node_ids;
    if (args.node_id || !Array.isArray(ids) || !ids.length || ids.length > 12 ||
        ids.some(id => typeof id !== 'string' || !id.trim()) || new Set(ids).size !== ids.length || limit < ids.length) {
      throw new Error('Передайте от 1 до 12 разных ID и общий лимит не меньше числа слоёв.');
    }
    const share = Math.floor(limit / ids.length);
    const remainder = limit % ids.length;
    const roots = await Promise.all(ids.map(nodeById));
    const reports = await Promise.all(roots.map((root, index) =>
      readDesignContext(root, depth, share + Number(index < remainder))));
    return { schemaVersion: DESIGN_BRIDGE_VERSION, file: figma.root.name, limit, reports };
  }
  const selection = figma.currentPage.selection;
  const root = args.node_id ? await nodeById(args.node_id) : selection.length === 1 ? selection[0] : null;
  return readDesignContext(root, depth, limit);
}

async function readDesignContext(root, depth, limit) {
  if (!root || ['DOCUMENT', 'PAGE'].includes(root.type)) throw new Error('Укажите ID слоя или выделите ровно один узел.');
  const queue = [{ node: root, level: 0 }];
  const nodes = [];
  let truncated = false;
  while (queue.length) {
    const { node, level } = queue.shift();
    const context = {
      ...brief(node), parentId: node.parent?.id, level,
      layout: readProperties(node, ['layoutMode', 'layoutWrap', 'layoutSizingHorizontal', 'layoutSizingVertical', 'layoutPositioning',
        'itemSpacing', 'counterAxisSpacing', 'primaryAxisAlignItems', 'counterAxisAlignItems', 'paddingTop', 'paddingRight', 'paddingBottom', 'paddingLeft',
        'constraints', 'minWidth', 'maxWidth', 'minHeight', 'maxHeight', 'clipsContent', 'overflowDirection']),
      styles: readProperties(node, ['fillStyleId', 'strokeStyleId', 'textStyleId', 'effectStyleId']),
      variables: readProperties(node, ['boundVariables', 'explicitVariableModes', 'resolvedVariableModes']),
      component: readProperties(node, ['componentProperties', 'componentPropertyReferences', 'variantProperties',
        ...(node.type === 'COMPONENT_SET' || (node.type === 'COMPONENT' && node.parent?.type !== 'COMPONENT_SET') ? ['componentPropertyDefinitions'] : [])]),
      reactions: (node.reactions || []).slice(0, 12).map(reaction => ({
        trigger: reaction.trigger?.type, actions: (reaction.actions || []).slice(0, 8).map(action => ({
          type: action.type, destinationId: action.destinationId, navigation: action.navigation,
        })),
      })),
    };
    if (node.type === 'INSTANCE' && typeof node.getMainComponentAsync === 'function') {
      const main = await node.getMainComponentAsync();
      context.component.main = main ? { id: main.id, name: main.name, remote: main.remote } : null;
    }
    nodes.push(context);
    if (level >= depth) continue;
    const children = node.children || [];
    const remaining = limit - nodes.length - queue.length;
    truncated ||= children.length > remaining;
    for (const child of children.slice(0, remaining)) queue.push({ node: child, level: level + 1 });
  }
  return { schemaVersion: DESIGN_BRIDGE_VERSION, file: figma.root.name, pageId: pageOf(root)?.id, rootId: root.id, depth, limit, truncated, nodes };
}

async function tokenSnapshot(args) {
  const [collections, variables] = await Promise.all([
    figma.variables.getLocalVariableCollectionsAsync(),
    figma.variables.getLocalVariablesAsync(),
  ]);
  if (args.collection_id && !collections.some(item => item.id === args.collection_id)) {
    throw new Error('Коллекция не найдена. Укажите ID локальной коллекции из figma_token_snapshot.');
  }
  const query = String(args.query ?? '').trim().toLowerCase();
  const matches = variables.filter(item => (!args.collection_id || item.variableCollectionId === args.collection_id)
    && (!query || item.name.toLowerCase().includes(query)));
  const offset = boundedNumber(args.offset, 0, 0, matches.length);
  const limit = boundedNumber(args.limit, 50, 1, 100);
  const page = matches.slice(offset, offset + limit);
  const collectionIds = new Set(page.map(item => item.variableCollectionId));
  const selectedCollections = args.collection_id ? collections.filter(item => item.id === args.collection_id)
    : collectionIds.size ? collections.filter(item => collectionIds.has(item.id)) : collections.slice(0, 100);
  const knownIds = new Set(variables.map(item => item.id));

  return {
    schemaVersion: DESIGN_BRIDGE_VERSION, file: figma.root.name, total: matches.length, totalCollections: collections.length,
    offset, ...(offset + page.length < matches.length ? { next_offset: offset + page.length } : {}),
    collections: selectedCollections.map(item => ({
      id: item.id, name: item.name, defaultModeId: item.defaultModeId,
      modes: item.modes.map(({ modeId, name }) => ({ id: modeId, name })),
    })),
    variables: page.map(item => ({
      id: item.id, name: item.name, collectionId: item.variableCollectionId, type: item.resolvedType,
      scopes: item.scopes || [], valuesByMode: Object.fromEntries(Object.entries(item.valuesByMode).map(([id, value]) => [
        id, value?.type === 'VARIABLE_ALIAS' ? { aliasId: value.id, inLocalCatalog: knownIds.has(value.id) } : plain(value),
      ])),
    })),
  };
}

const STREAM_DS_KEY = 'V64z9Zu1WugTBDLAkgxilK';
const STREAM_DS_BRAND = { id: '4:87', key: 'cbd3b982abfa3403aab90a248d91e38c5b5dba07' };

function nativeFileKey() {
  try { return figma.fileKey || ''; } catch { return ''; }
}

// Dynamic pages may stay unavailable offline. Identity must fail closed
// without blocking the local document session or its read-only commands.
async function identityAnchor(id) {
  let timer;
  try {
    return await Promise.race([
      figma.getNodeByIdAsync(id),
      new Promise(resolve => { timer = setTimeout(() => resolve(null), 1500); })
    ]);
  } finally {
    clearTimeout(timer);
  }
}

async function streamDSIdentity() {
  const fileKey = nativeFileKey();
  if (fileKey) return { fileKey, canonicalStreamDS: fileKey === STREAM_DS_KEY, identitySource: 'fileKey' };
  let match = false;
  try {
    const brand = await identityAnchor(STREAM_DS_BRAND.id);
    match = Boolean(brand?.type === 'COMPONENT' && !brand.remote && brand.key === STREAM_DS_BRAND.key);
  } catch { /* The active document may not expose the anchor. */ }
  return { fileKey: match ? STREAM_DS_KEY : '', canonicalStreamDS: match, identitySource: match ? 'localComponentKey' : 'unknown' };
}

const practiceName = 'StreamXR · Проверка действия';
const practiceBefore = 'Проверка начата';
const practiceAfter = 'Результат подтверждён';
let practiceId = null;
async function practiceTarget(args) {
  if (args.session !== bridgeSession || args.file_key !== STREAM_DS_KEY || !(await streamDSIdentity()).canonicalStreamDS)
    throw new Error('Откройте оригинал Stream DS и подключите Bridge.');
  if (args.action === 'open') {
    if (practiceId) throw new Error('Проверка уже идёт.');
    practiceId = 'pending';
    let node;
    try {
      const font = {family: 'Inter', style: 'Regular'};
      await figma.loadFontAsync(font);
      if (figma.currentPage.id !== args.page_id) throw new Error('Страница изменилась.');
      node = figma.createText();
      node.name = practiceName;
      node.fontName = font;
      node.characters = practiceBefore;
      const center = figma.viewport.center;
      node.x = center.x;
      node.y = center.y;
      node.setPluginData('streamxr.practice', bridgeSession);
      practiceId = node.id;
      return {id: node.id, page: args.page_id};
    } catch (error) {
      if (node && !node.removed) node.remove();
      practiceId = null;
      throw error;
    }
  }
  if (args.action !== 'close' || !args.node_id || args.node_id !== practiceId) throw new Error('Учебный слой не подтверждён.');
  const node = await nodeById(args.node_id);
  if (node.getPluginData('streamxr.practice') !== bridgeSession || node.name !== practiceName ||
      pageOf(node)?.id !== args.page_id || ![practiceBefore, practiceAfter].includes(node.characters)) {
    practiceId = null;
    throw new Error('Учебный слой был изменён другим участником. Он сохранён в документе.');
  }
  node.remove();
  practiceId = null;
  return {removed: args.node_id};
}

async function readOriginalText(args) {
  if (args.file_key !== STREAM_DS_KEY || args.session !== bridgeSession || !(await streamDSIdentity()).canonicalStreamDS)
    throw new Error('Сверка требует текущий сеанс оригинала Stream DS.');
  const ids = args.node_ids;
  if (!args.page_id || !Array.isArray(ids) || ids.length < 1 || ids.length > 32 || new Set(ids).size !== ids.length)
    throw new Error('Для сверки укажите страницу и от 1 до 32 разных слоёв.');
  const nodes = await Promise.all(ids.map(nodeById));
  const rows = nodes.map(node => {
    if (node.removed || node.type !== 'TEXT' || pageOf(node)?.id !== args.page_id)
      throw new Error('Текстовый слой больше не принадлежит странице: ' + node.id);
    return {id: node.id, characters: node.characters};
  });
  return {file_key: STREAM_DS_KEY, session: bridgeSession, page_id: args.page_id, rows};
}

async function changeOriginalText(args) {
  if (args.file_key !== STREAM_DS_KEY || args.session !== bridgeSession || !(await streamDSIdentity()).canonicalStreamDS) {
    throw new Error('Сеанс записи не принадлежит оригиналу Stream DS. Откройте оригинал и перечитайте слой.');
  }
  const batch = args.edits !== undefined;
  const edits = batch ? args.edits : [args];
  if (!args.page_id || !Array.isArray(edits) || !edits.length || edits.length > 32 ||
      edits.some(e => !e || typeof e.node_id !== 'string' || !e.node_id || typeof e.before !== 'string' || typeof e.after !== 'string') ||
      new Set(edits.map(e => e.node_id)).size !== edits.length || (batch && (args.node_id || args.before !== undefined || args.after !== undefined))) {
    throw new Error('Укажите страницу и от 1 до 32 разных подписей с исходным и новым текстом.');
  }
  const nodes = await Promise.all(edits.map(e => nodeById(e.node_id)));
  const fonts = new Map();
  function check(node, edit) {
    if (node.removed || node.type !== 'TEXT' || pageOf(node)?.id !== args.page_id) throw new Error('Слой или страница изменились: ' + edit.node_id);
    if (node.characters === edit.after) return false;
    if (node.characters !== edit.before) throw new Error('Текст изменился. Перечитайте слой ' + edit.node_id);
    const names = node.characters.length ? node.getRangeAllFontNames(0, node.characters.length) : [node.fontName];
    if (names.length !== 1 || node.hasMissingFont || node.fontName === figma.mixed ||
        node.getStyledTextSegments(['fontSize','fills','textStyleId','textDecoration','hyperlink','letterSpacing','lineHeight']).length > 1) {
      throw new Error('Для этой подписи требуется редактирование отдельных стилей текста.');
    }
    return names[0];
  }
  nodes.forEach((n,i) => { const font = check(n, edits[i]); if (font) fonts.set(JSON.stringify(font), font); });
  await Promise.all([...fonts.values()].map(font => figma.loadFontAsync(font)));
  const changes = nodes.map((node,i) => {
    const font = check(node, edits[i]);
    if (font && !fonts.has(JSON.stringify(font))) throw new Error('Шрифт изменился при подготовке правки.');
    return Boolean(font);
  });
  const written = [];
  try {
    for (let i = 0; i < nodes.length; i++) {
      if (changes[i]) { nodes[i].characters = edits[i].after; written.push(i); }
    }
    const rows = nodes.map((n,i) => {
      if (n.characters !== edits[i].after) throw new Error('Правка не подтверждена: ' + n.id);
      return { id:n.id, page:args.page_id, characters:n.characters, changed:changes[i] };
    });
    return batch ? {rows} : rows[0];
  } catch (error) {
    for (const i of written.reverse()) if (nodes[i].characters === edits[i].after) nodes[i].characters = edits[i].before;
    throw error;
  }
}

// This local component key belongs to the original training file. Duplicating a document
// produces new local component keys. Node IDs or a matching file name alone are insufficient.
const EXAM_FILE_KEY = 'z9bAMml3g1czzOJMVXsZNp';
const EXAM_PAGE_ID = '3:69';
const EXAM_ANCHOR = { id: '9:2', key: 'fda5f276278ddb04e91192fbe6966cf0338e1fea' };
const EXAM_ATTEMPT = 'streamxr.autolayout.attempt.v1';
const EXAM_REQUEST = 'streamxr.autolayout.request.v1';

function examCapabilities() {
  return {file_key:EXAM_FILE_KEY,page_id:EXAM_PAGE_ID,kinds:['auto_layout_padding','grid_resize','shared_variable','text_reflow','layout_wrap'],
    apply:'figma_exam_apply',observe:'figma_exam_observe',resize:'figma_exam_resize',updateVariable:'figma_exam_update_variable'};
}

async function examAnchor() {
  try {
    const anchor = await identityAnchor(EXAM_ANCHOR.id);
    if (anchor?.type === 'COMPONENT' && !anchor.remote && anchor.key === EXAM_ANCHOR.key &&
        anchor.parent?.id === EXAM_PAGE_ID && anchor.parent.type === 'PAGE') return anchor;
  } catch { /* Other files may not expose the training anchor. */ }
  return null;
}

async function examPage(args) {
  if (args.file_key !== EXAM_FILE_KEY || !/^[A-Za-z0-9_-]{1,80}$/u.test(args.attempt_id || ''))
    throw new Error('Неверная привязка учебной попытки.');
  const fileKey = nativeFileKey();
  if (fileKey && fileKey !== EXAM_FILE_KEY) throw new Error('Откройте оригинал файла «Обучение».');
  const anchor = await examAnchor();
  if (!anchor)
    throw new Error('Мост подключён к другому файлу. Откройте «Обучение» и запустите в нём StreamXR Bridge.');
  const page = anchor.parent;
  await page.loadAsync();
  return page;
}

function examSpec(input) {
  const integer = (value, low, high) => Number.isInteger(value) && value >= low && value <= high;
  if (input?.kind === 'text_reflow') {
    const {width, secondWidth, padding, characters} = input;
    if (width !== 320 || secondWidth !== 1024 || !integer(padding, 12, 32) ||
        typeof characters !== 'string' || characters.length < 90 || characters.length > 360 ||
        characters !== characters.trim() || /[\r\n\t]/u.test(characters) ||
        characters.split(/\s+/u).length < 12 || characters.split(/\s+/u).some(word => word.length > 28))
      throw new Error('Для проверки переноса нужны две ширины 320 и 1024 px и один абзац из 12 или более слов.');
    return {kind:'text_reflow', width, secondWidth, padding, characters};
  }
  if (input?.kind === 'shared_variable') {
    const name = value => typeof value === 'string' && value.trim().length > 0 && value.length <= 64 && !/[\r\n]/u.test(value);
    if (!name(input.variableName) || !/^#[0-9a-f]{6}$/iu.test(input.initialColor) || !/^#[0-9a-f]{6}$/iu.test(input.secondColor) ||
        input.initialColor.toUpperCase()===input.secondColor.toUpperCase() || !Array.isArray(input.items) ||
        input.items.length<2 || input.items.length>4 || input.items.some(item=>!name(item?.name)) ||
        new Set(input.items.map(item=>item.name.trim())).size!==input.items.length)
      throw new Error('Укажите имя цветовой переменной, два разных цвета и от двух до четырёх разных слоёв.');
    return {kind:'shared_variable',variableName:input.variableName.trim(),initialColor:input.initialColor.toUpperCase(),
      secondColor:input.secondColor.toUpperCase(),items:input.items.map(item=>({name:item.name.trim()}))};
  }
  if (input?.kind === 'layout_wrap') {
    const {width, secondWidth, gap, padding, itemSize, count} = input;
    if (!integer(width, 160, 1920) || !integer(secondWidth, 160, 1920) || width === secondWidth ||
        !integer(gap, 0, 96) || !integer(padding, 0, 96) || !integer(itemSize, 16, 240) ||
        !integer(count, 3, 12) || Math.min(width, secondWidth) < 2 * padding + itemSize)
      throw new Error('Для проверки переноса нужны две разные ширины, промежуток, отступ, размер элемента и от трёх до двенадцати элементов.');
    return {kind:'layout_wrap', width, secondWidth, gap, padding, itemSize, count};
  }
  if (input?.kind === 'grid_resize') {
    const {width, secondWidth, columns, margin, gutter, rowHeight} = input;
    if (!integer(width, 160, 1920) || !integer(secondWidth, 160, 1920) || width === secondWidth ||
        !integer(columns, 2, 12) || !integer(margin, 0, 96) || !integer(gutter, 0, 96) ||
        !integer(rowHeight, 8, 240) || Math.min(width, secondWidth) < 2 * margin + (columns - 1) * gutter + 8 * columns ||
        !Array.isArray(input.tiles) || input.tiles.length < 2 || input.tiles.length > 16)
      throw new Error('Проверьте две ширины, колонки, отступы, высоту строки и число плиток Grid.');
    const occupied = new Set();
    const names = new Set();
    const tiles = input.tiles.map(tile => {
      const name = typeof tile?.name === 'string' && tile.name.trim();
      if (!name || name.length > 64 || names.has(name) || !integer(tile.col, 0, columns - 1) ||
          !integer(tile.span, 1, columns - tile.col) || !integer(tile.row, 0, 15))
        throw new Error('Каждой плитке нужны уникальное имя и ячейки в пределах сетки.');
      names.add(name);
      for (let i = tile.col; i < tile.col + tile.span; i++) {
        const cell = tile.row * columns + i;
        if (occupied.has(cell)) throw new Error('Плитки пересекаются.');
        occupied.add(cell);
      }
      return {name, col:tile.col, span:tile.span, row:tile.row};
    });
    return {kind:'grid_resize', width, secondWidth, columns, margin, gutter, rowHeight, tiles};
  }
  if (!input || !['HORIZONTAL', 'VERTICAL'].includes(input.direction) ||
      !integer(input.spacing, 0, 96) || !integer(input.padding, 0, 96) ||
      !Array.isArray(input.children) || input.children.length < 2 || input.children.length > 8)
    throw new Error('Нужны направление, отступы и от двух до восьми элементов Auto Layout.');
  const children = input.children.map(child => {
    if (typeof child?.name !== 'string' || !child.name.trim() || child.name.length > 64 ||
        !integer(child.width, 8, 240) || !integer(child.height, 8, 160))
      throw new Error('У учебного элемента должны быть имя, ширина и высота в допустимом диапазоне.');
    return {name: child.name.trim(), width: child.width, height: child.height};
  });
  return {direction: input.direction, spacing: input.spacing, padding: input.padding, children};
}

function examReceipt(args, page, frame) {
  return {file_key: EXAM_FILE_KEY, page_id: page.id, attempt_id: args.attempt_id, node_id: frame.id};
}

const EXAM_VARIABLE = 'streamxr.exam.variable';
const EXAM_COLLECTION = 'streamxr.exam.collection';

function colorValue(value) {
  if (!value || ![value.r,value.g,value.b].every(n=>typeof n==='number' && n>=0 && n<=1) || (value.a ?? 1)!==1) return null;
  return '#' + [value.r,value.g,value.b].map(n=>Math.round(n*255).toString(16).padStart(2,'0')).join('').toUpperCase();
}

async function variableOfAttempt(node, attemptId) {
  const variable = await figma.variables.getVariableByIdAsync(node.getPluginData(EXAM_VARIABLE));
  const collection = await figma.variables.getVariableCollectionByIdAsync(node.getPluginData(EXAM_COLLECTION));
  if (!variable || !collection || variable.remote || collection.remote || variable.variableCollectionId!==collection.id ||
      variable.resolvedType!=='COLOR' || variable.getPluginData(EXAM_ATTEMPT)!==attemptId || collection.getPluginData(EXAM_ATTEMPT)!==attemptId)
    throw new Error('Переменная или коллекция больше не принадлежит этой учебной попытке.');
  return {variable, collection, value:colorValue(variable.valuesByMode[collection.defaultModeId])};
}

async function changeExamVariable(args) {
  const {page,node} = await ownedExamFrame(args);
  const spec = JSON.parse(node.getPluginData(EXAM_REQUEST));
  if (spec.kind!=='shared_variable') throw new Error('Эта попытка предназначена для другого упражнения.');
  const {variable,collection,value} = await variableOfAttempt(node,args.attempt_id);
  if (![spec.initialColor,spec.secondColor].includes(value)) throw new Error('Исходный цвет учебной переменной изменился.');
  if (value!==spec.secondColor) variable.setValueForMode(collection.defaultModeId,hex(spec.secondColor).color);
  reportExamStep(args.attempt_id,'Изменено значение общей переменной',node);
  return {...examReceipt(args,page,node),variableId:variable.id};
}

async function observeVariable(args, page, node, spec) {
  const {variable,collection,value} = await variableOfAttempt(node,args.attempt_id);
  const children = await Promise.all(node.children.map(async child=>{
    const fill = Array.isArray(child.fills) && child.fills[0];
    const aliasId = fill?.boundVariables?.color?.id || null;
    const alias = aliasId && await figma.variables.getVariableByIdAsync(aliasId);
    const resolvedColor = colorValue(alias ? alias.resolveForConsumer(child).value : fill?.color);
    return {id:child.id,name:child.name,aliasId,resolvedColor};
  }));
  return {...examReceipt(args,page,node),kind:spec.kind,stage:value===spec.initialColor?'initial':value===spec.secondColor?'changed':'external',
    variableId:variable.id,variableName:variable.name,collectionId:collection.id,value,children};
}

async function createReflowText(frame, spec, createdChildren) {
  const font = {family:'Inter',style:'Regular'};
  await loadFace(font);
  const text = figma.createText();
  createdChildren.push(text);
  frame.appendChild(text);
  text.fontName = font;
  text.fontSize = 16;
  text.lineHeight = {unit:'PIXELS',value:24};
  text.characters = spec.characters;
  text.name = 'Подпись';
  text.fills = [{type:'SOLID',color:{r:0.92,g:0.95,b:0.98}}];
  text.layoutSizingHorizontal = 'FILL';
  text.textAutoResize = 'HEIGHT';
  text.textTruncation = 'DISABLED';
}

function observeReflow(args, page, frame, spec) {
  return {...examReceipt(args,page,frame),kind:'text_reflow',
    stage:frame.width === spec.width ? 'initial' : frame.width === spec.secondWidth ? 'resized' : 'changed',
    layoutMode:frame.layoutMode,primaryAxisSizingMode:frame.primaryAxisSizingMode,
    width:frame.width,height:frame.height,padding:[frame.paddingTop,frame.paddingRight,frame.paddingBottom,frame.paddingLeft],
    children:frame.children.map(child => ({id:child.id,type:child.type,name:child.name,x:child.x,y:child.y,width:child.width,height:child.height,
      ...(child.type === 'TEXT' && {characters:child.characters,textAutoResize:child.textAutoResize,textTruncation:child.textTruncation,
        horizontalSizing:child.layoutSizingHorizontal,lineHeight:child.lineHeight?.unit === 'PIXELS' ? child.lineHeight.value : null,
        missingFont:child.hasMissingFont,visible:child.visible && child.opacity > 0})}))};
}

async function applyExam(args) {
  const spec = examSpec(args.spec);
  const page = await examPage(args);
  reportExamStep(args.attempt_id, 'Подтверждена учебная страница');
  await followReady;
  if (followLayer && figma.currentPage.id !== page.id) await figma.setCurrentPageAsync(page);
  const prior = page.children.filter(n => n.getPluginData(EXAM_ATTEMPT) === args.attempt_id);
  const serialized = JSON.stringify(spec);
  if (prior.length) {
    if (prior.length !== 1 || prior[0].type !== 'FRAME' || prior[0].getPluginData(EXAM_REQUEST) !== serialized)
      throw new Error('Эта попытка уже связана с другим состоянием.');
    reportExamStep(args.attempt_id, 'Найден фрейм этой попытки', prior[0]);
    return {...examReceipt(args, page, prior[0]), reused: true};
  }
  const y = page.children.reduce((bottom, n) => n.visible ? Math.max(bottom, n.y + n.height + 40) : bottom, 16);
  const frame = figma.createFrame();
  const createdChildren = [];
  let collection = null;
  try {
    page.appendChild(frame);
    const grid = spec.kind === 'grid_resize';
    const sharedColor = spec.kind === 'shared_variable';
    const reflow = spec.kind === 'text_reflow';
    const wrap = spec.kind === 'layout_wrap';
    let variable = null;
    if (sharedColor) {
      collection = figma.variables.createVariableCollection('Практика · ' + args.attempt_id);
      collection.setPluginData(EXAM_ATTEMPT,args.attempt_id);
      variable = figma.variables.createVariable(spec.variableName,collection,'COLOR');
      variable.setPluginData(EXAM_ATTEMPT,args.attempt_id);
      variable.setValueForMode(collection.defaultModeId,hex(spec.initialColor).color);
      frame.setPluginData(EXAM_VARIABLE,variable.id);
      frame.setPluginData(EXAM_COLLECTION,collection.id);
    }
    frame.name = (grid ? 'Grid · ' : sharedColor ? 'Переменная · ' : reflow ? 'Карточка · ' : wrap ? 'Перенос · ' : 'Auto Layout · ') + args.attempt_id;
    frame.x = 40;
    frame.y = y;
    frame.layoutMode = grid ? 'GRID' : sharedColor ? 'HORIZONTAL' : reflow ? 'VERTICAL' : wrap ? 'HORIZONTAL' : spec.direction;
    if (grid) {
      const rows = Math.max(...spec.tiles.map(tile => tile.row)) + 1;
      frame.resize(spec.width, 2 * spec.margin + rows * spec.rowHeight + (rows - 1) * spec.gutter);
      frame.gridColumnCount = spec.columns;
      frame.gridRowCount = rows;
      frame.gridRowGap = frame.gridColumnGap = spec.gutter;
      for (const track of frame.gridRowSizes) {
        track.type = 'FIXED';
        track.value = spec.rowHeight;
      }
      // The Plugin API creates equal FLEX column tracks in a new fixed GRID frame.
    } else if (reflow) {
      frame.resize(spec.width, 80);
      frame.counterAxisSizingMode = 'FIXED';
      frame.primaryAxisSizingMode = 'AUTO';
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
    const padding = grid ? spec.margin : sharedColor ? 16 : spec.padding;
    frame.paddingTop = frame.paddingBottom = frame.paddingLeft = frame.paddingRight = padding;
    frame.fills = [{type:'SOLID', color:{r:0.12,g:0.16,b:0.22}}];
    reportExamStep(args.attempt_id, sharedColor ? 'Создана общая цветовая переменная' : 'Настроены направление, интервалы и отступы', frame);
    if (reflow) await createReflowText(frame, spec, createdChildren);
    for (const child of grid ? spec.tiles : sharedColor ? spec.items : wrap ? Array.from({length: spec.count}, (_, i) => ({name: 'Элемент ' + (i + 1), width: spec.itemSize, height: spec.itemSize})) : spec.children || []) {
      const node = figma.createRectangle();
      createdChildren.push(node);
      if (grid) {
        frame.appendChildAt(node, child.row, child.col);
        node.gridColumnSpan = child.span;
        node.layoutSizingHorizontal = 'FILL';
        node.layoutSizingVertical = 'FILL';
      } else {
        frame.appendChild(node);
        node.resize(sharedColor ? 80 : child.width, sharedColor ? 56 : child.height);
      }
      node.name = child.name;
      const fill = {type:'SOLID',color:{r:0.35,g:0.65,b:0.88}};
      node.fills = [sharedColor ? figma.variables.setBoundVariableForPaint(fill,'color',variable) : fill];
    }
    frame.setPluginData(EXAM_REQUEST, serialized);
    frame.setPluginData(EXAM_ATTEMPT, args.attempt_id);
    reportExamStep(args.attempt_id, 'Добавлено элементов: ' + frame.children.length, frame);
    if (followLayer) {
      page.selection = [frame];
      figma.viewport.scrollAndZoomIntoView([frame]);
    }
    return {...examReceipt(args, page, frame), reused: false};
  } catch (error) {
    for (const node of createdChildren) if (!node.removed && node.parent !== frame) node.remove();
    if (!frame.removed) frame.remove();
    if (collection) collection.remove();
    throw error;
  }
}

async function ownedExamFrame(args) {
  const page = await examPage(args);
  const node = typeof args.node_id === 'string' && await figma.getNodeByIdAsync(args.node_id);
  if (!node || node.type !== 'FRAME' || node.parent?.id !== page.id || node.getPluginData(EXAM_ATTEMPT) !== args.attempt_id)
    throw new Error('Не найден фрейм этой учебной попытки.');
  return {page, node};
}

async function resizeExam(args) {
  const {page, node} = await ownedExamFrame(args);
  const spec = examSpec(JSON.parse(node.getPluginData(EXAM_REQUEST)));
  const layout = {grid_resize:'GRID',text_reflow:'VERTICAL',layout_wrap:'HORIZONTAL'}[spec.kind];
  if (!layout || node.layoutMode !== layout || ![spec.width,spec.secondWidth].includes(node.width))
    throw new Error('Фрейм изменился или не предназначен для проверки ширины.');
  if (node.width !== spec.secondWidth) node.resize(spec.secondWidth, node.height);
  if (spec.kind === 'text_reflow') node.primaryAxisSizingMode = 'AUTO';
  reportExamStep(args.attempt_id, 'Ширина фрейма · ' + node.width + ' px', node);
  return {...examReceipt(args,page,node), width:node.width};
}

async function observeExam(args) {
  const {page, node} = await ownedExamFrame(args);
  reportExamStep(args.attempt_id, 'Фрейм открыт для независимого чтения', node);
  const spec = JSON.parse(node.getPluginData(EXAM_REQUEST));
  if (spec.kind === 'shared_variable') return observeVariable(args,page,node,spec);
  if (spec.kind === 'text_reflow') return observeReflow(args,page,node,spec);
  if (spec.kind === 'layout_wrap') {
    const stage = node.width === spec.width ? 'initial' : node.width === spec.secondWidth ? 'resized' : 'changed';
    const rows = new Set(node.children.map(n => Math.round(n.y))).size;
    return {...examReceipt(args,page,node), kind:'layout_wrap', stage, layoutMode:node.layoutMode, layoutWrap:node.layoutWrap,
      width:node.width, height:node.height, itemSpacing:node.itemSpacing, counterAxisSpacing:node.counterAxisSpacing,
      padding:[node.paddingTop,node.paddingRight,node.paddingBottom,node.paddingLeft], rows,
      children:node.children.map(n => ({id:n.id,name:n.name,type:n.type,x:n.x,y:n.y,width:n.width,height:n.height}))};
  }
  if (spec.kind === 'grid_resize') {
    const tracks = sizes => sizes.map(track => ({type:track.type, value:track.value}));
    const grid = node.layoutMode === 'GRID';
    const stage = node.width === spec.width ? 'initial' : node.width === spec.secondWidth ? 'resized' : 'changed';
    return {...examReceipt(args,page,node), kind:'grid_resize', stage, layoutMode:node.layoutMode, width:node.width, height:node.height,
      padding:[node.paddingTop,node.paddingRight,node.paddingBottom,node.paddingLeft],
      ...(grid && {gridColumnCount:node.gridColumnCount,gridRowCount:node.gridRowCount,
        gridColumnGap:node.gridColumnGap,gridRowGap:node.gridRowGap,
        gridColumnSizes:tracks(node.gridColumnSizes),gridRowSizes:tracks(node.gridRowSizes)}),
      children:node.children.map(n => ({id:n.id,name:n.name,type:n.type,x:n.x,y:n.y,width:n.width,height:n.height,
        ...(grid && {row:n.gridRowAnchorIndex,col:n.gridColumnAnchorIndex,span:n.gridColumnSpan})}))};
  }
  return {...examReceipt(args,page,node), direction:node.layoutMode, spacing:node.itemSpacing, width:node.width, height:node.height,
    padding:[node.paddingTop,node.paddingRight,node.paddingBottom,node.paddingLeft],
    children:node.children.map(n => ({id:n.id,name:n.name,type:n.type,x:n.x,y:n.y,width:n.width,height:n.height}))};
}

const connectorTools = [
  "add_code_connect_map",
  "create_branch",
  "create_custom_skill",
  "create_generative_plugin",
  "create_new_file",
  "create_session",
  "create_shader",
  "download_assets",
  "edit_custom_skill",
  "export_video",
  "generate_diagram",
  "generate_figma_design",
  "generate_image",
  "generate_vector_illustration",
  "get_code_connect_map",
  "get_code_connect_suggestions",
  "get_comments",
  "get_context_for_code_connect",
  "get_design_context",
  "get_figjam",
  "get_generative_plugin",
  "get_interaction_context",
  "get_libraries",
  "get_metadata",
  "get_motion_context",
  "get_profile_for_chatgpt",
  "get_screenshot",
  "get_shader",
  "get_variable_defs",
  "list_file_shaders",
  "list_generative_plugins",
  "list_shaders",
  "open_figma_mcp_app_in_thread",
  "save_file_version",
  "search_design_system",
  "send_code_connect_mappings",
  "send_code_to_figma",
  "send_feedback",
  "update_generative_plugin",
  "update_shader",
  "upload_assets",
  "use_figma",
  "weave_build_workflow",
  "weave_cancel_tool_run",
  "weave_find_model",
  "weave_get_model_run_output",
  "weave_get_node_catalog",
  "weave_get_tool_inputs",
  "weave_get_tool_run_output",
  "weave_get_workflow",
  "weave_list_tools",
  "weave_request_report",
  "weave_run_model",
  "weave_run_tool",
  "weave_search_workspace",
  "weave_upload_asset",
  "whoami"
];
const bridgeRoutes = {
  create_session: 'figma_session',
  get_metadata: 'figma_tree',
  get_design_context: 'figma_design_context',
  get_variable_defs: 'figma_token_snapshot',
  get_screenshot: 'figma_shot',
  download_assets: 'figma_shot',
  get_context_for_code_connect: 'figma_design_context'
};

async function inspectDocument(args) {
  const operation = args.operation;
  if (operation === 'catalog') {
    const local = ['get_interaction_context','get_motion_context','search_design_system','get_libraries','get_code_connect_suggestions'];
    return { localOperations: ['pages','styles','variables', ...local],
      tools: connectorTools.map(name => ({
        name, route: bridgeRoutes[name] || (local.includes(name) ? 'figma_inspect' : null),
        availability: bridgeRoutes[name] || local.includes(name) ? 'local_subset' : 'requires_cloud_connector'
      })) };
  }
  if (operation === 'pages') {
    return {current: figma.currentPage.id, pages: figma.root.children.map(p => ({id:p.id, name:p.name}))};
  }
  if (operation === 'styles') {
    const rows = [];
    for (const read of ['getLocalPaintStylesAsync','getLocalTextStylesAsync','getLocalEffectStylesAsync','getLocalGridStylesAsync']) {
      for (const style of await figma[read]()) rows.push({id:style.id,name:style.name,type:style.type,key:style.key});
    }
    return {styles: rows};
  }
  if (operation === 'variables') {
    const collections = await figma.variables.getLocalVariableCollectionsAsync();
    return {collections: collections.map(c => ({id:c.id, name:c.name, modes:c.modes, variableIds:c.variableIds}))};
  }
  if (operation === 'get_libraries') {
    const collections = await figma.teamLibrary.getAvailableLibraryVariableCollectionsAsync();
    return {variableCollections:collections.map(c => ({name:c.name, key:c.key, library:c.libraryName}))};
  }
  if (operation === 'search_design_system' || operation === 'get_code_connect_suggestions') {
    const query = String(args.query || '').trim().toLowerCase();
    if (!query) throw new Error('Укажите название компонента в query.');
    const page = args.node_id ? await figma.getNodeByIdAsync(args.node_id) : figma.currentPage;
    if (page?.type !== 'PAGE') throw new Error('Нужен ID страницы.');
    await page.loadAsync();
    const matches = page.findAllWithCriteria({types:['COMPONENT','COMPONENT_SET']})
      .filter(node => node.name.toLowerCase().includes(query));
    return {page:page.id,total:matches.length, components:matches.slice(0,100).map(node => ({
      id:node.id, key:node.key, name:node.name, type:node.type, properties:Object.keys(node.componentPropertyDefinitions || {})
    }))};
  }
  if (operation === 'get_interaction_context' || operation === 'get_motion_context') {
    if (!args.node_id) throw new Error('Укажите node_id фрейма или слоя.');
    const root = await figma.getNodeByIdAsync(args.node_id);
    if (!root || ['DOCUMENT','PAGE'].includes(root.type)) throw new Error('Нужен фрейм или слой.');
    const pending = [root], layers = [];
    let visited = 0;
    while (pending.length && visited < 2000 && layers.length < 100) {
      const node = pending.pop();
      visited++;
      if (node.reactions?.length) layers.push({id:node.id, name:node.name, reactions:node.reactions});
      if ('children' in node) for (const child of node.children) pending.push(child);
    }
    return {root:root.id, layers, visited, truncated:pending.length > 0};
  }
  throw new Error('Неизвестная операция. Используйте figma_inspect с operation=catalog.');
}

async function run(tool, args) {
  if (tool === 'figma_inspect') return inspectDocument(args);
  if (tool === 'figma_exam_capabilities') {
    const page = await examPage(args);
    return {training:examCapabilities(),page_id:page.id,attempt_id:args.attempt_id,session:bridgeSession};
  }
  if (tool === 'figma_exam_apply') return applyExam(args);
  if (tool === 'figma_exam_resize') return resizeExam(args);
  if (tool === 'figma_exam_update_variable') return changeExamVariable(args);
  if (tool === 'figma_exam_observe') return observeExam(args);
  if (tool === 'figma_practice_target') return practiceTarget(args);
  if (tool === 'figma_read_text') return readOriginalText(args);
  if (tool === 'figma_ds_text') return changeOriginalText(args);
  const write = ['figma_create', 'figma_update', 'figma_prototype', 'figma_render_asis', 'figma_local_gradients', 'figma_delete', 'figma_eval'].includes(tool)
    || ['figma_page', 'figma_vars', 'figma_styles'].includes(tool) && !['list', 'select', 'get', undefined].includes(args.action);
  if (write && (/^stream ds$/iu.test(figma.root.name.trim()) || args.output_scope?.file_key === STREAM_DS_KEY)) {
    if (!(await streamDSIdentity()).canonicalStreamDS) throw new Error('Запись остановлена. Открыта копия Stream DS.');
  }
  if (tool === 'figma_capabilities') {
    return {
      schemaVersion: DESIGN_BRIDGE_VERSION, bridgeVersion:BRIDGE_RELEASE, liveActivity:1, renderReceipt:1, session: bridgeSession, editor: figma.editorType, file: figma.root.name,
      local: true, documentAccess: 'dynamic-page',
      designContextBatch: { maxRoots: 12, maxNodes: 50 }, originalTextBatch: { maxEdits: 32, readBack: true },
      read: ['figma_inspect', 'figma_read_text', 'figma_session', 'figma_tree', 'figma_components', 'figma_design_context', 'figma_token_snapshot', 'figma_styles', 'figma_study_notes', 'figma_shot'],
      write: ['figma_create', 'figma_update', 'figma_prototype', 'figma_ds_text'],
      training: examCapabilities(),
      notes: ['Читай дерево для ID, затем контекст конкретного узла.', 'Проверяй страницу перед записью и перечитывай узел после неё.',
        'Значения токенов привязаны к ID режимов. Алиас хранит ссылку на переменную, внешние ссылки проверяются отдельно.'],
    };
  }
  if (tool === 'figma_design_context') return designContext(args);
  if (tool === 'figma_token_snapshot') return tokenSnapshot(args);
  if (tool === 'figma_help') return HELP;
  if(tool==='figma_study_notes'){const local=await figma.clientStorage.getAsync(studyKey) || [];const core=Array.isArray(args.records)?args.records:null;if(core){const map=new Map(local.filter(x=>x&&x.key).map(x=>[x.key,x]));for(const r of core)if(r&&r.key)map.set(r.key,r);const merged=[...map.values()];await figma.clientStorage.setAsync(studyKey,merged);return {records:merged,syncedFromCore:core.length};}return {records:local};}
  if (tool === 'figma_session') return { file: figma.root.name, ...await streamDSIdentity(), session: bridgeSession, page: figma.currentPage.id, outputScope: 3, activityPanel: 1, inspectAppearance: 1, variableFaces: 1, stableAsIs: 1, independentTextRead: 1 };

  if (tool === 'figma_info') {
    const o = {
      file: figma.root.name,
      page: figma.currentPage?.name,
      selection: (figma.currentPage.selection || []).map(brief)
    };
    if (args.fonts !== undefined) {
      const q = String(args.fonts).toLowerCase();
      const all = await figma.listAvailableFontsAsync();
      const by = {};
      all.forEach(function (f) {
        if (f.fontName.family.toLowerCase().indexOf(q) >= 0) {
          (by[f.fontName.family] = by[f.fontName.family] || []).push(f.fontName.style);
        }
      });
      o.fonts = Object.keys(by).slice(0, 30).map(function (k) { return { family: k, styles: by[k] }; });
    }
    return o;
  }

  if (tool === 'figma_components') {
    const page = args.page_id ? await nodeById(args.page_id) : figma.currentPage;
    if (page.type !== 'PAGE') throw new Error('page_id должен указывать на страницу из figma_page.');
    await page.loadAsync();
    const query = String(args.query || '').trim().toLowerCase();
    const matches = page.findAllWithCriteria({ types: ['COMPONENT', 'COMPONENT_SET'] })
      .filter((node) => ((node.parent?.type === 'COMPONENT_SET' ? node.parent?.name + ' / ' : '') + node?.name).toLowerCase().includes(query));
    const offset = Math.max(0, Math.floor(Number(args.offset) || 0));
    return { file: figma.root.name, page: { id: page.id, name: page?.name }, total: matches.length, offset,
      components: matches.slice(offset, offset + 50).map((node) => ({
        id: node.id, name: node?.name, type: node.type, variantSet: node.parent?.type === 'COMPONENT_SET' ? node.parent?.name : null,
        instanceReady: node.type === 'COMPONENT'
      })),
    };
  }

  if (tool === 'figma_tree') {
    const depth = Math.min(Math.max(num(args.depth, 1), 0), args.node_id ? 8 : 4);
    const root = args.node_id ? await nodeById(args.node_id) : figma.currentPage;
    const o = {
      file: figma.root.name,
      fileKey: (await streamDSIdentity()).fileKey,
      page: figma.currentPage?.name,
      rootPage: { id: pageOf(root)?.id, name: pageOf(root)?.name,
        outputOwner: pageOf(root)?.getPluginData(outputOwnerKey) || undefined },
      pages: (figma.root.children || []).map(function (p) { return { id: p.id, name: p?.name }; })
    };
    if (root === figma.currentPage) o.nodes = root.children.slice(0, 100).map(function (c) { return tree(c, depth - 1); });
    else o.node = tree(root, depth, args.appearance === true && depth <= 2);
    return o;
  }

  if (tool === 'figma_shot') {
    const node = args.node_id ? await nodeById(args.node_id) : figma.currentPage.selection[0];
    if (!node) throw new Error('Нет выделения и не задан node_id');
    if (typeof node.exportAsync !== 'function') throw new Error('Узел не поддерживает экспорт');
    const scale = Number(args.scale) || 1;
    const bytes = await node.exportAsync({ format: 'PNG', constraint: { type: 'SCALE', value: scale } });
    return { name: node?.name || 'frame', b64: figma.base64Encode(bytes) };
  }

  if (tool === 'figma_prototype') {
    const scope = args.output_scope;
    if (scope) {
      const permitted = (scope.allowed_names || []).map((name) => getOutputPage({ ...scope, name })?.id).filter(Boolean);
      if (!permitted.includes(args.source_page_id) || !permitted.includes(args.target_page_id)) {
        throw new Error('Исходная и целевая страницы прототипа должны быть согласованными страницами этого проекта.');
      }
    }
    return await buildWorkspacePrototype(args);
  }

  if(tool==='figma_local_gradients'){
    const page=getOutputPage(args.output_scope);
    if(!page || !/^AS[- ]IS\b/iu.test(page.name))throw new Error('Не подтверждена страница AS-IS.');
    await page.loadAsync();
    const roots=page.children.filter(n=>n.type==='FRAME' && n.name.startsWith('StreamXR · ') && (n.getPluginData('streamxr.asisKey')===n.name || args.verified?.includes(n.id)));
    const helper=n=>n.type==='RECTANGLE' && (n.name==='Линейный градиент' || /^Фоновое свечение \d+$/u.test(n.name)) && n.fills?.length===1 && n.fills[0].type===(n.name==='Линейный градиент'?'GRADIENT_LINEAR':'GRADIENT_RADIAL');
    let changed=0,remaining=0;
    for(const root of roots){
      for(const n of root.findAll(helper)){
        const parent=n.parent;
        if(root.locked || n.locked || parent.locked || parent.type!=='FRAME' || n.reactions?.length || n.opacity!==1)continue;
        const [[a,b,x],[d,e,y]]=n.relativeTransform,det=a*e-b*d;
        if(!det || !Array.isArray(parent.fills))continue;
        const u=[e*parent.width/n.width/det,-b*parent.height/n.width/det,(b*y-e*x)/n.width/det];
        const v=[-d*parent.width/n.height/det,a*parent.height/n.height/det,(d*x-a*y)/n.height/det];
        const original=n.fills[0],matrix=original.gradientTransform.map(([i,j,k])=>[i*u[0]+j*v[0],i*u[1]+j*v[1],i*u[2]+j*v[2]+k]);
        parent.fills=[...parent.fills,{...original,gradientTransform:matrix}];
        n.remove();changed++;
      }
      remaining+=root.findAll(helper).length;
    }
    if(changed)figma.commitUndo();
    return {roots:roots.length,changed,remaining};
  }
  if (tool==='figma_render_asis' || tool==='figma_prune_asis') {
    const page=getOutputPage(args.output_scope);
    if (!page || page.id!==args.page_id || !/^AS[- ]IS\b/iu.test(page.name) || !/^StreamXR · [^\n]+$/u.test(args.base)) throw new Error('Не подтверждена рабочая страница AS-IS.');
    await page.loadAsync();
    const stem=args.base+' · ';
    if (tool==='figma_prune_asis') {
      const removed=[], preserved=[];
      const plan=args.groups || [];
      const protectedIds=new Set();
      await figma.loadAllPagesAsync();
      for (const p of figma.root.children) {
        for (const flow of p.flowStartingPoints || []) protectedIds.add(flow.nodeId);
        for (const n of p.findAll(n=>('reactions' in n) && n.reactions?.length>0)) {
          protectedIds.add(n.id);
          for (const reaction of n.reactions) for (const action of reaction.actions || []) if (action.destinationId) protectedIds.add(action.destinationId);
        }
      }
      for(const group of plan) {
        const kept=await nodeById(group.keep);
        if(kept.type!=='FRAME' || kept.parent?.id!==page.id || kept.name!==group.name || !kept.name.startsWith(stem)) throw new Error('Изменился сохраняемый фрейм.');
        for(const old of group.old) {
          const n=await figma.getNodeByIdAsync(old.id);
          if(!n) continue;
          const suffix=n.name.slice(stem.length);
          if(n.id===kept.id || n.type!=='FRAME' || n.parent?.id!==page.id || n.name!==old.name || !n.name.startsWith(stem)
            || !/^(?:\d+×\d+ · )?\d+\.\d+\.\d+$/u.test(suffix) || n.width!==kept.width || n.height!==kept.height
            || n.locked || protectedIds.has(n.id) || n.findOne(c=>c.locked || protectedIds.has(c.id) || ['COMPONENT','COMPONENT_SET','INSTANCE'].includes(c.type))) {preserved.push(old.id);continue;}
          n.remove();removed.push(old.id);
        }
      }
      if(removed.length) figma.commitUndo();
      return {removed,preserved};
    }
    const spec=args.frame;
    if (!spec || spec.type!=='FRAME' || spec.name!==stem+spec.width+'×'+spec.height || !/^\d+\.\d+\.\d+$/u.test(args.revision)) throw new Error('Неверный фрейм AS-IS.');
    validateNodeSpec(spec,'frame');
    const matches=page.children.filter(n=>n.name===spec.name);
    let root=matches[0];
    if(matches.length>1 || (root && (root.type!=='FRAME' || root.locked || root.getPluginData('streamxr.asisKey')!==spec.name))) throw new Error('Целевой фрейм не принадлежит автоматической отрисовке.');
    const oldSize=spec.width===1920?'1100×750':spec.width===2560?'2560×1369':'';
    const legacy=!root && oldSize && page.children.find(n=>n.type==='FRAME' && n.name===stem+oldSize && n.getPluginData('streamxr.asisKey')===n.name && !n.locked);
    if(legacy)root=legacy;
    if (root?.getPluginData('streamxr.asisHash')===args.hash) {root.setPluginData('streamxr.asisRevision',args.revision);return {existing:[brief(root)]};}
    const ctx={create:true,asis:true,warn:[],created:[]};
    let stage;
    const previous=root ? [...root.children] : [];
    if(root && root.findOne(n=>n.locked || ['COMPONENT','COMPONENT_SET','INSTANCE'].includes(n.type) || n.reactions?.length)) throw new Error('В рабочем фрейме есть защищённые слои.');
    try {
      stage=await build({...spec,name:'Сборка AS-IS',visible:false},page,ctx);
      if(root) {
        for(const n of [...stage.children]) root.appendChild(n);
        for(const n of previous) stage.appendChild(n);
        if(legacy){root.resize(spec.width,spec.height);root.x=spec.x;root.y=spec.y;}
        root.fills=stage.fills;root.clipsContent=stage.clipsContent;
      } else root=stage;
      root.name=spec.name;root.visible=true;
      root.setPluginData('streamxr.asisKey',spec.name);root.setPluginData('streamxr.asisHash',args.hash);
      root.setPluginData('streamxr.asisRevision',args.revision);
      if(stage!==root) stage.remove();
    } catch(error) {
      if(root && stage!==root) for(const [i,n] of previous.entries()) if(!n.removed) root.insertChild(i,n);
      for(const n of ctx.created.reverse()) if(!n.removed)n.remove();
      throw error;
    }
    figma.commitUndo();
    return {existing:[brief(root)],warnings:ctx.warn};
  }
  if (tool === 'figma_create') {
    const specs = Array.isArray(args.nodes) ? args.nodes : (args.nodes ? [args.nodes] : []);
    if (!specs.length) throw new Error('nodes пуст');
    const scope = args.output_scope;
    const sources = Array.isArray(scope?.source_pages) ? scope.source_pages : null;
    for (const [index, spec] of specs.entries()) {
      const path = `nodes[${index}]`;
      validateNodeSpec(spec, path);
      await validateComponentRefs(spec, path, sources);
    }
    let output = scope ? getOutputPage(scope) : null;
    let parent = args.parent_id ? await nodeById(args.parent_id) : null;
    if (scope && parent && (!output || pageOf(parent)?.id !== output.id)) {
      throw new Error('Родитель находится вне рабочей страницы прототипа. Для нового экрана опусти parent_id.');
    }
    const previous = figma.currentPage;
    const newPage = scope && !output ? makeOutputPage(scope) : null;
    output ||= newPage;
    parent ||= output || previous;
    const ctx = { create: true, warn: [], created: [] };
    const made = [];
    const existing = [];
    try {
      if (output && previous.id !== output.id) await figma.setCurrentPageAsync(output);
      for (const spec of specs) {
        const duplicate = output && parent.id === output.id && up(spec.type || 'FRAME') === 'FRAME' && spec.name
          ? parent.children.filter((node) => node.type === 'FRAME' && node?.name === spec.name) : [];
        if (duplicate.length > 1) throw new Error(`Найдено несколько экранов «${spec.name}». Укажи нужный ID.`);
        if (duplicate.length) existing.push(duplicate[0]);
        else made.push(await build(spec, parent, ctx));
      }
    } catch (error) {
      for (const node of ctx.created.reverse()) if (!node.removed) node.remove();
      if (newPage && !newPage.children.length) {
        await figma.setCurrentPageAsync(previous);
        newPage.remove();
      }
      throw error;
    }
    if (made.length) figma.commitUndo();
    return { created: (made || []).map(result), existing: (existing || []).map(result), warnings: ctx.warn,
      page: { id: pageOf(parent)?.id, name: pageOf(parent)?.name } };
  }

  if (tool === 'figma_update') {
    const list = Array.isArray(args.updates) && args.updates.length ? args.updates : [{ node_id: args.node_id, props: args.props }];
    const output = args.output_scope ? getOutputPage(args.output_scope) : null;
    if (args.output_scope) {
      if (!output) throw new Error('Рабочей страницы пока нет. Сначала создай экран через figma_create.');
      for (const entry of list) {
        const node = await nodeById(entry?.node_id);
        const parent = entry.props?.parent_id ? await nodeById(entry.props.parent_id) : node.parent;
        if (node.type === 'PAGE' || pageOf(node)?.id !== output.id || pageOf(parent)?.id !== output.id) {
          throw new Error('Изменять и перемещать можно только узлы рабочей страницы прототипа.');
        }
      }
    }
    const ctx = { create: false, warn: [] };
    const out = [];
    for (const u of list) {
      if (!u || !u.node_id) throw new Error('Не задан node_id');
      const n = await nodeById(u.node_id);
      const p = u.props || {};
      if (p.parent_id) {
        const np = container(await nodeById(p.parent_id));
        if (p.index !== undefined && 'insertChild' in np) np.insertChild(Number(p.index), n);
        else np.appendChild(n);
      }
      await applyProps(n, p, ctx);
      if (p.prototypeOutcome !== undefined) out.push(await createPrototypeOutcome(n, p.prototypeOutcome));
      if (p.prototypeTargetId !== undefined) await retargetPrototype(n, String(p.prototypeTargetId), Boolean(output));
      out.push(brief(n));
    }
    figma.commitUndo();
    return { updated: out, warnings: ctx.warn };
  }

  if (tool === 'figma_delete') {
    const ids = Array.isArray(args.node_ids) ? args.node_ids : [];
    if (!ids.length) throw new Error('node_ids пуст');
    let count = 0;
    for (const id of ids) { const n = await nodeById(id); n.remove(); count += 1; }
    figma.commitUndo();
    return { removed: count };
  }

  if (tool === 'figma_select') {
    const nodes = [];
    for (const id of (args.node_ids || [])) nodes.push(await nodeById(id));
    figma.currentPage.selection = nodes;
    if (args.zoom !== false && nodes.length) figma.viewport.scrollAndZoomIntoView(nodes);
    return { selected: (nodes || []).map(brief) };
  }

  if (tool === 'figma_page') {
    const act = String(args.action || 'list');
    const cur = figma.currentPage;
    const find = function () {
      if (args.id) return figma.root.children.find((page) => page.id === args.id);
      const candidates = figma.root.children.filter((page) => page?.name === args.name);
      if (candidates.length > 1) throw new Error('На странице несколько совпадений по имени. Выбери точный id из списка.');
      return candidates[0];

    };
    let createdPage = false;
    if (act === 'create') {
      if (args.output_scope) {
        const scope = args.output_scope;
        const existing = getOutputPage(scope);
        let page = existing;
        if (scope.adopt_id) {
          const target = figma.root.children.find(p => p.id === scope.adopt_id);
          if (!target || scope.file_key !== STREAM_DS_KEY || !(await streamDSIdentity()).canonicalStreamDS)
            throw Error('Документ или страница не подтверждены.');
          await target.loadAsync();
          if (target.removed || target.name !== scope.name || figma.root.children.filter(p=>p.name===scope.name).length !== 1
              || (existing && existing.id !== target.id)) throw Error('Изменилась страница назначения.');
          if (!existing) {
            if (target.children.length || target.getPluginData(outputOwnerKey) || target.getPluginData(outputNameKey))
              throw Error('Можно привязать только пустую свободную страницу.');
            target.setPluginData(outputNameKey,scope.name);
            target.setPluginData(outputOwnerKey,scope.owner);
            page = target;
          }
        }
        page = page || makeOutputPage(scope);
        await figma.setCurrentPageAsync(page);
        createdPage = !existing && !scope.adopt_id;
      } else {
        const pg = (args.reuse_existing === true ? find() : null) || figma.createPage();
        if (pg.name !== args.name) pg.name = String(args.name || 'Новая страница');
        await figma.setCurrentPageAsync(pg);
        createdPage = pg !== cur;
      }
    } else if (act === 'switch') {
      const pg = find();
      if (!pg) throw new Error('Страница не найдена');
      await figma.setCurrentPageAsync(pg);
    } else if (act === 'rename') {
      const pg = find();
      if (!pg) throw new Error('Страница не найдена');
      pg.name = String(args.new_name || pg.name);
    } else if (act !== 'list') throw new Error('action: list, switch, create, rename');
    return {
      current: figma.currentPage?.name, current_id: figma.currentPage.id, created: createdPage,
      pages: (figma.root.children || []).map(function (p) { return { id: p.id, name: p?.name }; }),
      previous: cur.name
    };
  }

  if (tool === 'figma_styles') {
    const act = String(args.action || 'list');
    if (act === 'list') {
      const ps = await figma.getLocalPaintStylesAsync();
      const ts = await figma.getLocalTextStylesAsync();
      const es = await figma.getLocalEffectStylesAsync();
      return {
        paint: (ps || []).map(function (s) { return { id: s.id, name: s.name }; }),
        text: (ts || []).map(function (s) { return { id: s.id, name: s.name, size: s.fontSize }; }),
        effect: (es || []).map(function (s) { return { id: s.id, name: s.name }; })
      };
    }
    if (act === 'create_paint') {
      const s = figma.createPaintStyle();
      s.name = String(args.name);
      s.paints = paints(args.color);
      figma.commitUndo();
      return { id: s.id, name: s.name };
    }
    if (act === 'create_text') {
      const s = figma.createTextStyle();
      const font = { family: args.fontFamily || 'Inter', style: args.fontStyle || 'Regular' };
      await figma.loadFontAsync(font);
      s.name = String(args.name);
      s.fontName = font;
      if (args.fontSize !== undefined) s.fontSize = Number(args.fontSize);
      if (args.lineHeight !== undefined) s.lineHeight = { unit: 'PIXELS', value: Number(args.lineHeight) };
      figma.commitUndo();
      return { id: s.id, name: s.name };
    }
    throw new Error('action: list, create_paint, create_text');
  }

  if (tool === 'figma_vars') {
    const act = String(args.action || 'list');
    if (act === 'list') {
      const cols = await figma.variables.getLocalVariableCollectionsAsync();
      const vars = await figma.variables.getLocalVariablesAsync();
      return {
        collections: (cols || []).map(function (c) { return { id: c.id, name: c.name, modes: (c.modes || []).map(function (m) { return m.name; }) }; }),
        variables: vars.slice(0, 300).map(function (v) { return { id: v.id, name: v.name, type: v.resolvedType, collection: v.variableCollectionId }; })
      };
    }
    if (act === 'create') {
      const col = figma.variables.createVariableCollection(String(args.name || 'Tokens'));
      const modes = Array.isArray(args.modes) && args.modes.length ? args.modes : ['Default'];
      col.renameMode(col.modes[0].modeId, String(modes[0]));
      for (let i = 1; i < modes.length; i += 1) col.addMode(String(modes[i]));
      const modeId = {};
      col.modes.forEach(function (m) { modeId[m.name] = m.modeId; });
      const made = [];
      for (const v of (args.variables || [])) {
        const type = up(v.type || 'COLOR');
        const vr = figma.variables.createVariable(String(v.name), col, type);
        const vals = v.values || (v.value !== undefined ? (function () { const o = {}; o[modes[0]] = v.value; return o; })() : {});
        for (const k of Object.keys(vals)) {
          if (!modeId[k]) continue;
          let val = vals[k];
          if (type === 'COLOR') { const c = hex(val); val = { r: c.color.r, g: c.color.g, b: c.color.b, a: c.a }; }
          vr.setValueForMode(modeId[k], val);
        }
        made.push({ id: vr.id, name: vr.name });
      }
      figma.commitUndo();
      return { collection: { id: col.id, name: col.name }, variables: made };
    }
    throw new Error('action: list, create');
  }

  if (tool === 'figma_eval') {
    const AsyncFunction = Object.getPrototypeOf(async function () {}).constructor;
    let fn;
    try { fn = new AsyncFunction('figma', String(args.code || '')); }
    catch (e) { throw new Error('Не удалось разобрать код: ' + (e && e.message ? e.message : e)); }
    const r = await fn(figma);
    figma.commitUndo();
    return plain(r);
  }

  throw new Error('Неизвестный инструмент: ' + tool);
}
