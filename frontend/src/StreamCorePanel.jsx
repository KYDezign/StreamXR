import { useCallback, useEffect, useState } from 'react';
import WebLabPanel from './WebLabPanel';
import KnowledgeLibrary from './KnowledgeLibrary';
import ArsenalPanel from './ArsenalPanel';
import FigmaCourseProgress from './FigmaCourseProgress';
import MaturityOverview from './MaturityOverview';
import { invoke } from '@tauri-apps/api/core';
import { sxInvalidate } from './streamOrchestrator';
import { foldJournal } from './pipeline';

const IN_TAURI = typeof window !== 'undefined' && '__TAURI_INTERNALS__' in window;
export const CORE_TABS = [['overview', 'Обзор'], ['arsenal', 'Арсенал'], ['agents', 'Агенты'], ['models', 'Модели'], ['skills', 'Навыки'], ['tools', 'Инструменты'], ['learn', 'Обучение'], ['knowledge', 'Знания и перенос']];

export default function StreamCorePanel({ scope, onOpenWork, onNavigate }) {
  const [courseAbility, setCourseAbility] = useState('');
  const [tab, setTab] = useState(() => (typeof window !== 'undefined' && window.__sxCoreTab) || 'overview');
  const [info, setInfo] = useState(null);
  const [agents, setAgents] = useState([]);
  const [models, setModels] = useState([]);
  const [skills, setSkills] = useState([]);
  const [tools, setTools] = useState({ groups: [], roots: [] });
  const [learn, setLearn] = useState({ level: 0, ok: 0, fail: 0, total: 0, decisions: [] });
  const [q, setQ] = useState('');
  const [edit, setEdit] = useState(null);
  const [skillEdit, setSkillEdit] = useState(null);
  const [controls, setControls] = useState([]);
  const [controlId, setControlId] = useState('');
  const [evidence, setEvidence] = useState('');
  const [toast, setToast] = useState(null);
  const [busy, setBusy] = useState(false);
  const [runtime, setRuntime] = useState('all');
  const [zone, setZone] = useState('all');
  const [sort, setSort] = useState('order');
  const [view, setView] = useState('grid');
  const [selMode, setSelMode] = useState(false);
  const [sel, setSel] = useState([]);
  const [webPanelOpen, setWebPanelOpen] = useState(false);
  const [webUrl, setWebUrl] = useState('');
  const [webHistory, setWebHistory] = useState(() => { try { return JSON.parse(localStorage.getItem('sx-web-history') || '[]'); } catch { return []; } });
  const [webStatus, setWebStatus] = useState('');
  const [savedViews, setSavedViews] = useState(() => { try { return JSON.parse(localStorage.getItem('sx-agent-views') || '[]'); } catch { return []; } });
  const [fresh, setFresh] = useState({ agents: [], skills: [] });

  const say = useCallback((m, k) => {
    setToast({ m, k: k || 'ok', id: Date.now() });
    setTimeout(() => setToast(null), 3600);
  }, []);

  const loadCore = useCallback(async () => {
    if (!IN_TAURI) return;
    setBusy(true);
    try {
      const [i, a, s] = await Promise.all([
        invoke('sx_core_info').catch(() => null),
        invoke('sx_agents').catch(() => []),
        invoke('sx_skills').catch(() => []),
      ]);
      setInfo(i); setAgents(a || []); setSkills(s || []);
      try {
        const seen = JSON.parse(localStorage.getItem('sx-core-seen') || '{"agents":[],"skills":[]}');
        const aIds = (a || []).map((x) => x.id);
        const sIds = (s || []).map((x) => x.id);
        const na = (seen.agents || []).length ? (aIds || []).filter((id) => !(seen.agents || []).includes(id)) : [];
        const ns = (seen.skills || []).length ? (sIds || []).filter((id) => !(seen.skills || []).includes(id)) : [];
        setFresh({ agents: na, skills: ns });
        if (!na.length && !ns.length) {
          localStorage.setItem('sx-core-seen', JSON.stringify({ agents: aIds, skills: sIds }));
        }
      } catch { /* хранилище недоступно */ }
    } finally { setBusy(false); }
  }, []);

  const loadModels = useCallback(async () => {
    if (!IN_TAURI) return;
    const tags = await invoke('sx_ollama_tags').catch(() => ({ models: [] }));
    const list = await invoke('sx_models', { ollama: (tags && tags.models) || [] }).catch(() => []);
    setModels(list || []);
  }, []);

  const loadTools = useCallback(async () => {
    if (!IN_TAURI) return;
    const files = await invoke('fs_tools').catch(() => []);
    const ids = await invoke('mcp_status').catch(() => []);
    const groups = [{ id: 'files', title: 'Файлы проекта', tools: files || [] }];
    for (const id of ids || []) {
      const t = await invoke('mcp_tools', { id }).catch(() => []);
      groups.push({ id, title: id, tools: t || [] });
    }
    const roots = await invoke('fs_roots_get').catch(() => []);
    setTools({ groups: groups.map((g) => ({ ...g, count: (g.tools || []).length })), roots: roots || [] });
  }, []);

  const loadLearn = useCallback(async () => {
    if (!IN_TAURI) return;
    const [lvl, dec] = await Promise.all([
      invoke('journal_level').catch(() => ({ level: 0, ok: 0, fail: 0, total: 0 })),
      invoke('sx_decisions', { limit: 30 }).catch(() => []),
    ]);
    setLearn({ ...lvl, decisions: dec || [] });
  }, []);

  useEffect(() => { loadCore(); loadModels(); loadLearn(); loadTools(); }, [loadCore, loadModels, loadLearn, loadTools]);
  useEffect(() => {
    window.addEventListener('sx-core-reload', loadCore);
    return () => window.removeEventListener('sx-core-reload', loadCore);
  }, [loadCore]);
  useEffect(() => {
    if (tab === 'models') loadModels();
    if (tab === 'tools') loadTools();
    if (tab === 'learn') loadLearn();
  }, [tab, loadModels, loadTools, loadLearn]);

  // Переходы ядра остаются доступны из карты интерфейса.
  useEffect(() => {
    try { window.__sxCoreTab = tab; } catch { /* окно недоступно */ }
    window.dispatchEvent(new CustomEvent('sx-core-state', { detail: { tab, counts: { agents: agents.length, models: models.length, skills: skills.length, tools: (tools.groups || []).reduce((n, g) => n + (g.count || 0), 0), learn: learn.total || 0 } } }));
  }, [tab, agents.length, models.length, skills.length, tools, learn.total]);
  const markSeen = (kind) => {
    try {
      const seen = JSON.parse(localStorage.getItem('sx-core-seen') || '{"agents":[],"skills":[]}');
      if (kind === 'all' || kind === 'agents') seen.agents = agents.map((x) => x.id);
      if (kind === 'all' || kind === 'skills') seen.skills = skills.map((x) => x.id);
      localStorage.setItem('sx-core-seen', JSON.stringify(seen));
    } catch { /* хранилище недоступно */ }
    setFresh((f) => ({
      agents: (kind === 'all' || kind === 'agents') ? [] : f.agents,
      skills: (kind === 'all' || kind === 'skills') ? [] : f.skills,
    }));
  };

  useEffect(() => { const h = (e) => { if (e.detail && e.detail.tab) setTab(e.detail.tab); }; window.addEventListener('sx-core-tab', h); return () => window.removeEventListener('sx-core-tab', h); }, []);

  const exportAgentMd = (a) => {
    const txt = '# ' + (a.name || a.id) + '\n\nid: ' + a.id + '\nзона: ' + (a.zone || '') + '\nрантайм: ' + (a.prefer || 'any') + '\nконнекторы: ' + ((a.connectors || []).join(', ') || '—') + '\n\n' + (a.mission || '') + '\n\n' + (a.rules || []).map((r) => '- ' + r).join('\n') + '\n\n' + (a.instruction || '');
    downloadMarkdown(a.id, txt);
  };
  const downloadMarkdown = (id, txt) => {
    const blob = new Blob([txt], { type: 'text/markdown;charset=utf-8' });
    const url = URL.createObjectURL(blob);
    const el = document.createElement('a');
    el.href = url; el.download = id + '.md'; el.click();
    setTimeout(() => URL.revokeObjectURL(url), 800);
    say('Экспортирован ' + id + '.md');
  };
  const exportSkillMd = async (skill) => {
    try {
      const body = await invoke('sx_skill_get', { id: skill.id });
      if (!body.trim()) { say('Текст навыка пуст.', 'warn'); return; }
      downloadMarkdown(skill.id, body);
    } catch (e) { say(String(e), 'bad'); }
  };
  const toggleSel = (id) => setSel((s) => (s.includes(id) ? (s || []).filter((x) => x !== id) : [...s, id]));
  const bulkOn = async () => { for (const id of sel) await toggleAgent(id, true); say('Включено: ' + sel.length); setSel([]); };
  const bulkOff = async () => { for (const id of sel) await toggleAgent(id, false); say('Выключено: ' + sel.length); setSel([]); };
  const [pulls, setPulls] = useState({});
  const startPull = async (id) => {
    setPulls((p) => ({ ...p, [id]: true }));
    say('Загрузка модели ' + id + '…');
    const ok = await invoke('sx_ollama_pull', { model: id }).then(() => true).catch((e) => { say('Не удалось запустить: ' + e, 'bad'); return false; });
    if (!ok) { setPulls((p) => { const n = { ...p }; delete n[id]; return n; }); return; }
    let n = 0;
    const iv = setInterval(async () => {
      n += 1;
      const s = await invoke('sx_ollama_tags').catch(() => null);
      const has = s && (s.models || []).some((x) => (x.name || x) === id);
      if (has || n > 40) {
        clearInterval(iv);
        setPulls((p) => { const q = { ...p }; delete q[id]; return q; });
        await loadModels();
        say(has ? 'Модель готова: ' + id : 'Загрузка идёт в фоне: ' + id);
      }
    }, 2000);
  };
  const checkOllama = async () => {
    const s = await invoke('sx_ollama_tags').catch(() => null);
    if (s && s.available) { setModels(await invoke('sx_models', { ollama: s.models || [] }).catch(() => [])); say('Ollama доступна: ' + ((s.models || []).length) + ' моделей'); }
    else say('Ollama не отвечает на 127.0.0.1:11434', 'bad');
  };
  const saveView = () => {
    const name = window.prompt('Название вида'); if (!name) return;
    const next = [...savedViews, { name, runtime, zone, sort, view }];
    setSavedViews(next); localStorage.setItem('sx-agent-views', JSON.stringify(next)); say('Вид «' + name + '» сохранён');
  };
  const applyView = (i) => { const w = savedViews[i]; if (!w) return; setRuntime(w.runtime); setZone(w.zone); setSort(w.sort); setView(w.view); say('Вид «' + w.name + '» применён'); };

  const webOpen = (mode) => {
    const url = webUrl.trim(); if (!url) return;
    const target = /^https?:\/\//.test(url) ? url : 'https://' + url;
    const rec = { url: target, mode, t: Date.now() };
    const next = [rec, ...(webHistory || []).filter((x) => x.url !== target)].slice(0, 20);
    setWebHistory(next); localStorage.setItem('sx-web-history', JSON.stringify(next));
    if (mode === 'external') { window.open(target, '_blank'); setWebStatus('Открыт во внешнем браузере под твоей учёткой'); return; }
    setWebStatus('Загружаю в iframe…');
  };
  const webCheck = async () => {
    const url = webUrl.trim(); if (!url) return;
    const target = /^https?:\/\//.test(url) ? url : 'https://' + url;
    setWebStatus('Проверяю HTTP…');
    try {
      const r = await fetch(target, { method: 'GET', mode: 'no-cors', cache: 'no-store' });
      setWebStatus('OK: ' + target + ' отвечает (opaque CORS)');
    } catch (e) { setWebStatus('Недоступен: ' + String(e)); }
  };
  const webClear = () => { setWebHistory([]); localStorage.removeItem('sx-web-history'); setWebStatus('История очищена'); };

  const saveAgent = async (a) => {
    const payload = a || edit;
    const list = await invoke('sx_agent_save', { agent: payload }).catch((e) => { say(String(e), 'bad'); return null; });
    if (list) { setAgents(list); setEdit(null); sxInvalidate(); say('Агент сохранён в ядре'); }
  };

  const toggleAgent = async (id, on) => {
    const list = await invoke('sx_agent_toggle', { id, enabled: on }).catch((e) => { say(String(e), 'bad'); return null; });
    if (list) { setAgents(list); sxInvalidate(); }
  };

  const removeAgent = async (id) => {
    const list = await invoke('sx_agent_remove', { id }).catch((e) => { say(String(e), 'bad'); return null; });
    if (list) { setAgents(list); sxInvalidate(); say('Агент удалён'); }
  };

  const resetAgents = async () => {
    const list = await invoke('sx_agents_reset').catch((e) => { say(String(e), 'bad'); return null; });
    if (list) { setAgents(list); sxInvalidate(); say('Штатный набор восстановлен'); loadCore(); }
  };

  const importAgent = () => {
    const inp = document.createElement('input');
    inp.type = 'file';
    inp.accept = '.md,.txt';
    inp.onchange = async () => {
      const f = inp.files && inp.files[0];
      if (!f) return;
      const text = await f.text();
      const id = f.name.replace(/\.(md|txt)$/i, '');
      const list = await invoke('sx_agent_import', { id, name: id, text }).catch((e) => { say(String(e), 'bad'); return null; });
      if (list) { setAgents(list); sxInvalidate(); say('Импортирован агент: ' + id); }
    };
    inp.click();
  };

  const openSkill = async (s) => {
    const body = await invoke('sx_skill_get', { id: s.id }).catch(() => '');
    setControlId(''); setEvidence(''); setControls([]);
    if (['journal-candidate', 'shared-candidate'].includes(s.source)) {
      const cases = foldJournal(await invoke('journal_read', { limit: 600 }).catch(() => []));
      const origin = cases.find(c => ['exp-', 'mentor-'].some(prefix => prefix + String(c.id).replace(/[^a-zA-Z0-9_-]/g, '-').slice(0, 100) === s.id));
      const used = new Set((origin?.exec || []).filter(step => step.status === 'ok').map(step => step.connector + '/' + step.tool));
      setControls(cases.filter(c => c.id !== origin?.id && c.outcome === 'ok' && c.note.trim() && c.text !== origin?.text &&
        c.exec.some(step => step.status === 'ok' && (s.source === 'shared-candidate' || used.has(step.connector + '/' + step.tool)))));
    }
    setSkillEdit({ ...s, body });
  };

  const saveSkill = async () => {
    const { body, ...meta } = skillEdit;
    const list = await invoke('sx_skill_save', { skill: meta, body: body || '' }).catch((e) => { say(String(e), 'bad'); return null; });
    if (list) { setSkills(list); setSkillEdit(null); sxInvalidate(); say('Навык сохранён в ядре'); }
  };

  const acceptControl = async () => {
    const control = controls.find(c => c.id === controlId);
    if (!control || !evidence.trim() || !['journal-candidate', 'shared-candidate'].includes(skillEdit?.source)) return;
    const { body, ...meta } = skillEdit;
    const record = body + '\n\nКонтрольное поручение ' + control.id + '\n' + control.text +
      '\nФакт проверки: ' + evidence.trim() + '\nИтог поручения: ' + control.note;
    const saved = await invoke('sx_skill_save', { skill: { ...meta, enabled: true, source: 'experience' }, body: record })
      .catch(e => { say(String(e), 'bad'); return null; });
    if (saved) { setSkills(saved); setSkillEdit(null); sxInvalidate(); say('Проверка сохранена. Навык доступен исполнителю.'); }
  };

  const removeSkill = async (id) => {
    const list = await invoke('sx_skill_remove', { id }).catch((e) => { say(String(e), 'bad'); return null; });
    if (list) { setSkills(list); sxInvalidate(); say('Навык удалён'); }
  };

  const learnFromJournal = async () => {
    const events = await invoke('journal_read', { limit: 600 }).catch(() => []);
    const good = foldJournal(events).filter((c) =>
      c.outcome === 'ok' && c.text.trim() && c.note.trim() && c.exec.some(step => step.status === 'ok')
    );
    let made = 0;
    let skipped = 0;
    const existing = new Set(skills.map((s) => s.id));
    for (const c of good.slice(-12)) {
      const id = 'exp-' + String(c.id).replace(/[^a-zA-Z0-9_-]/g, '-').slice(0, 100);
      if (existing.has(id)) { skipped += 1; continue; }
      const title = c.text.replace(/\s+/g, ' ').trim().slice(0, 60);
      const words = [...new Set(title.toLowerCase().split(/[^a-zа-яё0-9]+/iu)
        .filter((word) => word.length > 4))].slice(0, 4);
      if (!title || !words.length) { skipped += 1; continue; }
      const skill = { id, name: title, triggers: words, enabled: false, source: 'journal-candidate', updated: 0 };
      const body = 'Поручение ' + c.id + '\nЗадача: ' + c.text.slice(0, 1000) + '\n\nУрок из оценки:\n' + c.note.slice(0, 1200);
      const result = await invoke('sx_skill_save', { skill, body }).catch(() => null);
      if (result) { made += 1; existing.add(id); }
      else skipped += 1;
    }
    await loadCore();
    sxInvalidate();
    say(made ? 'Подготовлено к проверке: ' + made + (skipped ? ', пропущено: ' + skipped : '') : 'Нет новых оценённых случаев с описанием урока.', made ? 'ok' : 'warn');
  };

  const setRole = async (m, role) => {
    await invoke('sx_model_save', { model: { ...m, role } }).catch((e) => say(String(e), 'bad'));
    await loadModels();
    say('Роль модели обновлена: ' + m.id + ' → ' + role);
  };

  const zones = Array.from(new Set(agents.map((a) => a.zone))).sort((a, b) => String(a).localeCompare(String(b), 'ru'));
  let filtered = agents.filter((a) => {
    if (q && !(a.id + ' ' + (a.name || '') + ' ' + (a.zone || '')).toLowerCase().includes(q.toLowerCase())) return false;
    if (runtime !== 'all' && (a.prefer || 'any') !== runtime) return false;
    if (zone !== 'all' && a.zone !== zone) return false;
    return true;
  });
  if (sort === 'name') filtered = filtered.slice().sort((a, b) => String(a.name || '').localeCompare(String(b.name || ''), 'ru'));
  else if (sort === 'zone') filtered = filtered.slice().sort((a, b) => String(a.zone || '').localeCompare(String(b.zone || ''), 'ru'));
  else if (sort === 'status') filtered = filtered.slice().sort((a, b) => (b.enabled - a.enabled) || 0);

  return (
    <div className="sc-wrap sc-scroll">
      <div className="sc-head">
        <div className="sc-id">
          <span className="sc-core" />
          <div>
            <h2>Ядро СТРИМ</h2>
            <p>Агенты, навыки и обучение в одном месте.</p>
          </div>
        </div>
        <div className="sc-head-right">
          {info && <span className="sc-path" title={info.path}>{info.agentsOn}/{info.agents} агентов · {skills.length} навыков · {info.decisions} решений</span>}
            {(fresh.agents.length > 0 || fresh.skills.length > 0) && (
              <span className="sc-fresh">
                Новое: агентов {fresh.agents.length}, навыков {fresh.skills.length}
                <button className="sc-btn ghost" onClick={() => markSeen('all')}>Понятно</button>
              </span>
            )}
            {(fresh.agents.length > 0 || fresh.skills.length > 0) && (
              <div className="sc-freshlist">
                {fresh.agents.map((id) => { const a = agents.find((x) => x.id === id); return <span key={'a' + id} className="sc-chip-new" title="агент">{a ? a.name : id}</span>; })}
                {fresh.skills.map((id) => { const s = skills.find((x) => x.id === id); return <span key={'s' + id} className="sc-chip-new skill" title="навык">{s ? s.name : id}</span>; })}
              </div>
            )}
          <button className="sc-btn ghost" onClick={loadCore} disabled={busy}>{busy ? 'Обновляю…' : 'Обновить'}</button>
        </div>
      </div>

      {info?.executable && tab !== 'overview' && (
        <details className="sc-about">
          <summary>О СТРИМе · {info.version}</summary>
          <dl>
            {[
              ['Приложение', info.executable],
              ['Локальная библиотека', info.path],
              ['Агенты', info.agentsPath],
              ['Навыки', info.skillsPath],
              ['Журнал опыта', info.journalPath],
              ['Журнал решений', info.decisionsPath],
            ].map(([label, path]) => (
              <div key={label}><dt>{label}</dt><dd><code>{path}</code></dd></div>
            ))}
          </dl>
        </details>
      )}

      {tab !== 'overview' && <div className="sc-bar"><button className={'sc-btn' + (webPanelOpen ? ' accent' : '')} data-stream-action="click" onClick={() => setWebPanelOpen((value) => !value)}>Веб и концепты</button></div>}
      {tab !== 'overview' && webPanelOpen && <WebLabPanel />}
      <nav className="sc-tabs" aria-label="Разделы ядра">
        {CORE_TABS.map(([id, label]) => (
          <button key={id} type="button" className={'sc-tab' + (tab === id ? ' on' : '')} aria-current={tab === id}
            data-stream-action="click" onClick={() => { setTab(id); if (id === 'agents' || id === 'skills') markSeen(id); }}>
            {label}
          </button>
        ))}
      </nav>

      {tab === 'overview' && <MaturityOverview agents={agents} models={models} skills={skills}
        scope={scope} onNavigate={setTab} onOpenWork={onOpenWork} />}
      {tab === 'arsenal' && <ArsenalPanel initialAbility={courseAbility} agents={agents} skills={skills} groups={tools.groups} />}

      {tab === 'agents' && (
        <>
          <div className="sc-bar">
            <input className="sc-input" value={q} data-stream-action="fill" placeholder="Поиск агента" onChange={(e) => setQ(e.target.value)} />
            <button className="sc-btn ghost" onClick={resetAgents}>Восстановить штатных</button>
            <button className="sc-btn" onClick={importAgent}>Импорт .md</button>
            <button className="sc-btn pri" data-stream-action="click" onClick={() => setEdit({ id: '', name: '', zone: 'свой', mission: '', rules: [], rulesText: '', prefer: 'any', connectors: [], enabled: true, builtin: false, updated: 0 })}>Новый агент</button>
            <div className="sx-chips">{['all','any','cloud','local'].map((r) => <button key={r} className={'sx-chip' + (runtime === r ? ' on' : '')} data-stream-action="click" onClick={() => setRuntime(r)}>{r === 'all' ? 'все' : r}</button>)}</div>
            <select className="sc-input sx-sel" data-stream-action="select" aria-label="Фильтр по зоне" value={zone} onChange={(e) => setZone(e.target.value)}><option value="all">все зоны</option>{zones.map((z) => <option key={z} value={z}>{z}</option>)}</select>
            <select className="sc-input sx-sel" data-stream-action="select" aria-label="Сортировка" value={sort} onChange={(e) => setSort(e.target.value)}><option value="order">по порядку</option><option value="name">по имени</option><option value="zone">по зоне</option><option value="status">по статусу</option></select>
            <button className="sc-btn ghost" onClick={() => setView((v) => (v === 'grid' ? 'list' : 'grid'))} title="Сетка / список">{view === 'grid' ? '▦' : '☰'}</button>
            <button className={'sc-btn' + (selMode ? ' accent' : '')} onClick={() => { setSelMode((v) => !v); setSel([]); }}>{selMode ? 'Готово' : 'Выбрать'}</button>
            <select className="sc-input sx-sel" value="" onChange={(e) => { if (e.target.value === '__save') saveView(); else if (e.target.value !== '') applyView(+e.target.value); e.target.value = ''; }}><option value="">Виды…</option>{savedViews.map((v, i) => <option key={i} value={i}>{v.name}</option>)}<option value="__save">＋ Сохранить вид</option></select>
          </div>
          {selMode && sel.length ? <div className="sx-bulk"><b>{sel.length}</b> выбрано <button className="sc-btn tiny" onClick={bulkOn}>Включить</button><button className="sc-btn tiny" onClick={bulkOff}>Выключить</button><button className="sc-btn tiny ghost" onClick={() => setSel([])}>Снять</button></div> : null}
          <div className={'sc-grid' + (view === 'list' ? ' sx-list' : '')}>
            {filtered.map((a, ai) => (
              <article key={a.id} className={'card' + (a.enabled ? '' : ' off')} style={{'--i': ai}} draggable="true" data-drag={a.id} data-card={a.id}>
                <div className="top">
                  {selMode ? <input type="checkbox" checked={sel.includes(a.id)} onChange={() => toggleSel(a.id)} /> : <span className="grip" title="Перетащить для изменения порядка">⠿</span>}
                  <b>{a.name}</b>
                  <span className="rec-star" title="Актуально для режима">★</span>
                  <label className="sc-switch">
                    <input type="checkbox" checked={a.enabled} onChange={(e) => toggleAgent(a.id, e.target.checked)} />
                    <span />
                  </label>
                </div>
                <div className="tags">
                  <span className="tag t-id">{a.id}</span>
                  <span className="tag t-zone">{a.zone}</span>
                  <span className={'tag t-' + (a.prefer || 'any')}>{a.prefer}</span>
                  {(a.connectors || []).map((c) => <span key={c} className="tag t-conn">{c}</span>)}
                </div>
                <p>{a.mission}</p>
                <ul>{(a.rules || []).slice(0, 4).map((r, i) => <li key={i}>{r}</li>)}</ul>
                <div className="foot">
                  <button className="sc-btn tiny" onClick={() => exportAgentMd(a)}>.md</button>
                  <button className="sc-btn tiny" data-stream-action="click" onClick={() => setEdit({ ...a, rulesText: (a.rules || []).join('\n') })}>Править</button>
                  {!a.builtin && <button className="sc-btn tiny danger" onClick={() => removeAgent(a.id)}>Удалить</button>}
                  <span className="sx-ord">#{ai + 1}</span>
                </div>
              </article>
            ))}
          </div>
        </>
      )}

      {tab === 'models' && (
        <>
        <div className="sc-bar"><span className="sc-hint">Рабочая модель подставляется в чат. Локальная выбирается так же, как облачная.</span><button className="sc-btn ghost" onClick={checkOllama}>Проверить Ollama</button><div className="sx-chips">{['qwen3.5:9b','llama3.1:8b','gemma3:12b','bge-m3:latest'].map((id) => <button key={id} className="sx-chip" onClick={() => startPull(id)} disabled={!!pulls[id]}>{pulls[id] ? '…' : '↓ ' + id}</button>)}</div></div>
        <div className="sc-grid">
          {models.map((m) => (
            <div key={m.provider + m.id} className={'sc-card' + (m.available ? '' : ' off')}>
              <div className="sc-card-top">
                <b>{m.id}</b>
                <em className={'sc-pill ' + (m.local ? 'local' : 'cloud')}>{m.local ? 'локально' : 'облако'}</em>
                {m.role === 'worker' && <em className="sc-pill work">рабочая</em>}
                {m.local && !m.available && <em className="sc-pill pull" title={'ollama pull ' + m.id}>не загружена</em>}
              </div>
              <label className="sx-radio"><input type="radio" name="workmodel" checked={m.role === 'worker'} onChange={() => setRole(m, 'worker')} />рабочая</label>
              <div className="sc-tags"><em>{m.provider}</em><em>ctx {m.ctx}</em></div>
              <p>{m.note}</p>
              <div className="sc-card-actions">
                {['worker', 'router', 'embed', 'judge'].map((r) => (
                  <button key={r} className={'sc-btn tiny' + (m.role === r ? ' accent' : '')} onClick={() => setRole(m, r)}>{r}</button>
                ))}
                {m.local && !m.available && <button className="sc-btn tiny accent" onClick={() => startPull(m.id)} disabled={!!pulls[m.id]}>{pulls[m.id] ? 'Загрузка…' : 'Загрузить'}</button>}
                {m.local && m.available && <span className="tag t-local">загружена</span>}
              </div>
            </div>
          ))}
        </div>
        </>
      )}

      {tab === 'skills' && (
        <>
          <div className="sc-bar">
            <button className="sc-btn accent" onClick={learnFromJournal}>Разобрать опыт</button>
            <button className="sc-btn" data-stream-action="click" onClick={() => setSkillEdit({ id: '', name: '', triggers: [], enabled: true, source: 'manual', updated: 0, body: '' })}>Новый навык</button>
            <span className="sc-hint">Навык подмешивается исполнителю, когда запрос содержит его триггеры.</span>
          </div>
          <div className="sc-grid">
            {skills.map((s) => (
              <div key={s.id} className="sc-card">
                <div className="sc-card-top"><b>{s.name}</b><em className="sc-pill">{['journal-candidate','shared-candidate'].includes(s.source) ? 'Ждёт проверки' : s.source}</em></div>
                <div className="sc-tags">{(s.triggers || []).map((t) => <em key={t}>{t}</em>)}</div>
                <div className="sc-card-actions">
                  <button className="sc-btn tiny" data-stream-action="click" onClick={() => openSkill(s)}>Править</button>
                  <button className="sc-btn tiny" onClick={() => exportSkillMd(s)}>Экспорт .md</button>
                  <button className="sc-btn tiny danger" onClick={() => removeSkill(s.id)}>Удалить</button>
                </div>
              </div>
            ))}
            {!skills.length && <div className="sc-empty">Навыков пока нет. Нажмите «Разобрать опыт», затем проверьте приём в другом поручении.</div>}
          </div>
        </>
      )}

      {tab === 'knowledge' && <>
        <div className="sc-bar">
          <button className="sc-btn" onClick={() => onNavigate('refs')}>Справочники</button>
          <button className="sc-btn" onClick={() => onNavigate('concept')}>Эталон Stream DS</button>
        </div>
        <KnowledgeLibrary onImported={loadCore} />
      </>}
      {tab === 'tools' && (
        <>
          <div className="sc-bar">
            <span className="sc-hint">Доступы выдаёт ядро. Разрешённые папки: {(tools.roots || []).length}</span>
            <button className="sc-btn ghost" onClick={loadTools}>Обновить</button>
          </div>
          <div className="sc-roots">
            {(tools.roots || []).map((r, i) => (
              <span key={i} className="sc-root">{typeof r === 'string' ? r : r.path}{r && r.write ? ' · запись' : ' · чтение'}</span>
            ))}
          </div>
          <div className="sc-grid">
            {(tools.groups || []).map((g) => (
              <div key={g.id} className="sc-card">
                <div className="sc-card-top"><b>{g.title || g.id}</b><em className="sc-pill">{g.count} инструментов</em></div>
                <ul className="sc-tools">{(g.tools || []).slice(0, 18).map((t) => <li key={t.name}>{t.name}</li>)}</ul>
              </div>
            ))}
          </div>
        </>
      )}

      {tab === 'learn' && (
        <>
          <FigmaCourseProgress openAbility={id => { setCourseAbility(id); setTab('arsenal'); }} />
          <div className="sx-learn2">
            <div className="sx-panel">
              <h4>Обратная связь в журнале</h4>
              <div className="sx-stat"><span>Успешных</span><b>{learn.ok}</b></div>
              <div className="sx-stat"><span>Неудачных</span><b>{learn.fail}</b></div>
              <div className="sx-stat"><span>Оценок всего</span><b>{learn.total}</b></div>
            </div>
            <div className="sx-panel">
              <h4>Опыт по ролям</h4>
              {(() => { const z = {}; (learn.decisions || []).forEach((d) => { const k = (d.agents && d.agents[0]) || 'ядро'; z[k] = (z[k] || 0) + 1; }); const ks = Object.keys(z); const mx = Math.max(1, ...ks.map((k) => z[k])); const cols = ['#14b8a6', '#22d3ee', '#3b82f6', '#a3e635', '#f59e0b', '#d946ef']; return ks.length ? <svg viewBox={'0 0 ' + (ks.length * 64 + 20) + ' 150'} width="100%" height="150">{ks.map((k, i) => { const h = Math.round(z[k] / mx * 100); return <g key={k}><rect x={i * 64 + 10} y={120 - h} width={40} height={h} rx={5} fill={cols[i % 6]} opacity="0.85" /><text x={i * 64 + 30} y={112 - h} textAnchor="middle" fontSize="11" fill="#e8eef5">{z[k]}</text><text x={i * 64 + 30} y={138} textAnchor="middle" fontSize="9" fill="#93a1b5">{k.slice(0, 9)}</text></g>; })}</svg> : <p className="muted">Пока нет решений для графика.</p>; })()}
            </div>
          </div>
          <div className="sc-bar">
            <button className="sc-btn accent" onClick={learnFromJournal}>Разобрать опыт из журнала</button>
            <button className="sc-btn ghost" onClick={loadLearn}>Обновить</button>
          </div>
          <div className="sc-decisions">
            {(learn.decisions || []).map((d, i) => (
              <div key={i} className={'sc-dec ' + (d.outcome || '')}>
                <b>{d.intent || '—'}</b>
                <span>{(d.agents || []).join(', ')}</span>
                <em>{d.outcome}</em>
                <small>{d.reason}</small>
              </div>
            ))}
            {!(learn.decisions || []).length && <div className="sc-empty">Решений пока нет. Отправьте задачу в чат — ядро запишет план и итог.</div>}
          </div>
        </>
      )}

      {edit && (
        <div className="sc-overlay" onClick={() => setEdit(null)}>
          <div className="sc-modal sc-scroll" onClick={(e) => e.stopPropagation()}>
            <h3>Агент ядра</h3>
            <label>Идентификатор<input className="sc-input" data-stream-action="fill" value={edit.id} disabled={edit.builtin} onChange={(e) => setEdit({ ...edit, id: e.target.value })} /></label>
            <label>Имя<input className="sc-input" data-stream-action="fill" value={edit.name} onChange={(e) => setEdit({ ...edit, name: e.target.value })} /></label>
            <label>Зона<input className="sc-input" data-stream-action="fill" value={edit.zone} onChange={(e) => setEdit({ ...edit, zone: e.target.value })} /></label>
            <label>Миссия<textarea className="sc-input" rows={2} data-stream-action="fill" value={edit.mission} onChange={(e) => setEdit({ ...edit, mission: e.target.value })} /></label>
            <label>Правила (по одному в строке)<textarea className="sc-input" rows={6} data-stream-action="fill" value={edit.rulesText || ''} onChange={(e) => setEdit({ ...edit, rulesText: e.target.value })} /></label>
            <label>Инструкция роли<textarea className="sc-input" rows={5} data-stream-action="fill" value={edit.instruction || ''} placeholder="Инструкция из собственной библиотеки знаний" onChange={(e) => setEdit({ ...edit, instruction: e.target.value })} /></label>
            <label>Предпочтение модели
              <select className="sc-input" data-stream-action="select" aria-label="Предпочтение модели" value={edit.prefer} onChange={(e) => setEdit({ ...edit, prefer: e.target.value })}>
                <option value="any">любая</option><option value="local">локальная</option><option value="cloud">облачная</option>
              </select>
            </label>
            <div className="sc-modal-actions">
              <button className="sc-btn accent" onClick={() => saveAgent({ ...edit, rules: String(edit.rulesText || '').split('\n').map((s) => s.trim()).filter(Boolean) })}>Сохранить</button>
              <button className="sc-btn ghost" data-stream-action="click" onClick={() => setEdit(null)}>Отмена</button>
            </div>
          </div>
        </div>
      )}

      {skillEdit && (
        <div className="sc-overlay" onClick={() => setSkillEdit(null)}>
          <div className="sc-modal sc-scroll" onClick={(e) => e.stopPropagation()}>
            <h3>Навык ядра</h3>
            {['journal-candidate','shared-candidate'].includes(skillEdit.source) && <fieldset>
              <legend>Проверка на другом поручении</legend>
              {controls.length ? <label>Контрольное поручение с проверенным результатом<select className="sc-input" value={controlId}
                onChange={e => setControlId(e.target.value)}><option value="">Выберите поручение</option>
                {controls.map(c => <option key={c.id} value={c.id}>{c.text.slice(0, 100)}</option>)}</select></label>
                : <p>Выполните контроль на другом объекте и оцените результат в журнале.</p>}
              <label>Что совпало с ожидаемым результатом<input className="sc-input" value={evidence}
                onChange={e => setEvidence(e.target.value)} /></label>
              <button className="sc-btn" disabled={!controlId || !evidence.trim()} onClick={acceptControl}>Подтвердить и включить</button>
            </fieldset>}
            <label>Название<input className="sc-input" data-stream-action="fill" value={skillEdit.name} onChange={(e) => setSkillEdit({ ...skillEdit, name: e.target.value })} /></label>
            <label>Триггеры через запятую<input className="sc-input" value={(skillEdit.triggers || []).join(', ')} onChange={(e) => setSkillEdit({ ...skillEdit, triggers: e.target.value.split(',').map((s) => s.trim()).filter(Boolean) })} /></label>
            <label>Текст навыка<textarea className="sc-input" rows={10} data-stream-action="fill" value={skillEdit.body || ''} onChange={(e) => setSkillEdit({ ...skillEdit, body: e.target.value })} /></label>
            <div className="sc-modal-actions">
              <button className="sc-btn accent" onClick={saveSkill}>Сохранить</button>
              <button className="sc-btn ghost" data-stream-action="click" onClick={() => setSkillEdit(null)}>Отмена</button>
            </div>
          </div>
        </div>
      )}

      {toast && <div className={'sc-toast ' + toast.k}>{toast.m}</div>}
    </div>
  );
}
