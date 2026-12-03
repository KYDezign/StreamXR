// Блок версии и состояния СТРИМ внизу сайдбара; снапшот для любой ИИ.
import { useEffect, useState } from 'react';
import { invoke } from '@tauri-apps/api/core';
export default function StreamStatus() {
  const [md, setMd] = useState('');
  const [ver, setVer] = useState('');
  async function refresh() {
    const version = await invoke('app_version').catch(() => '');
    setVer(version);
    try {
      const raw = await invoke('sx_project_read', { projectRoot: 'project:streamxr', name: 'backlog.json' });
      const tasks = JSON.parse(raw).tasks || [];
      setMd('- всего задач: ' + tasks.length + ', готово: ' + (tasks || []).filter((t) => t.status === 'done').length + ', в работе: ' + (tasks || []).filter((t) => t.status === 'doing').length);
    } catch { setMd(''); }
  }
  useEffect(() => { refresh(); }, []);
  const counts = (md.match(/- всего задач: (\d+), готово: (\d+), в работе: (\d+)/) || []).slice(1);
  return (
    <div className="cat">
      <div className="cat-head"><span>Статус</span><button className="icon" onClick={refresh} title="Обновить реестр">↻</button></div>
      <div className="muted" style={{ padding: '2px 8px' }}>
        <div>версия {ver || '—'}</div>
        {counts.length === 3 && <div>задач {counts[0]} · готово {counts[1]} · работа {counts[2]}</div>}
      </div>
      {md && (
        <details style={{ padding: '0 8px' }}>
          <summary className="muted">снапшот для ИИ</summary>
          <textarea readOnly value={md} style={{ width: '100%', height: 120, fontSize: 11 }}
            onFocus={(e) => e.target.select()} />
        </details>
      )}
    </div>
  );
}
