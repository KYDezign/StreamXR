import { useEffect, useState } from 'react';
import { invoke } from '@tauri-apps/api/core';

const IN_TAURI = typeof window !== 'undefined' && '__TAURI_INTERNALS__' in window;

export default function ScreenPanel() {
  const [wins, setWins] = useState([]);
  const [busy, setBusy] = useState('');
  const [shot, setShot] = useState(null);
  const [err, setErr] = useState('');

  async function list() {
    setBusy('list'); setErr('');
    try { setWins(await invoke('screen_list')); }
    catch (e) { setErr(String(e)); }
    finally { setBusy(''); }
  }

  async function capture(id) {
    setBusy('cap'); setErr(''); setShot(null);
    try { setShot(await invoke('screen_capture', { id })); }
    catch (e) { setErr(String(e)); }
    finally { setBusy(''); }
  }

  async function selfcheck() {
    setBusy('self'); setErr(''); setShot(null);
    try { setShot(await invoke('screen_selfcheck')); }
    catch (e) { setErr(String(e)); }
    finally { setBusy(''); }
  }

  useEffect(() => { if (IN_TAURI) list(); }, []);

  if (!IN_TAURI) return <p>Коннектор «Экран» доступен только в установленном приложении.</p>;

  return (
    <div>
      <p>
        Выберите дисплей Windows для снимка. Локальный помощник может получить PNG через streamxr.exe --screen-png «путь к новому файлу» [ID дисплея].
      </p>
      <div className="row">
        <button onClick={list} disabled={!!busy}>{busy === 'list' ? 'Обновляю…' : 'Обновить список'}</button>
        <button className="ghost" onClick={selfcheck} disabled={!!busy}>
          {busy === 'self' ? 'Снимаю…' : 'Снять основной дисплей'}
        </button>
      </div>
      {err && <div className="note">{err}</div>}
      {wins.length > 0 && (
        <ul style={{ listStyle: 'none', padding: 0, margin: '8px 0' }}>
          {wins.map((w) => (
            <li key={w.id} style={{ padding: '4px 0', display: 'flex', gap: 8, alignItems: 'center' }}>
              <button className="ghost" onClick={() => capture(w.id)} disabled={!!busy}>Снять</button>
              <span><b>{w.title}</b> — {w.width}×{w.height}</span>
            </li>
          ))}
        </ul>
      )}
      {shot && (
        <div style={{ marginTop: 12 }}>
          <div className="muted">
            {shot.title} · {shot.width}×{shot.height} · PNG {Math.round(shot.bytes / 1024)} КБ
          </div>
          <img src={`data:image/png;base64,${shot.png_base64}`} alt={shot.title} style={{ maxWidth: '100%', border: '1px solid #333', marginTop: 6 }} />
          <div className="note" style={{ marginTop: 6 }}>{shot.note}</div>
        </div>
      )}
    </div>
  );
}