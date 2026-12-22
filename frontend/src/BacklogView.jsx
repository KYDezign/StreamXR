import { useCallback, useEffect, useRef, useState } from 'react';
import { readDb, readLog, mutate, enableWrite, createProjectBacklog } from './backlogLive';
import ExecutionPlan from './ExecutionPlan';
import {
  PRI, PRI_NAMES, STATUSES, STATUS_NAMES, mapOf, stateOf, waitingOf, summary, addTask, updateTask, setStatus, removeTask,
} from './backlogOps';

const FILTERS = [['open', 'Осталось'], ['doing', 'В работе'], ['done', 'Готово'], ['blocked', 'Блокировано'], ['all', 'Все']];
const hhmmss = () => new Date().toTimeString().slice(0, 8);

export default function BacklogView({ projectRoot, onOrigin }) {
  const [data, setData] = useState(null);
  const [log, setLog] = useState([]);
  const [err, setErr] = useState('');
  const [stamp, setStamp] = useState('');
  const [filter, setFilter] = useState('open');
  const [q, setQ] = useState('');
  const [edit, setEdit] = useState(null);
  const [adding, setAdding] = useState(false);
  const [form, setForm] = useState({ title: '', pri: 'P2', zone: 'release', deps: '', note: '' });
  const [note, setNote] = useState('');
  const [creating, setCreating] = useState(false);
  const rawRef = useRef('');

  const load = useCallback(async () => {
    try {
      const { root, db, raw } = await readDb(projectRoot);
      if (raw !== rawRef.current) {
        rawRef.current = raw;
        setData({ root, db });
        setLog((await readLog(root)).slice(-8).reverse());
      }
      setErr('');
      setStamp(hhmmss());
    } catch (e) { setErr(String(e).replace(/^Error: /, '')); }
  }, [projectRoot]);

  useEffect(() => {
    load();
    const timer = setInterval(load, 4000);
    const onChange = () => { rawRef.current = ''; load(); };
    window.addEventListener('streamxr-backlog', onChange);
    return () => { clearInterval(timer); window.removeEventListener('streamxr-backlog', onChange); };
  }, [load]);

  const act = async (fn) => {
    setNote('');
    try { setNote(await mutate(fn, 'user', projectRoot)); } catch (e) { setNote(String(e).replace(/^Error: /, '')); }
  };

  if (err && !data) {
    if (/\bos error 2\b/i.test(err)) return <div className="blv">
      <button type="button" className="bl-create sc-btn pri" data-stream-action="click" disabled={creating} onClick={async () => {
        setCreating(true);
        setNote('');
        try { await createProjectBacklog(projectRoot); }
        catch (error) { setNote(String(error)); }
        finally { await load(); setCreating(false); }
      }}>Создать бэклог проекта</button>
      {note && <div role="alert" className="blv-note bad">{note}</div>}
    </div>;
    return <div className="blv"><div role="alert" className="blv-note bad">{err}</div></div>;
  }
  if (!data) return <div className="blv"><p className="muted">Загрузка…</p></div>;

  const { db, root } = data;
  const m = mapOf(db);
  const s = summary(db);
  const pct = s.total ? Math.round((s.done / s.total) * 100) : 0;
  const ql = q.trim().toLowerCase();
  const visible = (db.tasks || []).filter((t) => {
    if (filter === 'open' && t.status === 'done') return false;
    if (filter !== 'open' && filter !== 'all' && t.status !== filter) return false;
    if (ql && !(`${t.id} ${t.title} ${t.note} ${t.zone}`).toLowerCase().includes(ql)) return false;
    return true;
  });
  const counts = { open: s.total - s.done, doing: s.doing, done: s.done, blocked: s.blocked, all: s.total };

  const changeStatus = (t, status) => {
    let why = '';
    if (status === 'blocked') {
      why = window.prompt('Причина блокировки') || '';
      if (!why.trim()) return;
    }
    act((d, by) => setStatus(d, t.id, status, why, by, true));
  };
  const submitEdit = () => {
    act((d, by) => updateTask(d, edit.id, { title: edit.title, pri: edit.pri, zone: edit.zone, note: edit.note, deps: edit.deps }, by));
    setEdit(null);
  };
  const submitAdd = () => {
    if (!form.title.trim()) { setNote('Введите название задачи.'); return; }
    act((d, by) => `Добавлена задача ${addTask(d, form, by)}.`);
    setForm({ title: '', pri: 'P2', zone: form.zone, deps: '', note: '' });
    setAdding(false);
  };

  return (
    <div className="blv">
      <ExecutionPlan db={db} root={root} />
      <div className="blv-sync">
        <span className="blv-dot" />
        <span className="blv-sync-text">бэклог в профиле СТРИМа · обновлено {stamp}{err ? ` · ошибка чтения: ${err}` : ''}</span>
        <button className="sc-btn tiny ghost" onClick={() => { rawRef.current = ''; load(); }}>Обновить</button>
      </div>
      <div className="blv-meter" title={`${pct}% готово`}><i style={{ width: `${pct}%` }} /></div>
      <div className="blv-filters">
        {FILTERS.map(([id, label]) => (
          <button key={id} className={`sx-chip${filter === id ? ' on' : ''}`} data-stream-action="click" onClick={() => setFilter(id)}>{label} <b>{counts[id]}</b></button>
        ))}
        <input className="sc-input" value={q} data-stream-action="fill" placeholder="Поиск по задачам" onChange={(e) => setQ(e.target.value)} />
        <button className="sc-btn pri" data-stream-action="click" onClick={() => setAdding((v) => !v)}>{adding ? 'Скрыть' : 'Новая задача'}</button>
      </div>
      <p className="muted blv-hint">СТРИМ ведёт этот список сам: напишите в чате «добавь задачу…», «отметь B12 готовой», «что осталось по Unreal?». Изменения видны здесь сразу.</p>
      {note && (
        <div className={`blv-note${/только для чтения|Нет |Нельзя|ошибк/i.test(note) ? ' bad' : ''}`}>
          {note}
          {/только для чтения/.test(note) && <button className="sc-btn tiny" onClick={async () => { try { await enableWrite(projectRoot); setNote('Запись в папку разрешена. Повторите действие.'); } catch (e) { setNote(String(e)); } }}>Разрешить запись</button>}
        </div>
      )}
      {db.resume && (db.resume.file || db.resume.note) && (
        <div className="blv-resume"><b>Продолжить с:</b> {db.resume.file}{db.resume.line ? `:${db.resume.line}` : ''} {db.resume.note && <span>· {db.resume.note}</span>}</div>
      )}
      {adding && (
        <div className="blv-form">
          <input className="sc-input" data-stream-action="fill" value={form.title} placeholder="Название" onChange={(e) => setForm({ ...form, title: e.target.value })} />
          <select className="sc-input" data-stream-action="select" value={form.pri} onChange={(e) => setForm({ ...form, pri: e.target.value })}>{PRI.map((p) => <option key={p} value={p}>{p} · {PRI_NAMES[p]}</option>)}</select>
          <input className="sc-input" data-stream-action="fill" value={form.zone} placeholder="Зона" onChange={(e) => setForm({ ...form, zone: e.target.value })} />
          <input className="sc-input" value={form.deps} placeholder="После (B02, B05)" onChange={(e) => setForm({ ...form, deps: e.target.value })} />
          <input className="sc-input blv-wide" data-stream-action="fill" value={form.note} placeholder="Заметка" onChange={(e) => setForm({ ...form, note: e.target.value })} />
          <button className="sc-btn accent" onClick={submitAdd}>Добавить</button>
        </div>
      )}
      {PRI.map((p) => {
        const items = (visible || []).filter((t) => t.pri === p);
        if (!items.length) return null;
        return (
          <details key={p} className={`blv-group pri-${p.toLowerCase()}`} open>
            <summary className="blv-ghead"><span>{p} · {PRI_NAMES[p]}</span><b>{items.length}</b></summary>
            <ul className="blv-list">
              {items.map((t) => (
                <li key={t.id} className={`blv-row st-${t.status}`}>
                  {edit && edit.id === t.id ? (
                    <div className="blv-edit">
                      <input className="sc-input blv-wide" value={edit.title} onChange={(e) => setEdit({ ...edit, title: e.target.value })} />
                      <select className="sc-input" value={edit.pri} onChange={(e) => setEdit({ ...edit, pri: e.target.value })}>{PRI.map((x) => <option key={x} value={x}>{x}</option>)}</select>
                      <input className="sc-input" value={edit.zone} onChange={(e) => setEdit({ ...edit, zone: e.target.value })} />
                      <input className="sc-input" value={edit.deps} placeholder="После" onChange={(e) => setEdit({ ...edit, deps: e.target.value })} />
                      <input className="sc-input blv-wide" value={edit.note} placeholder="Заметка" onChange={(e) => setEdit({ ...edit, note: e.target.value })} />
                      <button className="sc-btn tiny accent" onClick={submitEdit}>Сохранить</button>
                      <button className="sc-btn tiny ghost" onClick={() => setEdit(null)}>Отмена</button>
                    </div>
                  ) : (
                    <>
                      <b className="blv-id">{t.id}</b>
                      <span className="blv-title">{t.origin && onOrigin && <button type="button" onClick={() => onOrigin(t.origin)}>К сообщению</button>} {t.title}{t.note ? <em className="blv-note-text"> — {t.note}</em> : null}
                        {t.evidence && <small className="blv-evidence">Проверено · {t.evidence}</small>}</span>
                      <span className="tag t-zone">{t.zone}</span>
                      <span className={`blv-state${waitingOf(t, m).length ? ' wait' : ''}`}>{stateOf(t, m)}</span>
                      <select className="sc-input blv-st" value={STATUSES.includes(t.status) ? t.status : 'todo'} onChange={(e) => changeStatus(t, e.target.value)}>
                        {STATUSES.map((x) => <option key={x} value={x}>{STATUS_NAMES[x]}</option>)}
                      </select>
                      <button className="sc-btn tiny ghost" title="Править" onClick={() => setEdit({ id: t.id, title: t.title, pri: t.pri, zone: t.zone, note: t.note, deps: (t.deps || []).join(', ') })}>✎</button>
                      <button className="sc-btn tiny danger" title="Удалить" onClick={() => { if (window.confirm(`Удалить ${t.id}?`)) act((d, by) => removeTask(d, t.id, by)); }}>×</button>
                    </>
                  )}
                </li>
              ))}
            </ul>
          </details>
        );
      })}
      {!visible.length && <div className="blv-empty">Нет задач под этот фильтр.</div>}
      {log.length > 0 && (
        <div className="blv-log">
          <h4>Последние правки</h4>
          <ul>
            {log.map((l, i) => (
              <li key={i}><em className={`blv-by ${l.by}`}>{l.by === 'stream' ? 'СТРИМ' : 'вы'}</em> <span className="muted">{l.ts}</span> {l.op}{l.id ? ` ${l.id}` : ''}{l.note ? ` — ${l.note}` : ''}</li>
            ))}
          </ul>
        </div>
      )}
    </div>
  );
}