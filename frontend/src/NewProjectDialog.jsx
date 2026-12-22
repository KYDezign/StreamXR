import { useEffect, useRef, useState } from 'react';

export default function NewProjectDialog({ onCreate, onClose }) {
  const dialog = useRef(null);
  const [name, setName] = useState('');
  useEffect(() => {
    dialog.current.showModal();
  }, []);
  return <dialog ref={dialog} className="ds-new-project" aria-labelledby="ds-new-project-title" onClose={onClose}>
    <form onSubmit={event => {
      event.preventDefault();
      const trimmed = name.trim();
      if (!trimmed) return;
      onCreate(trimmed);
      dialog.current.close();
    }}>
      <h2 id="ds-new-project-title">Новый проект</h2>
      <label htmlFor="ds-project-name">Название проекта</label>
      <input id="ds-project-name" autoFocus required value={name} onChange={event => setName(event.target.value)} />
      <div className="ds-dialog-actions">
        <button type="button" onClick={() => dialog.current.close()}>Отмена</button>
        <button type="submit" className="send" disabled={!name.trim()}>Создать</button>
      </div>
    </form>
  </dialog>;
}