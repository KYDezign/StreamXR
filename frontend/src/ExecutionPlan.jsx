import { useEffect, useState } from 'react';
import { live } from './liveStatus';
import { mapOf, stateOf, nextReadyTask } from './backlogOps';

const normalize = (path) => String(path || '').replace(/\\/g, '/').replace(/\/+$/, '').toLowerCase();

export default function ExecutionPlan({ db, root }) {
  const [run, setRun] = useState(live.get);
  useEffect(() => live.subscribe(setRun), []);
  const active = root && normalize(run.projectPath) === normalize(root) && run.active;
  const running = active && run.steps.find((step) => step.state === 'run');
  const tasks = db ? mapOf(db) : {};
  const plan = db?.execution;
  const ids = [plan?.current, ...(plan?.next || [])].filter((id) => tasks[id] && tasks[id].status !== 'done');
  const current = plan?.current && tasks[plan.current]?.status !== 'done' ? tasks[plan.current] : null;
  const next = (ids || []).filter((id) => id !== current?.id);
  const candidate = !plan && db ? nextReadyTask(db) : null;
  const row = (id) => <li key={id}><b>{id}</b> {tasks[id].title}<br /><small>{stateOf(tasks[id], tasks)}</small></li>;

  return (
    <section className="blv-resume" aria-label="Исполнение СТРИМа" aria-live="polite">
      <b>{active ? 'СТРИМ выполняет' : 'Точка продолжения'}</b>
      {active && <p>{run.request}</p>}
      {active && <p>{running ? running.label : run.phase || 'Подготовка следующего шага'}</p>}
      {active && run.planned?.length > 0 && <><b>Следующие шаги</b><ol>{run.planned.map((label, index) => <li key={index}>{label}</li>)}</ol></>}
      {current && <><p>Текущая задача</p><ul>{row(current.id)}</ul></>}
      {next.length > 0 && <><p>Далее по плану</p><ol>{next.map(row)}</ol></>}
      {!plan && <p>План СТРИМа ещё не сохранён.</p>}
      {candidate && <p>Готова к старту по приоритету — {candidate.id} {candidate.title}</p>}
      {plan && !ids.length && <p>Открытых задач в сохранённом плане нет.</p>}
    </section>
  );
}
