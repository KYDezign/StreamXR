
import RoyAvatar from './RoyAvatar';
import { useEffect, useMemo, useState } from 'react';
import { invoke } from '@tauri-apps/api/core';
import { listen } from '@tauri-apps/api/event';
import { LEVELS, LEVEL_MEANING, PROFILES, describeScope, reviewStats } from './maturity';
import './MaturityOverview.css';

const STATUS = {
  queued: 'В очереди', running: 'Контроль идёт', blocked: 'Нужна корректировка',
  passed: 'Две серии без ошибок',
};

function useProgress() {
  const [data, setData] = useState({ study: null, control: null, records: [], notes: [], ready: false });
  useEffect(() => {
    let open = true;
    async function readKnowledge() {
      const topics = ['figma', 'unreal', 'blender', 'word', 'powerpoint'];
      const [asset, notes] = await Promise.all([
        invoke('sx_knowledge_read', { path: 'learning/arsenal-assessments.json' }).catch(() => null),
        Promise.all(topics.map(async (id) => {
          const note = await invoke('sx_knowledge_read', { path: 'learning/editors/' + id + '.md' }).catch(() => null);
          const content = note?.content || '';
          return { id, reviewed: content.includes('## Проверка наставника'),
            references: (content.match(/^- \[.*\]\(https?:\/\/.+\)$/gmu) || []).length };
        })),
      ]);
      let records = [];
      try {
        const value = JSON.parse(asset?.content || '[]');
        if (Array.isArray(value)) records = value;
      } catch { /* Файл оценки доступен в библиотеке. */ }
      if (open) setData((current) => ({ ...current, records, notes }));
    }
    function refresh() {
      return Promise.all([invoke('study_status'), invoke('study_control_status')]).then(([study, control]) => {
        if (open) setData((current) => ({ ...current, study, control, ready: true }));
      }).catch(() => {});
    }
    void readKnowledge();
    void refresh();
    const listener = listen('streamxr-work-event', ({ payload }) => {
      if (payload?.study && (payload.type === 'checkpoint' || payload.type === 'request' || payload.type === 'work_call_finish')) {
        void refresh();
      }
    });
    const timer = window.setInterval(refresh, 4500);
    return () => {
      open = false;
      window.clearInterval(timer);
      listener.then((detach) => detach()).catch(() => {});
    };
  }, []);
  return data;
}

function SkillDetail({ assessment }) {
  return (
    <ul className="mo-skills">
      {assessment.items.map((skill) => (
        <li key={skill.id}>
          <div><strong>{skill.title}</strong><span>{skill.proof ? LEVELS[skill.level] : 'Ждёт испытания'}</span></div>
          {skill.proof ? <p>{skill.proof.observation} · {skill.proof.artifact}</p> : <p>{skill.check}</p>}
        </li>
      ))}
    </ul>
  );
}

function AgentList({ agents, profile, records, controlItems, onNavigate }) {
  const [filter, setFilter] = useState('');
  const [all, setAll] = useState(false);
  const rows = useMemo(() => agents.map((agent) => ({
    agent, result: describeScope(profile, records, agent.id),
    tested: reviewStats(controlItems.flatMap(({ attempts }) => attempts || []).filter(({ actor }) => actor === agent.id)),
  })).filter((row) => row.result.items.length || row.tested.total || all)
    .sort((a, b) => b.result.items.length - a.result.items.length
      || a.agent.name.localeCompare(b.agent.name, 'ru')), [agents, all, profile, records, controlItems]);
  const shown = rows.filter(({ agent }) => (agent.name + ' ' + agent.id).toLowerCase().includes(filter.toLowerCase()));
  return (
    <section className="mo-card">
      <div className="mo-card-head"><h3>Навыки агентов</h3><button type="button" onClick={() => onNavigate('agents')}>Реестр</button></div>
      <p className="mo-muted">Покрытие роли по Арсеналу</p>
      <input className="mo-search" value={filter} onChange={(event) => setFilter(event.target.value)} placeholder="Найти агента" aria-label="Найти агента" />
      {shown.slice(0, all || filter ? undefined : 5).map(({ agent, result, tested }) => (
        <details key={agent.id} className="mo-row">
          <summary>
            <strong><RoyAvatar id={agent.id} size={24} />{agent.name}</strong>
            <span>{result.items.length ? result.assessed + ' из ' + result.items.length : 'Без назначений из Арсенала'}</span>
          </summary>
          {result.items.length > 0 && <p className="mo-agent-level">{LEVELS[result.level]} · {result.coverage}% целевого профиля</p>}
          {tested.total > 0 && <p className="mo-agent-level">{tested.correct}/{tested.total} верных ответов в теории</p>}
          <SkillDetail assessment={result} />
        </details>
      ))}
      {!shown.length && <p className="mo-muted">Подходящих ролей пока нет.</p>}
      <button className="mo-link" type="button" onClick={() => setAll((value) => !value)}>{all ? 'Роли с назначениями' : 'Все агенты'}</button>
    </section>
  );
}

function References({ study, notes, onNavigate }) {
  return (
    <details className="mo-subsection">
      <summary>Справочники</summary>
      {(study?.items || []).map((item) => {
        const note = notes.find(({ id }) => id === item.id);
        return <div key={item.id} className="mo-quality-row">
          <strong>{item.title}</strong>
          <span>{note?.references ? note.references + ' источника' : 'Источники собираются'}</span>
          {note?.reviewed && <small>Есть замечания наставника</small>}
        </div>;
      })}
      <button className="mo-link" type="button" onClick={() => onNavigate('knowledge')}>Открыть библиотеку</button>
    </details>
  );
}

export default function MaturityOverview({ agents, models, skills, scope, onNavigate, onOpenWork }) {
  const { study, control, records, notes, ready } = useProgress();
  const [profile, setProfile] = useState('middle');
  const [error, setError] = useState('');
  const [launching, setLaunching] = useState(false);
  const overview = describeScope(profile, records);
  const controlItems = control?.items || [];
  const cleared = controlItems.filter(({ state }) => state === 'passed').length;
  const current = controlItems.find(({ state }) => state === 'running') || controlItems.find(({ state }) => state === 'blocked');
  const attempts = reviewStats(controlItems.flatMap(({ attempts }) => attempts || []));
  const sourceReady = study?.items.length && study.items.every(({ status }) => status === 'checked');
  const shouldStart = ready && sourceReady && (!control || controlItems.some(({ state }) => state === 'blocked'));
  const subject = controlItems.find(({ state }) => state === 'running')
    || (study?.items || []).find(({ status }) => status === 'running');

  async function startControl() {
    setError('');
    setLaunching(true);
    try {
      await invoke('study_control_start', { project: scope.project, projectId: scope.projectId, model: scope.model || study?.model || '' });
      onOpenWork();
    } catch (failure) {
      setError(String(failure));
    } finally { setLaunching(false); }
  }

  return (
    <div className="mo">
      <section className="mo-hero" aria-label="Уровень СТРИМа">
        <div>
          <h3>Уровень СТРИМа</h3>
          <div className="mo-level">{overview.level ? LEVELS[overview.level] : 'Основа'}</div>
          <p>{LEVEL_MEANING[overview.level || 0]}</p>
          <div className="mo-ladder" aria-label="Шкала Арсенала">
            {LEVELS.map((label, index) => <span key={label} aria-current={index === (overview.level || 0)}>{index} {label}</span>)}
          </div>
        </div>
        <div className="mo-metrics">
          <label>Целевой профиль
            <select value={profile} onChange={(event) => setProfile(event.target.value)}>
              {PROFILES.map(({ id, label }) => <option value={id} key={id}>{label}</option>)}
            </select>
          </label>
          <div><span>Практика подтверждена</span><strong>{overview.assessed} из {overview.items.length}</strong></div>
          <div><span>Соответствие цели</span><strong>{overview.coverage}%</strong></div>
          <div title="Компетенции, которым до целевого уровня не хватает двух ступеней или больше"><span>Значимые пробелы</span><strong>{overview.gaps}</strong></div>
        </div>
      </section>

      <section className="mo-card mo-now">
        <div className="mo-card-head">
          <div><h3>Обучение сейчас</h3><p className="mo-muted">{subject?.title || (cleared ? 'Базовые темы' : 'Чтение и контрольные случаи')}</p></div>
          <div className="mo-actions">
            {scope?.project === 'StreamXR' && shouldStart && <button type="button" disabled={launching} onClick={startControl}>{current?.state === 'blocked' ? 'Повторить контроль' : 'Запустить контроль'}</button>}
            <button type="button" onClick={onOpenWork}>Ход работы</button>
          </div>
        </div>
        <div className="mo-summary">
          <span><strong>{cleared} из 5</strong> базовых тем с чистыми сериями</span>
          <span>{overview.next && <>Главный пробел ядра <strong>{overview.next.title}</strong></>}</span>
        </div>
        {current && <p className="mo-muted">{STATUS[current.state]} · {current.attempts.at(-1)?.explanation || current.title}</p>}
        {error && <p role="alert">{error}</p>}
        {controlItems.length > 0 && <details className="mo-subsection">
          <summary>Прогоны по направлениям</summary>
          {controlItems.map((item) => <div key={item.id} className="mo-quality-row">
            <strong>{item.title}</strong><span>{STATUS[item.state]}</span>
            <small>{item.attempts.length > 0 ? item.attempts.length + ' серий' : 'Ожидает запуска'}</small>
          </div>)}
        </details>}
      </section>

      <div className="mo-columns">
        <AgentList {...{ agents, profile, records, controlItems, onNavigate }} />
        <section className="mo-card">
          <div className="mo-card-head"><h3>Модели и справочники</h3></div>
          <div className="mo-quality-row">
            <strong>{control?.model || 'Локальная модель'}</strong>
            <span>{attempts.total ? attempts.correct + '/' + attempts.total + ' верных ответов' : 'Ожидает контрольных прогонов'}</span>
            {attempts.rounds > 0 && <small>{attempts.rounds} серий · теория редакторов</small>}
          </div>
          <details className="mo-subsection">
            <summary>Модели в реестре</summary>
            {models.map((model) => <div key={model.provider + model.id} className="mo-quality-row">
              <strong>{model.id}</strong><span>{model.id === control?.model && attempts.total ? attempts.correct + '/' + attempts.total : 'Контрольная выборка отсутствует'}</span>
            </div>)}
            <button className="mo-link" type="button" onClick={() => onNavigate('models')}>Открыть модели</button>
          </details>
          <References {...{ study, notes, onNavigate }} />
          <p className="mo-muted mo-library-count">В библиотеке {skills.filter(({ enabled }) => enabled).length} включённых навыков</p>
        </section>
      </div>
    </div>
  );
}
