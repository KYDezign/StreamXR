import { useEffect, useMemo, useState } from 'react';
import { invoke } from '@tauri-apps/api/core';
import { validateWorkspace, keepWorkspaceAccess } from './workspaceDocument.js';
import { workspaceDiff } from './workspaceDiff.js';

const time = new Intl.DateTimeFormat('ru-RU', {day:'2-digit',month:'2-digit',year:'numeric',hour:'2-digit',minute:'2-digit',second:'2-digit'});
const message = e => String(e?.message || e);

export default function WorkspaceHistory({projectRoot, current, busy, readOnly, onRestore}) {
  const [list, setList] = useState(null);
  const [id, setId] = useState('');
  const [preview, setPreview] = useState(null);
  const [retry, setRetry] = useState(0);
  useEffect(() => {
    let live = true;
    setList(null); setId(''); setPreview(null);
    invoke('sx_workspace_history',{projectRoot}).then(items => {
      if (live) { setList({current,items}); setId(items[0]?.id || ''); }
    }).catch(e => { if (live) setList({current,error:message(e)}); });
    return () => { live = false; };
  }, [projectRoot,current,retry]);
  const selected = !!id && list?.current === current && list.items?.some(v => v.id === id);
  useEffect(() => {
    if (!selected) return;
    let live = true;
    invoke('sx_workspace_version',{projectRoot,id}).then(validateWorkspace)
      .then(doc => { if (live) setPreview({id,current,doc}); })
      .catch(e => { if (live) setPreview({id,current,error:message(e)}); });
    return () => { live = false; };
  }, [projectRoot,id,current,selected,retry]);
  const active = selected && preview?.id === id && preview.current === current ? preview : null;
  const target = useMemo(() => active?.doc && keepWorkspaceAccess(current,active.doc),[current,active]);
  const diff = useMemo(() => target ? workspaceDiff(current,target) : [],[current,target]);
  const error = list?.error || active?.error;
  return <section className="wb-history" aria-label="История рабочего пространства">
    <h3>История версий</h3>
    <small>На этом компьютере хранится до 20 предыдущих состояний. Экспорт JSON содержит текущую версию.</small>
    {error ? <p role="alert">{error} <button onClick={() => setRetry(n => n+1)}>Обновить историю</button></p>
      : !list || list.current !== current ? <p role="status">Открываю историю…</p>
      : !list.items.length ? <p>Здесь появится предыдущая версия после первого изменения.</p>
      : <>
        <label className="wb-control">Сохранённая версия
          <select aria-label="Сохранённая версия" data-stream-action="select" value={id} disabled={busy} onChange={e => setId(e.target.value)}>
            {list.items.map(v => <option key={v.id} value={v.id}>{time.format(v.at)} · виджетов {v.widgets} · {v.id.slice(0,7)}</option>)}
          </select>
        </label>
        {!active ? <p role="status">Сравниваю версии…</p> : <>
          <div className="wb-diff wb-table-scroll">
            <table><thead><tr><th>Изменение</th><th>Сейчас</th><th>После восстановления</th></tr></thead>
              <tbody>{diff.map((row,i) => <tr key={i}><th scope="row">{row.label}</th><td>{row.before}</td><td>{row.after}</td></tr>)}</tbody>
            </table>
          </div>
          {current.access && <p className="wb-empty">При восстановлении сохраняются действующие права.</p>}
          <button data-stream-action="click" disabled={busy || readOnly || !diff.length} onClick={() => onRestore(target)}>Восстановить версию</button>
        </>}
      </>}
  </section>;
}
