import { useEffect, useState } from 'react';
import { invoke } from '@tauri-apps/api/core';
import { readDb } from './backlogLive';
import { summary } from './backlogOps';

export default function StreamStatus({ model, providerName }) {
  const [version, setVersion] = useState('');
  const [counts, setCounts] = useState(null);
  const [error, setError] = useState('');
  useEffect(() => {
    let open = true;
    invoke('app_version').then(value => { if (open) setVersion(value); }).catch(() => {});
    return () => { open = false; };
  }, []);
  async function refresh() {
    try { setCounts(summary((await readDb('project:streamxr')).db)); setError(''); }
    catch { setCounts(null); setError('Не удалось прочитать бэклог СТРИМа.'); }
  }
  const snapshot = counts ? `Всего задач: ${counts.total}, готово: ${counts.done}, в работе: ${counts.doing}.` : '';
  return <details className="ds-runtime" onToggle={event => { if (event.currentTarget.open) refresh(); }}>
    <summary title="Версия, модель и состояние СТРИМа">
      <span>{providerName || 'СТРИМ'}<small>{model || 'Модель не выбрана'}</small></span>
      <span className="ds-runtime-version">{version}</span>
    </summary>
    <div><strong>Бэклог СТРИМа</strong><button type="button" onClick={refresh}>Обновить</button></div>
    {error && <p role="alert">{error}</p>}
    {snapshot && <textarea aria-label="Снимок бэклога для ИИ" readOnly value={snapshot} onFocus={event => event.target.select()} rows={2} />}
  </details>;
}
