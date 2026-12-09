import { invoke } from '@tauri-apps/api/core';

export const ROLES = [
  { role: 'chat', label: 'Диалог и рассуждения', model: 'qwen3.5:9b' },
  { role: 'code', label: 'Код и скрипты', model: 'qwen2.5-coder:14b' },
  { role: 'vision', label: 'Картинки и скриншоты', model: 'qwen3-vl:8b' },
  { role: 'embed', label: 'Поиск опыта (эмбеддинги)', model: 'bge-m3:latest' },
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
export function findIn(list, name) {
  return list.find((n) => n === name || n === name + ':latest' || name === n + ':latest') || null;
}
export function roleFor(text) {
  const t = String(text || '');
  if (/скриншот|на картинке|изображени|чертёж|чертеж|эскиз|\.png|\.jpg|\.jpeg|\.webp|посмотри на фото/i.test(t)) return 'vision';
  if (/схем[ау]|размер|резервуар|blender|блендер|unreal|сцен[ау]|объект в сцен/i.test(t)) return 'code';
  if (/код|скрипт|функци|баг|ошибк|компил|python|rust|cargo|jsx|javascript|css|html/i.test(t)) return 'code';
  return 'chat';
}
// Класс определяется по признакам имени: инструмент не зависит от конкретной модели.
export function byClass(list, role) {
  const pick = (re) => list.find((n) => re.test(String(n || ''))) || null;
  if (role === 'vision') return pick(/(^|[-:.])(vl|vision|llava|bakllava)([-:.]|$)/i);
  if (role === 'embed') return pick(/(embed|bge|e5|minilm)/i);
  if (role === 'code') return pick(/(coder|code|devstral|starcoder)/i);
  return list.find((n) => !/(embed|bge|e5|minilm|[-:.]vl[-:.])/i.test(String(n || ''))) || null;
}
export async function pickLocal(text, current) {
  if (!autoOn()) return { model: current, role: '' };
  const list = await installedModels();
  const role = roleFor(text);
  const found = findIn(list, getRouting()[role] || '');
  if (found) return { model: found, role };   const alt = byClass(list, role);   return alt ? { model: alt, role } : { model: current, role: "" };
}
