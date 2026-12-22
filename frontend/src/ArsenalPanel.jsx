import { useState } from 'react';
import { abilities, domains, standards, tools, workflow } from './arsenalCatalog.js';
import { evidenceStatus, isaLevels, ramiHierarchy, ramiLayers, ramiPhases, reviewIndustrialProject, trainingProject } from './arsenal.js';
import FigmaCourseProgress from './FigmaCourseProgress';
import './ArsenalPanel.css';

const modes = [['workflow', 'Маршрут'], ['abilities', 'Компетенции'], ['architecture', 'Архитектура'], ['course', 'Обучение Figma']];
const byId = new Map(abilities.map(item => [item.id, item]));
const stepsById = new Map(workflow.map(step => [step.id, step]));
const scopeNames = { deferred: 'Добыча отложена', optional: 'Отдельный проектный профиль' };

export default function ArsenalPanel({ initialAbility, agents = [], skills = [], groups = [] }) {
  const [mode, setMode] = useState(initialAbility ? 'abilities' : 'workflow');
  const [activeStep, setActiveStep] = useState(workflow[0].id);
  const [selectedId, setSelectedId] = useState(initialAbility || 'A5');
  const [domain, setDomain] = useState('');
  const [query, setQuery] = useState('');
  const step = stepsById.get(activeStep);
  const term = query.trim().toLocaleLowerCase('ru');
  const shown = abilities.filter(item => (!domain || item.domain === domain)
    && (!term || [item.id, item.title, item.artifact, ...item.tools.map(id => tools[id]), ...item.actions]
      .join(' ').toLocaleLowerCase('ru').includes(term)));
  const selected = shown.find(item => item.id === selectedId) ?? shown[0];

  function openAbility(id) {
    setDomain('');
    setQuery('');
    setSelectedId(id);
    setMode('abilities');
  }

  return (
    <section className="arsenal" aria-labelledby="arsenal-title">
      <header className="arsenal-header">
        <div>
          <h3 id="arsenal-title">АРСЕНАЛ</h3>
          <p>Профиль разработки отраслевых систем</p>
        </div>
        <div className="arsenal-count"><strong>{abilities.length}</strong><span>компетенция</span></div>
      </header>
      <nav className="arsenal-tabs" aria-label="Разделы АРСЕНАЛА">
        {modes.map(([id, label]) => <button key={id} type="button" aria-pressed={mode === id} onClick={() => setMode(id)}>{label}</button>)}
      </nav>

      {mode === 'workflow' && (
        <>
          <div className="arsenal-section-head">
            <div><h4>{trainingProject.title}</h4><p>Учебная симуляция · маршрут для будущего прогона</p></div>
            <button type="button" className="arsenal-link" onClick={() => setMode('architecture')}>ISA-95 и RAMI 4.0 <span aria-hidden="true">↗</span></button>
          </div>
          <ol className="arsenal-steps">
            {workflow.map(item => (
              <li key={item.id}>
                <button type="button" className="arsenal-step" aria-pressed={activeStep === item.id} onClick={() => setActiveStep(item.id)}>
                  <strong>{item.title}</strong>
                  {item.deps.length > 0 && <span>После: {item.deps.map(id => stepsById.get(id).title).join(' и ')}</span>}
                </button>
              </li>
            ))}
          </ol>
          <article className="arsenal-detail" aria-live="polite">
            <h4>{step.title}</h4>
            <p>{step.output}</p>
            <div className="arsenal-chips">
              {step.uses.map(id => <button type="button" key={id} onClick={() => openAbility(id)}>{id} · {byId.get(id).title}</button>)}
            </div>
          </article>
          <details className="arsenal-scenarios">
            <summary>Сценарии приёмки</summary>
            <dl>{trainingProject.cases.map(item => <div key={item.id}><dt>{item.title}</dt><dd>{item.expected}</dd></div>)}</dl>
          </details>
        </>
      )}

      {mode === 'abilities' && (
        <>
          <div className="arsenal-filter">
            <label>Поиск<input type="search" value={query} onChange={event => setQuery(event.target.value)} placeholder="Код, навык или инструмент" /></label>
            <label>Домен<select value={domain} onChange={event => setDomain(event.target.value)}>
              <option value="">Все домены</option>
              {Object.entries(domains).map(([id, label]) => <option value={id} key={id}>{label}</option>)}
            </select></label>
          </div>
          <div className="arsenal-directory">
            <div className="arsenal-list" aria-label="Компетенции">
              {shown.map(item => (
                <button type="button" key={item.id} aria-pressed={selected?.id === item.id} onClick={() => setSelectedId(item.id)}>
                  <span>{item.id}</span>{item.title}
                </button>
              ))}
              {!shown.length && <p>По запросу ничего не найдено.</p>}
            </div>
            {selected && <Ability key={selected.id} item={selected} agents={agents} skills={skills} groups={groups} openAbility={openAbility} />}
          </div>
        </>
      )}

      {mode === 'course' && <FigmaCourseProgress agents={agents} openAbility={openAbility} />}
      {mode === 'architecture' && <Architecture />}
    </section>
  );
}

function Ability({ item, agents, skills, groups, openAbility }) {
  const agent = agents.find(role => role.id === item.role);
  const skill = skills.find(row => row.id === item.nativeSkill);
  const next = abilities.filter(candidate => candidate.deps.includes(item.id));
  return (
    <article className="arsenal-detail arsenal-ability" aria-label={item.title}>
      <div className="arsenal-section-head">
        <h4>{item.title}</h4>
        <span className="arsenal-tag">{evidenceStatus(item, { groups })}</span>
      </div>
      {scopeNames[item.scope] && <p>{scopeNames[item.scope]}</p>}
      <dl className="arsenal-facts">
        <div><dt>Агент</dt><dd>{agent?.name || item.role}{agent?.enabled === false && ' · выключен'}</dd></div>
        <div><dt>Инструменты</dt><dd>{item.tools.map(id => tools[id]).join(' · ')}</dd></div>
        {item.nativeSkill && <div><dt>Связанный навык</dt><dd>{skill?.name || item.nativeSkill}{skill?.enabled === false && ' · выключен'}</dd></div>}
      </dl>
      <h5>Действия</h5>
      <ul>{item.actions.map(action => <li key={action}>{action}</li>)}</ul>
      <h5>Результат</h5><p>{item.artifact}</p>
      <h5>Критерий проверки</h5><p>{item.check}</p>
      {[[item.deps, 'Зависит от'], [next.map(row => row.id), 'Открывает']].map(([ids, label]) => ids.length > 0 && (
        <div key={label}>
          <h5>{label}</h5>
          <div className="arsenal-chips">{ids.map(id => <button type="button" key={id} onClick={() => openAbility(id)}>{id} · {byId.get(id).title}</button>)}</div>
        </div>
      ))}
    </article>
  );
}

function Architecture() {
  const project = trainingProject;
  const [assetId, setAssetId] = useState('pump');
  const asset = project.assets.find(item => item.id === assetId);
  const type = project.assetTypes.find(item => item.id === asset.typeId);
  const issues = reviewIndustrialProject(project);
  return (
    <>
      <div className="arsenal-section-head">
        <div><h4>Архитектура учебного стенда</h4><p>Функции, обмен и координаты активов</p></div>
        <span className="arsenal-tag">{issues.length ? 'Паспорт требует уточнений' : 'Связи паспорта проверены'}</span>
      </div>
      {issues.length > 0 && <ul>{issues.map(issue => <li key={issue}>{issue}</li>)}</ul>}
      <div className="arsenal-architecture">
        <article className="arsenal-detail">
          <h4>ISA-95</h4>
          <ol className="arsenal-levels" start={0}>
            {isaLevels.map((label, index) => (
              <li key={label} data-in-use={project.functions.some(item => item.isa === index)}>
                <span>L{index}</span><div>{label}{project.functions.filter(item => item.isa === index).map(item => <small key={item.id}>{item.label}</small>)}</div>
              </li>
            ))}
          </ol>
          <p>Измерение L1 → мониторинг L2 · {project.exchanges[0].signals.length} сигнала из симулятора</p>
        </article>
        <article className="arsenal-detail">
          <h4>RAMI 4.0</h4>
          <div className="arsenal-chips" aria-label="Активы стенда">
            {project.assets.map(item => <button type="button" key={item.id} aria-pressed={item.id === assetId} onClick={() => setAssetId(item.id)}>{item.label}</button>)}
          </div>
          <dl className="arsenal-facts">
            <div><dt>Иерархия</dt><dd>{ramiHierarchy[asset.hierarchy]}</dd></div>
            <div><dt>Жизненный цикл</dt><dd>{ramiPhases[asset.kind][asset.phase]}</dd></div>
            <div><dt>Слои</dt><dd>{asset.layers.map(id => ramiLayers[id]).join(' · ')}</dd></div>
            <div><dt>Тип актива</dt><dd>{type?.label} · рев. {type?.revision}</dd></div>
            {asset.parentId && <div><dt>Родитель</dt><dd>{project.assets.find(item => item.id === asset.parentId).label}</dd></div>}
          </dl>
        </article>
      </div>
      <details className="arsenal-scenarios">
        <summary>Сигналы учебного обмена</summary>
        <dl>{project.exchanges[0].signals.map(item => (
          <div key={item.id}><dt>{item.id}</dt><dd>{project.assets.find(asset => asset.id === item.assetId).label} · {item.unit} · устаревание через {item.staleAfterMs / 1000} с</dd></div>
        ))}</dl>
      </details>
      <h4 className="arsenal-standards-title">Стандарты и применимость</h4>
      <div className="arsenal-standards">
        {standards.map(item => (
          <details key={item.id}>
            <summary><strong>{item.name}</strong><span>{item.use}</span></summary>
            <p>{item.detail}</p><p><a href={item.url} target="_blank" rel="noreferrer">Источник ↗</a></p>
          </details>
        ))}
      </div>
    </>
  );
}
