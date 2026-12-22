import { ARSENAL_VERSION, abilities, domains, evidenceFields, standards, tools, workflow } from './arsenalCatalog.js';

export const isaLevels = [
  'Физический процесс', 'Измерение и воздействие', 'Мониторинг и управление',
  'Управление производственными операциями', 'Бизнес-планирование и логистика',
];

export const ramiLayers = {
  asset: 'Актив', integration: 'Интеграция', communication: 'Коммуникация',
  information: 'Информация', functional: 'Функциональность', business: 'Бизнес',
};

export const ramiHierarchy = {
  product: 'Продукт', field: 'Полевое устройство', control: 'Управляющее устройство',
  station: 'Станция', workcenters: 'Рабочие центры', enterprise: 'Предприятие', connected: 'Связанный мир',
};

export const ramiPhases = {
  type: { development: 'Разработка типа', maintenance: 'Сопровождение типа' },
  instance: { production: 'Изготовление экземпляра', usage: 'Эксплуатация экземпляра' },
};

export const trainingProject = {
  id: 'water-loop',
  title: 'Учебный стенд циркуляции воды',
  profile: 'industrial',
  revision: '1',
  sources: [{ id: 'sim', label: 'Учебный симулятор', mode: 'simulation', isa: 1 }],
  assetTypes: [
    { id: 'loop-type', label: 'Циркуляционный стенд', revision: '1' },
    { id: 'pump-type', label: 'Циркуляционный насос', revision: '1' },
    { id: 'tank-type', label: 'Бак стенда', revision: '1' },
  ],
  assets: [
    { id: 'loop', label: 'Стенд', kind: 'instance', typeId: 'loop-type', hierarchy: 'station', phase: 'usage', layers: ['asset', 'functional'] },
    { id: 'pump', label: 'Насос', parentId: 'loop', kind: 'instance', typeId: 'pump-type', hierarchy: 'field', phase: 'usage', layers: ['asset', 'information', 'functional'] },
    { id: 'tank', label: 'Бак', parentId: 'loop', kind: 'instance', typeId: 'tank-type', hierarchy: 'field', phase: 'usage', layers: ['asset', 'information'] },
  ],
  functions: [
    { id: 'measurement', label: 'Измерение параметров', isa: 1, assetIds: ['pump', 'tank'] },
    { id: 'monitoring', label: 'Мониторинг стенда', isa: 2, assetIds: ['loop', 'pump', 'tank'] },
  ],
  exchanges: [{
    id: 'telemetry', from: 'measurement', to: 'monitoring', sourceId: 'sim',
    signals: [
      { id: 'pump-state', assetId: 'pump', unit: 'состояние', staleAfterMs: 2000 },
      { id: 'flow', assetId: 'pump', unit: 'л/мин', staleAfterMs: 2000 },
      { id: 'tank-level', assetId: 'tank', unit: '%', staleAfterMs: 2000 },
    ],
  }],
  screens: [{ id: 'overview', label: 'Мониторинг стенда', functionId: 'monitoring', assetIds: ['loop', 'pump', 'tank'], exchangeIds: ['telemetry'] }],
  cases: [
    { id: 'normal', title: 'Норма', expected: 'Показаны текущие значения и пометка симуляции.' },
    { id: 'deviation', title: 'Отклонение', expected: 'На экране видны актив, причина и время события.' },
    { id: 'stale', title: 'Потеря связи', expected: 'Сигнал помечен как устаревший. Время последнего измерения видно.' },
    { id: 'restore', title: 'Восстановление', expected: 'Новые измерения обновляют экран. Интервал обрыва остаётся в истории.' },
  ],
};

const byId = (rows) => new Map(rows.map((item) => [item.id, item]));
const isLevel = (value) => Number.isInteger(value) && value >= 0 && value < isaLevels.length;
const hasText = (value) => typeof value === 'string' && value.trim().length > 0;
const list = (value) => Array.isArray(value) ? value : [];
const exists = (record, key) => Object.hasOwn(record, key);

export function reviewIndustrialProject(project) {
  const issues = [];
  if (!project || typeof project !== 'object' || Array.isArray(project)) return ['Ожидался объект паспорта проекта.'];
  if (project.profile !== 'industrial' || !hasText(project.id) || !hasText(project.revision)) {
    issues.push('Укажите промышленный профиль, ID и ревизию проекта.');
  }
  const collections = ['assets', 'assetTypes', 'sources', 'functions', 'exchanges', 'screens'];
  const indexes = {};
  for (const key of collections) {
    const rows = list(project[key]);
    if (!rows.length) issues.push('Заполните ' + key + '.');
    const identified = rows.filter(item => hasText(item?.id));
    const index = byId(identified);
    if (identified.length !== rows.length) issues.push('Нужны идентификаторы всех записей в ' + key + '.');
    if (index.size !== identified.length) issues.push('Повторяются идентификаторы в ' + key + '.');
    indexes[key] = index;
  }
  const { assets, assetTypes, sources, functions, exchanges, screens } = indexes;
  const linked = (ids, index) => list(ids).length > 0 && ids.every(id => index.has(id));

  for (const type of assetTypes.values()) {
    if (!hasText(type.revision) || !hasText(type.label)) issues.push(type.id + ' · укажите название и ревизию типа актива.');
  }
  for (const item of assets.values()) {
    const { id, kind, typeId, hierarchy, phase, layers } = item;
    if (!exists(ramiHierarchy, hierarchy) || !exists(ramiPhases, kind) || !exists(ramiPhases[kind], phase)
        || !list(layers).length || layers.some(layer => !exists(ramiLayers, layer))) {
      issues.push(id + ' · заполните координаты RAMI 4.0.');
    }
    if (kind === 'instance' && (!assetTypes.has(typeId) || typeId === id)) issues.push(id + ' · укажите существующий тип актива.');
    const seen = new Set([id]);
    for (let parent = item.parentId; parent; parent = assets.get(parent).parentId) {
      if (!assets.has(parent) || seen.has(parent)) {
        issues.push(id + ' · проверьте родителя и цикл в дереве активов.');
        break;
      }
      seen.add(parent);
    }
  }

  for (const source of sources.values()) {
    if (!isLevel(source.isa) || !['live', 'simulation', 'replay', 'forecast'].includes(source.mode)) {
      issues.push(source.id + ' · укажите режим источника и уровень ISA-95.');
    }
  }
  for (const item of functions.values()) {
    if (!isLevel(item.isa) || !linked(item.assetIds, assets)) issues.push(item.id + ' · укажите уровень ISA-95 и активы функции.');
  }
  for (const exchange of exchanges.values()) {
    const from = functions.get(exchange.from);
    const to = functions.get(exchange.to);
    const source = sources.get(exchange.sourceId);
    if (!from || !to || !source || from.isa !== source.isa) issues.push(exchange.id + ' · проверьте отправителя, получателя и уровень источника.');
    const signalIds = new Set();
    if (!list(exchange.signals).length) issues.push(exchange.id + ' · перечислите сигналы.');
    for (const signal of list(exchange.signals)) {
      if (!hasText(signal?.id) || signalIds.has(signal.id) || !assets.has(signal.assetId) || !from?.assetIds?.includes?.(signal.assetId)
          || !hasText(signal.unit) || !Number.isFinite(signal.staleAfterMs) || signal.staleAfterMs <= 0) {
        issues.push(exchange.id + ' · каждому сигналу нужны уникальный ID, актив отправителя, единица и порог устаревания.');
      }
      if (hasText(signal?.id)) signalIds.add(signal.id);
    }
  }
  for (const screen of screens.values()) {
    const owner = functions.get(screen.functionId);
    if (!owner || !linked(screen.assetIds, assets) || !screen.assetIds.every(id => list(owner.assetIds).includes(id))
        || !linked(screen.exchangeIds, exchanges) || screen.exchangeIds.some(id => exchanges.get(id).to !== screen.functionId)) {
      issues.push(screen.id + ' · свяжите экран с функцией ISA-95, её активами и входящим обменом.');
    }
  }
  return issues;
}

export function evidenceStatus(ability, { groups = [], records = [], projectId = '', inputRevision = '', toolVersion = '' } = {}) {
  if (ability.scope === 'deferred') return 'Отложено';
  const matches = records.filter(record => record?.abilityId === ability.id
    && record.inputRevision === inputRevision && record.toolVersion === toolVersion
    && record.criterion === ability.check && record.outcome === 'passed'
    && evidenceFields.every(field => hasText(record[field])));
  if (projectId && matches.some(record => record.projectId === projectId)) return 'Проверено в проекте';
  if (matches.some(record => record.projectId === trainingProject.id)) return 'Проверено на эталоне';
  const connectors = ability.tools.filter(id => id !== 'core');
  if (connectors.length > 0 && connectors.every(id => groups.some(group => group.id === id && group.count > 0))) return 'Инструменты доступны';
  return 'Описано';
}

export function arsenalResource({ resource = 'overview', id = '', project } = {}) {
  if (resource === 'competency') {
    const item = abilities.find(ability => ability.id === String(id).trim().toUpperCase());
    if (!item) throw new Error('Укажите код компетенции из обзора АРСЕНАЛА.');
    return { ...item, toolNames: item.tools.map(tool => tools[tool]), evidenceFields };
  }
  if (resource === 'workflow') return { version: ARSENAL_VERSION, workflow, cases: trainingProject.cases, evidenceFields };
  if (resource === 'architecture') return { standards, isaLevels, ramiLayers, ramiHierarchy, ramiPhases, example: trainingProject };
  if (resource === 'review') {
    const issues = reviewIndustrialProject(project);
    return { passed: issues.length === 0, checks: 'Структура паспорта и ссылок в схеме СТРИМа', issues };
  }
  if (resource !== 'overview') throw new Error('Неизвестный раздел АРСЕНАЛА.');
  return { version: ARSENAL_VERSION, domains, abilities: abilities.map(({ id: code, title, scope }) => ({ id: code, title, scope })),
    resources: ['competency', 'workflow', 'architecture', 'review'] };
}
