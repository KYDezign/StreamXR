
import { redactSecrets, riskOf } from './pipeline.js';

const TARGET_FIELDS = ['path', 'query', 'name', 'title', 'url', 'node_id', 'page_id',
  'page_name', 'resource', 'range', 'file', 'object_name', 'asset_path', 'tool', 'toolset', 'destination',
  'id', 'view', 'sheet', 'worksheet', 'workbook', 'document_id', 'object_id', 'cell', 'row_id', 'field'];
const SECRET_FIELD = /(?:password|passwd|secret|token|api[_-]?key|authorization|cookie|credentials)/iu;

export function workText(value, limit = 16000) {
  const clean = redactSecrets(String(value ?? '')).text.replace(
    /("(?:[^"\\]|\\.)*(?:password|passwd|secret|token|api[_-]?key|authorization|cookie|credentials)(?:[^"\\]|\\.)*"\s*:\s*)("(?:[^"\\]|\\.)*"|[^,}\]\r\n]+)/giu,
    '$1"***"',
  );
  return clean.length > limit ? clean.slice(0, limit) + '\n…' : clean;
}

export function callPreview(call) {
  const args = call.arguments || {};
  const fields = Object.fromEntries(TARGET_FIELDS
    .filter((key) => ['string', 'number'].includes(typeof args[key]))
    .map((key) => [key, workText(args[key], 700)]));
  for (const key of ['nodes', 'updates', 'objects', 'node_ids', 'edits']) {
    if (!Array.isArray(args[key])) continue;
    fields[key] = args[key].slice(0, 8).map((item) => ({
      name: workText(typeof item === 'string' ? item : item?.name || item?.node_id || item?.type || '', 180),
    }));
    fields[key + '_count'] = args[key].length;
  }
  return fields;
}

export function operationStatus(call, report) {
  if (!report?.ok) return 'error';
  if (call.connector === 'files' && ['fs_write', 'fs_edit'].includes(call.tool)) return 'verified';
  if (call.connector === 'ui' && call.tool === 'use_widget') {
    try { if (JSON.parse(report.text).valueAccepted === true) return 'verified'; } catch {}
    return 'acknowledged';
  }
  return riskOf(call.connector, call.tool, call.arguments) === 'read' || call.connector === 'model' ? 'ok' : 'acknowledged';
}

export function callResultPreview(result, call) {
  if (!result?.ok) return workText(result?.text);
  if (call.connector === 'shell') return '';
  const text = String(result.text || '');
  try {
    const data = JSON.parse(text);
    return workText(JSON.stringify(data, (key, value) => SECRET_FIELD.test(key) ? '***' : value));
  } catch {
    return workText(text);
  }
}

export const EDITORS = {
  figma: 'Figma', figma_bridge: 'Figma', figma_mcp: 'Figma',
  blender: 'Blender', blender_mcp: 'Blender',
  unreal: 'Unreal Engine', unreal_engine: 'Unreal Engine', unreal_mcp: 'Unreal Engine',
  ue: 'Unreal Engine', ue5: 'Unreal Engine',
  word: 'Word', word_mcp: 'Word', powerpoint: 'PowerPoint', powerpoint_mcp: 'PowerPoint',
  excel: 'Excel', excel_mcp: 'Excel',
};

const TOOLS = {
  web_search: 'Поиск в интернете', fs_search: 'Поиск по файлам', fs_read: 'Чтение файла',
  fs_list: 'Просмотр папки', fs_write: 'Запись файла', fs_edit: 'Изменение файла',
  open_figma: 'Открытие Figma', figma_session: 'Проверка открытого файла', figma_tree: 'Чтение слоёв',
  figma_read_text: 'Сверка текста в Figma', figma_design_context: 'Чтение структуры макета', figma_create: 'Создание в Figma',
  figma_update: 'Изменение в Figma', figma_shot: 'Экспорт изображения',
  list: 'Поиск в ядре', read: 'Чтение из ядра', query_model: 'Запрос к модели',
  study_fetch: 'Чтение учебного сайта', study_review: 'Проверка контрольного ответа',
  study_control: 'Контрольный пример',
};

const EVENTS = {
  analysis: 'Анализ запроса', plan: 'План работы', checkpoint: 'Состояние поручения',
  verification: 'Проверка результата', learning: 'Сохранение навыка',
  decision: 'Решение', preflight_reject: 'Вызов отклонён', provider_stop: 'Сбой модели',
  tool_format: 'Ошибка формата вызова', tool_deferred: 'Вызов отложен',
  request: 'Поручение', figma_delivery: 'Ответ моста Figma', work_phase: 'Фаза работы',
};

export function rowTitle(row) {
  if (row.type === 'work_phase') return row.label || EVENTS.work_phase;
  return TOOLS[row.tool] || EVENTS[row.type] || row.label || row.tool || row.type;
}

export function rowTarget(row) {
  const data = row.target || {};
  const location = [data.workbook || data.document_id || data.file, data.sheet || data.worksheet,
    data.range || data.cell || data.row_id, data.field].filter(value => value !== undefined && value !== '');
  if (location.length) return location.join(' / ');
  if (data.view && data.id) return [data.view, data.id].join(' / ');
  const group = ['node_ids', 'edits', 'updates', 'objects', 'nodes'].find(key => data[key + '_count'] > 0);
  if (group) {
    const names = data[group].slice(0, 2).map(item => item.name).filter(Boolean).join(', ');
    return [data.page_name, names, data[group + '_count'] > 2 ? '+' + (data[group + '_count'] - 2) : ''].filter(Boolean).join(' · ');
  }
  return data.query || data.path || data.url || data.object_name || data.asset_path || data.node_id
    || data.object_id || data.id || data.page_name || data.page_id || data.name || data.title
    || data.tool || data.destination || row.page || '';
}

export function scopedRequests(events, scope) {
  if (!scope) return [];
  const byRun = new Map();
  for (const event of events) {
    if (event.type !== 'request') continue;
    const matches = event.projectId !== undefined
      ? String(event.projectId) === String(scope.projectId)
      : event.project === scope.project && pathKey(event.projectPath) === pathKey(scope.projectPath);
    if (matches) byRun.set(event.taskId, event);
  }
  return [...byRun.values()].sort((a, b) => a.t - b.t);
}

function pathKey(path) {
  return String(path || '').replaceAll('\\', '/').replace(/\/+$/u, '').toLowerCase();
}

export function runRows(events, turn, active = true) {
  const list = events.filter((event) => event.taskId === turn);
  const started = new Map();
  const finished = new Map();
  const checks = new Map();
  for (const event of list) {
    if (event.type === 'work_call_start') started.set(event.callId, event);
    if (event.type === 'work_call_finish' || (event.type === 'practice_verified' && event.callId)) finished.set(event.callId, event);
    if (event.type === 'verification') {
      const callId = event.callId || event.observationId;
      if (callId) checks.set(callId, event);
    }
  }
  const last = list.filter((event) => event.type === 'checkpoint').at(-1);
  const closed = !active || (last && last.status !== 'waiting');
  return list.flatMap((event, index) => {
    if (event.type === 'work_call_start') {
      const result = finished.get(event.callId);
      const check = checks.get(event.callId);
      return [{ ...event, ...result, t: event.t, key: event.callId, verification: check?.result ?? check?.label,
        status: check ? (check.status === 'ok' ? 'verified' : check.status) : result?.status || (closed ? 'interrupted' : 'running') }];
    }
    if (event.type === 'work_call_finish') {
      return started.has(event.callId) ? [] : [{ ...event, key: event.callId }];
    }
    if (event.type === 'verification' && started.has(event.callId || event.observationId)) return [];
    if (event.type === 'exec') {
      if (event.callId && started.has(event.callId)) return [];
      return [{ ...event, key: 'event-' + index }];
    }
    return Object.hasOwn(EVENTS, event.type) ? [{ ...event, key: 'event-' + index }] : [];
  });
}
