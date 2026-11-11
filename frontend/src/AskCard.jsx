// Вопрос пользователю прямо в чате: разрешить изучить папку или изменить файл.
export default function AskCard({ ask, onAnswer }) {
  if (!ask) return <div className="msg system">Запрос разрешения устарел.</div>;
  const done = ask.choice !== null && ask.choice !== undefined;
  const chosen = done ? ask.options.find((o) => o.id === ask.choice) : null;
  return (
    <div className={`ask-card ${ask.danger ? 'danger' : ''}`}>
      <div className="ask-title">{ask.title}</div>
      <pre className="ask-detail">{ask.detail}</pre>
      {done ? (
        <div className="ask-done">Ваш ответ: {chosen ? chosen.label : '—'}</div>
      ) : (
        <div className="ask-actions">
          {ask.options.map((o, i) => (
            <button key={o.id} className={i === 0 ? '' : 'ghost'} onClick={() => onAnswer(ask.id, o.id)}>{o.label}</button>
          ))}
        </div>
      )}
    </div>
  );
}
