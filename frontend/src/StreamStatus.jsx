// Блок версии и состояния СТРИМ внизу сайдбара; снапшот для любой ИИ.
import { useEffect, useState } from 'react';
import { invoke } from '@tauri-apps/api/core';
export default function StreamStatus() {
  const [md, setMd] = useState('');
  const [ver, setVer] = useState('');
  async function refresh() {
    try {
      const raw = await invoke('fs_call', { tool: 'fs_read', arguments: { path: 'D:/XR/StreamXR/stream_registry.md', max_lines: 400 } });
      const text = String(raw || '').split('\n').filter((l) => !l.startsWith('— строки')).map((l) => l.replace(/^\s*\d+\| /, '')).join('\n');
      setMd(text);
      const m = text.match(/tauri.conf.json: (\S+)/);
      setVer(m ? m[1] : '');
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
