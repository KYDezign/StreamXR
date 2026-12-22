// Управление: иерархия Stream -> фазы процесса -> агенты.
// Живые метрики по каждому агенту: действия, время, ошибки, последние шаги.
import { useEffect, useState } from 'react';
import { invoke } from '@tauri-apps/api/core';

const PHASES = [
  ['Анализ и план', ['analyst', 'researcher', 'backlog', 'stream']],
  ['Разработка', ['architect', 'coder', 'react-ui', 'rust-tauri', 'figma', 'builder', 'mcp-connectors']],
  ['Качество', ['reviewer', 'verifier', 'qa-verifier', 'mistakes']],
  ['Сборка и релиз', ['builder', 'release', 'repo-hygiene']],
  ['Обучение', ['stream-model']],
];

function strip(t) {
  return String(t || '').split('\n').filter((l) => !l.startsWith('— строки')).map((l) => l.replace(/^\s*\d+\|\s?/, '')).join('\n');
}
function fmtMs(ms) {
  const n = Number(ms || 0);
  if (n <= 0) return '—';
  if (n < 1000) return n + ' мс';
  if (n < 60000) return (n / 1000).toFixed(1) + ' с';
  return Math.round(n / 60000) + ' мин';
}

export default function ControlTree() {
  const [events, setEvents] = useState([]);
  const [known, setKnown] = useState([]);
  const [queue, setQueue] = useState([]);
  const [open, setOpen] = useState({});
  async function refresh() {
    try { setEvents(await invoke('journal_read', { limit: 3000 })); } catch (e) { void e; }
    try { setKnown(await invoke('sx_agents').catch(() => [])); } catch (e) { void e; }
    try {
      const raw = await invoke('sx_project_read', { projectRoot: 'project:streamxr', name: 'backlog.json' });
      const tasks = (JSON.parse(raw).tasks || []).filter((t) => t.status === 'doing' || t.status === 'todo');
      setQueue(tasks);
    } catch (e) { setQueue([]); }
  }
  useEffect(() => { refresh(); const id = setInterval(refresh, 5000); return () => clearInterval(id); }, []);

  const now = Date.now();
  const stats = {};
  const acts = {};
  for (const ev of events || []) {
    if (!ev || ev.type !== 'exec') continue;
    const roles = (ev.roles && ev.roles.length) ? ev.roles : ['stream'];
    for (const r of roles) {
      const s = stats[r] || (stats[r] = { calls: 0, ok: 0, fail: 0, ms: 0, last: 0 });
      s.calls += 1;
      if (ev.status === 'ok') s.ok += 1; else s.fail += 1;
      s.ms += Number(ev.ms || 0);
      s.last = Math.max(s.last, ev.t || 0);
      const la = acts[r] || (acts[r] = []);
      if (la.length < 6) la.push({ label: (ev.connector || '') + '.' + (ev.tool || ''), ok: ev.status === 'ok', ms: ev.ms || 0 });
    }
  }
  const active = new Set();
  for (const ev of events || []) {
    if (ev && ev.type === 'exec' && now - (ev.t || 0) < 90000) {
      (ev.roles || ['stream']).forEach((r) => active.add(r));
    }
  }
  const queuedZones = {};
  for (const t of queue) queuedZones[t.zone] = (queuedZones[t.zone] || 0) + 1;
  const knownIds = new Set((known || []).map((a) => a.id || a.name));

  const row = (id) => {
    const s = stats[id];
    const st = active.has(id) ? 'сейчас работает' : (queuedZones[id] ? 'в очереди задач: ' + queuedZones[id] : (s ? 'участвовал ранее' : 'ожидает'));
    const color = active.has(id) ? '#34d399' : (queuedZones[id] ? '#fbbf24' : '#61708a');
    return (
      <div key={id} style={{ marginLeft: 34, padding: '5px 10px', borderLeft: '1px solid #223144', marginBottom: 4 }}>
        <div style={{ display: 'flex', gap: 8, alignItems: 'baseline', flexWrap: 'wrap' }}>
          <span style={{ width: 8, height: 8, borderRadius: '50%', background: color, display: 'inline-block', boxShadow: active.has(id) ? '0 0 8px #34d399' : 'none' }} />
          <b style={{ fontSize: 12.5 }}>{id}</b>
          <span style={{ fontSize: 11, color: '#94a3b8' }}>{st}</span>
          {s && (
            <span style={{ fontSize: 11, color: '#94a3b8', marginLeft: 'auto' }}>
              шагов {s.calls} · ок {s.ok} · ошибок {s.fail} · время {fmtMs(s.ms)}
            </span>
          )}
          {acts[id] && (
            <button className="ghost" style={{ fontSize: 10.5, padding: '1px 8px' }} data-stream-action="click" onClick={() => setOpen((o) => ({ ...o, [id]: !o[id] }))}>
              {open[id] ? 'скрыть' : 'что делал'}
            </button>
          )}
        </div>
        {open[id] && acts[id] && (
          <ul style={{ margin: '4px 0 0 16px', padding: 0, listStyle: 'none', fontSize: 11, color: '#94a3b8' }}>
            {acts[id].map((a, i) => (
              <li key={i}>
                <span style={{ color: a.ok ? '#34d399' : '#f87171' }}>{a.ok ? 'ок' : 'ошибка'}</span>
                {' '}{a.label} · {fmtMs(a.ms)}
              </li>
            ))}
          </ul>
        )}
      </div>
    );
  };

  return (
    <div>
      <h2>Управление: иерархия и исполнение</h2>
      <p className="muted">
        Stream — оркестратор. Ниже фазы процесса разработки и агенты внутри фаз.
        Зелёный — работает сейчас (шаги за последние 90 с), жёлтый — есть задачи в очереди бэклога,
        серый — ожидает. Метрики считаются по журналу: шаги, успехи, ошибки, суммарное время.
      </p>
      <div style={{ border: '1px solid #223144', borderRadius: 12, padding: '10px 12px', background: '#111a24' }}>
        <b style={{ fontSize: 13.5 }}>Stream (ядро, оркестрация)</b>
        <span className="muted" style={{ marginLeft: 10, fontSize: 11 }}>
          выбирает агентов и модель, выдаёт правила, проверяет итог, учится на оценках
        </span>
      </div>
      {PHASES.map(([phase, ids]) => {
        const present = (ids || []).filter((id) => knownIds.has(id) || stats[id] || queuedZones[id] || active.has(id));
        return (
          <div key={phase} style={{ marginTop: 12 }}>
            <div style={{ fontSize: 12, fontWeight: 700, color: '#22d3ee', marginLeft: 12 }}>└─ {phase}</div>
            {present.length ? present.map(row) : <div style={{ marginLeft: 34, fontSize: 11, color: '#61708a' }}>агенты фазы не задействованы</div>}
          </div>
        );
      })}
      <h2 className="sub" style={{ marginTop: 18 }}>Очередь работ (что будет задействовано до завершения)</h2>
      {queue.length ? (
        <ul style={{ listStyle: 'none', padding: 0, margin: 0, fontSize: 12 }}>
          {queue.slice(0, 14).map((t) => (
            <li key={t.id} style={{ padding: '3px 0', color: '#94a3b8' }}>
              <b style={{ color: '#22d3ee' }}>{t.id}</b> [{t.pri}] {t.title}
              <span style={{ color: '#61708a' }}> → {t.zone}</span>
            </li>
          ))}
        </ul>
      ) : <p className="muted">Открытых задач в бэклоге нет.</p>}
    </div>
  );
}
