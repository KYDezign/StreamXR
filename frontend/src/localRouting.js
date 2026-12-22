import { chooseWorker } from './localPolicy.js';
export { findIn, roleFor, byClass } from './localPolicy.js';
import { invoke } from '@tauri-apps/api/core';

export const ROLES = [
  { role: 'chat', label: 'Диалог и рассуждения', model: '' },
  { role: 'code', label: 'Код и скрипты', model: '' },
  { role: 'vision', label: 'Картинки и скриншоты', model: '' },
  { role: 'embed', label: 'Поиск опыта (эмбеддинги)', model: '' },
];
const KEY = 'streamxr.routing';
const defaults = () => Object.fromEntries(ROLES.map((r) => [r.role, r.model]));
export function getRouting() {
  try { return { ...defaults(), ...JSON.parse(localStorage.getItem(KEY) || '{}') }; } catch (e) { return defaults(); }
}
export function setRouting(r) { try { localStorage.setItem(KEY, JSON.stringify(r)); } catch (e) { void e; } }
export function autoOn() { try { return localStorage.getItem('streamxr.autoModel') !== '0'; } catch (e) { return true; } }
export function setAutoOn(v) { try { localStorage.setItem('streamxr.autoModel', v ? '1' : '0'); } catch (e) { void e; } }
export async function installedModels() {
  const t = await invoke('sx_ollama_tags').catch(() => null);
  return ((t && t.models) || []).map((m) => (m && m.name) || String(m));
}
export async function pickLocal(text, current, images = false, manual = false) {
  return chooseWorker({ list: await installedModels(), text, current, images, auto: !manual && autoOn(), routes: getRouting() });
}
