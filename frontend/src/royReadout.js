import {activity} from './projectActivity.js';

// Активное поручение обычно обновляется раз в 2,5 с. Долгий шаг сам по себе не означает обрыв связи.
const FRESH_SECONDS = 15;
const pad = n=>String(n).padStart(2,'0');
const timer = seconds=>[Math.floor(seconds/3600), Math.floor(seconds/60)%60, seconds%60].map(pad).join(':');

function failure(detail) {
  if (!detail) return 'Шаг завершился с ошибкой. Причина не указана.';
  const [type, hint] = detail.split(' · ');
  if (type==='MCP provider') {
    if (hint==='stream interrupted') return 'Ответ модели прервался.';
    if (hint==='headers timeout' || hint==='body timeout') return 'Ответ модели не получен вовремя.';
    if (hint==='session only' || hint==='post only') return 'Начало ответа модели не подтверждено.';
    if (['connection','dns','reset','refused','unreachable','connect timeout','socket','aborted',
      'pre connect','pre socket','post tls','post connect'].includes(hint)) return 'Сбой соединения с провайдером.';
    if (hint==='availability') return 'Провайдер временно недоступен.';
  }
  return ({
    'MCP rate':'Достигнут лимит частоты запросов.',
    'MCP timeout':'Время ожидания ответа истекло.',
    'MCP length':'Ответ превысил ограничение длины.',
    'MCP receipt':'Получение результата не подтверждено.',
    'MCP schema':'Ответ модели не прошёл проверку формата.',
    'MCP image_receipt':'Не подтверждено чтение изображений.',
  })[type] || detail;
}

export function readout(g, synced, now) {
  const state = activity(g,now);
  if (g.workLabel && now-synced>=FRESH_SECONDS) return {stale:true,label:'Данные устарели'};
  if (g.state!=='active') return g.workLabel ? {...state,label:g.workLabel} : state;
  if (now-synced>=FRESH_SECONDS) return {stale:true,label:'Данные устарели'};
  if (g.lease && g.lease<=now) return {stale:true,label:state.label};
  if (state.running) return {running:true,label:'Шаг выполняется',timer:timer(now-g.started)};
  const latest = g.events[0];
  const retry = latest?.status==='error' && latest.stage===g.stage;
  if (g.due>now) return {
    label:retry ? 'Повтор через' : 'До начала шага',
    timer:timer(g.due-now), reason:retry ? failure(latest.detail) : '',
  };
  if (retry) return {label:'Ожидание повтора',reason:failure(latest.detail)};
  return state;
}
