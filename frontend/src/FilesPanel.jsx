import { useEffect, useState } from 'react';
import { invoke } from '@tauri-apps/api/core';

// Доступ облачной модели к папкам: пользователь сам добавляет папки и выбирает режим.
export default function FilesPanel() {
  const [roots, setRoots] = useState([]);
  const [path, setPath] = useState('');
  const [write, setWrite] = useState(false);
  const [note, setNote] = useState('');
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    invoke('fs_roots_get').then(setRoots).catch(() => {});
  }, []);

  async function run(cmd, args, okText) {
    setBusy(true);
    setNote('');
    try {
      setRoots(await invoke(cmd, args));
      if (okText) setNote(okText);
    } catch (e) {
      setNote(String(e));
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="conn">
      <div className="conn-head">
        <span className={`dot ${roots.length ? 'ok' : ''}`}>Доступ к файлам</span>
        <em>{roots.length ? `папок: ${roots.length}` : 'папки не выданы'}</em>
      </div>
      <p className="hint">
        Облачная модель видит только список инструментов. Файлы читаются и меняются шагами плана, которые вы
        одобряете в карточке задачи. Содержимое прочитанных файлов уходит модели только по кнопке
        «Отправить результат модели». Файлы с секретами (.env, ключи, сертификаты) недоступны. Перед правкой
        делается копия, удаление переносит файл в корзину приложения.
      </p>
      {roots.map((r) => (
        <div key={r.path} className="conn-row">
          <input value={r.path} readOnly />
          <label className="toggle">
            <input
              type="checkbox"
              checked={r.write}
              disabled={busy}
              onChange={(e) => run('fs_root_set_write', { path: r.path, write: e.target.checked })}
            />
            запись
          </label>
          <button className="ghost" disabled={busy} onClick={() => run('fs_root_remove', { path: r.path }, 'Доступ к папке закрыт.')}>
            Убрать
          </button>
        </div>
      ))}
      <div className="conn-row">
        <input value={path} placeholder="Полный путь к папке, например D:\XR\StreamXR" onChange={(e) => setPath(e.target.value)} />
        <label className="toggle">
          <input type="checkbox" checked={write} onChange={(e) => setWrite(e.target.checked)} />
          запись
        </label>
        <button
          disabled={busy || !path.trim()}
          onClick={async () => {
            await run('fs_root_add', { path, write }, 'Папка добавлена.');
            setPath('');
          }}
        >
          Выдать доступ
        </button>
      </div>
      {note && <div className="note">{note}</div>}
    </div>
  );
}
