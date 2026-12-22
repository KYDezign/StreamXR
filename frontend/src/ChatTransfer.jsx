import { useRef, useEffect, useState } from 'react';

export default function ChatTransfer({ projects, message, onTransfer, onClose }) {
  const dialog = useRef(null);
  const saving = useRef(false);
  const [target, setTarget] = useState(String(projects[0]?.id ?? ''));
  const [name, setName] = useState('');
  const [title, setTitle] = useState(message.content.split('\n')[0].slice(0, 180));
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  useEffect(() => { dialog.current.showModal(); }, []);
  async function submit(event) {
    event.preventDefault();
    if (saving.current) return;
    saving.current = true; setBusy(true); setError('');
    try { await onTransfer({ target, name: name.trim(), title: title.trim() }); onClose(); }
    catch (e) { setError(String(e.message || e)); }
    finally { saving.current = false; setBusy(false); }
  }
  return <dialog ref={dialog} className="ds-new-project" onCancel={e => { if (saving.current) e.preventDefault(); }} onClose={onClose}>
    <form onSubmit={submit}><h2>Передать в проект</h2>
      <label>Проект<select value={target} onChange={e => setTarget(e.target.value)}>
        {projects.map(p => <option key={p.id} value={p.id}>{p.name}</option>)}<option value="">Создать проект…</option></select></label>
      {!target && <label>Название проекта<input required maxLength={100} value={name} onChange={e => setName(e.target.value)} /></label>}
      <label>Поручение<input required maxLength={248} value={title} onChange={e => setTitle(e.target.value)} /></label>
      {error && <p role="alert">{error}</p>}
      <div className="ds-dialog-actions"><button type="button" disabled={busy} onClick={onClose}>Отмена</button>
        <button className="send" disabled={busy || !title.trim() || (!target && !name.trim())}>Передать</button></div>
    </form></dialog>;
}
