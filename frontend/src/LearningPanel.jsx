import { useMemo, useState } from 'react';
import './LearningPanel.css';

const TABS = [
  { id: 'lessons', label: 'Уроки' },
  { id: 'sources', label: 'Источники' },
  { id: 'practice', label: 'Практика' },
  { id: 'review', label: 'Проверка' },
  { id: 'process', label: 'Процесс' },
  { id: 'brief', label: 'Материал' },
  { id: 'plan', label: 'Задание' },
  { id: 'context', label: 'Контекст' }
];

function editorOf(url) {
  const host = String(url || '').replace(/^https?:\/\//, '').split('/')[0].toLowerCase();
  if (host.endsWith('figma.com')) return 'Figma';
  if (host.endsWith('blender.org')) return 'Blender';
  if (host.endsWith('epicgames.com')) return 'Unreal Engine';
  if (host.endsWith('microsoft.com')) return 'Office';
  return host || 'Прочее';
}

function Ring({ percent }) {
  const p = Math.max(0, Math.min(100, percent || 0));
  const hue = p === 100 ? '#4ade80' : p >= 60 ? '#2fe0cd' : p > 0 ? '#fbbf24' : '#61748f';
  const style = { background: 'conic-gradient(' + hue + ' ' + (p * 3.6) + 'deg, #1b2740 0deg)' };
  return <div className="sx-ring" style={style}><span style={{ color: hue }}>{p}%</span></div>;
}

function Badge({ state }) {
  const map = {
    passed: ['is-ok', 'принято'], read: ['is-ok', 'прочитано'],
    queued: ['is-warn', 'в очереди'], unavailable: ['is-bad', 'недоступно'],
    locally_verified: ['is-info', 'проверено локально'], awaiting_mentor: ['is-warn', 'ожидает проверки']
  };
  const [cls, label] = map[state] || ['is-info', state || '—'];
  return <span className={'sx-badge ' + cls}>{label}</span>;
}

export default function LearningPanel({ lessons, sources, trace, context, arch, plans, briefs, placeOptions, busy, onOpen, onShow, onReview, onAddSource, onKickstart, onPlanStart, onSubscribe, onCheckUpdates, onBriefCreate, onBriefPlace, onBriefStart, onLoadPlaces }) {
  const [tab, setTab] = useState('lessons');
  const [bTitle, setBTitle] = useState('');
  const [bUrl, setBUrl] = useState('');
  const [bText, setBText] = useState('');
  const [bFile, setBFile] = useState('');
  const [bPage, setBPage] = useState('');
  const [bDs, setBDs] = useState('');
  const [query, setQuery] = useState('');
  const [filter, setFilter] = useState('all');
  const [expanded, setExpanded] = useState({});
  const [url, setUrl] = useState('');

  const lessonRows = lessons?.lessons ?? [];
  const sourceRows = sources?.sources ?? [];
  const notes = sources?.notes ?? [];
  const attempts = sources?.attempts ?? [];
  const requests = lessons?.requests ?? [];
  const reviews = lessons?.reviews ?? [];
  const pending = requests.filter(r => !reviews.some(v => v.source === r.source));

  const counts = {
    lessons: lessonRows.length,
    sources: sourceRows.length,
    practice: attempts.length,
    review: pending.length,
    process: (trace?.events ?? []).length,
    context: (context?.attempts ?? []).length,
    plan: (plans?.plans ?? []).length,
    brief: (briefs?.briefs ?? []).length
  };

  const filteredSources = useMemo(() => {
    const q = query.trim().toLowerCase();
    return sourceRows.filter(s => {
      if (filter === 'learned' && !notes.some(n => n.source === s.url)) return false;
      if (filter === 'failed' && s.state !== 'unavailable') return false;
      if (filter === 'queued' && s.state !== 'queued') return false;
      if (q && !((s.title || '') + ' ' + s.url).toLowerCase().includes(q)) return false;
      return true;
    });
  }, [sourceRows, notes, filter, query]);

  const groups = useMemo(() => {
    const g = {};
    filteredSources.forEach(s => {
      const k = editorOf(s.url);
      if (!g[k]) g[k] = [];
      g[k].push(s);
    });
    return g;
  }, [filteredSources]);

  const toggle = id => setExpanded(prev => ({ ...prev, [id]: !prev[id] }));

  return (
    <div className="sx-learn">
      <div className="sx-fields">
        <div className="sx-field">
          <label htmlFor="sx-src">Источник знаний · любой редактор</label>
          <div className="sx-row">
            <input id="sx-src" className="sx-input" type="url" value={url}
              placeholder="https://docs.blender.org/… или help.figma.com/…"
              onChange={e => setUrl(e.target.value)}
              onKeyDown={e => { if (e.key === 'Enter' && url.trim()) { onAddSource(url.trim()); setUrl(''); } }} />
            <button className="sx-btn is-primary" disabled={busy || !url.trim()}
              onClick={() => { onAddSource(url.trim()); setUrl(''); }}>Добавить</button>
          </div>
        </div>
        <div className="sx-field">
          <label>Что изучено</label>
          <div className="sx-row" style={{ alignItems: 'center', gap: 14 }}>
            <span className="sx-note">Уроков принято при 100%: <b style={{ color: '#4ade80' }}>{lessons?.accepted ?? 0}</b> из {lessons?.total ?? 0}</span>
            <span className="sx-note">Конспектов: <b>{sources?.counts?.notes ?? 0}</b></span>
            <span className="sx-note">Ждут твоей проверки: <b style={{ color: '#fbbf24' }}>{pending.length}</b></span>
          </div>
        </div>
      </div>

      <div className="sx-tabs" role="tablist">
        {TABS.map(t => (
          <button key={t.id} role="tab" aria-selected={tab === t.id}
            className={'sx-tab' + (tab === t.id ? ' is-on' : '')} onClick={() => setTab(t.id)}>
            {t.label}<span className="sx-count">{counts[t.id]}</span>
          </button>
        ))}
      </div>

      {tab === 'lessons' && (
        <div className="sx-list">
          {lessonRows.length === 0 && <div className="sx-empty"><b>Уроков пока нет</b>Добавь источник и нажми «Изучай» — курс начнёт разбор.</div>}
          {lessonRows.map(l => (
            <article className="sx-card" key={l.id}>
              <div className="sx-card-top">
                <Ring percent={l.score?.percent} />
                <div style={{ flex: 1, minWidth: 0 }}>
                  <div className="sx-card-title">{l.technique}</div>
                  <div className="sx-card-sub">{l.id} · критериев {l.score?.passed ?? 0}/{l.score?.total ?? 0}</div>
                  {l.source && <button className="sx-link" onClick={() => onOpen(l.source)}>{l.source}</button>}
                </div>
                <Badge state={l.state} />
              </div>
              {(l.score?.todo ?? []).length > 0 && (
                <div className="sx-todo">
                  <b>Что нужно сделать</b>
                  {l.score.todo.map((r, i) => <div key={i}>{r.title}: нужно {r.expected}, сейчас {r.actual}</div>)}
                </div>
              )}
              {(l.score?.criteria ?? []).length > 0 && (
                <>
                  <button className="sx-btn is-ghost is-sm" style={{ marginTop: 9 }} onClick={() => toggle(l.id)}>
                    {expanded[l.id] ? 'Скрыть критерии' : 'Показать критерии'}
                  </button>
                  {expanded[l.id] && (
                    <div className="sx-crit">
                      {l.score.criteria.map(c => (
                        <div className="sx-crit-row" key={c.id}>
                          <span className={'sx-crit-mark ' + (c.ok ? 'is-ok' : 'is-bad')}>{c.ok ? '✓' : '✗'}</span>
                          <span><b>{c.title}</b><div className="sx-crit-val">ожидалось {c.expected} → получено {c.actual}</div></span>
                        </div>
                      ))}
                    </div>
                  )}
                </>
              )}
            </article>
          ))}
        </div>
      )}

      {tab === 'sources' && (
        <>
          <div className="sx-toolbar">
            <input className="sx-input" style={{ maxWidth: 320 }} value={query}
              placeholder="Поиск по названию или адресу…" onChange={e => setQuery(e.target.value)} />
            {[['all', 'Все'], ['learned', 'Изучено'], ['failed', 'Недоступно'], ['queued', 'В очереди']].map(([k, label]) => (
              <button key={k} className={'sx-chip' + (filter === k ? ' is-on' : '')} onClick={() => setFilter(k)}>{label}</button>
            ))}
            <span className="sx-note">показано {filteredSources.length} из {sourceRows.length}</span>
          </div>
          {Object.keys(groups).length === 0 && <div className="sx-empty"><b>Ничего не найдено</b>Измени фильтр или запрос.</div>}
          {Object.keys(groups).sort().map(name => (
            <section className="sx-group" key={name}>
              <header className="sx-group-head">
                <strong>{name}</strong>
                <span>{groups[name].length} источников</span>
              </header>
              <div className="sx-group-body">
                {groups[name].slice(0, 40).map(s => {
                  const learned = notes.filter(n => n.source === s.url);
                  return (
                    <div className="sx-card" key={s.url} style={{ padding: '10px 12px' }}>
                      <div className="sx-card-top">
                        <div style={{ flex: 1, minWidth: 0 }}>
                          <div className="sx-card-title" style={{ fontSize: 13 }}>{s.title || s.url}</div>
                          <button className="sx-link" onClick={() => onOpen(s.url)}>{s.url}</button>
                          {s.diagnostic && <div className="sx-card-sub" style={{ color: '#fb7185' }}>{s.diagnostic}</div>}
                          <div className="sx-card-sub">
                            {learned.length ? 'Выучено: ' + learned.map(n => n.skill).join(' · ') : 'Темы не выделены'}
                          </div>
                        </div>
                        <Badge state={s.state} />
                      </div>
                    </div>
                  );
                })}
              </div>
            </section>
          ))}
        </>
      )}

      {tab === 'practice' && (
        <div className="sx-list">
          {attempts.length === 0 && <div className="sx-empty"><b>Попыток нет</b>Практика появится после первого разбора источника.</div>}
          {attempts.map(a => (
            <article className="sx-card" key={a.id}>
              <div className="sx-card-top">
                <div style={{ flex: 1, minWidth: 0 }}>
                  <div className="sx-card-title">{a.technique}</div>
                  <div className="sx-card-sub">{a.id} · ревизия {a.revision}</div>
                  {a.diagnostic && <div className="sx-card-sub">{a.diagnostic}</div>}
                </div>
                <Badge state={a.state} />
              </div>
              <div className="sx-toolbar" style={{ marginTop: 9 }}>
                <button className="sx-btn is-sm" disabled={busy} onClick={() => onShow(a.id)}>Показать в Figma</button>
                {a.source && <button className="sx-link" onClick={() => onOpen(a.source)}>Источник</button>}
              </div>
            </article>
          ))}
        </div>
      )}

      {tab === 'brief' && (
        <div className="sx-list">
          <div className="sx-card">
            <div className="sx-card-title">Задание на обучение</div>
            <div className="sx-card-sub">Вставьте текст материала. Ссылка необязательна — разбор идёт по тексту, без обращения к сайту.</div>
            <div className="sx-field" style={{marginTop:8}}>
              <label>Название</label>
              <input className="sx-input" value={bTitle} onChange={e => setBTitle(e.target.value)} placeholder="Например: Отступы и сетка Auto Layout" />
            </div>
            <div className="sx-field" style={{marginTop:8}}>
              <label>Ссылка на источник (необязательно)</label>
              <input className="sx-input" value={bUrl} onChange={e => setBUrl(e.target.value)} placeholder="https://help.figma.com/hc/..." />
            </div>
            <div className="sx-field" style={{marginTop:8}}>
              <label>Текст материала</label>
              <textarea className="sx-input" rows={8} value={bText} onChange={e => setBText(e.target.value)}
                placeholder="Вставьте описание приёма, заголовки и абзацы из документации…" style={{resize:'vertical',fontFamily:'inherit'}} />
            </div>
            <div className="sx-toolbar" style={{marginTop:9}}>
              <button className="sx-btn is-primary" disabled={busy || bText.trim().length < 40}
                onClick={() => { onBriefCreate(bTitle, bUrl, bText); setBText(''); setBTitle(''); setBUrl(''); }}>Разобрать материал</button>
              <span className="sx-note">символов: {bText.trim().length}</span>
            </div>
          </div>
          {(briefs?.briefs ?? []).map(b => {
            const tp = (briefs?.topics ?? []).filter(x => x.brief_id === b.id);
            const ls = (briefs?.lessons ?? []).filter(x => x.brief_id === b.id);
            const pages = placeOptions?.pages?.pages ?? placeOptions?.pages ?? [];
            const cols = placeOptions?.variables?.collections ?? [];
            return <article className="sx-card" key={b.id}>
              <div className="sx-card-top">
                <div style={{flex:1,minWidth:0}}>
                  <div className="sx-card-title">{b.title}</div>
                  {b.source_url && <button className="sx-link" onClick={() => onOpen(b.source_url)}>{b.source_url}</button>}
                  <div className="sx-card-sub"><b>Цель:</b> {b.goal}</div>
                  <div className="sx-card-sub"><b>Ожидаемый результат:</b> {b.expected}</div>
                </div>
                <Badge state={b.state} />
              </div>
              <div className="sx-crit">
                {tp.map((x,i) => <div className="sx-crit-row" key={i}>
                  <span className={'sx-crit-mark ' + (x.verdict === 'known' ? 'is-ok' : 'is-bad')}>{x.verdict === 'known' ? '✓' : (x.verdict === 'compare' ? '⇄' : '+')}</span>
                  <span><b>{x.topic}</b><div className="sx-crit-val">{x.why}</div></span>
                </div>)}
              </div>
              <div className="sx-field" style={{marginTop:10}}>
                <label>Место практики · ключ файла Figma</label>
                <div className="sx-row">
                  <input className="sx-input" value={bFile} onChange={e => setBFile(e.target.value)} placeholder="z9bAMml3g1czzOJMVXsZNp" />
                  <button className="sx-btn" disabled={busy || !bFile.trim()} onClick={() => onLoadPlaces(bFile.trim())}>Загрузить страницы и DS</button>
                </div>
              </div>
              <div className="sx-fields" style={{marginTop:8}}>
                <div className="sx-field">
                  <label>Страница</label>
                  <select className="sx-input" value={bPage} onChange={e => setBPage(e.target.value)}>
                    <option value="">— выберите —</option>
                    {(Array.isArray(pages) ? pages : []).map(p => <option key={p.id} value={p.id}>{p.name}</option>)}
                  </select>
                </div>
                <div className="sx-field">
                  <label>Дизайн-система / коллекция токенов</label>
                  <select className="sx-input" value={bDs} onChange={e => setBDs(e.target.value)}>
                    <option value="">— без DS —</option>
                    {(Array.isArray(cols) ? cols : []).map(cn => <option key={cn.id} value={cn.id}>{cn.name}</option>)}
                  </select>
                </div>
              </div>
              <div className="sx-toolbar" style={{marginTop:9}}>
                <button className="sx-btn" disabled={busy || !bFile.trim() || !bPage}
                  onClick={() => {
                    const pg = (Array.isArray(pages) ? pages : []).find(x => x.id === bPage);
                    const ds = (Array.isArray(cols) ? cols : []).find(x => x.id === bDs);
                    onBriefPlace(b.id, bFile.trim(), bPage, pg?.name || '', bDs, ds?.name || '');
                  }}>Зафиксировать место</button>
                <button className="sx-btn is-primary" disabled={busy || !b.file_key || !b.page_id}
                  onClick={() => onBriefStart(b.id)}>Сформировать бэклог и начать</button>
              </div>
              {b.file_key && <div className="sx-card-sub" style={{marginTop:6}}>Практика: файл {b.file_key} · страница {b.page_name || b.page_id} · DS {b.ds_name || 'не задана'}</div>}
              {ls.length > 0 && <div className="sx-todo">
                <b>Бэклог уроков · {ls.length}</b>
                {ls.map(x => <div key={x.ordinal}>{x.ordinal}. {x.title} — {x.task}</div>)}
              </div>}
            </article>;
          })}
        </div>
      )}
      {tab === 'plan' && (
        <div className="sx-list">
          <div className="sx-toolbar">
            <button className="sx-btn" disabled={busy} onClick={onCheckUpdates}>Проверить обновления источников</button>
            <span className="sx-note">планов: <b>{(plans?.plans ?? []).length}</b> · подписок: <b>{(plans?.subscriptions ?? []).length}</b></span>
          </div>
          {(plans?.plans ?? []).length === 0 && <div className="sx-empty"><b>Заданий пока нет</b>Вставь ссылку в поле «Источник знаний» и нажми «Добавить» — ядро разберёт материал, сравнит с имеющимися навыками и составит бэклог уроков.</div>}
          {(plans?.plans ?? []).map(p => {
            const tp = (plans?.topics ?? []).filter(x => x.plan_id === p.id);
            const ls = (plans?.lessons ?? []).filter(x => x.plan_id === p.id);
            const done = ls.filter(x => x.percent === 100).length;
            const sub = (plans?.subscriptions ?? []).some(s => s.url === p.source_url);
            return <article className="sx-card" key={p.id}>
              <div className="sx-card-top">
                <div style={{flex:1,minWidth:0}}>
                  <div className="sx-card-title">{p.title || p.source_url}</div>
                  <button className="sx-link" onClick={() => onOpen(p.source_url)}>{p.source_url}</button>
                  <div className="sx-card-sub" style={{marginTop:5}}><b>Цель:</b> {p.goal}</div>
                  <div className="sx-card-sub"><b>Ожидаемый результат:</b> {p.expected_result}</div>
                </div>
                <Badge state={p.state} />
              </div>
              <div className="sx-crit">
                {tp.map((x,i) => <div className="sx-crit-row" key={i}>
                  <span className={'sx-crit-mark ' + (x.verdict === 'known' ? 'is-ok' : 'is-bad')}>{x.verdict === 'known' ? '✓' : (x.verdict === 'compare' ? '⇄' : '+')}</span>
                  <span><b>{x.topic}</b>
                    <div className="sx-crit-val">{x.rationale}</div>
                    {x.verdict === 'compare' && x.existing_skill && <div className="sx-crit-val">Текущий навык: {x.existing_skill} · совпадение {Math.round((x.similarity||0)*100)}%</div>}
                  </span>
                </div>)}
              </div>
              {ls.length > 0 && <div className="sx-todo">
                <b>Бэклог уроков · {done} из {ls.length} при 100%</b>
                {ls.map(x => <div key={x.ordinal}>{x.ordinal}. {x.title} — {x.task} <span style={{opacity:.7}}>({x.percent}%)</span></div>)}
              </div>}
              <div className="sx-toolbar" style={{marginTop:9}}>
                {p.state !== 'running' && <button className="sx-btn is-primary is-sm" disabled={busy} onClick={() => onPlanStart(p.id)}>Начать обучение</button>}
                {!sub && <button className="sx-btn is-sm" disabled={busy} onClick={() => onSubscribe(p.source_url)}>Подписаться на источник</button>}
                {sub && <span className="sx-badge is-ok">подписка активна</span>}
              </div>
            </article>;
          })}
          {(plans?.subscriptions ?? []).some(s => s.new_items > 0) && <div className="sx-todo">
            <b>В источниках появилось новое</b>
            {plans.subscriptions.filter(s => s.new_items > 0).map(s => <div key={s.url}>{s.url} — добавь как задание, чтобы разобрать новые темы</div>)}
          </div>}
        </div>
      )}
      {tab === 'context' && (
        <div className="sx-list">
          <div className="sx-card">
            <div className="sx-card-title">Где проходит практика</div>
            <div className="sx-card-sub">Файл: {arch?.practiceContext?.fileName ?? '—'} · ключ {arch?.practiceContext?.fileKey ?? '—'}</div>
            <div className="sx-card-sub">Страница: {arch?.practiceContext?.page ?? '—'}</div>
            <div className="sx-card-sub" style={{color:'#fbbf24'}}>Дизайн-система: {arch?.practiceContext?.designSystem ?? '—'}</div>
            <div className="sx-card-sub">{arch?.practiceContext?.note ?? ''}</div>
            <div className="sx-card-sub">Экзамены: {(arch?.practiceContext?.examKinds ?? []).join(' · ')}</div>
          </div>
          {(context?.attempts ?? []).map(a => {
            const lessonsFor = (context?.notes ?? []).filter(n => n.source === a.source);
            const target = (context?.targetSources ?? []).find(x => x.source === a.source);
            return <article className="sx-card" key={a.id}>
              <div className="sx-card-top">
                <div style={{flex:1,minWidth:0}}>
                  <div className="sx-card-title">{target?.title || a.technique}</div>
                  <button className="sx-link" onClick={() => onOpen(a.source)}>{a.source}</button>
                  <div className="sx-card-sub">Рабочая область: файл {a.file_key} · узел {a.node_id || '—'}</div>
                  <div className="sx-card-sub">Уроков из источника: {lessonsFor.length}</div>
                  {lessonsFor.map((n,i) => <div className="sx-card-sub" key={i}>· {n.skill} — {n.criterion}</div>)}
                  {target?.excerpt && <div className="sx-card-sub" style={{opacity:.7}}>Цитата: {target.excerpt}</div>}
                </div>
                <Badge state={a.state} />
              </div>
              <div className="sx-toolbar" style={{marginTop:8}}>
                <button className="sx-btn is-sm" disabled={busy} onClick={() => onShow(a.id)}>Показать в Figma</button>
              </div>
            </article>;
          })}
        </div>
      )}
      {tab === 'process' && (
        <div className="sx-list">
          <div className="sx-toolbar">
            <button className="sx-btn is-primary" disabled={busy} onClick={onKickstart}>Возобновить поиск источников</button>
            <span className="sx-note">в очереди: <b>{trace?.queued ?? 0}</b></span>
            <span className="sx-note">ждут адаптера: <b style={{color:'#fbbf24'}}>{trace?.waiting ?? 0}</b></span>
            <span className="sx-note">активных попыток: <b>{trace?.active ?? 0}</b></span>
          </div>
          {(trace?.events ?? []).length === 0 && <div className="sx-empty"><b>Событий пока нет</b>Нажми «Возобновить поиск» — исследователь начнёт читать источники, и шаги появятся здесь.</div>}
          {(trace?.events ?? []).map((e, i) => (
            <article className="sx-card" key={i} style={{padding:'9px 12px'}}>
              <div className="sx-card-top">
                <div style={{flex:1,minWidth:0}}>
                  <div className="sx-card-title" style={{fontSize:12.5}}>{e.detail}</div>
                  <div className="sx-card-sub">{e.attempt_id} · {e.created_at}</div>
                </div>
                <Badge state={e.state} />
              </div>
            </article>
          ))}
          {(trace?.refresh ?? []).length > 0 && <div className="sx-card">
            <div className="sx-card-title" style={{marginBottom:6}}>Обновления источников</div>
            {trace.refresh.map((r, i) => <div className="sx-card-sub" key={i}>{r.reason} · {r.source}</div>)}
          </div>}
        </div>
      )}
      {tab === 'review' && (
        <div className="sx-list">
          {pending.length === 0 && <div className="sx-empty"><b>Всё проверено</b>Приёмы без механического экзамена появятся здесь.</div>}
          {pending.map(r => (
            <article className="sx-card" key={r.source}>
              <div className="sx-card-title">{r.skill}</div>
              {r.exercise && <div className="sx-card-sub" style={{ color: '#8ea4c9' }}>{r.exercise}</div>}
              <button className="sx-link" onClick={() => onOpen(r.source)}>{r.source}</button>
              <div className="sx-toolbar" style={{ marginTop: 9 }}>
                <button className="sx-btn is-ok is-sm" disabled={busy}
                  onClick={() => onReview(r.source, r.skill, 'approved')}>Подтверждаю</button>
                <button className="sx-btn is-bad is-sm" disabled={busy}
                  onClick={() => onReview(r.source, r.skill, 'rejected')}>Не подтверждено</button>
              </div>
            </article>
          ))}
          {reviews.length > 0 && (
            <div className="sx-card">
              <div className="sx-card-title" style={{ marginBottom: 7 }}>Твои решения</div>
              {reviews.map(v => (
                <div className="sx-crit-row" key={v.source}>
                  <span className={'sx-crit-mark ' + (v.decision === 'approved' ? 'is-ok' : 'is-bad')}>{v.decision === 'approved' ? '✓' : '✗'}</span>
                  <span>{v.skill}</span>
                </div>
              ))}
            </div>
          )}
        </div>
      )}
    </div>
  );
}