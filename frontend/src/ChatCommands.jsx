export default function ChatCommands({ commands, start, match }) {
  const errors = commands.filter(row => row.failed).length;
  return <details className="chat-work">
    <summary><span>Ход работы</span><small>Команд · {commands.length}</small>
      {errors > 0 && <strong>Ошибок · {errors}</strong>}</summary>
    <ol>{commands.map((row, offset) =>
      <li key={row.id || offset} data-message-index={start + offset} data-message-id={row.id}
        data-found={match === start + offset} tabIndex={-1} className={row.failed ? 'failed' : undefined}>
        <span>{row.content}</span>
        {(row.targetLabel || Number.isFinite(row.ms)) && <small>{[row.targetLabel,
          Number.isFinite(row.ms) ? row.ms + ' мс' : ''].filter(Boolean).join(' · ')}</small>}
      </li>)}</ol>
  </details>;
}
