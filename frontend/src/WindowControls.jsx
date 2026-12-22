import { useEffect, useState } from 'react';
import { getCurrentWindow } from '@tauri-apps/api/window';

export default function WindowControls() {
  const [maximized, setMaximized] = useState(false);
  const [error, setError] = useState('');
  useEffect(() => {
    const current = getCurrentWindow();
    let alive = true;
    const sync = () => current.isMaximized().then(value => {
      if (alive) setMaximized(value);
    }).catch(() => {});
    sync();
    const subscription = current.onResized(sync);
    return () => {
      alive = false;
      subscription.then(unlisten => unlisten()).catch(() => {});
    };
  }, []);
  const resizeLabel = maximized ? 'Восстановить размер' : 'Развернуть';
  async function perform(action) {
    try {
      setError('');
      const current = getCurrentWindow();
      if (action === 'minimize') await current.minimize();
      if (action === 'resize') {
        await current.toggleMaximize();
        setMaximized(await current.isMaximized());
      }
      if (action === 'close') await current.close();
    } catch {
      setError('Не удалось изменить состояние окна.');
    }
  }
  return <div className="ds-window-controls" role="group" aria-label="Управление окном">
    <button type="button" aria-label="Свернуть" title="Свернуть" onClick={() => perform('minimize')}>
      <svg viewBox="0 0 16 16" aria-hidden="true"><path d="M3 8.5h10" /></svg>
    </button>
    <button type="button" aria-label={resizeLabel} title={resizeLabel} onClick={() => perform('resize')}>
      <svg viewBox="0 0 16 16" aria-hidden="true">{maximized
        ? <path d="M5.5 4.5v-2h8v8h-2m-9-6h9v9h-9z" />
        : <rect x="3.5" y="3.5" width="9" height="9" />}</svg>
    </button>
    <button type="button" aria-label="Закрыть окно" title="Закрыть окно" onClick={() => perform('close')}>
      <svg viewBox="0 0 16 16" aria-hidden="true"><path d="m3.5 3.5 9 9m0-9-9 9" /></svg>
    </button>
    {error && <span role="alert">{error}</span>}
  </div>;
}