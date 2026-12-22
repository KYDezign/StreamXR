import { useState } from 'react';
import { principalPattern } from './workspaceDocument.js';

export const roleNames = {owner:'Владелец',editor:'Редактор',viewer:'Просмотр'};

export default function WorkspaceAccess({actor,role,policy,busy,onSave}) {
  const [participant,setParticipant] = useState('');
  const [message,setMessage] = useState('');
  const editors = policy?.editors || [];
  async function add(event) {
    event.preventDefault();
    const id = participant.trim();
    if (!principalPattern.test(id)) { setMessage('Вставьте код из раздела «Доступ» на компьютере участника.'); return; }
    if (id === policy.owner || editors.includes(id)) { setMessage('У этой учётной записи уже есть права.'); return; }
    if (await onSave([...editors,id])) { setParticipant(''); setMessage('Редактор добавлен.'); }
  }
  async function copy() {
    try { await navigator.clipboard.writeText(actor); setMessage('Код скопирован.'); }
    catch { setMessage('Выделите и скопируйте код в поле.'); }
  }
  return <section className="wb-history wb-access" aria-label="Доступ к конструктору">
    <h3>Доступ к конструктору</h3>
    <p>{policy ? 'Ваша роль · ' + roleNames[role] : 'Личное рабочее пространство'}</p>
    <label className="wb-control">Ваш код участника
      <input aria-label="Ваш код участника" readOnly value={actor || ''} onFocus={e => e.target.select()} />
    </label>
    <button type="button" onClick={copy} disabled={!actor}>Скопировать код</button>
    {!policy ? <>
      <p>Включите права перед передачей проекта. Вы сможете назначать редакторов. Остальным будет доступен просмотр.</p>
      <button type="button" disabled={!actor || busy} onClick={() => onSave([])}>Включить права</button>
    </> : <>
      <p>Редакторы меняют виджеты и данные. При просмотре можно выбирать категории на графиках. Экспорт JSON передаёт содержимое и права на момент сохранения. Изменения здесь действуют в этой копии проекта.</p>
      {role === 'owner' && <>
        <form className="wb-actions" onSubmit={add}>
          <label className="wb-control">Код участника
            <input aria-label="Код участника" autoComplete="off" spellCheck={false} required value={participant} onChange={e => {setMessage('');setParticipant(e.target.value);}} />
          </label>
          <button type="submit" disabled={busy || editors.length >= 64}>Добавить редактора</button>
        </form>
        {editors.length > 0 && <ul>{editors.map(id => <li key={id}>
          <code>{id}</code>
          <button type="button" disabled={busy} onClick={async () => {
            if (await onSave(editors.filter(editor => editor !== id))) setMessage('Права редактора отозваны.');
          }}>Убрать редактора</button>
        </li>)}</ul>}
      </>}
    </>}
    {message && <p role="status">{message}</p>}
  </section>;
}
