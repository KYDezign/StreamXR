import './DrawingCard.css';
import { useRef, useState } from 'react';
import { invoke } from '@tauri-apps/api/core';
import { byClass, findIn, getRouting, installedModels } from './localRouting';

export function DrawingCard({ card, project, image, update, log }) {
  const lock = useRef(false);
  const [status, setStatus] = useState('');
  const [error, setError] = useState('');
  async function run() {
    if (lock.current) return;
    lock.current = true;
    setError('');
    const event = (type, data) => log(card.ticket, type, data);
    try {
      if (!card.read) {
        setStatus('Читаю размеры чертежа…');
        const models = await installedModels();
        const model = findIn(models, getRouting().vision) || byClass(models, 'vision');
        if (!model) throw new Error('Подключите локальную модель зрения.');
        await event('work_phase', { label: 'Читаю чертёж', model });
        const read = await invoke('drawing_read', { image, model, ticket: card.ticket });
        await event('checkpoint', { status: 'waiting', summary: 'Размеры прочитаны. Ожидает подтверждения.' });
        update({ read });
      } else if (!card.result) {
        setStatus('Сохраняю сцену и сверяю размеры…');
        await event('work_phase', { label: 'Строю блок и проверяю файл', actor: 'app-agent' });
        const result = await invoke('drawing_build', { project, ticket: card.ticket, mm: card.read.mm });
        update({ result });
        await event('exec', { connector: 'editors', tool: 'blender_object_info', status: 'ok', changed: false, result: 'Размеры подтверждены повторным открытием файла' });
        await event('checkpoint', { status: 'answered', summary: 'Сцена сохранена. Размеры объекта подтверждены.' });
      } else {
        await invoke('drawing_open', { project, ticket: card.ticket });
      }
    } catch (e) {
      setError(String(e));
      await event('checkpoint', { status: 'error', summary: String(e) });
    }
    finally { lock.current = false; setStatus(''); }
  }
  const result = card.result;
  const dims = (result?.actual || card.read?.mm)?.map(n => Number(n.toPrecision(7))).join(' × ');
  return <section aria-label="Деталь Blender" className="drawing-result">
    <strong>{result ? 'Размеры подтверждены в сохранённой сцене' : 'Прямоугольный блок · Blender'}</strong>
    {dims && <p>X × Y × Z · {dims} мм</p>}
    {result && <details><summary>Файл и замеры</summary><p>{result.path}</p>
      <p>Чтение · {card.read.readMs} мс · {card.read.model}<br/>Поиск Blender · {result.locateMs ?? "—"} мс<br/>Создание и сохранение · {result.saveMs} мс<br/>Повторное открытие и проверка · {result.verifyMs} мс</p></details>}
    {card.read?.traceError && <p role="status">Журнал модели недоступен · {card.read.traceError}</p>}
    {error && <p role="alert">{error}</p>}
    <button type="button" disabled={!!status || !project || (!image && !card.read)} onClick={run}>
      {status || (result ? 'Открыть в Blender' : card.read ? 'Подтвердить размеры и построить' : 'Прочитать размеры блока')}
    </button>
  </section>;
}
