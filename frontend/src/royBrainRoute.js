import { explicitLocal } from './localPolicy.js';

// Keep the receipt on the reply. A later model switch must not rewrite earlier turns.
const cloudNames = { qwen: 'Qwen Code', codex: 'Codex' };
const localName = /^(?:qwen[0-9.]+(?:-coder)?|llama[0-9.]+|gemma[0-9.]+|mistral|deepseek-r1):(?:latest|\d{1,3}(?:\.\d)?b)$/iu;
const cloudName = /^(?:qwen|gpt-)\d[\d.]*(?:-(?:codex|coder|max|plus|mini|pro|preview|\d{4})){0,4}$/iu;

export function royReceipt(model, state) {
  const provider = state?.provider ?? 'local';
  const local = provider === 'local';
  if (typeof provider !== 'string' || (!local && !Object.hasOwn(cloudNames,provider))) return {};
  const data = { engine: local ? 'ollama' : 'roy-mcp', workerProvider: provider };
  if (typeof model === 'string' && model.length <= 64 && (local ? localName : cloudName).test(model) &&
      (local || (model === state.model && (provider === 'qwen') === /^qwen/iu.test(model)))) data.workerModel = model;
  if (!local && ['low','medium','high','xhigh','max','ultra'].includes(state.effort)) data.workerEffort = state.effort;
  return data;
}

export function royRouteLabel(row) {
  if (row?.role !== 'assistant' || !row.workerProvider) return '';
  const receipt = royReceipt(row.workerModel, {provider:row.workerProvider,model:row.workerModel,effort:row.workerEffort});
  if (!receipt.engine || receipt.engine !== row.engine) return '';
  return [receipt.engine==='ollama' ? 'Ollama' : 'MCP · '+cloudNames[receipt.workerProvider],
    receipt.workerModel,receipt.workerEffort].filter(Boolean).join(' · ');
}

export const royLocalOnly = text => explicitLocal(text) ||
  /без сети|только на этом компьютере|не (?:передавай|отправляй) (?:данные )?(?:в )?облако|offline only|local only|no cloud/iu.test(text);

// Exclude the whole locally restricted request including its answer, clarifications and project excerpt.
export function historyForRoyBrain(rows, state) {
  if (!state || state.provider === 'local') return rows;
  const restricted = row => row && (row.royLocalOnly || ((row.role === 'user' || row.royContext) && royLocalOnly(row.content)));
  const ids = new Set(rows.filter(restricted).map(m => m.request_id).filter(Boolean));
  return rows.filter(m => m && !ids.has(m.request_id) && !restricted(m));
}

// A command must be the entire message. Never use model output or quoted text as consent.
export function switchIntent(value) {
  if(typeof value !== 'string' || value.length > 200 || /[\r\n]/.test(value))return null;
  const text = value.trim().toLowerCase().replace(/^(?:рой|roy)[,\s!]+/u,'').replace(/[.!]+$/u,'');
  const match = text.match(/^(?:давай\s+)?(?:\/brain|переключись|переключи(?: модель)?|смени модель|перейди|включи|вернись|работай|выбери)(?:\s+(?:на|через|с))?(?:\s+модель)?(?:\s+mcp)?\s*(.*)$/u);
  if (!match) return null;
  let target=match[1].trim();
  if (!target && text==='/brain')return {provider:''};
  if (/^(?:локально|локалку|локальную(?: модель)?|локальный режим|local|ollama)$/u.test(target)) return {provider:'local'};
  const parts=target.match(/^(?:(codex|кодекс|qwen|кв[еэ]н)(?: code)?(?:\s+|$))?(?:(gpt-[a-z0-9._-]+|qwen\d[a-z0-9._-]*)(?:\s+|$))?(low|medium|high|xhigh|max|ultra)?$/u);
  if (!parts || !(parts[1]||parts[2]))return null;
  const model=parts[2]||'', provider=/^(?:кодекс|codex|gpt-)/u.test(parts[1]||model)?'codex':'qwen';
  if(model && (provider==='codex')!==model.startsWith('gpt-'))return null;
  return {provider,model,effort:parts[3]||''};
}

export async function cloudTurn(call,state,options) {
  const {format,messages,maxTokens}=options;
  if (!format || !Array.isArray(messages) || options.images?.length) throw Error('Для этого шага нужен структурированный ответ Роя.');
  const result=await call({action:'infer',revision:state.revision,format,budget:maxTokens||1200,
    messages:messages.map(({role,content})=>({role,content}))});
  if (result.revision!==state.revision || result.model!==state.model || !result.text)
    throw Error('Не удалось проверить источник ответа.');
  return result;
}
