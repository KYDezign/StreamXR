import { useEffect, useState } from 'react';
import { live } from './liveStatus';
import { cachedHardware } from './hardware';
import { TASKS, ROLES, buildPlan, cachedLibrary, cachedCaps, loadCaps, installedNames, loadPs, gpuNow, envAdvice } from './modelAdvisor';
import './live.css';

const GB = 1024 * 1024 * 1024;
const roleLabel = (r) => (ROLES.find((x) => x.role === r) || {}).label || r;
const pct = (v, t) => (t > 0 ? Math.min(100, Math.max(0, (v / t) * 100)) : 0);

// Карта: система сейчас, модели под управлением СТРИМ, связь «задача → модель → агенты», настройка Ollama.
export default function LocalMap() {
  const [hw, setHw] = useState(cachedHardware());
  const [lib, setLib] = useState(cachedLibrary());
  const [caps, setCaps] = useState(cachedCaps());
  const [installed, setInstalled] = useState([]);
  const [gpu, setGpu] = useState(null);
  const [ps, setPs] = useState(null);
  const [lv, setLv] = useState(live.get());
  const [copied, setCopied] = useState(false);

  useEffect(() => live.subscribe(setLv), []);
  useEffect(() => {
    const refresh = () => { setHw(cachedHardware()); setLib(cachedLibrary()); setCaps(cachedCaps()); };
    const reload = () => installedNames().then(setInstalled);
    window.addEventListener('sx-advisor', refresh);
    window.addEventListener('sx-models-changed', reload);
    reload();
    return () => { window.removeEventListener('sx-advisor', refresh); window.removeEventListener('sx-models-changed', reload); };
  }, []);
  useEffect(() => {
    let dead = false;
    const tick = async () => { const [g, p] = await Promise.all([gpuNow(), loadPs()]); if (!dead) { setGpu(g); setPs(p); } };
    tick();
    const t = setInterval(tick, 4000);
    return () => { dead = true; clearInterval(t); };
  }, []);
  const plan = hw ? buildPlan(hw, lib, installed, caps) : null;
  const tagKey = plan ? plan.models.map((m) => m.tag).join('|') : '';
  useEffect(() => { if (tagKey) loadCaps(tagKey.split('|')).then(setCaps); }, [tagKey]);

  if (!hw || !plan) return <div className="sx-note">Жду сведений о компьютере: они появятся после сканирования ниже.</div>;

  const loaded = (ps || []).map((m) => ({ name: m.name, gb: (m.size_vram || 0) / GB, size: (m.size || 0) / GB, ctx: m.context_length || 0 }));
  const isLoaded = (tag) => loaded.find((l) => l.name === tag || l.name === tag + ':latest' || l.name.replace(/:latest$/, '') === tag);
  const totalGb = gpu ? gpu.totalGb : hw.vramGb;
  const ollamaGb = loaded.reduce((s, l) => s + l.gb, 0);
  const otherGb = gpu ? Math.max(0, gpu.usedGb - ollamaGb) : 0;
  const route = lv.route;

  // Схема: слева классы задач, в центре модели, справа агенты.
  const mods = plan.models;
  const rowY = (i, n, h) => 40 + i * ((h - 60) / Math.max(n - 1, 1));
  const H = 330;
  const modIdx = (role) => mods.findIndex((m) => m.roles.includes(role));
  const taskModel = (task) => { const tag = plan.assign[task.role]; return mods.findIndex((m) => m.tag === tag); };
  const agentsNow = lv.agents.length ? lv.agents : lv.history.slice(0, 4);
  const lowCtx = loaded.find((l) => l.ctx && l.ctx < 12000);

  const env = envAdvice(plan);
  const envText = env.map(([k, v]) => `setx ${k} ${v}`).join('\n') + '\n# затем полностью закройте Ollama (значок в трее → Quit) и запустите снова';
  const copy = () => { try { navigator.clipboard.writeText(envText); setCopied(true); setTimeout(() => setCopied(false), 1500); } catch (e) { void e; } };

  return (
    <div className="sx-setup lm">
      <h3>Компьютер сейчас</h3>
      <div className="sx-hw">
        <div><b>Видеокарта</b><span>{hw.gpu || 'не определена'}{gpu ? ` · загрузка ${gpu.util}% · ${gpu.temp}°C` : ''}</span></div>
        <div><b>Видеопамять</b><span>{totalGb ? totalGb.toFixed(1) + ' ГБ всего' : 'не определена'}{gpu ? `, свободно ${gpu.freeGb.toFixed(1)} ГБ` : ''}</span></div>
        <div><b>Оперативная память</b><span>{hw.ramGb || '?'} ГБ{hw.freeRamGb ? `, свободно ${hw.freeRamGb} ГБ (на момент скана)` : ''}</span></div>
        <div><b>Бюджет для моделей</b><span>{plan.budget ? plan.budget.toFixed(1) + ' ГБ (минус запас на систему, браузер и Figma)' : 'неизвестен'}</span></div>
      </div>
      {totalGb > 0 && gpu && (
        <>
          <div className="lm-bar" title="Видеопамять: модели Ollama, другие программы, свободно">
            {loaded.map((l) => <i key={l.name} className="lm-seg lm-model" style={{ width: pct(l.gb, totalGb) + '%' }}>{l.name}</i>)}
            {otherGb > 0.2 && <i className="lm-seg lm-other" style={{ width: pct(otherGb, totalGb) + '%' }}>другие программы</i>}
            <i className="lm-seg lm-free" style={{ flex: 1 }}>свободно</i>
          </div>
          <div className="sx-note">{loaded.length ? 'Сейчас в памяти: ' + loaded.map((l) => `${l.name} (${l.gb.toFixed(1)} ГБ${l.size - l.gb > 0.3 ? ', часть в ОЗУ' : ''}${l.ctx ? ', контекст ' + l.ctx : ''})`).join('; ') : 'Модели не загружены: загрузятся при первом запросе.'}</div>
        </>
      )}
      {ps === null && <div className="sx-note sx-bad">Ollama не отвечает на 127.0.0.1:11434 или монитор недоступен. Запустите Ollama.</div>}
      {lowCtx && <div className="sx-note sx-bad">Контекст у «{lowCtx.name}» всего {lowCtx.ctx} токенов: длинные спеки обрежутся, JSON в конце вызова сломается. Исправьте настройками ниже.</div>}

      <h3>Модели под управлением СТРИМ</h3>
      <table className="sx-table">
        <thead><tr><th>Модель</th><th>Берёт задачи</th><th>Память</th><th>Режим</th></tr></thead>
        <tbody>
          {mods.map((m) => {
            const l = isLoaded(m.tag);
            const c = caps[m.tag] || [];
            return (
              <tr key={m.tag}>
                <td><b>{m.tag}</b> {l && <span className="sx-ok">● в памяти</span>}{!m.installed && <span className="sx-bad"> · не установлена</span>}
                  <div className="lm-caps">{c.filter((x) => x !== 'completion').map((x) => <span key={x} className="sx-chip">{x}</span>)}</div></td>
                <td>{m.roles.map(roleLabel).join('; ')}</td>
                <td>~{m.need} ГБ</td>
                <td>{m.resident ? <span className="sx-ok">держится в видеопамяти</span> : <span className="sx-warn">по требованию{m.why ? ': ' + m.why : ''}</span>}</td>
              </tr>
            );
          })}
        </tbody>
      </table>
      {plan.notes.map((n, i) => <div key={i} className="sx-note">{n}</div>)}

      <h3>Как СТРИМ выбирает: задача → модель → агенты</h3>
      <svg className="lm-flow" viewBox={`0 0 760 ${H}`}>
        <text x="20" y="18" className="lm-col">Запрос определяет класс</text>
        <text x="330" y="18" className="lm-col">Модель</text>
        <text x="610" y="18" className="lm-col">Агенты</text>
        {TASKS.map((t, i) => {
          const y = rowY(i, TASKS.length, H);
          const mi = taskModel(t);
          const my = mi >= 0 ? rowY(mi, Math.max(mods.length, 1), H) : y;
          const on = route && route.cls === t.cls;
          return (
            <g key={t.cls}>
              {mi >= 0 && <path className={'lm-edge' + (on ? ' on' + (lv.active ? ' run' : '') : '')} d={`M170,${y} C250,${y} 250,${my} 330,${my}`} />}
              <rect x="20" y={y - 15} width="150" height="30" rx="8" className={'lm-node' + (on ? ' on' : '')} />
              <text x="95" y={y + 4} textAnchor="middle" className="lm-t">{t.label}</text>
            </g>
          );
        })}
        {mods.map((m, i) => {
          const y = rowY(i, Math.max(mods.length, 1), H);
          const l = isLoaded(m.tag);
          const on = route && plan.assign[(TASKS.find((t) => t.cls === route.cls) || {}).role] === m.tag;
          return (
            <g key={m.tag}>
              <path className={'lm-edge' + (on ? ' on' + (lv.active ? ' run' : '') : '')} d={`M510,${y} C560,${y} 560,${H / 2} 610,${H / 2}`} />
              <rect x="330" y={y - 20} width="180" height="40" rx="10" className={'lm-node mod' + (on ? ' on' : '')} />
              <text x="420" y={y - 2} textAnchor="middle" className="lm-t">{m.tag.length > 24 ? m.tag.slice(0, 23) + '…' : m.tag}</text>
              <text x="420" y={y + 12} textAnchor="middle" className="lm-s">{l ? '● в памяти' : m.resident ? 'в плане: держать' : 'по требованию'}</text>
            </g>
          );
        })}
        <rect x="610" y={H / 2 - 40} width="140" height="80" rx="12" className={'lm-node ag' + (lv.active ? ' on' : '')} />
        <text x="680" y={H / 2 - 14} textAnchor="middle" className="lm-t">Агенты</text>
        {agentsNow.slice(0, 3).map((a, i) => <text key={a} x="680" y={H / 2 + 4 + i * 14} textAnchor="middle" className="lm-s">{a.length > 18 ? a.slice(0, 17) + '…' : a}</text>)}
      </svg>
      <div className="sx-note">
        {route ? `Последний запрос: класс «${route.cls}» → ${route.model}${route.auto ? ' (выбор по вашему железу)' : ' (из настроек маршрутизации)'}.` : 'Пока не было запросов: линия подсветится на первом.'}
        {' '}Агентов СТРИМ подбирает по тексту запроса сам; показаны реально подключённые к последней задаче.
      </div>

      <h3>Настройка Ollama против зависаний</h3>
      <table className="sx-table">
        <tbody>{env.map(([k, v, why]) => <tr key={k}><td><b>{k}</b> = {v}</td><td className="sx-note">{why}</td></tr>)}</tbody>
      </table>
      <div className="sx-row">
        <button className="ghost" onClick={copy}>{copied ? 'Скопировано' : 'Скопировать команды для PowerShell'}</button>
        <span className="sx-note">Применяются после перезапуска Ollama. Эти значения расчётные; проверьте колонку CONTEXT в `ollama ps` после первого запроса.</span>
      </div>
    </div>
  );
}
