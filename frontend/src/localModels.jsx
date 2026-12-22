import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { invoke } from '@tauri-apps/api/core';

const IN_TAURI = typeof window !== 'undefined' && '__TAURI_INTERNALS__' in window;

const CATALOG = [
  { name: 'qwen3.5:9b', tag: 'чат', note: 'Основная модель агента' },
  { name: 'qwen2.5:7b', tag: 'чат', note: 'Быстрая, уверенный русский' },
  { name: 'llama3.1:8b', tag: 'чат', note: 'Общее назначение' },
  { name: 'mistral:7b', tag: 'чат', note: 'Лёгкая для средних GPU' },
  { name: 'gemma2:9b', tag: 'чат', note: 'Аккуратные короткие ответы' },
  { name: 'deepseek-r1:8b', tag: 'рассуждение', note: 'Пошаговый разбор задач' },
  { name: 'phi4:14b', tag: 'код', note: 'Сильная в коде и математике' },
  { name: 'bge-m3:latest', tag: 'эмбеддинг', note: 'Поиск по опыту СТРИМ' },
  { name: 'nomic-embed-text:latest', tag: 'эмбеддинг', note: 'Лёгкие эмбеддинги' },
  { name: 'mxbai-embed-large:latest', tag: 'эмбеддинг', note: 'Точные эмбеддинги' },
];

function fmtBytes(n) {
  const v = Number(n || 0);
  if (v <= 0) return '—';
  const u = ['Б', 'КБ', 'МБ', 'ГБ', 'ТБ'];
  let i = 0;
  let x = v;
  while (x >= 1024 && i < u.length - 1) { x /= 1024; i += 1; }
  return (x >= 10 || i === 0 ? Math.round(x) : x.toFixed(1)) + ' ' + u[i];
}

function fmtDate(s) {
  if (!s) return '—';
  const d = new Date(s);
  if (Number.isNaN(d.getTime())) return '—';
  return d.toLocaleDateString('ru-RU', { day: '2-digit', month: 'short', year: 'numeric' });
}

function fmtSpeed(bps) {
  if (!bps || bps <= 0) return '';
  return fmtBytes(bps) + '/с';
}

function fmtEta(sec) {
  if (!sec || sec <= 0 || !Number.isFinite(sec)) return '';
  const s = Math.round(sec);
  if (s < 60) return s + ' с';
  const m = Math.floor(s / 60);
  if (m < 60) return m + ' мин ' + (s % 60) + ' с';
  return Math.floor(m / 60) + ' ч ' + (m % 60) + ' мин';
}

function isEmbed(m) {
  const fam = String(m?.details?.family || '').toLowerCase();
  const n = String(m?.name || '').toLowerCase();
  return fam.includes('bert') || n.includes('embed') || n.includes('bge');
}

export default function LocalModelsPanel({ onUse, active }) {
  const [st, setSt] = useState({ loading: true, ok: false, version: '', base: '', error: '', models: [], running: [] });
  const [q, setQ] = useState('');
  const [filter, setFilter] = useState('all');
  const [sort, setSort] = useState('name');
  const [pulls, setPulls] = useState([]);
  const [name, setName] = useState('');
  const [showCatalog, setShowCatalog] = useState(true);
  const [info, setInfo] = useState(null);
  const [confirm, setConfirm] = useState('');
  const [toast, setToast] = useState(null);
  const [busy, setBusy] = useState({});
  const samples = useRef({});
  const doneRef = useRef({});
  const timer = useRef(0);

  const say = useCallback((msg, kind) => {
    setToast({ msg, kind: kind || 'ok', id: Date.now() });
    if (timer.current) clearTimeout(timer.current);
    timer.current = setTimeout(() => setToast(null), 4200);
  }, []);

  const load = useCallback(async () => {
    if (!IN_TAURI) {
      setSt({ loading: false, ok: false, version: '', base: '', error: 'Панель работает в установленном приложении StreamXR.', models: [], running: [] });
      return;
    }
    setSt((s) => ({ ...s, loading: true }));
    try {
      const r = await invoke('sx_ollama_list');
      setSt({ loading: false, ok: true, version: r.version || '', base: r.base || '', error: '', models: r.models || [], running: r.running || [] });
    } catch (e) {
      setSt({ loading: false, ok: false, version: '', base: '', error: String(e), models: [], running: [] });
    }
  }, []);

  useEffect(() => { load(); }, [load]);
  useEffect(() => () => { if (timer.current) clearTimeout(timer.current); }, []);

  useEffect(() => {
    if (!IN_TAURI) return undefined;
    let alive = true;
    const tick = async () => {
      try {
        const list = await invoke('sx_ollama_pull_status');
        if (!alive) return;
        const now = Date.now();
        const next = (list || []).map((p) => {
          const prev = samples.current[p.model];
          let speed = prev ? prev.speed : 0;
          if (prev && now - prev.t > 400 && p.completed >= prev.c) {
            const d = (p.completed - prev.c) / ((now - prev.t) / 1000);
            if (d > 0) speed = d;
          }
          samples.current[p.model] = { t: now, c: p.completed, speed };
          const eta = speed > 0 && p.total > p.completed ? (p.total - p.completed) / speed : 0;
          return { ...p, speed, eta };
        });
        setPulls(next);
        for (const p of next) {
          if (p.done && !doneRef.current[p.model]) {
            doneRef.current[p.model] = true;
            if (p.cancelled) say('Загрузка отменена: ' + p.model, 'warn');
            else if (p.error) say('Ошибка загрузки: ' + p.error, 'bad');
            else {
              say('Модель загружена: ' + p.model, 'ok');
              load();
              window.dispatchEvent(new Event('sx-models-changed'));
            }
          }
          if (!p.done) doneRef.current[p.model] = false;
        }
      } catch (e) { void e; }
    };
    tick();
    const id = setInterval(tick, 800);
    return () => { alive = false; clearInterval(id); };
  }, [load, say]);

  const startPull = async (m) => {
    const v = String(m || '').trim();
    if (!v) { say('Введите имя модели, например qwen3.5:9b', 'warn'); return; }
    if (!IN_TAURI) { say('Доступно в установленном приложении', 'warn'); return; }
    try {
      doneRef.current[v] = false;
      await invoke('sx_ollama_pull', { model: v });
      say('Загрузка началась: ' + v, 'ok');
      setName('');
    } catch (e) { say(String(e), 'bad'); }
  };

  const cancelPull = async (m) => {
    try { await invoke('sx_ollama_pull_cancel', { model: m }); say('Отменяю: ' + m, 'warn'); }
    catch (e) { say(String(e), 'bad'); }
  };

  const mark = (m, on) => setBusy((b) => ({ ...b, [m]: on }));

  const removeModel = async (m) => {
    mark(m, true);
    try {
      await invoke('sx_ollama_delete', { model: m });
      say('Удалена: ' + m, 'ok');
      setConfirm('');
      await load();
      window.dispatchEvent(new Event('sx-models-changed'));
    } catch (e) { say(String(e), 'bad'); }
    finally { mark(m, false); }
  };

  const memory = async (m, on) => {
    mark(m, true);
    try {
      const ms = await invoke('sx_ollama_load', { model: m, keep: on });
      say((on ? 'Загружена в память: ' : 'Выгружена из памяти: ') + m + ' · ' + ms, 'ok');
      await load();
    } catch (e) { say(String(e), 'bad'); }
    finally { mark(m, false); }
  };

  const probe = async (m) => {
    mark(m, true);
    try {
      const r = await invoke('sx_ollama_probe', { model: m });
      say('Ответ за ' + r.ms + ' мс · токенов ' + r.tokens + ': ' + (r.text || 'пусто'), r.text ? 'ok' : 'warn');
    } catch (e) { say(String(e), 'bad'); }
    finally { mark(m, false); }
  };

  const openInfo = async (m) => {
    mark(m, true);
    try {
      const r = await invoke('sx_ollama_show', { model: m });
      setInfo({ model: m, data: r });
    } catch (e) { say(String(e), 'bad'); }
    finally { mark(m, false); }
  };

  const copy = async (m) => {
    try { await navigator.clipboard.writeText(m); say('Скопировано: ' + m, 'ok'); }
    catch (e) { void e; say('Не удалось скопировать', 'warn'); }
  };

  const use = (m) => {
    if (typeof onUse === 'function') { onUse(m); say('Активная модель: ' + m, 'ok'); }
    else { copy(m); say('Имя скопировано — выберите модель вверху', 'warn'); }
  };

  const running = st.running || [];
  const totalSize = (st.models || []).reduce((a, m) => a + Number(m.size || 0), 0);

  const list = useMemo(() => {
    let arr = [...(st.models || [])];
    const needle = q.trim().toLowerCase();
    if (needle) arr = (arr || []).filter((m) => String(m.name || '').toLowerCase().includes(needle));
    if (filter === 'ram') arr = (arr || []).filter((m) => running.includes(m.name));
    if (filter === 'chat') arr = (arr || []).filter((m) => !isEmbed(m));
    if (filter === 'embed') arr = (arr || []).filter((m) => isEmbed(m));
    if (sort === 'size') arr.sort((a, b) => Number(b.size || 0) - Number(a.size || 0));
    else if (sort === 'date') arr.sort((a, b) => String(b.modified_at || '').localeCompare(String(a.modified_at || '')));
    else arr.sort((a, b) => String(a.name || '').localeCompare(String(b.name || '')));
    return arr;
  }, [st.models, q, filter, sort, running]);

  const activePulls = (pulls || []).filter((p) => !p.done);
  const failedPulls = (pulls || []).filter((p) => p.done && (p.error || p.cancelled));

  return (
    <div className="sx-wrap sx-scroll">
      <div className="sx-head">
        <div className="sx-title">
          <span className={'sx-orb' + (st.ok ? ' on' : '')} />
          <div>
            <h2>Локальные модели</h2>
            <p>{st.ok ? 'Ollama ' + (st.version || '') + ' · ' + (st.base || '127.0.0.1:11434') : 'Сервер Ollama не отвечает'}</p>
          </div>
        </div>
        <div className="sx-head-actions">
          <button className="sx-btn ghost" onClick={load} disabled={st.loading}>{st.loading ? 'Обновляю…' : 'Обновить'}</button>
          <button className="sx-btn" onClick={() => setShowCatalog((v) => !v)}>{showCatalog ? 'Скрыть каталог' : 'Каталог моделей'}</button>
        </div>
      </div>

      <div className="sx-stats">
        <div className="sx-stat"><b>{st.models.length}</b><span>моделей на диске</span></div>
        <div className="sx-stat vio"><b>{running.length}</b><span>в памяти сейчас</span></div>
        <div className="sx-stat amb"><b>{activePulls.length}</b><span>загрузок идёт</span></div>
        <div className="sx-stat"><b>{fmtBytes(totalSize)}</b><span>занято на диске</span></div>
      </div>

      {!st.ok && !st.loading && (
        <div className="sx-alert">
          <b>Ollama недоступна.</b>
          <span>{st.error}</span>
          <div className="sx-steps">
            <code>ollama serve</code>
            <code>ollama pull qwen3.5:9b</code>
          </div>
          <button className="sx-btn" onClick={load}>Проверить снова</button>
        </div>
      )}

      <div className="sx-pullbox">
        <input
          className="sx-input"
          value={name}
          placeholder="Имя модели для загрузки, например qwen2.5:7b"
          onChange={(e) => setName(e.target.value)}
          onKeyDown={(e) => { if (e.key === 'Enter') startPull(name); }}
        />
        <button className="sx-btn accent" onClick={() => startPull(name)} disabled={!st.ok}>Загрузить</button>
      </div>

      {showCatalog && (
        <div className="sx-catalog">
          {CATALOG.map((c) => {
            const have = st.models.some((m) => m.name === c.name);
            return (
              <button key={c.name} className={'sx-chip' + (have ? ' have' : '')} onClick={() => (have ? use(c.name) : startPull(c.name))} disabled={!st.ok}>
                <span className="sx-chip-name">{c.name}</span>
                <span className="sx-chip-tag">{have ? 'установлена' : c.tag}</span>
                <span className="sx-chip-note">{c.note}</span>
              </button>
            );
          })}
        </div>
      )}

      {activePulls.map((p) => (
        <div key={p.model} className="sx-progress">
          <div className="sx-progress-top">
            <b>{p.model}</b>
            <span className="sx-progress-status">{p.status}</span>
            <button className="sx-btn tiny ghost" onClick={() => cancelPull(p.model)}>Отменить</button>
          </div>
          <div className="sx-bar"><i style={{ width: Math.max(2, p.percent || 0) + '%' }} /></div>
          <div className="sx-progress-meta">
            <span>{(p.percent || 0).toFixed(1)}%</span>
            <span>{fmtBytes(p.completed)} / {fmtBytes(p.total)}</span>
            <span>{fmtSpeed(p.speed)}</span>
            <span>{p.eta ? 'осталось ' + fmtEta(p.eta) : ''}</span>
          </div>
        </div>
      ))}

      {failedPulls.map((p) => (
        <div key={p.model} className={'sx-fail' + (p.cancelled ? ' warn' : '')}>
          <b>{p.model}</b>
          <span>{p.cancelled ? 'загрузка отменена' : p.error}</span>
          {!p.cancelled && <button className="sx-btn tiny" onClick={() => startPull(p.model)}>Повторить</button>}
        </div>
      ))}

      <div className="sx-toolbar">
        <input className="sx-input search" value={q} data-stream-action="fill" placeholder="Поиск по имени" onChange={(e) => setQ(e.target.value)} />
        <select className="sx-select" value={filter} onChange={(e) => setFilter(e.target.value)}>
          <option value="all">Все модели</option>
          <option value="ram">В памяти</option>
          <option value="chat">Чат</option>
          <option value="embed">Эмбеддинги</option>
        </select>
        <select className="sx-select" value={sort} onChange={(e) => setSort(e.target.value)}>
          <option value="name">По имени</option>
          <option value="size">По размеру</option>
          <option value="date">По дате</option>
        </select>
        <span className="sx-count">{list.length} из {st.models.length}</span>
      </div>

      {st.ok && list.length === 0 && (
        <div className="sx-empty">
          <b>{st.models.length ? 'Ничего не найдено' : 'Моделей пока нет'}</b>
          <span>{st.models.length ? 'Измените поиск или фильтр.' : 'Загрузите первую модель из каталога выше — например qwen3.5:9b.'}</span>
        </div>
      )}

      <div className="sx-list">
        {list.map((m) => {
          const inRam = running.includes(m.name);
          const emb = isEmbed(m);
          const isActive = active === m.name;
          const d = m.details || {};
          return (
            <div key={m.name} className={'sx-card' + (isActive ? ' active' : '')}>
              <div className="sx-card-main">
                <div className="sx-card-name">
                  <span className={'sx-dot' + (inRam ? ' ram' : '')} />
                  <b title={m.name}>{m.name}</b>
                  {isActive && <em className="sx-badge act">активная</em>}
                  {inRam && <em className="sx-badge ram">в памяти</em>}
                  {emb && <em className="sx-badge emb">эмбеддинг</em>}
                </div>
                <div className="sx-card-meta">
                  <span>{fmtBytes(m.size)}</span>
                  {d.family && <span>{d.family}</span>}
                  {d.parameter_size && <span>{d.parameter_size}</span>}
                  {d.quantization_level && <span>{d.quantization_level}</span>}
                  <span>{fmtDate(m.modified_at)}</span>
                </div>
              </div>
              <div className="sx-card-actions">
                {!emb && <button className="sx-btn tiny accent" onClick={() => use(m.name)}>Использовать</button>}
                <button className="sx-btn tiny" disabled={busy[m.name]} onClick={() => memory(m.name, !inRam)}>{inRam ? 'Выгрузить' : 'В память'}</button>
                {!emb && <button className="sx-btn tiny" disabled={busy[m.name]} onClick={() => probe(m.name)}>Проверить</button>}
                <button className="sx-btn tiny ghost" disabled={busy[m.name]} data-stream-action="click" onClick={() => openInfo(m.name)}>Инфо</button>
                <button className="sx-btn tiny ghost" onClick={() => copy(m.name)}>Копировать</button>
                {confirm === m.name ? (
                  <span className="sx-confirm">
                    <button className="sx-btn tiny danger" disabled={busy[m.name]} onClick={() => removeModel(m.name)}>Удалить</button>
                    <button className="sx-btn tiny ghost" onClick={() => setConfirm('')}>Отмена</button>
                  </span>
                ) : (
                  <button className="sx-btn tiny danger-ghost" onClick={() => setConfirm(m.name)}>Удалить</button>
                )}
              </div>
            </div>
          );
        })}
      </div>

      {info && (
        <div className="sx-overlay" onClick={() => setInfo(null)}>
          <div className="sx-modal sx-scroll" onClick={(e) => e.stopPropagation()}>
            <div className="sx-modal-head">
              <b>{info.model}</b>
              <button className="sx-btn tiny ghost" data-stream-action="click" onClick={() => setInfo(null)}>Закрыть</button>
            </div>
            <div className="sx-modal-grid">
              <span>Семейство</span><b>{info.data?.details?.family || '—'}</b>
              <span>Параметры</span><b>{info.data?.details?.parameter_size || '—'}</b>
              <span>Квантование</span><b>{info.data?.details?.quantization_level || '—'}</b>
              <span>Формат</span><b>{info.data?.details?.format || '—'}</b>
            </div>
            {info.data?.parameters && (<><h4>Параметры запуска</h4><pre className="sx-pre sx-scroll">{info.data.parameters}</pre></>)}
            {info.data?.template && (<><h4>Шаблон</h4><pre className="sx-pre sx-scroll">{info.data.template}</pre></>)}
            {info.data?.modelfile && (<><h4>Modelfile</h4><pre className="sx-pre sx-scroll">{String(info.data.modelfile).slice(0, 4000)}</pre></>)}
          </div>
        </div>
      )}

      {toast && <div className={'sx-toast ' + toast.kind}>{toast.msg}</div>}
    </div>
  );
}
