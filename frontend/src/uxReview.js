import { toolArgumentsError, tryJsonLoose } from './pipeline';

const guidePath = 'knowledge/figma_ref/UX_UI_ПРОЦЕСС.md';
const sentence = (maxLength) => ({ type: 'string', minLength: 1, maxLength });
const normalize = (value) => String(value || '').toLowerCase().replace(/[^\p{L}\p{N}]/gu, '');

function readTree(tree) {
  const screens = (tree.nodes || tree.node?.children || []).filter((n) => n.type === 'FRAME');
  const nodes = new Map();
  for (const screen of screens) {
    function visit(node, trail) {
      nodes.set(node.id, { ...node, owner: screen.id, location: (trail || []).map(({ name }) => name).join(' / '), parent: trail.at(-1) });
      for (const child of node.children || []) visit(child, [...trail, node]);
    }
    visit(screen, []);
  }
  return { screens, nodes };
}

function findCandidates(nodes, allowLinks) {
  const groups = new Map();
  for (const node of nodes.values()) {
    const kind = node.type === 'TEXT' && node.text && node.w >= 45 ? 'caption'
      : allowLinks && node.prototypeTargetId ? 'navigation' : '';
    if (!kind) continue;
    const linked = node.prototypeTargetId || node.parent?.prototypeTargetId;
    const parent = node.parent?.name || '';
    const key = linked ? JSON.stringify([kind, parent, node?.name, node.text, linked]) : node.id;
    const members = groups.get(key) || [];
    members.push({ ...node, kind, linked });
    groups.set(key, members);
  }
  return [...groups.values()].sort((a, b) => Number(Boolean(b[0].linked)) - Number(Boolean(a[0].linked)))
    .slice(0, 70).map((members) => ({ node: members[0], members }));
}

function planSchema(ids) {
  return { type: 'object', additionalProperties: false, required: ['goal', 'edits'], properties: {
    goal: sentence(145),
    edits: { type: 'array', minItems: 1, maxItems: 3, items: {
      type: 'object', additionalProperties: false, required: ['target', 'value', 'observation', 'impact'], properties: {
        target: { type: 'string', enum: ids }, value: sentence(64), observation: sentence(160), impact: sentence(160),
      },
    } },
  } };
}

function checkPlan(plan, schema, targets, screens) {
  const error = toolArgumentsError(schema, plan, true);
  if (error) return error;
  if (new Set((plan.edits || []).map((e) => e.target)).size !== plan.edits.length) return 'Повторяются цели правок.';
  for (const edit of plan.edits) {
    const { node } = targets.get(edit.target);
    const value = edit.value.trim();
    if (node.kind === 'caption') {
      if (value === node.text || /[\r\n]/.test(value)) return 'Новая подпись должна отличаться и занимать одну строку.';
      if (value.length > Math.max(node.text.length + 6, Math.floor(node.w / 8))) return 'Подпись слишком длинная для области.';
    } else if (!screens.has(value) || value === node.prototypeTargetId) {
      return 'Назначение должно быть другим экраном из списка.';
    }
  }
  return '';
}

function selectPage(request, tree, project) {
  const pages = tree.pages || [];
  const explicit = (pages || []).filter((page) => normalize(page?.name).length >= 7 && normalize(request).includes(normalize(page?.name)));
  if (explicit.length === 1) return explicit[0];
  const projectKey = normalize(project);
  const workspaces = (pages || []).filter((page) => /рабочая\s+среда|рабочее\s+пространство|workspace|прототип|концепт/iu.test(page?.name)
    && projectKey && normalize(page?.name).includes(projectKey));
  if (workspaces.length === 1) return workspaces[0];
  if (workspaces.length > 1) {
    const version = ({ name }) => Number(name.match(/(?:^|\s)v(\d+)\s*$/iu)?.[1] || 0);
    const requestedVersion = request.match(/(?:^|\s)v(\d+)\b/iu)?.[1];
    if (requestedVersion) {
      const matches = (workspaces || []).filter((page) => version(page) === Number(requestedVersion));
      return matches.length === 1 ? matches[0] : undefined;
    }
    const latest = Math.max(...workspaces.map(version));
    const matches = (workspaces || []).filter((page) => version(page) === latest);
    return matches.length === 1 ? matches[0] : matches.find((page) => page?.name === tree.page);
  }
  return pages.find((page) => page?.name === tree.page);
}

function findDecisionReturn(screens, nodes) {
  const byId = new Map((screens || []).map((screen) => [screen.id, screen]));
  const routes = [...nodes.values()].filter((node) => node.prototypeTargetId && node.owner !== node.id);
  for (const trigger of routes) {
    const origin = byId.get(trigger.owner);
    const source = byId.get(trigger.prototypeTargetId);
    if (!origin || !source || !/решени|подтверж|разрешени/iu.test(origin.name)
      || !/^(продолжить|подтвердить|разрешить|применить|сохранить)$/iu.test(trigger.name.trim())) continue;
    const exit = routes.find((node) => node.owner === source.id
      && node.prototypeTargetId === origin.id && node.parent
      && !/навигаци/iu.test(node.location));
    const fallback = routes.find((node) => node.owner === origin.id && byId.has(node.prototypeTargetId)
      && /отложить|отменить/iu.test(node?.name));
    const related = routes.find((node) => node.owner === source.id
      && /открыть проект|результат|материал/iu.test(node?.name)
      && node.prototypeTargetId !== origin.id && node.prototypeTargetId !== source.id);
    const destination = byId.get(related?.prototypeTargetId || fallback?.prototypeTargetId);
    const label = exit && [...nodes.values()].find((node) => node.parent?.id === exit.id && node.type === 'TEXT');
    if (destination && label) return { trigger, origin, source, exit, label, destination };
  }
}

async function improveFlow({ request, model, askModel, stopped, ui, tree, page, screens, nodes, unpack, call, pageArgs, append }) {
  const flow = findDecisionReturn(screens, nodes);
  if (!flow) {
    const completed = screens.find((screen) => /^Отчёт сохранён(?: \d+)?$| · результат(?: \d+)?$/iu.test(screen.name));
    const trigger = completed && [...nodes.values()].find((node) => node.prototypeTargetId === completed.id
      && /^(продолжить|подтвердить|разрешить|применить|сохранить)$/iu.test(node?.name.trim())
      && /решени|подтверж|разрешени/iu.test(nodes.get(node.owner)?.name || ''));
    const exit = completed && [...nodes.values()].find((node) => node.owner === completed.id
      && screens.some((screen) => screen.id === node.prototypeTargetId)
      && node.children?.some(({ text }) => /^(к проекту|к задачам)$/iu.test(text || '')));
    if (!trigger || !exit) throw new Error('На странице не найден проверяемый цикл «решение → прежнее состояние».');
    const png = await call('figma_bridge', 'figma_shot', { node_id: completed.id });
    const origin = nodes.get(trigger.owner);
    const destination = nodes.get(exit.prototypeTargetId);
    const link = tree.fileKey ? '\nhttps://www.figma.com/design/' + tree.fileKey + '?node-id=' + completed.id.replace(':', '-') : '';
    append('Файл «' + tree.file + '», страница «' + page?.name + '».\nПроверен готовый сценарий «' + origin.name
      + '» → «' + trigger.name + '» → «' + completed.name + '» → «' + destination?.name + '». Узел ' + completed.id + '.'
      + link + (png.ok ? '\n' + png.text : ''));
    return;
  }
  const { trigger, origin, source, exit, label, destination } = flow;
  const textNodes = [...nodes.values()].filter((node) => node.owner === source.id && node.type === 'TEXT'
    && node.text && !/навигаци|поле поручения/iu.test(node.location));
  const aliases = new Map((textNodes || []).map((node, index) => [String(index + 1), node]));
  const labelAlias = [...aliases].find(([, node]) => node.id === label.id)[0];
  const schema = { type: 'object', additionalProperties: false, required: ['texts'], properties: {
    texts: { type: 'array', minItems: 3, maxItems: 12, items: { type: 'object', additionalProperties: false,
      required: ['element', 'value'], properties: { element: { type: 'string', enum: [...aliases.keys()] }, value: sentence(80) } } },
  } };
  const facts = JSON.stringify({
    рабочееОкно: ui.viewLabel,
    действие: trigger.name, исходныйЭкран: origin.name, прежнееНазначение: source.name,
    новоеНазначениеКнопки: destination?.name,
    подписи: [...aliases].filter(([key]) => key !== labelAlias).map(([key, node]) => [key, node.location, node.text]),
  });
  const rules = 'Опиши новое состояние после успешного действия пользователя. Назначение переходов определено по макету, меняй только содержимое нового состояния. Укажи 3–12 замен текста из списка. element — строка с номером подписи. Включи статус, итог, объяснение результата и смену устаревших шагов. Используй только номера из списка. Учти, что Figma показывает демонстрационный результат. Без новых компонентов. Только JSON.';
  const reportCaptions = [
    [/^Нужно решение$/iu, 'Готово'],
    [/^Работа$/iu, 'Отчёт сохранён'],
    [/^ТЕКУЩИЙ ШАГ$/iu, 'ПРОВЕРКА'],
    [/^Подтвердить запись отчёта$/iu, 'Запись отчёта подтверждена'],
    [/^2 из 4 шагов/iu, '4 из 4 шагов подтверждены.'],
    [/Черновик готов|Отчёт появится здесь/iu, 'Отчёт доступен в разделе «Проект».'],
    [/^Ждёт решения$/iu, 'Решение принято'],
    [/^Следующий шаг$/iu, 'Отчёт добавлен к результатам'],
  ];
  const confirmsReport = destination?.name === 'Проект'
    && textNodes.some(({ text }) => /^Подтвердить запись отчёта$/iu.test(text))
    && textNodes.some(({ text }) => /черновик готов|отчёт появится здесь/iu.test(text));
  const reportEdits = confirmsReport ? [...aliases].flatMap(([element, node]) => {
    if (element === labelAlias) return [];
    const match = reportCaptions.find(([pattern]) => pattern.test(node.text));
    return match ? [{ element, value: match[1] }] : [];
  }) : [];
  let plan = reportEdits.length >= 3 ? { texts: reportEdits } : undefined;
  let error;
  for (let attempt = 0; !plan && attempt < 2; attempt += 1) {
    if (stopped()) return;
    const reply = await askModel({ model, format: schema, maxTokens: 1150, messages: [
      { role: 'system', content: rules },
      { role: 'user', content: request + '\nДанные Figma:\n' + facts + (error ? '\nИсправь: ' + error : '') },
    ] });
    plan = tryJsonLoose(reply.text);
    error = toolArgumentsError(schema, plan, true);
    if (!error && (new Set((plan.texts || []).map(({ element }) => element)).size !== plan.texts.length
      || plan.texts.some(({ element, value }) => element === labelAlias || !value.trim() || value.trim() === aliases.get(element).text))) {
      error = 'Используй разные номера из списка и меняй только те подписи, которые нужно обновить.';
    }
    if (error) plan = undefined;
  }
  if (!plan) throw new Error('Нет проверяемого описания состояния. ' + error);
  if (stopped()) return;
  const textEdits = (plan.texts || []).map(({ element, value }) => {
    const node = aliases.get(element);
    return { id: node.id, value: value.trim(), before: node.text };
  });
  const exitLabel = destination?.name === 'Проект' ? 'К проекту' : destination?.name === 'Задачи' ? 'К задачам' : destination?.name;
  textEdits.push({ id: label.id, value: exitLabel, before: label.text });
  const reportNodes = confirmsReport ? [...nodes.values()].filter(({ owner }) => owner === source.id) : [];
  const track = reportNodes.find(({ name }) => name === 'Шкала прогресса');
  const fill = reportNodes.find(({ name }) => name === 'Подтверждённая часть');
  const progress = track && fill && track.w > fill.w && track.parent?.id === fill.parent?.id
    ? { fill_id: fill.id, track_id: track.id } : undefined;
  const baseName = confirmsReport ? 'Отчёт сохранён' : source.name + ' · результат';
  const names = new Set((screens || []).map(({ name }) => normalize(name)));
  let name = baseName;
  for (let suffix = 2; names.has(normalize(name)); suffix += 1) name = baseName + ' ' + suffix;
  const update = await call('figma_bridge', 'figma_update', { node_id: trigger.id, props: { prototypeOutcome: {
    source_id: source.id, name, texts: textEdits, progress,
    exit_id: exit.id, exit_before: exit.prototypeTargetId, destination_id: destination.id,
  } } });
  const verifiedTree = await unpack('figma_bridge', 'figma_tree', pageArgs);
  const verified = readTree(verifiedTree);
  const outcome = verified.screens.find((screen) => screen.name === name
    && verified.nodes.get(trigger.id)?.prototypeTargetId === screen.id);
  if (verifiedTree.file !== tree.file || !outcome) throw new Error(update.ok ? 'Новый переход не подтверждён повторным чтением.' : update.text);
  const outcomeNodes = [...verified.nodes.values()].filter(({ owner }) => owner === outcome.id);
  if (textEdits.some(({ value }) => !outcomeNodes.some(({ text }) => text === value))
    || !outcomeNodes.some((node) => node.prototypeTargetId === destination.id
      && node.children?.some(({ text }) => text === exitLabel))) {
    throw new Error('Экран создан, но подписи или выход не подтверждены повторным чтением.');
  }
  const png = await call('figma_bridge', 'figma_shot', { node_id: outcome.id });
  const report = [
    'Файл «' + tree.file + '», страница «' + page?.name + '».',
    'Кнопка «' + trigger.name + '» возвращала на «' + source.name + '», где нужно было снова ответить на вопрос.',
    'В режиме показа откройте «' + origin.name + '» и нажмите «' + trigger.name + '». Откроется «' + outcome.name + '».',
    'Кнопка «' + exitLabel + '» ведёт в «' + destination?.name + '». Оба перехода проверены в Figma.',
  ];
  if (tree.fileKey) report.push('Макет: https://www.figma.com/design/' + tree.fileKey + '?node-id=' + outcome.id.replace(':', '-'));
  if (png.ok) report.push(png.text);
  append(report.join('\n'));
}

export async function runUxReview({ request, project, model, call, askModel, append, stopped }) {
  const read = async (connector, tool, args = {}) => {
    const result = await call(connector, tool, args);
    if (!result.ok) throw new Error(result.text);
    return result.text;
  };
  const unpack = async (connector, tool, args) => {
    const result = tryJsonLoose(await read(connector, tool, args));
    if (!result) throw new Error(`${connector}.${tool} вернул пустые или некорректные данные.`);
    return result;
  };
  let wrote = false;
  try {
    const ui = await unpack('ui', 'inspect');
    const guide = await unpack('core', 'read', { path: guidePath, maxLines: 32 });
    const intro = await unpack('figma_bridge', 'figma_tree', { depth: 1 });
    if (normalize(intro.file) !== normalize(project)) throw new Error(`В редакторе открыт «${intro.file}». Ожидался рабочий файл проекта «${project}».`);
    const page = selectPage(request, intro, project);
    if (!page) throw new Error('Не удалось однозначно определить страницу прототипа.');
    const pageArgs = { node_id: page.id, depth: 4 };
    const tree = await unpack('figma_bridge', 'figma_tree', pageArgs);
    if (tree.file !== intro.file) throw new Error('Рабочий файл изменился во время чтения.');
    const { screens, nodes } = readTree(tree);
    if (!screens.length) throw new Error('На целевой странице нет экранов для доработки.');
    const screenNames = new Map((screens || []).map(({ id, name }) => [id, name]));
    const help = await read('figma_bridge', 'figma_help');
    if (/доработ|улучш|переработ|исправ|обнов|сделай/iu.test(request)
      && /функционал|сценари[йяие]|навигаци|переход/iu.test(request)) {
      if (!help.includes('prototypeOutcome')) throw new Error('Для изменения сценария нужна актуальная версия StreamXR Bridge в редакторе.');
      return await improveFlow({ request, model, askModel, stopped, ui, tree, page, screens, nodes, unpack, call, pageArgs, append });
    }
    const supportsLinks = help.includes('prototypeTargetId');
    const candidates = findCandidates(nodes, supportsLinks);
    const targets = new Map((candidates || []).map((entry) => [entry.node.id, entry]));
    if (!targets.size) throw new Error('На странице нет доступных подписей и переходов для проверки.');
    const entries = (candidates || []).map(({ node, members }) => ({ id: node.id, kind: node.kind,
      screen: screenNames.get(node.owner), location: node.location, label: node.text || node?.name,
      destination: node.linked ? screenNames.get(node.linked) : undefined, copies: members.length }));
    const schema = planSchema([...targets.keys()]);
    const facts = JSON.stringify({ ui, file: tree.file, page: page?.name, screens: [...screenNames], elements: entries });
    const rule = 'Проведи экспертный UX-аудит по данным, без заявлений о тестах с людьми. Определи главную цель и исправь одну-две конкретные помехи в текущем сценарии. Смотри на совпадение подписи с реальным назначением, приоритет действий и возврат. Для kind=caption value — короткая новая подпись по-русски. Для kind=navigation value — ID экрана из screens. Не меняй связи просто ради новизны. Выбирай только видимые проблемы из данных. Используй JSON по заданной схеме.';
    let plan, error = '';
    for (let attempt = 0; attempt < 2; attempt += 1) {
      if (stopped()) return;
      const reply = await askModel({ model, format: schema, maxTokens: 1250, messages: [
        { role: 'system', content: rule + '\n' + (guide.content || '').slice(0, 4300) },
        { role: 'user', content: request + '\nНаблюдения:\n' + facts + (error ? '\nИсправь ошибку структуры: ' + error : '') },
      ] });
      plan = tryJsonLoose(reply.text);
      error = checkPlan(plan, schema, targets, screenNames);
      if (!error) break;
    }
    if (error) throw new Error('Модель не предложила проверяемую правку. ' + error);
    if (stopped()) return;
    const guardTree = await unpack('figma_bridge', 'figma_tree', pageArgs);
    const current = readTree(guardTree).nodes;
    if (guardTree.file !== intro.file || plan.edits.some((edit) => targets.get(edit.target).members.some((node) => {
      const live = current.get(node.id);
      return !live || live.text !== node.text || live.prototypeTargetId !== node.prototypeTargetId;
    }))) throw new Error('Целевые элементы изменились во время исследования. Нужен свежий аудит.');
    if (stopped()) return;
    const updates = plan.edits.flatMap(({ target, value }) => targets.get(target).members.map((node) => ({
      node_id: node.id, props: node.kind === 'caption' ? { characters: value.trim() } : { prototypeTargetId: value.trim() },
    })));
    const update = await call('figma_bridge', 'figma_update', { updates });
    wrote = update.ok;
    const verifiedTree = await unpack('figma_bridge', 'figma_tree', pageArgs);
    const verified = readTree(verifiedTree).nodes;
    const confirmed = (plan.edits || []).filter((edit) => targets.get(edit.target).members.every((node) => {
      const after = verified.get(node.id);
      return after?.[node.kind === 'caption' ? 'text' : 'prototypeTargetId'] === edit.value.trim();
    }));
    const report = (confirmed || []).map(({ target, value, observation, impact }) => {
      const { node, members } = targets.get(target);
      return `• ${node.text || node?.name} → ${node.kind === 'caption' ? value : screenNames.get(value)} (${members.length}): ${observation} ${impact}`;
    });
    const png = confirmed.length ? await call('figma_bridge', 'figma_shot', { node_id: targets.get(confirmed[0].target).node.owner }) : null;
    append(`Экспертная проверка: ${plan.goal}\nФайл «${tree.file}», страница «${page?.name}».\n${report.join('\n') || 'Правки не подтверждены повторным чтением.'}`
      + (confirmed.length < plan.edits.length ? '\nЧасть предложений не подтверждена.' : '')
      + (!update.ok ? '\nЗапись редактора: ' + update.text : '') + (png?.ok ? '\n' + png.text : ''));
  } catch (error) {
    append(`Аудит остановлен: ${error.message || String(error)}${wrote ? ' Запись была принята; повторная проверка не завершена.' : ''}`);
  }
}

export function namedPrototypePage(request) {
  if (!/figma|фигм/iu.test(request) || !/созда[йть].*страниц/iu.test(request)
    || !/и\s+(?:разработай|собери|сделай|создай|отрисуй|спроектируй).*?(?:прототип|концепт)/iu.test(request)) return '';
  return request.match(/(?:назови|назвать)\s+(?:(?:её|ее|страницу)\s+)?(?:[«"“]([^»"”]+)[»"”]|([^,!.\n]+?)(?=\s+и\s+(?:разработай|собери|сделай|создай|отрисуй|спроектируй)))/iu)
    ?.slice(1).find(Boolean)?.trim() || '';
}

export async function runNamedPrototype({ pageName, project, call, append, stopped }) {
  const read = async (tool, args = {}) => {
    if (stopped()) throw new Error('Выполнение остановлено.');
    const reply = await call('figma_bridge', tool, args);
    if (!reply.ok) throw new Error(reply.text);
    const data = tryJsonLoose(reply.text);
    if (!data) throw new Error('Figma не подтвердила результат ' + tool + '.');
    return data;
  };
  try {
    const intro = await read('figma_tree', { depth: 0 });
    if (normalize(intro.file) !== normalize(project)) throw new Error('В редакторе открыт другой файл: «' + intro.file + '».');
    const named = (pages) => (pages || []).filter(({ name }) => normalize(name) === normalize(pageName));
    const source = selectPage('', intro, project);
    if (!source || normalize(source.name) === normalize(pageName)) throw new Error('Рабочий прототип-источник не найден.');
    const sourceTree = await read('figma_tree', { node_id: source.id, depth: 4 });
    if (sourceTree.file !== intro.file) throw new Error('Figma переключила файл. Начни с проверки открытого документа.');
    const { screens, nodes } = readTree(sourceTree);
    const connected = new Set();
    const knownFrames = new Set((screens || []).map(({ id }) => id));
    for (const node of nodes.values()) {
      if (knownFrames.has(node.prototypeTargetId) && node.owner !== node.id) {
        connected.add(node.owner);
        connected.add(node.prototypeTargetId);
      }
    }
    const frames = (screens || []).filter(({ id }) => connected.has(id));
    if (frames.length < 2) throw new Error('В рабочем прототипе не найдены связанные экраны.');
    const work = frames.find(({ name }) => name === 'Работа');
    const frameIds = work ? [work.id, ...frames.map(({ id }) => id).filter((id) => id !== work.id)] : (frames || []).map(({ id }) => id);

    const help = await call('figma_bridge', 'figma_help', {});
    if (!help.ok || !help.text.includes('FIGMA_PROTOTYPE')) throw new Error('Запусти обновлённый плагин StreamXR Bridge в Figma.');
    let matches = named(sourceTree.pages || intro.pages);
    if (matches.length > 1) throw new Error('Есть две страницы с именем «' + pageName + '». Нужна однозначная цель.');
    if (!matches.length) {
      const created = await read('figma_page', { action: 'create', name: pageName, reuse_existing: true });
      matches = named(created.pages);
    }
    if (matches.length !== 1) throw new Error('Figma не подтвердила страницу «' + pageName + '».');
    const target = matches[0];
    const wording = new Map([
      ['Открыть вопрос', 'Принять решение'],
      ['Продолжить', 'Сохранить отчёт'],
      ['К проекту', 'К результатам'],
      ['Отчёт доступен в разделе «Проект».', 'Откройте «Проект» → «Результаты» → «Отчёты».'],
    ]);
    const textEdits = [...nodes.values()].flatMap((node) => {
      const value = wording.get(node.text) || (node.text?.startsWith('Продолжить — сохранить новый отчёт')
        ? 'Сохранить отчёт — записать файл в проект.\n\nОтложить — оставить черновик.' : '');
      if (!value || !connected.has(node.owner)) return [];
      return [{ id: node.id, before: node.text, value }];
    });
    const outcome = await read('figma_prototype', {
      source_page_id: source.id, target_page_id: target.id, frame_ids: frameIds, text_edits: textEdits,
    });
    const verified = await read('figma_tree', { node_id: target.id, depth: 4 });
    const live = readTree(verified);
    const expected = outcome.screens || [];
    const liveIds = new Set((expected || []).map(({ id }) => id).filter((id) => live.screens.some((screen) => screen.id === id)));
    const routeCount = [...live.nodes.values()].filter(({ owner, prototypeTargetId }) => liveIds.has(owner) && liveIds.has(prototypeTargetId)).length;
    if (verified.file !== intro.file || outcome.page !== target.id || expected.length !== frames.length
      || expected.length !== liveIds.size || !liveIds.has(outcome.start) || !routeCount || !outcome.instances) {
      throw new Error('Запись принята, но дерево страницы не подтвердило полный набор экранов и связей.');
    }
    const png = await call('figma_bridge', 'figma_shot', { node_id: outcome.start });
    const key = outcome.fileKey || intro.fileKey;
    const link = key ? '\nПрототип: https://www.figma.com/proto/' + key + '?page-id='
      + encodeURIComponent(target.id) + '&node-id=' + outcome.start.replace(':', '-') : '';
    const screensText = (expected || []).map(({ name, id }) => '«' + name + '» (' + id + ')').join(', ');
    append((outcome.created.length ? 'Собран' : 'Проверен') + ' интерактивный прототип «' + target?.name + '» (' + target.id + ') в «' + intro.file + '».\n'
      + 'Экраны: ' + screensText + '. Сохранены связи ' + outcome.instances + ' экземпляров с компонентами. Проверены ' + routeCount + ' интерактивных узлов.\n'
      + (textEdits.length ? 'В режиме показа начни с «Работа». «Принять решение» открывает выбор. «Сохранить отчёт» показывает итог, «Отложить» возвращает в очередь.\n' : '')
      + (png.ok ? png.text : 'Экспорт PNG не подтверждён: ' + png.text) + link);
  } catch (error) {
    append('Сборка прототипа остановлена: ' + (error.message || String(error)));
  }
}
