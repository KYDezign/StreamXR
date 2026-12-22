import React, { useId, useMemo, useState } from 'react';
import { roySessionData } from './roySessionData.js';
import './RoySidebar.css';

const TABS = ['История', 'Анализ', 'Журнал'];
const AUTHOR = { user: 'Вы', assistant: 'Рой', tool: 'Инструмент', system: 'Система' };
const stamp = new Intl.DateTimeFormat('ru-RU', {
  day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit', second: '2-digit',
});

function Time({ value }) {
  if (!value) return null;
  const date = new Date(value);
  return <time dateTime={date.toISOString()} title={date.toLocaleString('ru-RU')}>{stamp.format(date)}</time>;
}

function Record({ row, onJump, label, trace = false }) {
  const jump = row.id && onJump;
  const Tag = jump ? 'button' : 'div';
  return <Tag className="roy-side-row" data-issue={row.issue || undefined}
    {...(jump ? { type: 'button', onClick: () => onJump(row.id) } : {})}>
    <span className="roy-side-meta">
      <strong>{label || (row.context ? 'Контекст' : AUTHOR[row.role])}</strong>
      <Time value={row.time}/>
    </span>
    {row.text && <span className="roy-side-text">{row.text}</span>}
    {(row.duration || row.status || row.route || (trace && row.turnId)) && <span className="roy-side-facts">
      {row.status && <span>{row.status}</span>}
      {row.duration && <span>Ответ за {row.duration}</span>}
      {row.route && <span>{row.route}</span>}
      {trace && row.turnId && <code title={'ID обращения · ' + row.turnId}>{row.turnId}</code>}
    </span>}
  </Tag>;
}

function Page({ rows, size = 24, children }) {
  const [limit, setLimit] = useState(size);
  return <>
    {rows.slice(0, limit).map(children)}
    {rows.length > limit && <button className="roy-side-more" type="button"
      onClick={() => setLimit(n => n + size)}>Показать ещё · {Math.min(size, rows.length - limit)}</button>}
  </>;
}

function History({ data, onSelect, onJump }) {
  return <>
    <h3>Беседы <span>{data.sessions.length}</span></h3>
    <Page rows={data.sessions} size={5}>{session =>
      <button key={session.key} className="roy-side-row roy-side-session" type="button"
        aria-current={session.current ? 'true' : undefined}
        onClick={() => session.current ? onJump?.(data.messages[0]?.id) : onSelect(session.key)}>
        <span className="roy-side-text">{session.title}</span>
        <span className="roy-side-meta">
          <span>Сообщений · {session.count}</span>
          <Time value={session.time}/>
        </span>
      </button>
    }</Page>
    <h3>В этой беседе <span>{data.messages.length}</span></h3>
    {data.messages.length ? <Page rows={data.messages}>{row =>
      <Record key={row.index} row={row} onJump={onJump}/>
    }</Page> : <p className="roy-side-empty">Здесь появятся сообщения текущей беседы.</p>}
  </>;
}

function Analysis({ data, onJump }) {
  if (!data.turns.length) return <p className="roy-side-empty">Здесь будут видны запрос, действия и результат.</p>;
  return <Page rows={data.turns} size={10}>{(turn, n) =>
    <section key={turn.goal?.index ?? 'event-' + n} className="roy-side-turn">
      <h3>Обращение {data.turns.length - n}
        {turn.turnId && <code title={'ID обращения · ' + turn.turnId}>{turn.turnId}</code>}
      </h3>
      {turn.goal && <Record row={turn.goal} label="Цель" onJump={onJump}/>}
      {turn.answers.map(row => <Record key={row.index} row={row}
        label={row.issue ? 'Проблема' : 'Результат'} onJump={onJump}/>)}
      {!turn.answers.length && <p className="roy-side-empty">Ответ не зафиксирован.</p>}
      {turn.events.length > 0 && <details className="roy-side-checks">
        <summary>Действия и проверки · {turn.events.length}
          {turn.events.some(row => row.issue) && <span>Есть ошибки</span>}
        </summary>
        <Page rows={turn.events}>{row => <Record key={row.index} row={row} onJump={onJump}/>}</Page>
      </details>}
    </section>
  }</Page>;
}

function Journal({ data, onJump }) {
  const [filter, setFilter] = useState('all');
  const choices = [
    ['all', 'Все', data.events.length], ['tools', 'Инструменты', data.tools], ['issues', 'Проблемы', data.problems],
  ];
  const rows = data.events.filter(row => filter === 'all' || (filter === 'tools' ? row.role === 'tool' : row.issue));
  return <>
    <div className="roy-side-filters" role="group" aria-label="События этой беседы">
      {choices.map(([id, name, count]) => <button key={id} type="button" aria-pressed={filter === id}
        onClick={() => setFilter(id)}>{name} {count}</button>)}
    </div>
    {rows.length ? <Page key={filter} rows={rows}>{row =>
      <Record key={row.index} row={row} onJump={onJump} trace/>
    }</Page> : <p className="roy-side-empty">Нет записей для показа.</p>}
  </>;
}

export function RoySidebar({ chats, scopeKey, chatKey, project, onSelect, onJump }) {
  const [tab, setTab] = useState(0);
  const uid = useId();
  const data = useMemo(() => roySessionData(chats, scopeKey, chatKey, project), [chats, scopeKey, chatKey, project]);
  const View = [History, Analysis, Journal][tab];
  function switchTab(event, index) {
    const next = { ArrowRight: (index + 1) % TABS.length, ArrowLeft: (index + TABS.length - 1) % TABS.length,
      Home: 0, End: TABS.length - 1 }[event.key];
    if (!Number.isInteger(next)) return;
    event.preventDefault();
    event.currentTarget.parentElement.children[next].focus();
    setTab(next);
  }
  return <div className="roy-side">
    <div className="ds-inspector-nav" role="tablist" aria-label="Беседы с Роем">
      {TABS.map((name, i) => <button key={name} type="button" id={uid + '-tab-' + i}
        role="tab" aria-selected={tab === i} aria-controls={uid + '-panel'} tabIndex={tab === i ? 0 : -1}
        onKeyDown={e => switchTab(e, i)} onClick={() => setTab(i)}>{name}</button>)}
    </div>
    <section role="tabpanel" className="roy-side-content" tabIndex={0} id={uid + '-panel'}
      aria-labelledby={uid + '-tab-' + tab} key={chatKey + '-' + tab}>
      <View data={data} onSelect={onSelect} onJump={onJump}/>
    </section>
  </div>;
}

export default RoySidebar;
