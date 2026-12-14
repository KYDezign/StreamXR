import './DrawingCard.css';
import { useRef, useState } from 'react';
import { invoke } from '@tauri-apps/api/core';
import { byClass, findIn, getRouting, installedModels } from './localRouting';

export function DrawingCard({ card, project, image, update, log }) {
  const lock = useRef(false);
  const [status, setStatus] = useState('');
  const [error, setError] = useState('');
  const [grant, setGrant] = useState(null);
  const [confirming, setConfirming] = useState(false);
  const [grantBusy, setGrantBusy] = useState(false);
  async function run(verifyExisting = false) {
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
      } else if (!card.result || verifyExisting) {
        setStatus(verifyExisting ? 'Проверяю сохранённую сцену…' : 'Сохраняю сцену и сверяю размеры…');
        await event('work_phase', { label: verifyExisting ? 'Повторно проверяю файл' : 'Строю блок и проверяю файл', actor: 'app-agent' });
        const result = await invoke('drawing_build', { project, ticket: card.ticket, mm: card.read.mm, existingOnly: verifyExisting });
        update({ result });
        await event('exec', { callId: result.callId, observationId: result.observationId, connector: 'editors', tool: 'blender_object_info', status: 'ok', changed: false, result: 'Размеры подтверждены повторным открытием файла' });
        await event('checkpoint', { status: 'answered', summary: 'Сцена сохранена. Размеры объекта подтверждены.' });
      } else {
        await invoke('drawing_open', { project, ticket: card.ticket, expectedSha256: card.result.sha256 ?? null });
      }
    } catch (e) {
      const text = String(e);
      setError(text);
      const denied = text.match(/Ядро не разрешило (\S+) \(([^)]+)\)/u);
      setGrant(denied ? { capability: denied[1], actor: denied[2] } : null);
      setConfirming(false);
      await event('checkpoint', { status: 'error', summary: text });
    }
    finally { lock.current = false; setStatus(''); }
  }
  // Заявка владельцу правил: выдача только после явного подтверждения оператором в окне,
  // затем повтор шага без перезапуска поручения. Агент не выдаёт права себе сам.
  async function requestGrant() {
    if (grantBusy) return;
    setGrantBusy(true);
    setError('');
    try {
      await invoke('core_gate_grant_editor_access');
      setGrant(null);
      setConfirming(false);
      await log(card.ticket, 'decision', { kind: 'approve', note: 'выдача редакторных прав владельцем', by: 'оператор' });
      await run();
    } catch (e) {
      setError(String(e));
    } finally { setGrantBusy(false); }
  }
  const result = card.result;
  const dims = (result?.actual || card.read?.mm)?.map(n => Number(n.toPrecision(7))).join(' × ');
  return <section aria-label="Деталь Blender" className="drawing-result">
    <strong>{result ? 'Размеры подтверждены в сохранённой сцене' : 'Прямоугольный блок · Blender'}</strong>
    {dims && <p>X × Y × Z · {dims} мм</p>}
    {result && <details><summary>Файл и замеры</summary><p>{result.path}</p>{result.sha256 && <p>SHA-256 · <code style={{overflowWrap: 'anywhere'}}>{result.sha256}</code></p>}
      <p>Чтение · {card.read.readMs} мс · {card.read.model}<br/>Поиск Blender · {result.locateMs ?? "—"} мс<br/>Создание и сохранение · {result.saveMs} мс<br/>Повторное открытие и проверка · {result.verifyMs} мс</p></details>}
    {card.read?.traceError && <p role="status">Журнал модели недоступен · {card.read.traceError}</p>}
    {error && <p role="alert">{error}</p>}
    {grant && <div className="drawing-grant" role="status" style={{ border: '1px solid var(--ds-line)', borderRadius: 8, padding: 10, marginTop: 8 }}>
      <p>Не хватает права: <code>{grant.capability}</code> для актора <code>{grant.actor}</code>. Выдаёт только владелец правил.</p>
      {!confirming
        ? <button type="button" disabled={grantBusy} onClick={() => setConfirming(true)}>Запросить право</button>
        : <span style={{ display: 'inline-flex', gap: 8 }}>
            <button type="button" disabled={grantBusy} onClick={requestGrant}>{grantBusy ? 'Выдаю…' : 'Подтвердить выдачу владельцем'}</button>
            <button type="button" disabled={grantBusy} onClick={() => setConfirming(false)}>Отмена</button>
          </span>}
    </div>}
    <button type="button" disabled={!!status || !project || (!image && !card.read)} onClick={() => run()}>
      {status || (result ? 'Открыть в Blender' : card.read ? 'Подтвердить размеры и построить' : 'Прочитать размеры блока')}
    </button>
    {result && error && <button type="button" disabled={!!status} onClick={() => run(true)}>Проверить сцену заново</button>}
  </section>;
}
