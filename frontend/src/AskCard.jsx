import { useState } from 'react';

// Вопрос пользователю: согласование плана или разрешение отдельного действия.
export default function AskCard({ ask, onAnswer }) {
  const [feedback, setFeedback] = useState('');
  const [revising, setRevising] = useState(false);
  if (!ask) return null;
  const done = ask.choice !== null && ask.choice !== undefined;
  const chosen = done ? ask.options.find((o) => o.id === ask.choice) : null;
  return (
    <div data-ask-id={ask.id} className={'ask-card ' + (ask.danger ? 'danger' : '')}>
      <div className="ask-title">{ask.title}</div>
      <pre className="ask-detail">{ask.detail}</pre>
      {done ? (
        <div className="ask-done">Ваш ответ: {chosen ? chosen.label : '—'}</div>
      ) : (
        <>
          {ask.planReview && revising && (
            <label>Что изменить в плане
              <textarea className="sc-input" rows={4} value={feedback}
                onChange={(event) => setFeedback(event.target.value)} />
            </label>
          )}
          <div className="ask-actions">
            {ask.options.map((option, index) => (
              <button key={option.id} className={index === 0 ? '' : 'ghost'}
                disabled={ask.planReview && revising && option.id === 'approve'}
                onClick={() => {
                  if (ask.planReview && option.id === 'revise') {
                    if (!revising) { setRevising(true); return; }
                    if (!feedback.trim()) return;
                    onAnswer(ask.id, option.id, feedback.trim());
                  } else onAnswer(ask.id, option.id);
                }}>
                {ask.planReview && revising && option.id === 'revise' ? 'Отправить замечания' : option.label}
              </button>
            ))}
          </div>
        </>
      )}
    </div>
  );
}
