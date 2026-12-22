import { useEffect, useState } from 'react';
import { invoke } from '@tauri-apps/api/core';
import { listen } from '@tauri-apps/api/event';
import { ROLES, getRouting, setRouting, autoOn, setAutoOn, installedModels, byClass, findIn } from './localRouting';

const CONCEPTS_DIR = 'concepts';
const strip = (s) => String(s).replace(/\x1b\[[0-9;?]*[A-Za-z]/g, '').trim();
const dec = (b64) => { const bin = atob(b64); const u = new Uint8Array(bin.length); for (let i = 0; i < bin.length; i += 1) u[i] = bin.charCodeAt(i); return u; };
const PURPOSE = { 'qwen3.5:9b': 'диалог, рассуждения, выбор роли', 'devstral-small-2:24b': 'код и скрипты', 'qwen3-vl:8b': 'скриншоты и картинки', 'bge-m3': 'эмбеддинги: поиск опыта', 'stream-1': 'локальная модель СТРИМ', 'tev1': 'малая быстрая модель' };
const purposeOf = (n) => { const k = Object.keys(PURPOSE).find((p) => n.startsWith(p)); return k ? PURPOSE[k] : ''; };

export function ModelsTab() {
  const [list, setList] = useState([]);
  const [routing, setR] = useState(getRouting());
  const [prog, setProg] = useState({});
  const [custom, setCustom] = useState('');
  const [auto, setA] = useState(autoOn());
  const [note, setNote] = useState('');
  const refresh = () => installedModels().then(setList).catch(() => setNote('Ollama не отвечает: запустите её.'));
  useEffect(() => {
    refresh();
    let un = null;
    listen('ollama_pull', (e) => {
      const p = e.payload || {};
      setProg((s) => {
        const cur = s[p.model] || {};
        if (p.done) return { ...s, [p.model]: { ...cur, done: true, ok: p.ok } };
        const line = strip(p.line || '');
        const pct = line.match(/(\d+)%/);
        const size = line.match(/([\d.]+ ?[KMGT]?B\/[\d.]+ ?[KMGT]?B)/);
        return { ...s, [p.model]: { ...cur, line, pct: pct ? pct[1] : cur.pct, size: size ? size[1] : cur.size } };
      });
      if (p.done) refresh();
    }).then((f) => { un = f; }).catch(() => {});
    return () => { if (un) un(); };
  }, []);
  function pull(m) {
    if (!m) return;
    setProg((s) => ({ ...s, [m]: { line: 'старт…' } }));
    invoke('xr_ollama_pull', { model: m }).then(refresh).catch((e) => { setNote(String(e)); setProg((s) => ({ ...s, [m]: { done: true, ok: false } })); });
  }
  const status = (m) => {
    const p = prog[m];
    if (findIn(list, m)) return <span style={{ color: 'var(--figma-color-positive)' }}>есть</span>;
    if (p && !p.done) return <span style={{ color: 'var(--figma-color-waiting)' }}>{p.pct ? p.pct + '%' : '…'} {p.size || ''}</span>;
    if (p && p.done && !p.ok) return <span style={{ color: 'var(--figma-color-error)' }}>ошибка</span>;
    return <span style={{ color: 'var(--figma-color-error)' }}>нет</span>;
  };
  return (
    <div className="ds-tool-page">
      <label><input type="checkbox" checked={auto} onChange={(e) => { setA(e.target.checked); setAutoOn(e.target.checked); }} /> Автоматически выбирать локальную модель по задаче</label>
      <table style={{ width: '100%', marginTop: 12, borderCollapse: 'collapse' }}>
        <thead><tr style={{ textAlign: 'left', color: 'var(--ds-muted)' }}><th>Роль</th><th>Модель</th><th>Статус</th><th /></tr></thead>
        <tbody>
          {ROLES.map((r) => (
            <tr key={r.role} style={{ borderTop: '1px solid var(--ds-line)' }}>
              <td>{r.label}</td>
              <td><input aria-label={r.label} placeholder={byClass(list, r.role) || "Автовыбор"} value={routing[r.role]} onChange={(e) => { const n = { ...routing, [r.role]: e.target.value }; setR(n); setRouting(n); }} /></td>
              <td>{status(routing[r.role] || byClass(list, r.role))}</td>
              <td>{routing[r.role]?.trim() && !findIn(list, routing[r.role]) && <button onClick={() => pull(routing[r.role])}>Скачать</button>}</td>
            </tr>
          ))}
        </tbody>
      </table>
      <div style={{ marginTop: 14 }}>
        <input aria-label="Название модели" placeholder="любая модель, например qwen3:14b" value={custom} onChange={(e) => setCustom(e.target.value)} />
        <button onClick={() => pull(custom.trim())}>Скачать</button>
      </div>
      {Object.entries(prog).filter(([, p]) => p && !p.done).map(([m, p]) => <div key={m} className="ds-tool-note">{m}: {p.line}</div>)}
      {note && <div className="ds-tool-note">{note}</div>}
      <h4 style={{ marginTop: 18 }}>Установлено ({list.length})</h4>
      {list.map((n) => <div key={n} style={{ padding: '2px 0' }}>{n} <span style={{ color: 'var(--ds-muted)' }}>{purposeOf(n)}</span></div>)}
    </div>
  );
}

export function ViewTab() {
  const [names, setNames] = useState([]);
  const [sel, setSel] = useState('');
  const [html, setHtml] = useState('');
  const [img, setImg] = useState(null);
  const [auto, setAuto] = useState(false);
  const [blend, setBlend] = useState('');
  const [note, setNote] = useState('');
  useEffect(() => { invoke('sx_knowledge_list', { query: 'concepts/' }).then((items) => { const names = (items || []).filter((item) => item.path.endsWith('.html')).map((item) => item.path.slice(9)); setNames(names); if (names.length) setSel(names[0]); }).catch((e) => setNote(String(e))); }, []);
  useEffect(() => {
    if (!sel) return;
    invoke('sx_knowledge_read', { path: CONCEPTS_DIR + '/' + sel, maxLines: 1000 }).then((doc) => setHtml(doc.content)).catch((e) => setNote(String(e)));
  }, [sel]);
  async function showPath(p) { const r = await invoke('xr_view_read', { path: p, projectRoot: document.querySelector('.app')?.dataset.projectFolder }); setImg('data:' + r.mime + ';base64,' + r.b64); }
  async function latest() {
    try {
      const p = await invoke('xr_view_latest', { projectRoot: document.querySelector('.app')?.dataset.projectFolder });
      if (p) { await showPath(p); setNote('Кадр: ' + p); } else setNote('В профиле приложения пока нет кадров.');
    } catch (e) { setNote(String(e)); }
  }
  async function figma() {
    try {
      const out = String(await invoke('figma_call', { tool: 'figma_shot', arguments: {}, projectRoot: document.querySelector('.app')?.dataset.projectFolder }));
      const m = out.match(/[A-Za-z]:[\\/][^\n]*?\.png/i);
      if (!m) throw new Error(out);
      await showPath(m[0]);
      setNote('Figma: ' + m[0]);
    } catch (e) { setNote(String(e)); }
  }
  async function blender() {
    if (!blend.trim()) { setNote('Укажите путь к .blend'); return; }
    try {
      const out = String(await invoke('shell_run', { command: 'python render_preview.py blender "' + blend.trim().replace(/"/g, '') + '"' }));
      setNote(out.slice(0, 600));
    } catch (e) { setNote(String(e)); }
  }
  useEffect(() => { if (!auto) return undefined; const t = setInterval(latest, 5000); return () => clearInterval(t); }, [auto]);
  const base = sel ? 'Концепт concepts/' + sel + '. Прочитай его через core.read, опиши экраны, компоненты, состояния и логику. ' : '';
  const P = {
    figma: base + 'Собери его в Figma через figma_create по навыку figma-spektr. Проверяй каждый экран через figma_shot.',
    blender: base + 'Построй по нему сцену через blender-mcp. Сверяй результат с концептом.',
    unreal: base + 'Собери интерфейс через коннектор Unreal, записи по одной при остановленном PIE.',
    fresh: 'Создай интерактивный HTML-концепт. Сохрани результат в рабочей папке текущего проекта, согласованной пользователем. Тема: ',
  };
  const copy = (k) => navigator.clipboard.writeText(P[k]).then(() => setNote('Скопировано. Вставьте в чат.')).catch(() => setNote(P[k]));
  return (
    <div className="ds-tool-page">
      <div>
        <select aria-label="Концепт" value={sel} onChange={(e) => setSel(e.target.value)}>{names.map((n) => <option key={n}>{n}</option>)}</select>
        <button onClick={() => copy('figma')}>Промпт → Figma</button>
        <button onClick={() => copy('blender')}>→ Blender</button>
        <button onClick={() => copy('unreal')}>→ UE</button>
        <button onClick={() => copy('fresh')}>Новый концепт</button>
      </div>
      {note && <div className="ds-tool-note">{note}</div>}
      {html
        ? <iframe title="concept" sandbox="allow-scripts" srcDoc={html} style={{ width: '100%', height: 460, border: '1px solid var(--ds-line)', borderRadius: 8, background: '#fff', marginTop: 8 }} />
        : <div className="ds-tool-note">Концептов в собственной библиотеке пока нет.</div>}
      <h4 style={{ marginTop: 16 }}>Кадры из редакторов</h4>
      <button onClick={figma}>Снимок Figma</button>
      <button onClick={latest}>Последний кадр из view/</button>
      <label><input type="checkbox" checked={auto} onChange={(e) => setAuto(e.target.checked)} /> обновлять каждые 5 с</label>
      <div style={{ marginTop: 8 }}>
        <input aria-label="Путь к сцене Blender" placeholder="D:\путь\сцена.blend" value={blend} onChange={(e) => setBlend(e.target.value)} />
        <button onClick={blender}>Blender → GLB</button>
      </div>
      {img && <img alt="кадр" src={img} style={{ display: 'block', maxWidth: '100%', marginTop: 8, border: '1px solid var(--ds-line)', borderRadius: 8 }} />}
    </div>
  );
}
