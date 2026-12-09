import catalog from 'virtual:streamxr-ui-catalog';

const surfaces = {
  workspace: { parts: ['App', 'Workspace', 'ModelBar', 'AskCard', 'LivePreloader', 'WorkLogPanel', 'ProjectPanel', 'AutonomySwitch', 'Dock'],
    actions: ['create_project', 'connect_project', 'open_project', 'set_mode', 'set_model', 'set_panel'],
    behavior: 'Боковая навигация и шапка общие. Рабочая область идёт под шапкой. Чат зависит от проекта и режима. Карточка согласования находится в ленте сообщений, пока ожидается ответ. Панель проекта стоит рядом с чатом и видна при выбранном проекте, если открыта рабочая область и включена панель.' },
  'project-panel': { parts: ['ProjectPanel', 'ProjectBacklog', 'ExecutionPlan'], actions: ['read_project', 'update_project', 'rename_project', 'list_tasks', 'update_task'],
    behavior: 'Вкладки Паспорт, Состояние, Бэклог, Агенты и Структура находятся внутри панели справа. Бэклог здесь показывает очередь текущего проекта; самостоятельный раздел бэклога открывается из боковой навигации.' },
  'stream-core': { parts: ['StreamCorePanel', 'ArsenalPanel', 'KnowledgeLibrary'], actions: ['core_inventory', 'read_agent', 'update_agent', 'read_skill', 'update_skill'],
    behavior: 'Вкладки ядра находятся внутри раздела и доступны также как дочерние пункты боковой навигации. Агентам и навыкам принадлежит содержимое ядра; расположение и оформление вкладок принадлежат коду интерфейса.' },
  'core-arsenal': { parts: ['ArsenalPanel'], actions: [],
    behavior: 'Маршрут, компетенции и архитектурный профиль промышленного проекта. Агент получает те же данные через core.arsenal.' },
  'workspace-builder': { parts: ['WorkspaceBuilder', 'ProjectCanvas'], actions: ['read_widgets', 'use_widget'],
    behavior: 'Конструктор сохраняет раскладку и связи виджетов в проекте. Источники таблиц — бэклог или локальный CSV. Фильтр таблицы обновляет график и KPI. В настройках графика можно назначить выбор категории с порогом числа записей. Таблица и KPI покажут выбранные строки. Сброс возвращает исходную выборку. В JSON входит правило. Временный выбор действует только в открытом проекте. Импорт CSV показывает заголовки и строки до сохранения. Экспорт рабочего пространства с CSV включает строки. Раздел «Доступ» управляет правами конструктора. Владелец добавляет редакторов по коду учётной записи Windows. Просмотр позволяет выбирать категории. При восстановлении истории сохраняются действующие права. История хранит предыдущие состояния по проектам. Перед восстановлением видны различия, после — можно вернуть предыдущее состояние.' },
  backlog: { parts: ['BacklogView', 'ExecutionPlan'], actions: ['list_tasks', 'update_task'],
    behavior: 'Для привязанного проекта бэклог хранится в профиле StreamXR. Интерфейс отдельно показывает состояние загрузки, ошибку чтения, фильтры, карточки задач и состояние выполнения.' },
  screen: { parts: ['ScreenPanel'], actions: [], behavior: 'Раздел захвата экрана. Захват экрана является отдельной функцией и не нужен для чтения этой карты.' },
  'agent-map': { parts: ['AgentGraph'], actions: ['core_inventory'] },
  control: { parts: ['ControlTree'], actions: [] },
  connectors: { parts: ['ConnectorsPanel'], actions: [], behavior: 'Внешние подключения управляются каталогом connectors. Наличие пункта в интерфейсе не подтверждает связь с редактором.' },
  accounts: { parts: ['AccountsPanel'], actions: [] },
  update: { parts: ['UpdatePanel', 'ReleaseBanner'], actions: [] },
  concept: { parts: ['ConceptPreview'], actions: [] },
  refs: { parts: ['Section'], actions: [], behavior: 'Маршрут присутствует в навигации. В Section для него отображается стандартное пустое состояние.' },
  mcp: { parts: ['McpLinkPanel'], actions: ['read_widgets'], behavior: 'Статус связи, очередь поручений и параметры подключения.' },
  mentors: { parts: ['MentorPanel'], actions: ['mentor_history', 'read_widgets'] },
  'conn-qwen': { parts: ['QwenPanel', 'ModelTable'], actions: ['read_widgets', 'set_model'] },
  'conn-gigachat': { parts: ['GigaChatPanel'], actions: ['set_model'] },
  'conn-router': { parts: ['CompatiblePanel'], actions: ['set_model'] },
  'conn-chad': { parts: ['CompatiblePanel'], actions: ['set_model'] },
  'conn-yandex': { parts: ['CompatiblePanel'], actions: ['set_model'] },
  'conn-ollama': { parts: ['LocalMap', 'LocalSetup', 'LocalModelsPanel'], actions: ['set_model'] },
};

const componentIndex = Object.entries(catalog.components).map(([id, { name, file, dependencies }]) => ({ id, name, file, dependencies }));

export function uiArchitecture(state) {
  return {
    source: 'bundled-streamxr-source', revision: catalog.revision,
    surfaces: state.destinations.map(({ id, label, parent }) => ({ id, label, ...(parent ? { parent } : {}),
      parts: surfaces[id]?.parts || surfaces[parent]?.parts || [],
      ...(surfaces[id]?.behavior ? { behavior: surfaces[id].behavior } : {}) })),
    boundaries: 'Через ui можно менять только данные и настройки, указанные в зарегистрированных командах. В актуальных схемах есть поля, предшествующие вызовы и требования ревизии. Вложенность, маршруты, CSS, компоненты и доступность функций входят в исходники сборки. Их редактирование относится к разработке приложения.',
  };
}

function windowed(rows, offset, limit = 18) {
  return { offset, total: rows.length, items: rows.slice(offset, offset + limit),
    ...(offset + limit < rows.length ? { next_offset: offset + limit } : {}) };
}

export function screenMap(state, root, layout) {
  if (!root?.isConnected || !layout?.regions?.length) throw new Error('Окно не отрисовано.');
  const surface = describeUi(state, { resource: 'surface', query: state.view });
  const components = surface.components || [];
  const actions = [];
  const bindings = [];
  for (const part of components) {
    for (const row of catalog.components[part.id]?.wiring || []) {
      if (row.binding && bindings.length < 12) bindings.push({ component: part.name, ...row });
      for (const call of row.calls || []) {
        const command = /^invoke\(['"](\w+)['"]\)$/u.exec(call)?.[1];
        if (command && catalog.rustCommands[command]) actions.push({ component: part.name, handler: row.handler, command, ...catalog.rustCommands[command] });
      }
    }
  }
  const rendered = [];
  for (const part of components) {
    for (const name of catalog.components[part.id]?.classes || []) {
      const selector = '.' + CSS.escape(name);
      const el = root.matches(selector) ? root : root.querySelector(selector);
      if (!el || !el.getClientRects().length) continue;
      const rule = catalog.styles.find(s => s.selector.includes(selector) && (() => { try { return el.matches(s.selector); } catch { return false; } })());
      if (!rule) continue;
      const style = getComputedStyle(el);
      rendered.push({ component: part.name, selector: rule.selector, css: rule.file, font: style.fontFamily, color: style.color });
      break;
    }
  }
  return { revision: catalog.revision, version: state.runningVersion, view: state.view, components, bindings,
    actions: actions.slice(0, 24), rendered, viewport: layout.viewport, regions: layout.regions.map(r => r.id),
    coverage: { routes: state.destinations.length, mappedRoutes: uiArchitecture(state).surfaces.filter(s => s.parts.length).length } };
}

export function describeUi(state, { resource = 'overview', query = '', offset = 0 } = {}) {
  const key = query.trim().toLowerCase();
  const source = { source: 'bundled-streamxr-source', revision: catalog.revision };
  const actions = state.actions.map(({ name, risk, description, inputSchema }) => ({ name, risk, description, inputSchema }));
  if (resource === 'overview') return { ...uiArchitecture(state), components: componentIndex.length,
    styleRules: catalog.styles.length, actionNames: actions.map(({ name }) => name) };
  if (resource === 'surface') {
    const route = state.destinations.find(({ id, label }) => [id.toLowerCase(), label.toLowerCase()].includes(key));
    if (!route && key !== 'project-panel') return { ...source, available: false, query, routes: state.destinations.map(({ id }) => id), message: 'Такого раздела в этой сборке нет.' };
    const contract = surfaces[key === 'project-panel' ? key : route.id] || surfaces[route.parent];
    const { parts = [], behavior = '', actions: names = [] } = contract || {};
    return { ...source, route: route || { id: 'project-panel', parent: 'workspace' }, behavior,
      components: (componentIndex || []).filter(({ name }) => parts.includes(name)), actions: (actions || []).filter(({ name }) => names.includes(name)) };
  }
  if (resource === 'component') {
    const exact = componentIndex.find(({ id }) => id.toLowerCase() === key);
    const candidates = (componentIndex || []).filter(({ id }) => id.toLowerCase().includes(key));
    const item = exact || (candidates.length === 1 ? candidates[0] : null);
    if (!item) return { ...source, ...windowed(candidates, offset) };
    const { elements, classes, variants } = catalog.components[item.id];
    const rows = [];
    function flatten(node, path) {
      if (Array.isArray(node)) return node.forEach((child, i) => flatten(child, `${path}.${i}`));
      if (!node || typeof node !== 'object') { rows.push({ path, text: node }); return; }
      const { children, then, otherwise, right, ...properties } = node;
      rows.push({ path, ...properties });
      if (children) flatten(children, path);
      if (then) flatten(then, `${path}.then`);
      if (otherwise) flatten(otherwise, `${path}.else`);
      if (right) flatten(right, `${path}.right`);
    }
    flatten(elements, 'root');
    return { ...source, ...item, classes, variants, ...windowed(rows, offset, 20) };
  }
  if (resource === 'wiring') {
    const item = componentIndex.find(({ id }) => id.toLowerCase() === key);
    if (!item) throw new Error('Укажи точный ID компонента из описания раздела.');
    return { ...source, ...item, ...windowed(catalog.components[item.id].wiring, offset, 10) };
  }
  if (resource === 'style' || resource === 'tokens') {
    const rows = catalog.styles.flatMap(({ file, selector, context, declarations }) => {
      if (resource === 'style') return selector.toLowerCase().includes(key) ? [{ file, selector, context, declarations }] : [];
      const tokens = (declarations || []).filter(([prop]) => prop.startsWith('--') && prop.toLowerCase().includes(key));
      return tokens.length ? [{ file, selector, context, declarations: tokens }] : [];
    });
    return { ...source, ...windowed(rows, offset, 8) };
  }
  if (resource === 'action') return { ...source, ...windowed((actions || []).filter(({ name }) => name.includes(key)), offset, 8) };
  throw new Error('Неизвестный раздел карты интерфейса.');
}
