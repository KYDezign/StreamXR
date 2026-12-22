import { useCallback, useEffect, useId, useLayoutEffect, useRef, useState } from 'react';
import { createPortal } from 'react-dom';
import './RoyBrain.css';

const names = { local: 'Локально', codex: 'Codex', qwen: 'Qwen' };
const levels = { low: 'Низкая', medium: 'Средняя', high: 'Высокая', xhigh: 'Очень высокая', max: 'Максимум', ultra: 'Ультра' };

function label(state) {
  return state.provider === 'local' ? 'Локально · Рой' : [names[state.provider], state.model, state.effort].join(' · ');
}

function draft(state, intent) {
  const { revision } = state;
  if (!Object.hasOwn(names, intent.provider)) return { ...state };
  const { provider, model = '', effort = '' } = intent;
  return provider === 'local' ? { provider, revision, model: 'auto', effort: 'auto' }
    : { provider, revision, model, effort };
}

export default function RoyBrain({ call, intent }) {
  const id = useId();
  const trigger = useRef(null);
  const panel = useRef(null);
  const api = useRef(call);
  const sequence = useRef(0);
  const applying = useRef(false);
  const lastIntent = useRef(null);
  const [data, setData] = useState(null);
  const [choice, setChoice] = useState(null);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState('');
  const open = !!choice;

  useLayoutEffect(() => { api.current = call; }, [call]);

  const close = useCallback(() => {
    setChoice(null);
    trigger.current?.focus({ preventScroll: true });
  }, []);

  const refresh = useCallback(async () => {
    if (applying.current) return;
    const seq = ++sequence.current;
    try {
      const result = await api.current({ action: 'status' });
      if (seq !== sequence.current) return;
      if (!result?.state || !result.catalog) throw Error();
      setData(result);
      setChoice(prev => prev?.requested ? draft(result.state, prev.requested) : prev);
    } catch {
      if (seq === sequence.current) setData(false);
    }
  }, []);

  const show = useCallback((requested = {}) => {
    setError('');
    setChoice({ requested });
    refresh();
  }, [refresh]);

  useEffect(() => {
    if (!intent?.nonce) refresh();
    const timer = setInterval(refresh, 10000);
    return () => { clearInterval(timer); sequence.current++; };
  }, [refresh]);

  useEffect(() => {
    if (saving || !intent?.nonce || lastIntent.current === intent.nonce) return;
    lastIntent.current = intent.nonce;
    show(intent);
  }, [intent, saving, show]);

  useLayoutEffect(() => {
    if (!open) return;
    const anchor = trigger.current;
    const box = panel.current;
    function place() {
      const rect = anchor.getBoundingClientRect();
      box.style.left = Math.max(12, Math.min(rect.left, innerWidth - box.offsetWidth - 12)) + 'px';
      box.style.bottom = (innerHeight - rect.top + 8) + 'px';
      box.style.maxHeight = Math.max(0, rect.top - 20) + 'px';
    }
    function outside(e) {
      if (!box.contains(e.target) && !anchor.contains(e.target)) setChoice(null);
    }
    function escape(e) {
      if (e.key === 'Escape') { e.preventDefault(); e.stopPropagation(); close(); }
    }
    place();
    box.focus({ preventScroll: true });
    const observer = new ResizeObserver(place);
    observer.observe(anchor);
    observer.observe(anchor.closest('.compose-box') || anchor);
    window.addEventListener('resize', place);
    document.addEventListener('pointerdown', outside, true);
    document.addEventListener('focusin', outside, true);
    document.addEventListener('keydown', escape, true);
    return () => {
      observer.disconnect();
      window.removeEventListener('resize', place);
      document.removeEventListener('pointerdown', outside, true);
      document.removeEventListener('focusin', outside, true);
      document.removeEventListener('keydown', escape, true);
    };
  }, [open, close]);

  const state = data?.state;
  const { provider, model, effort, revision } = choice || {};
  const info = data?.catalog?.[provider];
  const local = provider === 'local';
  const models = info?.models || [];
  const levelsForModel = info?.efforts_by_model?.[model] || info?.efforts || [];
  const validModel = models.includes(model);
  const validPower = validModel && levelsForModel.includes(effort);
  const stale = state && revision != null && revision !== state.revision;
  const unchanged = state && provider === state.provider && model === state.model && effort === state.effort;
  const allowed = info?.available && !data.offline && !stale && !unchanged && validPower && !saving;
  const status = data === false ? 'Нет связи с Роем' : data?.offline ? 'Локально · без службы'
    : state ? label(state) : 'Модель Роя…';

  function change(values) {
    setChoice(values);
    setError('');
  }

  async function apply() {
    if (!allowed || applying.current) return;
    applying.current = true;
    setSaving(true);
    setError('');
    const seq = ++sequence.current;
    try {
      const result = await api.current({ action: 'select', revision, provider, model, effort, confirm: true });
      if (seq !== sequence.current) return;
      if (!result?.state || !result.catalog) throw Error();
      setData(result);
      if (result.offline || result.state.provider !== provider || result.state.model !== model || result.state.effort !== effort) {
        setError('Смена режима не подтверждена. Проверьте текущую модель.');
      } else if (panel.current) close();
    } catch {
      if (seq === sequence.current) {
        setData(false);
        setError('Не удалось подтвердить смену режима.');
      }
    } finally {
      applying.current = false;
      setSaving(false);
    }
  }

  return <>
    <div className="roy-brain">
      <button type="button" ref={trigger} aria-haspopup="dialog" aria-expanded={open} aria-controls={open ? id : undefined}
          title={'Выбрать модель Роя · ' + status} aria-label={'Выбрать модель Роя · ' + status}
          aria-disabled={saving} onClick={() => { if (!saving) open ? close() : show(); }}>
        <span className="roy-brain-dot" data-offline={!data || data.offline || !data.catalog[state.provider]?.available} />
        <span aria-live="polite">{status}</span>
        <svg width="12" height="12" viewBox="0 0 12 12" fill="none" aria-hidden="true">
          <path d="M2 8 6 4l4 4" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round"/>
        </svg>
      </button>
    </div>
    {open && createPortal(
      <div id={id} role="dialog" aria-label="Модель Роя" tabIndex={-1} className="roy-brain-panel" ref={panel}>
        <div className="roy-brain-head">
          <strong>Модель Роя</strong>
          <button type="button" aria-label="Закрыть" onClick={close}>×</button>
        </div>
        {state && <div className="roy-brain-caption">Сейчас · {status}</div>}
        {error && <div role="alert">{error}</div>}
        {data === false || data?.offline || stale ? <>
          <div role="status">{stale ? 'Режим уже изменился. Обновите выбор перед переключением.'
            : data?.offline ? 'Служба Роя недоступна. В приложении работает локальная модель.'
            : 'Нет связи с Роем. Выбор модели временно недоступен.'}</div>
          <button type="button" onClick={() => show(choice.requested || choice)}>Обновить выбор</button>
        </> : !state || choice.requested ? <div role="status">Обновляю список моделей…</div> : <>
          <div role="group" aria-label="Режим" className="roy-brain-modes">
            {Object.entries(names).map(([key, name]) =>
              <button type="button" key={key} aria-pressed={key === provider}
                disabled={saving} onClick={() => change(draft(state, { provider: key }))}>
                {name}
              </button>)}
          </div>
          {!info?.available ? <div role="status">{info?.detail || 'Режим пока недоступен.'}</div>
            : local ? <div>Рой автоматически подберёт локальную модель для задачи. История чата сохранится.</div>
            : <>
              <label>Модель
                <select value={validModel ? model : ''} disabled={saving}
                  onChange={e => change({ ...choice, model: e.target.value, effort: '' })}>
                  <option value="" disabled>Выберите модель</option>
                  {models.map(value => <option value={value} key={value}>{value}</option>)}
                </select>
              </label>
              <label>Мощность
                <select value={validPower ? effort : ''} disabled={saving || !validModel}
                  onChange={e => change({ ...choice, effort: e.target.value })}>
                  <option value="" disabled>Выберите уровень</option>
                  {levelsForModel.map(value => <option value={value} key={value}>
                    {levels[value] ? levels[value] + ' · ' + value : value}
                  </option>)}
                </select>
              </label>
              <div id={id + '-notice'} className="roy-brain-notice">
                До смены режима Рой будет передавать в облако {names[provider]} ваши запросы, недавнюю историю
                личного диалога, названия проектов и необходимые данные задач. Редакторы работают только локально.
                Обсуждения в группах Рой обрабатывает на этом компьютере.
              </div>
            </>}
          {info?.available && <button className="roy-brain-apply" type="button" disabled={!allowed}
            aria-describedby={local ? undefined : id + '-notice'} onClick={apply}>
            {saving ? 'Переключаю…' : unchanged ? 'Текущий режим' : local ? 'Работать локально'
              : 'Разрешить передачу в ' + names[provider]}
          </button>}
        </>}
      </div>, document.body)}
  </>;
}
