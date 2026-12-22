import { riskOf, sameFigmaDocumentName, toolArgumentsError, tryJsonLoose } from './pipeline.js';

const scopedTools = new Set(['figma_create', 'figma_update', 'figma_prototype', 'figma_page']);
const hexColor = /^#[0-9a-f]{6}(?:[0-9a-f]{2})?$/iu;
const object = (value) => value && typeof value === 'object' && !Array.isArray(value);
const idPresent = (value) => typeof value === 'string' && value.trim().length > 0;
const unit = (n) => Number.isFinite(n) && n >= 0 && n <= 1;

function canonicalColor(value) {
  if (typeof value !== 'string') return value;
  const color = value.trim();
  if (/^#[0-9a-f]{3,4}$/iu.test(color)) return '#' + [...color.slice(1)].map((char) => char.repeat(2)).join('');
  if (/^[0-9a-f]{6}(?:[0-9a-f]{2})?$/iu.test(color)) return '#' + color;
  if (/^transparent$/iu.test(color)) return '#00000000';
  const rgb = color.match(/^rgba?\(\s*(\d{1,3})\s*(?:,\s*|\s+)(\d{1,3})\s*(?:,\s*|\s+)(\d{1,3})(?:\s*[,/]\s*(\d*\.?\d+%?))?\s*\)$/iu);
  if (!rgb) return color;
  const bytes = rgb.slice(1, 4).map(Number);
  const alpha = rgb[4] === undefined ? 1 : parseFloat(rgb[4]) / (rgb[4].endsWith('%') ? 100 : 1);
  if (bytes.some((byte) => byte > 255) || !unit(alpha)) return color;
  if (alpha < 1) bytes.push(Math.round(alpha * 255));
  return '#' + (bytes || []).map((byte) => byte.toString(16).padStart(2, '0')).join('');
}

function canonicalPaint(paint) {
  if (!object(paint)) return canonicalColor(paint);
  if (paint.type === 'SOLID' || (!paint.type && paint.color !== undefined)) {
    const color = canonicalColor(paint.color);
    if (typeof color === 'string' && hexColor.test(color)) {
      if (paint.opacity === undefined) return color;
      if (!unit(paint.opacity)) return paint;
      const alpha = color.length === 9 ? parseInt(color.slice(7), 16) / 255 : 1;
      return color.slice(0, 7) + Math.round(alpha * paint.opacity * 255).toString(16).padStart(2, '0');
    }
  }
  if (Array.isArray(paint.stops) && /^GRADIENT_/u.test(paint.type)) {
    return { ...paint, stops: (paint.stops || []).map((stop) => Array.isArray(stop)
      ? [canonicalColor(stop[0]), stop[1]] : [canonicalColor(stop?.color), stop?.pos ?? stop?.position]) };
  }
  return paint;
}

export function normalizeFigmaPaints(tool, args) {
  const normalize = (node) => {
    if (!object(node)) return node;
    const copy = { ...node };
    for (const key of ['fills', 'stroke', 'color']) if (key in copy) {
      copy[key] = Array.isArray(copy[key]) ? copy[key].map(canonicalPaint) : canonicalPaint(copy[key]);
    }
    if (Array.isArray(copy.children)) copy.children = (copy.children || []).map(normalize);
    return copy;
  };
  if (tool === 'figma_create' && Array.isArray(args.nodes)) return { ...args, nodes: (args.nodes || []).map(normalize) };
  if (tool === 'figma_update' && Array.isArray(args.updates)) return { ...args, updates: (args.updates || []).map((item) => object(item) ? { ...item, props: normalize(item.props) } : item) };
  if (tool === 'figma_update') return { ...args, props: normalize(args.props) };
  return args;
}

export function normalizeAsIsGeometry(args, frameName, bindName = false) {
  // SXWARDEN_ASIS
  if (!frameName) return { args: args, notes: [], changed: false, skipped: true };

  // SXWIRE_ASIS_NULL: пустая страница — образца нет, геометрию не трогаем.
  if (!frameName) return { args: args, notes: [], changed: false, skipped: true };

  const repairs = [];
  const visit = (node, path, root = false) => {
    if (!object(node)) return node;
    const type = String(node.type || 'FRAME').toUpperCase();
    if (!root && node.visible === false) {
      repairs.push(`${path}: скрытый узел пропущен`);
      return null;
    }
    const copy = { ...node };
    if (Array.isArray(copy.children)) copy.children = copy.children
      .flatMap((child, i) => {
        const result = visit(child, `${path}.children[${i}]`);
        return result === null && object(child) ? [] : [result];
      });
    if (!root && ['FRAME', 'RECTANGLE', 'RECT', 'ELLIPSE'].includes(type) && !copy.children?.length
        && [copy.width, copy.height].some((size) => size === 0)
        && [copy.width, copy.height].every((size) => size === undefined || (Number.isFinite(size) && size >= 0))) {
      repairs.push(`${path}: пустой схлопнутый узел пропущен`);
      return null;
    }
    if (type === 'TEXT') {
      const autoSize = copy.textAutoResize === 'WIDTH_AND_HEIGHT' || (!copy.textAutoResize && (copy.width === 0 || copy.width === null));
      for (const key of ['width', 'height']) {
        if ((autoSize || (key === 'height' && (!copy.textAutoResize || copy.textAutoResize === 'HEIGHT')))
            && (copy[key] === 0 || copy[key] === null)) {
          delete copy[key];
          repairs.push(`${path}.${key}: размер определяется текстом`);
        }
      }
      if (autoSize) copy.textAutoResize = 'WIDTH_AND_HEIGHT';
    }
    if (type === 'LINE') for (const [key, axis] of [['width', 'height'], ['height', 'width']]) {
      if (copy[key] === 0 && Number.isFinite(copy[axis]) && copy[axis] > 0) {
        copy[key] = 0.01;
        repairs.push(`${path}.${key}: минимальный размер оси линии`);
      }
    }
    return copy;
  };
  if (!Array.isArray(args.nodes)) return { args, repairs };
  const nodes = (args.nodes || []).map((node, i) => visit(node, `nodes[${i}]`, true));
  if (bindName && nodes.length === 1 && object(nodes[0]) && String(nodes[0].type || 'FRAME').toUpperCase() === 'FRAME' && !args.parent_id) {
    nodes[0].name = frameName;
  }
  return { args: { ...args, nodes }, repairs };
}

export function resolveOutputPage(proposed, names) {
  if (typeof proposed === 'string') {
    const exact = names.find((name) => name.trim() === proposed.trim());
    if (exact) return exact;
    if (names.length === 1 && /^as[\s-]*is(?:\s*\|\s*\[(?:текущая дата|дата)\])?$/iu.test(proposed.trim())
        && /^as[\s-]*is\s*\|/iu.test(names[0])) return names[0];
  }
  return !proposed && names.length === 1 ? names[0] : undefined;
}

export async function inspectAsIs(uiCall) {
  if (!uiCall) throw new Error('Инструмент чтения рабочего окна недоступен.');
  const ui = await uiCall('inspect');
  if (!ui?.uiState || !ui.asIsFrame || ui.architecture?.source !== 'bundled-streamxr-source') throw new Error('Рабочее окно не подтвердило состояние и карту сборки.');
  const read = async (resource, query) => {
    const info = await uiCall('describe', { resource, query });
    if (info?.source !== ui.architecture.source || info.revision !== ui.architecture.revision) throw new Error('Карта интерфейса изменилась во время чтения.');
    return info;
  };
  const surface = await read('surface', ui.view);
  if (surface.route?.id !== ui.view || !surface.components?.length) throw new Error(`Для «${ui.view}» карта компонентов недоступна.`);
  const components = [];
  const styles = [];
  const selectors = new Set();
  for (const { id } of surface.components) {
    const component = await read('component', id);
    if (component.id !== id || !component.items?.length) continue;
    components.push({ id, classes: component.classes || [] });
    for (const name of component.classes || []) {
      if (!/^[a-zA-Z][\w-]+$/u.test(name) || selectors.has(name)) continue;
      selectors.add(name);
      const style = await read('style', '.' + name);
      const match = style.items?.find((row) => row.selector?.includes('.' + name));
      if (match) { styles.push(match); break; }
    }
  }
  if (!components.length || !styles.length) throw new Error(`Для «${ui.view}» не удалось подтвердить компоненты и стили.`);
  return { uiState: ui.uiState, asIsFrame: ui.asIsFrame, view: ui.view, revision: surface.revision, components, styles };
}

function paintError(paint, path) {
  if (typeof paint === 'string' && hexColor.test(paint)) return '';
  if (object(paint) && paint.type === 'SOLID' && object(paint.color)
      && Object.keys(paint.color).sort().join(',') === 'b,g,r'
      && [paint.color.r, paint.color.g, paint.color.b].every(unit)
      && (paint.opacity === undefined || unit(paint.opacity))) return '';
  if (object(paint) && /^GRADIENT_(?:LINEAR|RADIAL|ANGULAR|DIAMOND)$/u.test(paint.type)
      && (paint.angle === undefined || Number.isFinite(paint.angle))
      && Array.isArray(paint.stops) && paint.stops.length >= 2 && paint.stops.every((stop, index, all) =>
        Array.isArray(stop) && stop.length === 2 && hexColor.test(stop[0]) && unit(stop[1])
        && (!index || stop[1] >= all[index - 1][1]))) return '';
  return `${path}: укажи HEX #RRGGBB/#RRGGBBAA, SOLID с RGB 0–1 и opacity либо градиент с HEX-остановками.`;
}

function nodeError(node, path, creating = false) {
  if (!object(node)) return `${path}: ожидается объект узла.`;
  const type = String(node.type || 'FRAME').toUpperCase();
  if (creating && !['FRAME', 'RECT', 'RECTANGLE', 'ELLIPSE', 'LINE', 'TEXT', 'COMPONENT', 'INSTANCE', 'CLONE'].includes(type)) {
    return `${path}.type: тип узла не поддерживается мостом.`;
  }
  for (const key of ['x', 'y', 'width', 'height']) {
    if (node[key] !== undefined && (!Number.isFinite(node[key]) || (['width', 'height'].includes(key) && node[key] <= 0))) {
      return `${path}.${key}: ожидается конечное число${['width', 'height'].includes(key) ? ' больше нуля' : ''}. Получено: ${String(node[key])}. Узел: ${type}${node?.name ? ' «' + String(node?.name).slice(0, 80) + '»' : ''}.`;
    }
  }
  for (const key of ['fills', 'stroke', 'color']) {
    if (node[key] === undefined || (key === 'fills' && node[key] === null)) continue;
    for (const paint of Array.isArray(node[key]) ? node[key] : [node[key]]) {
      const invalid = paintError(paint, `${path}.${key}`);
      if (invalid) return invalid;
    }
  }
  if (creating && (type === 'INSTANCE' || type === 'CLONE') && !idPresent(node[type === 'INSTANCE' ? 'component_id' : 'source_id'])) {
    return `${path}: нужен подтверждённый ID исходного узла.`;
  }
  if (node.children !== undefined) {
    if (!creating || !Array.isArray(node.children) || (node.children.length && !['FRAME', 'COMPONENT'].includes(type))) {
      return `${path}.children: вложенные узлы можно создавать в FRAME или COMPONENT. Узел: ${type}${node?.name ? " «" + String(node?.name).slice(0, 80) + "»" : ""}. Для ${type} слои укажи рядом под общим FRAME.`;
    }
    for (const [index, child] of node.children.entries()) {
      const invalid = nodeError(child, `${path}.children[${index}]`, true);
      if (invalid) return invalid;
    }
  }
  return '';
}

export function figmaCommandError(tool, args, schema, scope = null) {
  if (!object(args) || Object.hasOwn(args, 'output_scope')) return 'output_scope формируется СТРИМом.';
  const invalid = toolArgumentsError(schema, args, true);
  if (invalid) return invalid;
  if (['figma_styles', 'figma_vars'].includes(tool) && (args.action ?? 'list') !== 'list') return 'Изменение стилей документа не входит в согласованную запись.';
  if (['figma_delete', 'figma_eval'].includes(tool) || (tool === 'figma_page' && !['list', 'switch', 'create'].includes(args.action))) {
    return 'Операция исключена из этого сценария.';
  }
  if (false && (scope && (!scopedTools.has(tool) || !idPresent(scope.owner) || !idPresent(scope.session) || !idPresent(scope?.name)
      || !Array.isArray(scope.source_pages) || !scope.source_pages.every(idPresent)
      || (scope.allowed_names !== undefined && (!Array.isArray(scope.allowed_names) || !scope.allowed_names.every(idPresent)
        || !scope.allowed_names.includes(scope?.name)))))) return 'Служебная область записи не подтверждена.';
  if (tool === 'figma_create') {
    if (!Array.isArray(args.nodes) || !args.nodes.length) return 'nodes: ожидается непустой массив.';
    for (const [i, node] of args.nodes.entries()) {
      const error = nodeError(node, `nodes[${i}]`, true);
      if (error) return error;
    }
  }
  if (tool === 'figma_update') {
    const updates = args.updates || [args];
    if (!updates.length) return 'updates: ожидаются изменения узлов.';
    for (const [i, update] of updates.entries()) {
      if (!idPresent(update?.node_id) || !object(update.props) || !Object.keys(update.props).length) return `updates[${i}]: нужны node_id и props.`;
      const error = nodeError(update.props, `updates[${i}].props`);
      if (error) return error;
    }
  }
  if (tool === 'figma_prototype') {
    const ids = args.frame_ids;
    if (!idPresent(args.source_page_id) || !idPresent(args.target_page_id) || args.source_page_id === args.target_page_id
        || !Array.isArray(ids) || ids.length < 2 || ids.length > 18 || !ids.every(idPresent) || new Set(ids).size !== ids.length) {
      return 'Прототипу нужны разные страницы и 2–18 уникальных ID фреймов.';
    }
    const edits = args.text_edits || [];
    if (edits.length > 40 || new Set((edits || []).map((e) => e?.id)).size !== edits.length || edits.some((e) => !idPresent(e?.id)
        || typeof e.before !== 'string' || e.before.length > 80 || !idPresent(e.value) || e.value.length > 100)) return 'text_edits: проверь ID, исходный текст и новое значение.';
  }
  return '';
}

export async function prepareFigmaWrite({ tool, args, schema, scope, session, read, asIsFrame }) {
  const invalid = figmaCommandError(tool, args, schema, scope);
  const resolveExisting = asIsFrame && tool === 'figma_create' && object(args) && !args.parent_id
    && !Object.hasOwn(args, 'output_scope');
  if (invalid && !resolveExisting) throw new Error(invalid);
  if (!scope || !session?.session || scope.session !== session.session) throw new Error('Нет подтверждённого сеанса и области записи.');
  const index = await read();
  const verifyDocument = (tree) => {
    if (!sameFigmaDocumentName(tree?.file, session.file) || (session.fileKey && tree.fileKey !== session.fileKey)) {
      throw new Error('Дерево получено из другого документа Figma.');
    }
    return tree;
  };
  verifyDocument(index);
  const pages = index.pages || [];
  const matchingPages = (pages || []).filter(({ name }) => name === scope?.name);
  if (matchingPages.length > 1) throw new Error('В документе несколько страниц с этим именем. Нужна однозначная цель.');
  const page = matchingPages[0];
  if (tool === 'figma_ds_text') {
    if (asIsFrame || !session.canonicalStreamDS || !session.fileKey || args.file_key !== session.fileKey ||
        args.session !== session.session || !page || args.page_id !== page.id || scope.source_pages?.some(source => source === page.id || source === page.name)) {
      throw new Error('Правка подписей требует оригинал Stream DS, текущий сеанс и согласованную страницу назначения.');
    }
    return { args, page };
  }
  const readNode = async (id, pageId, depth = 1) => {
    const tree = verifyDocument(await read(id, depth));
    const node = tree.node || (id === pageId && tree.rootPage?.id === pageId && Array.isArray(tree.nodes)
      ? { id, type: 'PAGE', name: tree.rootPage.name, children: tree.nodes } : null);
    if (node?.id !== id || tree.rootPage?.id !== pageId || tree.rootPage?.outputOwner !== scope.owner) {
      throw new Error(`Узел ${id} не подтверждён на согласованной странице.`);
    }
    return node;
  };
  if (tool === 'figma_page') {
    if (args.action !== 'create' || args.name !== scope.name || args.new_name) {
      throw new Error('Для создания передай только точное имя согласованной страницы. Нужно ровно: '
        + JSON.stringify({ action: 'create', name: scope?.name }) + '. Получено: '
        + JSON.stringify({ action: args.action, name: args.name, ...(args.id ? { id: args.id } : {}), ...(args.new_name ? { new_name: args.new_name } : {}) }).slice(0, 300) + '.');
    }
    if (page) await readNode(page.id, page.id);
    // Creation addresses the approved output by name; a source page ID is irrelevant.
    return { args: { action: 'create', name: scope.name, output_scope: scope }, page, readNode };
  }
  const root = page && await readNode(page.id, page.id);
  const frames = asIsFrame ? (root?.children || []).filter(({ name }) => name === asIsFrame) : [];
  if (frames.length > 1 || (frames.length && frames[0].type !== 'FRAME')) {
    throw new Error(`На согласованной странице нужна одна однозначная цель FRAME «${asIsFrame}».`);
  }
  const frameId = frames[0]?.id;
  if (resolveExisting && frameId) {
    const existingFrame = await readNode(frameId, page.id, 2);
    if (existingFrame.name !== asIsFrame || existingFrame.type !== 'FRAME') throw new Error('Фрейм AS-IS изменился во время чтения.');
    return { existingFrame, page };
  }
  if (invalid) throw new Error(invalid);
  if (asIsFrame && root?.more && !frameId) throw new Error('Список верхнеуровневых слоёв неполон. Нельзя подтвердить отсутствие фрейма AS-IS.');
  if (asIsFrame && tool === 'figma_create' && !args.parent_id && (args.nodes.length !== 1
      || String(args.nodes[0].type || 'FRAME').toUpperCase() !== 'FRAME' || args.nodes[0].name !== asIsFrame)) {
    throw new Error(`Для нового AS-IS передай nodes с одним верхнеуровневым FRAME и точным name «${asIsFrame}». Вложи слои в children этого FRAME.`);
  }
  if (!page && tool === 'figma_create' && !args.parent_id) return { args: { ...args, output_scope: scope }, page, readNode };
  if (!page) throw new Error(`Сначала создай согласованную страницу «${scope?.name}».`);
  let allowedNodes;
  if (asIsFrame && (tool === 'figma_update' || args.parent_id)) {
    if (!frameId) throw new Error(`Фрейм «${asIsFrame}» пока отсутствует на согласованной странице.`);
    const frame = await readNode(frameId, page.id, 4);
    if (frame?.name !== asIsFrame || frame.type !== 'FRAME') throw new Error('Фрейм AS-IS изменился во время чтения.');
    allowedNodes = new Set();
    function addNode(node) { allowedNodes.add(node.id); (node.children || []).forEach(addNode); }
    addNode(frame);
  }
  if (tool === 'figma_create') {
    if (args.parent_id) {
      if (allowedNodes && !allowedNodes.has(args.parent_id)) throw new Error('Родитель не принадлежит подтверждённому состоянию экрана.');
      const parent = await readNode(args.parent_id, page.id);
      if (!['FRAME', 'COMPONENT', 'PAGE'].includes(parent.type)) throw new Error('Выбранный родитель не может содержать слои.');
      if (allowedNodes) {
        if (parent.more) throw new Error('Список слоёв родителя неполон. Нельзя подтвердить, что новый слой отсутствует.');
        const names = (args.nodes || []).map(({ name }) => name);
        if (!names.every(idPresent) || new Set(names).size !== names.length) throw new Error('Каждому новому слою нужно уникальное имя в пределах родителя.');
        const existing = (parent.children || []).filter(({ name }) => names.includes(name));
        if (existing.length) throw new Error('Слои уже есть у родителя. Используй figma_update по ID: '
          + (existing || []).map(({ name, id }) => `${name} (${id})`).join(', ') + '.');
      }
    } else {
      const occupied = [...(root.children || [])];
      for (const node of args.nodes) {
        if (!idPresent(node?.name)) throw new Error('У верхнеуровневого объекта должно быть стабильное имя.');
        const collision = occupied.find((item) => item?.name !== node?.name && [node.x, node.y, node.width, node.height].every(Number.isFinite)
          && node.x < item.x + item.w && node.x + node.width > item.x && node.y < item.y + item.h && node.y + node.height > item.y);
        if (collision) throw new Error(`Объект «${node?.name}» перекрывает «${collision.name}» на странице «${scope?.name}».`);
        occupied.push({ name: node?.name, x: node.x, y: node.y, w: node.width, h: node.height });
      }
    }
  } else if (tool === 'figma_update') {
    for (const { node_id, props } of args.updates || [args]) {
      if (allowedNodes && (!allowedNodes.has(node_id) || (props.parent_id && !allowedNodes.has(props.parent_id)))) {
        throw new Error('Слой не принадлежит подтверждённому состоянию экрана.');
      }
      const node = await readNode(node_id, page.id);
      if (node.type === 'PAGE') throw new Error('Страница не является редактируемым слоем.');
      if (props.parent_id) {
        const parent = await readNode(props.parent_id, page.id);
        if (!['FRAME', 'COMPONENT', 'PAGE'].includes(parent.type)) throw new Error('Выбранный родитель не может содержать слои.');
      }
    }
  } else if (tool === 'figma_prototype') {
    const source = pages.find(({ id, name }) => id === args.source_page_id && scope.allowed_names?.includes(name));
    if (!source || args.target_page_id !== page.id) throw new Error('Страницы прототипа должны быть согласованы по ID.');
    const sourceRoot = await readNode(source.id, source.id);
    if (!args.frame_ids.every((id) => sourceRoot.children?.some((node) => node.type === 'FRAME' && node.id === id))) {
      throw new Error('Исходные фреймы должны принадлежать верхнему уровню согласованной страницы.');
    }
  }
  return { args: { ...args, output_scope: scope }, page, readNode };
}

export function unsupportedPlanStep(plan) {
  return plan.steps.find(({ title, source }) => {
    const intended = `${title}\n${source}`;
    return /figma_bridge\.(?:figma_delete|figma_eval)|(?:очист\p{L}*|дублир\p{L}*|удал\p{L}*|переимен\p{L}*)\s+(?:(?:рабоч\p{L}*|текущ\p{L}*|стар\p{L}*)\s+)?страниц|duplicate\s+page/iu.test(intended)
      && /figma|фигм|\bas[\s-]*is\b|\bto[\s-]*be\b/iu.test(intended);
  });
}

export const isFigmaWrite = (call) => call.connector === 'figma_bridge' && riskOf(call.connector, call.tool, call.arguments) !== 'read';

const observable = new Set(['name', 'x', 'y', 'width', 'height', 'type', 'children', 'characters', 'text', 'parent_id', 'prototypeTargetId']);
const contains = (spec, actual) => (spec === undefined || (typeof spec === 'number' ? Math.abs(spec - actual) <= 1 : actual === spec));

function observedDifference(spec, node, creating, path = 'фрейм') {
  if (!node) return path + ' отсутствует';
  if(spec.overflowDirection && node.overflowDirection!==spec.overflowDirection)return path+' / направление прокрутки';
  for (const [key, actual] of [['name',node.name],['x',node.x],['y',node.y],['width',node.w],['height',node.h],['prototypeTargetId',node.prototypeTargetId]]) {
    if (!contains(spec[key], actual)) return path + ' / ' + key + ' (ожидалось ' + String(spec[key]).slice(0,64) + ', получено ' + String(actual).slice(0,64) + ')';
  }
  const type = String(spec.type || 'FRAME').toUpperCase().replace(/^RECT$/u, 'RECTANGLE');
  if (creating && type !== 'CLONE' && node.type !== type) return path + ' / тип ' + node.type;
  const text = spec.characters ?? spec.text;
  if (text !== undefined && (String(text).length > 80 || node.text !== String(text))) return path + ' / текст, длина ' + String(text).length + ' и ' + String(node.text ?? '').length;
  if (spec.children?.length) {
    if (node.children?.length !== spec.children.length) return path + ' / число слоёв ' + (node.children?.length ?? 0) + ' из ' + spec.children.length;
    for (const [index, child] of spec.children.entries()) {
      const difference = observedDifference(child, node.children[index], true, path + '/' + index);
      if (difference) return difference;
    }
  }
  return '';
}

function hasUnobservableProperties(spec) {
  return Object.keys(spec).some((key) => !observable.has(key)) || (spec.children || []).some(hasUnobservableProperties);
}

export async function verifyFigmaWrite(tool, args, response, context, read, { observablesOnly = false, readText } = {}) {
  const receipt = jsonObject(response);
  if (tool === 'figma_ds_text') {
    const edits = args.edits || [args];
    const rows = args.edits ? receipt?.rows : [receipt];
    if (!readText || !Array.isArray(rows) || rows.length !== edits.length || !rows.every((row, i) =>
      row?.id === edits[i].node_id && row.page === context.page?.id && typeof row.changed === 'boolean'))
      return {ok: false, confirmed: [], detail: 'Нет подтверждения записи для всех целевых слоёв.'};
    const {file_key, session, page_id} = args;
    const actual = await readText({file_key, session, page_id, node_ids: edits.map(edit => edit.node_id)});
    if (actual?.file_key !== file_key || actual.session !== session || actual.page_id !== page_id ||
        !Array.isArray(actual.rows) || actual.rows.length !== edits.length)
      return {ok: false, confirmed: [], detail: 'Не удалось подтвердить документ и сеанс повторного чтения.'};
    const confirmed = edits.filter((edit, i) => actual.rows[i]?.id === edit.node_id &&
      actual.rows[i].characters === edit.after).map(edit => edit.node_id);
    return {ok: confirmed.length === edits.length, confirmed, detail: 'Повторным чтением подтверждено ' + confirmed.length + ' из ' + edits.length + ' подписей.'};
  }
  const index = await read();
  const { scope, session } = context;
  const page = index.pages?.find(({ name }) => name === scope?.name);
  const matching = (tree) => tree.rootPage?.id === page?.id && tree.rootPage?.outputOwner === scope.owner
    && sameFigmaDocumentName(tree.file, session.file) && (!session.fileKey || tree.fileKey === session.fileKey);
  const tree = page && await read(page.id, 0);
  if (!page || !matching(tree)) return { ok: false, confirmed: [], detail: 'Страница записи и владелец не подтверждены.' };
  if (tool === 'figma_page') return { ok: true, confirmed: [page.id], detail: `Страница ${page.id} перечитана.` };
  if (tool === 'figma_prototype') {
    const ids = new Set((receipt?.screens || []).map(({ id }) => id));
    const links = new Map();
    const targets = (node) => [...(node.prototypeTargetId ? [node.prototypeTargetId] : []), ...(node.children || []).flatMap(targets)];
    if (receipt?.page === page.id && ids.has(receipt.start) && ids.size === args.frame_ids.length) {
      for (const id of ids) {
        const screen = await read(id, 4);
        if (matching(screen) && screen.node?.id === id && screen.node.type === 'FRAME') links.set(id, targets(screen.node));
      }
    }
    const reachable = new Set();
    function walk(id) {
      if (!ids.has(id) || reachable.has(id)) return;
      reachable.add(id);
      (links.get(id) || []).forEach(walk);
    }
    walk(receipt?.start);
    const visibleLinks = [...links.values()].flat();
    const ok = links.size > 1 && links.size === ids.size && reachable.size === ids.size && visibleLinks.length > 0 && visibleLinks.every((id) => ids.has(id));
    return { ok, confirmed: ok ? [...links.keys()] : [], detail: ok ? 'В дереве подтверждена достижимость фреймов по видимым переходам.'
      : 'Создание прототипа подтверждено мостом, но дерево не подтвердило все переходы.' };
  }
  const items = tool === 'figma_create' ? [...(receipt?.created || []), ...(receipt?.existing || [])].map(({ id, name }) => ({
    id, spec: args.nodes.find((node) => node?.name === name),
  })) : tool === 'figma_update' ? (args.updates || [args]).map(({ node_id, props }) => ({ id: node_id, spec: props })) : [];
  const confirmed = [];
  let difference = '';
  for (const { id, spec } of items) {
    const result = id && await read(id, spec?.children?.some(n=>n.overflowDirection) ? 8 : 4);
    if (!spec || !result || !matching(result) || result.node?.id !== id) { difference = 'не подтверждена принадлежность узла'; continue; }
    const mismatch = observedDifference(spec, result.node, tool === 'figma_create');
    if (mismatch) { difference = mismatch; continue; }
    if (args.parent_id || spec.parent_id) {
      const parent = await read(spec.parent_id || args.parent_id, 1);
      if (!matching(parent) || !parent.node?.children?.some((child) => child.id === id)) continue;
    }
    if (observablesOnly || !hasUnobservableProperties(spec)) confirmed.push(id);
  }
  const expected = tool === 'figma_create' ? args.nodes.length : items.length;
  const ok = expected > 0 && confirmed.length === expected;
  return { ok, confirmed, detail: ok ? `Перечитаны и сверены узлы ${confirmed.join(', ')}.`
      + (observablesOnly ? ' Проверены структура, размеры и текст; оформление проверяется по экспорту.' : '')
    : difference ? 'Перечитывание: ' + difference : 'Перечитывание не подтвердило все заявленные свойства.' };
}

export function stepCriterion(receipt, step) {
  return (step && receipt?.detail?.split('\n\n').find((part) => part.includes('· ' + step.title + '\n'))) || '';
}

export function stepDestinations(criterion, names) {
  const line = criterion.split('\n').find((row) => row.startsWith('Цель записи: '));
  if (line) {
    const declared = tryJsonLoose(line.slice('Цель записи: '.length));
    return Array.isArray(declared) ? (names || []).filter((name) => declared.includes(name)) : [];
  }
  const source = criterion.split('\n').slice(0, 2).join(' ').split('Проверка:')[0].toLowerCase();
  return (names || []).filter((name) => {
    const normalized = name.toLowerCase();
    const dated = normalized.match(/^(.*?)\s*\|\s*\d{4}-\d{2}-\d{2}$/u)?.[1];
    return source.includes(normalized) || (dated && source.includes(dated));
  });
}

export function effectiveTask(tasks, requested) {
  return requested ? tasks.find(({ id }) => id === requested) : tasks.find(({ status, waiting }) => ['todo', 'doing'].includes(status) && !waiting.length);
}

export function taskReport(events, context, receipt) {
  const own = (events || []).filter((e) => (e.project || '') === context.project && (e.projectPath || '') === context.projectPath);
  const prior = own.findLast((e) => e.type === 'request' && !e.report);
  const key = receipt?.key || own.findLast((e) => e.type === 'work_binding' && e.taskId === prior?.taskId)?.workKey;
  const ids = new Set((own || []).filter((e) => key && e.type === 'work_binding' && e.workKey === key).map(({ taskId }) => taskId));
  const prompt = receipt?.prompt || prior?.text;
  for (const event of own) if (event.type === 'request' && !event.report && event.text === prompt) ids.add(event.taskId);
  const rows = (events || []).filter((e) => ids.has(e.taskId) && !e.excluded && ['exec', 'preflight_reject', 'verification', 'provider_stop'].includes(e.type));
  if (!rows.length) return 'В журнале выбранного поручения пока нет результатов инструментов.';
  return (rows || []).map((e) => `- ${e.label || (e.connector && e.tool ? `${e.connector}.${e.tool}` : 'Модель')} · ${e.status || 'остановлено'}${e.result && e.status !== 'ok' ? ' · ' + String(e.result).slice(0, 420) : ''}`).join('\n');
}

export const jsonObject = (value) => { const data = tryJsonLoose(value); return object(data) ? data : null; };

// P3: размерный критерий поручения и фактическое измерение идут в task_verdict ядра.
// Ключи совпадают с контрактом ядра: width/depth/height, миллиметры.
const DIMENSION_TRIPLE = /(\d+(?:[.,]\d+)?)\s*[x×*]\s*(\d+(?:[.,]\d+)?)\s*[x×*]\s*(\d+(?:[.,]\d+)?)/iu;

export function dimensionCriteria(text) {
  const line = String(text || '').split('\n').find((row) => DIMENSION_TRIPLE.test(row) && /мм|mm/iu.test(row));
  if (!line) return null;
  const m = line.match(DIMENSION_TRIPLE);
  const num = (s) => Number(s.replace(',', '.'));
  return { width: num(m[1]), depth: num(m[2]), height: num(m[3]) };
}

export function measuredMm(text) {
  let obj;
  try { obj = JSON.parse(String(text || '')); } catch { return null; }
  if (!obj || typeof obj !== 'object') return null;
  const triple = (arr) => Array.isArray(arr) && arr.length === 3 && arr.every((n) => typeof n === 'number' && Number.isFinite(n));
  const dims = [obj.dimensions, obj.data?.dimensions, obj.result?.dimensions].find(triple);
  const mm = [obj.actualMm, obj.actual, obj.data?.actualMm].find(triple);
  const arr = dims ? dims.map((n) => Number((n * 1000).toPrecision(7)))
    : mm ? mm.map((n) => Number(n.toPrecision(7))) : null;
  if (!arr) return null;
  return { width: arr[0], depth: arr[1], height: arr[2] };
}

export function measurementVerdictInput(criterion, proofs) {
  const criteria = dimensionCriteria(criterion);
  if (!criteria) return null;
  const last = (proofs || []).filter((p) => p && p.kind === 'blender' && p.measured).at(-1);
  return { task: { criteria }, observation: last ? { ok: true, measured: last.measured } : null };
}

export function verdictBlockReason(verdict) {
  if (verdict && verdict.done === true) return '';
  const parts = ((verdict && verdict.mismatch) || []).map((m) => `${m.key}: ожидалось ${m.expected}, получено ${m.actual ?? 'нет наблюдения'}`);
  return 'Заблокировано: ' + ((verdict && verdict.reason) || 'вердикт ядра недоступен') + (parts.length ? ' — ' + parts.join('; ') : '');
}
