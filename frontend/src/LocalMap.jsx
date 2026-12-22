import { useEffect, useState } from 'react';
import { live } from './liveStatus';
import { cachedHardware } from './hardware';
import { ROLES, buildPlan, cachedLibrary, cachedCaps, loadCaps, installedNames, loadPs, gpuNow, envAdvice } from './modelAdvisor';
import './live.css';

const GB = 1024 * 1024 * 1024;
const WORKFLOW = [['request', 'Запрос'], ['model', 'Выбранная модель'], ['core', 'Ядро'],
  ['plan', 'Агенты и навыки'], ['editor', 'Редактор'], ['execute', 'Выполнение'], ['verify', 'Проверка']];
const PHASE_NAMES = { ok: 'Подтверждено', run: 'Выполняется', fail: 'Остановилось', skip: 'Не требуется', pause: 'Приостановлено' };

function Workflow({ state }) {
  return <>
    <h3>Процесс текущего поручения</h3>
    <table className="sx-table">
      <thead><tr><th>Этап</th><th>Состояние</th><th>Фактические данные</th></tr></thead>
      <tbody>{WORKFLOW.map(([id, label]) => {
        const entry = state.workflow?.[id];
        return <tr key={id}><td>{label}</td><td className={entry?.state === 'fail' ? 'sx-bad' : entry?.state === 'ok' ? 'sx-ok' : ''}>
          {PHASE_NAMES[entry?.state] || 'Ожидает'}</td><td>{entry?.detail || '—'}</td></tr>;
      })}</tbody>
    </table>
  </>;
}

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

  if (!hw || !plan) return <div className="sx-setup lm"><Workflow state={lv} /></div>;

  const loaded = (ps || []).map((m) => ({ name: m.name, gb: (m.size_vram || 0) / GB, size: (m.size || 0) / GB, ctx: m.context_length || 0 }));
  const isLoaded = (tag) => loaded.find((l) => l.name === tag || l.name === tag + ':latest' || l.name.replace(/:latest$/, '') === tag);
  const totalGb = gpu ? gpu.totalGb : hw.vramGb;
  const ollamaGb = loaded.reduce((s, l) => s + l.gb, 0);
  const otherGb = gpu ? Math.max(0, gpu.usedGb - ollamaGb) : 0;
  const mods = plan.models;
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
                  <div className="lm-caps">{(c || []).filter((x) => x !== 'completion').map((x) => <span key={x} className="sx-chip">{x}</span>)}</div></td>
                <td>{m.roles.map(roleLabel).join('; ')}</td>
                <td>~{m.need} ГБ</td>
                <td>{m.resident ? <span className="sx-ok">держится в видеопамяти</span> : <span className="sx-warn">по требованию{m.why ? ': ' + m.why : ''}</span>}</td>
              </tr>
            );
          })}
        </tbody>
      </table>
      {plan.notes.map((n, i) => <div key={i} className="sx-note">{n}</div>)}

      <Workflow state={lv} />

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
