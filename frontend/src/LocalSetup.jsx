import { useEffect, useState } from 'react';
import { invoke } from '@tauri-apps/api/core';
import { listen } from '@tauri-apps/api/event';
import { detectHardware, cachedHardware } from './hardware';
import { fetchLibrary, cachedLibrary, buildPlan, installedNames, setRoles, getRoles, loadCaps, cachedCaps, MODE_TEXT } from './modelAdvisor';
import { cloudVerifyOn, setCloudVerify, cloudTargets } from './cloudVerify';
import './live.css';

const strip = (s) => String(s).replace(/\x1b\[[0-9;?]*[A-Za-z]/g, '').trim();
const WEEK = 7 * 24 * 3600 * 1000;

export default function LocalSetup() {
  const [hw, setHw] = useState(cachedHardware());
  const [lib, setLib] = useState(cachedLibrary());
  const [caps, setCaps] = useState(cachedCaps());
  const [installed, setInstalled] = useState([]);
  const [prog, setProg] = useState({});
  const [busy, setBusy] = useState('');
  const [applied, setApplied] = useState(getRoles());
  const [verify, setVerify] = useState(cloudVerifyOn());
  const [cloud, setCloud] = useState(null);
  const [msg, setMsg] = useState('');

  async function refreshInstalled() { setInstalled(await installedNames()); }
  async function scan() {
    setBusy('hw');
    try { setHw(await detectHardware()); } finally { setBusy(''); }
  }
  async function check() {
    setBusy('net');
    try { setLib(await fetchLibrary()); await refreshInstalled(); } finally { setBusy(''); }
  }
  async function refreshCaps(list) {
    setCaps(await loadCaps(list));
  }

  useEffect(() => {
    refreshInstalled();
    cloudTargets().then((t) => setCloud(t[0] ? t[0].label : '')).catch(() => setCloud(''));
    (async () => {
      if (!hw || Date.now() - hw.at > WEEK) await scan();
      await check();
    })();
    let un = null;
    listen('sxl_pull', (e) => {
      const raw = String(e.payload || '');
      const i = raw.indexOf('|');
      const model = raw.slice(0, i);
      const line = strip(raw.slice(i + 1));
      setProg((s) => {
        const cur = s[model] || {};
        if (line.startsWith('__done__')) return { ...s, [model]: { ...cur, done: true, ok: line.endsWith(':ok') } };
        const pct = line.match(/(\d+)%/);
        const size = line.match(/([\d.]+ ?[KMGT]?B\/[\d.]+ ?[KMGT]?B)/);
        return { ...s, [model]: { ...cur, line, pct: pct ? pct[1] : cur.pct, size: size ? size[1] : cur.size } };
      });
      if (line.startsWith('__done__')) refreshInstalled();
    }).then((f) => { un = f; }).catch(() => {});
    return () => { if (un) un(); };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const plan = hw ? buildPlan(hw, lib, installed, caps) : null;
  const rows = plan ? plan.rows : [];
  const capKey = installed.join('|');
  useEffect(() => { if (installed.length) refreshCaps(installed); /* eslint-disable-next-line react-hooks/exhaustive-deps */ }, [capKey]);
  const missing = (rows || []).filter((r) => !r.installed && r.mode !== 'no');

  function pull(tag) {
    setProg((s) => ({ ...s, [tag]: { line: 'старт…' } }));
    invoke('sxl_pull', { model: tag }).catch((e) => { setMsg(String(e)); setProg((s) => ({ ...s, [tag]: { done: true, ok: false } })); });
  }
  function pullAll() { missing.forEach((r) => { if (!prog[r.tag] || prog[r.tag].done) pull(r.tag); }); }
  function apply() {
    const roles = { ...plan.assign };
    setRoles(roles); setApplied(roles);
    setMsg('Подбор применён: на вкладке «локально» СТРИМ сам выбирает из установленных моделей нужную под задачу.');
  }
  const status = (r) => {
    const p = prog[r.tag];
    if (r.installed) return <span className="sx-ok">установлена</span>;
    if (p && !p.done) return <span className="sx-warn">{p.pct ? p.pct + '%' : '…'} {p.size || ''}</span>;
    if (p && p.done && !p.ok) return <span className="sx-bad">ошибка загрузки</span>;
    return <span className="sx-bad">нет</span>;
  };
  const gb = (x) => (x ? x + ' ГБ' : 'не определено');

  return (
    <div className="sx-setup">
      <h3>Компьютер и модели</h3>
      <div className="sx-hw">
        {hw ? (
          <>
            <div><b>Процессор</b><span>{hw.cpu || 'не определён'}{hw.cores ? ', ' + hw.cores + ' ядер' : ''}</span></div>
            <div><b>Память</b><span>{gb(hw.ramGb)}{hw.freeRamGb ? ', свободно ' + hw.freeRamGb + ' ГБ' : ''}</span></div>
            <div><b>Видеокарта</b><span>{hw.gpu || 'не определена'}{hw.vramKnown ? ', ' + hw.vramGb + ' ГБ' : ''}</span></div>
            <div><b>Диск моделей</b><span>{hw.modelsDrive}: свободно {gb(hw.freeDiskGb)}</span></div>
            <div><b>Источник</b><span>{hw.source === 'system' ? 'системные сведения' : 'только данные окна'}</span></div>
          </>
        ) : <div className="sx-note">Сканирую компьютер…</div>}
        {hw && hw.notes.map((n, i) => <div key={i} className="sx-note">{n}</div>)}
      </div>
      <div className="sx-row">
        <button className="ghost" onClick={scan} disabled={!!busy}>{busy === 'hw' ? 'Сканирую…' : 'Пересканировать'}</button>
        <button className="ghost" onClick={check} disabled={!!busy}>{busy === 'net' ? 'Проверяю каталог…' : 'Проверить новинки в сети'}</button>
        <span className="sx-note">
          {lib ? (lib.ok ? 'Каталог ollama.com проверен, моделей в нём: ' + lib.items.length : 'Сеть не проверена: ' + lib.error + '. Показан встроенный список.') : 'Проверка каталога…'}
        </span>
      </div>

      {rows.length > 0 && (
        <>
          <table className="sx-table">
            <thead><tr><th>Роль</th><th>Модель под ваш компьютер</th><th>Нужно памяти</th><th>Статус</th><th /></tr></thead>
            <tbody>
              {rows.map((r) => (
                <tr key={r.role}>
                  <td>{r.label}</td>
                  <td>
                    <b>{r.tag}</b>
                    <div className="sx-note">{MODE_TEXT[r.mode]}</div>
                    {r.replaces && <div className="sx-new">Есть новее, чем {r.replaces}{r.updated ? ' · обновлена ' + r.updated : ''}</div>}
                    {!r.replaces && r.updated && <div className="sx-note">Обновлена {r.updated}</div>}
                    {r.source !== 'сеть' && <div className="sx-note">{r.source}</div>}
                    {r.haveAlt && <div className="sx-note">Уже есть у вас: {r.haveAlt}</div>}
                    {plan && plan.assign[r.role] !== r.tag && <div className="sx-new">Работает через {plan.assign[r.role]}: она сама справляется, отдельная не нужна</div>}
                  </td>
                  <td>~{r.need} ГБ</td>
                  <td>{status(r)}</td>
                  <td>{!r.installed && r.mode !== 'no' && <button className="ghost" onClick={() => pull(r.tag)} disabled={!!(prog[r.tag] && !prog[r.tag].done)}>Скачать</button>}</td>
                </tr>
              ))}
            </tbody>
          </table>
          <div className="sx-row">
            {missing.length > 0 && <button className="send-lite" onClick={pullAll}>Скачать недостающее ({missing.length})</button>}
            <button className="ghost" onClick={apply}>{applied ? 'Обновить автовыбор' : 'Применить подбор'}</button>
            {applied && <span className="sx-ok">автовыбор включён</span>}
          </div>
          {hw && hw.freeDiskGb > 0 && missing.some((r) => r.need > hw.freeDiskGb) && <div className="sx-note sx-bad">На диске {hw.modelsDrive}: меньше места, чем нужно одной из моделей.</div>}
        </>
      )}
      {Object.entries(prog).filter(([, p]) => p && !p.done).map(([m, p]) => <div key={m} className="sx-note">{m}: {p.line}</div>)}
      {msg && <div className="sx-note">{msg}</div>}

      <label className="sx-check">
        <input type="checkbox" checked={verify} onChange={(e) => { setVerify(e.target.checked); setCloudVerify(e.target.checked); }} />
        Сверять ответы локальной модели в облаке
      </label>
      <div className="sx-note">
        {cloud === null ? 'Ищу подключённое облако…' : cloud
          ? 'Сверка пойдёт через «' + cloud + '». В облако уходят запрос и ответ после фильтра секретов; файлы целиком не отправляются.'
          : 'Облако не подключено (GigaChat или роутер): сверка и подстраховка недоступны.'}
      </div>
    </div>
  );
}
