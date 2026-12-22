import { useState } from 'react';

export default function BacklogPanel({ tasks, backlogErr }) {
  const [open, setOpen] = useState({ done: false, doing: true, todo: true });

  if (backlogErr) return <p className="muted">backlog.json: {backlogErr}</p>;
  if (!tasks || !tasks.length) return <p className="muted">Загрузка…</p>;

  const norm = (t) => t.status || 'todo';
  const done = (tasks || []).filter((t) => norm(t) === 'done');
  const doing = (tasks || []).filter((t) => norm(t) === 'doing');
  const todo = (tasks || []).filter((t) => norm(t) !== 'done' && norm(t) !== 'doing');
  const pct = tasks.length ? Math.round((done.length / tasks.length) * 100) : 0;
  const syncAt = new Date().toLocaleTimeString('ru-RU');

  const group = (st, label, list, cls) => (
    <div className={'bl-group ' + cls}>
      <button className="bl-ghead" onClick={() => setOpen((o) => ({ ...o, [st]: !o[st] }))}>
        <span className="bl-caret">{open[st] ? '▾' : '▸'}</span>
        <span>{label}</span>
        <b>{list.length}</b>
      </button>
      {open[st] && (
        <ul className="bl-list">
          {list.map((t) => (
            <li key={t.id} className={'bl-row pri-' + String(t.pri || 'P3').toLowerCase()}>
              <em className="bl-pri">{t.pri || '—'}</em>
              <b className="bl-id">{t.id}</b>
              <span className="bl-title">{t.title}</span>
            </li>
          ))}
          {!list.length && <li className="bl-empty">пусто</li>}
        </ul>
      )}
    </div>
  );

  return (
    <div className="bl-panel">
      <div className="bl-sync">
        <span className="bl-dot ok" />
        <span className="bl-sync-text">синхронизировано с backlog.json · {syncAt}</span>
      </div>
      <div className="bl-meter" title={pct + '% готово'}><i style={{ width: pct + '%' }} /></div>
      <div className="bl-sum">
        <b className="ok">{done.length}</b> готово · <b className="w">{doing.length}</b> в работе · <b className="t">{todo.length}</b> осталось · всего {tasks.length}
      </div>
      {group('doing', 'В работе', doing, 'doing')}
      {group('todo', 'Осталось', todo, 'todo')}
      {group('done', 'Готово', done, 'done')}
    </div>
  );
}
