// StreamXR Bridge v2 — выполняет команды моста внутри Figma.
figma.showUI(__html__, { visible: false, width: 1, height: 1 });

figma.ui.onmessage = async function (msg) {
  if (msg && msg.note) { figma.notify(String(msg.note), { timeout: 6000 }); return; }
  if (!msg || !msg.id || !msg.cmd) return;
  try {
    const data = await run(msg.cmd.tool, msg.cmd.args || {});
    figma.ui.postMessage({ id: msg.id, ok: true, data: data });
  } catch (e) {
    figma.ui.postMessage({ id: msg.id, ok: false, data: String(e && e.message ? e.message : e) });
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
  'FRAME без fills создаётся прозрачным. Верхнеуровневые узлы без x ставятся правее существующих. После создания узлы выделяются.',
  'FIGMA_UPDATE: props принимает те же свойства, плюс parent_id и index для переноса в другой фрейм.',
  'Шрифты: figma_info {fonts:"Inter"}. Всё нестандартное: figma_eval.'
].join('\n');

async function nodeById(id) {
  const n = figma.getNodeByIdAsync ? await figma.getNodeByIdAsync(String(id)) : figma.getNodeById(String(id));
  if (!n) throw new Error('Узел не найден: ' + id);
  return n;
}

function brief(n) {
  return {
    id: n.id, name: n.name, type: n.type,
    x: Math.round(n.x || 0), y: Math.round(n.y || 0),
    w: Math.round(n.width || 0), h: Math.round(n.height || 0)
  };
}

function tree(n, depth) {
  const o = brief(n);
  if (n.type === 'TEXT') o.text = String(n.characters || '').slice(0, 80);
  if ('children' in n) {
    if (depth > 0) {
      o.children = n.children.slice(0, 100).map(function (c) { return tree(c, depth - 1); });
      if (n.children.length > 100) o.more = n.children.length - 100;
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
      gradientTransform: [[c, s, 0.5 - 0.5 * c - 0.5 * s], [-s, c, 0.5 + 0.5 * s - 0.5 * c]],
      gradientStops: v.stops.map(function (st) {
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

async function loadNodeFonts(n) {
  if (n.fontName !== figma.mixed) { await figma.loadFontAsync(n.fontName); return; }
  const fonts = n.getRangeAllFontNames(0, n.characters.length);
  for (const f of fonts) await figma.loadFontAsync(f);
}

async function prepareText(n, p) {
  await loadNodeFonts(n);
  if (p.fontFamily || p.fontStyle || p.fontWeight !== undefined) {
    const cur = n.fontName === figma.mixed ? { family: 'Inter', style: 'Regular' } : n.fontName;
    const target = { family: p.fontFamily || cur.family, style: styleOf(p) || cur.style };
    try { await figma.loadFontAsync(target); }
    catch (e) { throw new Error('Шрифт недоступен: ' + target.family + ' ' + target.style + '. Проверьте имя через figma_info {fonts:"..."}'); }
    n.fontName = target;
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
  if (p.name !== undefined) n.name = String(p.name);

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
  if (spec.children === undefined) return;
  if (!Array.isArray(spec.children)) throw new Error(path + '.children: ожидается массив');
  if (spec.children.length && !['FRAME', 'COMPONENT'].includes(type)) {
    throw new Error(path + ': ' + type + ' не поддерживает children. Используй FRAME.');
  }
  spec.children.forEach(function (child, index) { validateNodeSpec(child, path + '.children[' + index + ']'); });
}

async function build(spec, parent, ctx) {
  const t = up(spec.type || 'FRAME');
  let n;
  if (t === 'FRAME') { n = figma.createFrame(); n.fills = []; }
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

function result(n) {
  const o = brief(n);
  if ('children' in n && n.children.length) o.children = n.children.map(result);
  return o;
}

function plain(v) {
  if (v === undefined) return null;
  try { return JSON.parse(JSON.stringify(v)); } catch (e) { return String(v); }
}

async function run(tool, args) {
  if (tool === 'figma_help') return HELP;

  if (tool === 'figma_info') {
    const o = {
      file: figma.root.name,
      page: figma.currentPage.name,
      selection: figma.currentPage.selection.map(brief)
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

  if (tool === 'figma_tree') {
    const depth = Math.min(Math.max(num(args.depth, 1), 0), 4);
    const root = args.node_id ? await nodeById(args.node_id) : figma.currentPage;
    const o = {
      file: figma.root.name,
      page: figma.currentPage.name,
      pages: figma.root.children.map(function (p) { return { id: p.id, name: p.name }; })
    };
    if (root === figma.currentPage) o.nodes = root.children.slice(0, 100).map(function (c) { return tree(c, depth - 1); });
    else o.node = tree(root, depth);
    return o;
  }

  if (tool === 'figma_shot') {
    const node = args.node_id ? await nodeById(args.node_id) : figma.currentPage.selection[0];
    if (!node) throw new Error('Нет выделения и не задан node_id');
    if (typeof node.exportAsync !== 'function') throw new Error('Узел не поддерживает экспорт');
    const scale = Number(args.scale) || 1;
    const bytes = await node.exportAsync({ format: 'PNG', constraint: { type: 'SCALE', value: scale } });
    return { name: node.name || 'frame', b64: figma.base64Encode(bytes) };
  }

  if (tool === 'figma_create') {
    const parent = args.parent_id ? await nodeById(args.parent_id) : figma.currentPage;
    const specs = Array.isArray(args.nodes) ? args.nodes : (args.nodes ? [args.nodes] : []);
    if (!specs.length) throw new Error('nodes пуст');
    specs.forEach(function (spec, index) { validateNodeSpec(spec, 'nodes[' + index + ']'); });
    const ctx = { create: true, warn: [], created: [] };
    const made = [];
    try {
      for (const spec of specs) made.push(await build(spec, parent, ctx));
    } catch (error) {
      for (const node of ctx.created.reverse()) if (!node.removed) node.remove();
      throw error;
    }
    if (parent === figma.currentPage || made.length) {
      figma.currentPage.selection = made;
      figma.viewport.scrollAndZoomIntoView(made);
    }
    figma.commitUndo();
    return { created: made.map(result), warnings: ctx.warn };
  }

  if (tool === 'figma_update') {
    const list = Array.isArray(args.updates) && args.updates.length ? args.updates : [{ node_id: args.node_id, props: args.props }];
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
    return { selected: nodes.map(brief) };
  }

  if (tool === 'figma_page') {
    const act = String(args.action || 'list');
    const cur = figma.currentPage;
    const find = function () {
      return figma.root.children.find(function (p) { return p.id === args.id || p.name === args.name; });
    };
    if (act === 'create') {
      const pg = figma.createPage();
      pg.name = String(args.name || 'Новая страница');
      await figma.setCurrentPageAsync(pg);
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
      current: figma.currentPage.name,
      pages: figma.root.children.map(function (p) { return { id: p.id, name: p.name }; }),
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
        paint: ps.map(function (s) { return { id: s.id, name: s.name }; }),
        text: ts.map(function (s) { return { id: s.id, name: s.name, size: s.fontSize }; }),
        effect: es.map(function (s) { return { id: s.id, name: s.name }; })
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
        collections: cols.map(function (c) { return { id: c.id, name: c.name, modes: c.modes.map(function (m) { return m.name; }) }; }),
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
