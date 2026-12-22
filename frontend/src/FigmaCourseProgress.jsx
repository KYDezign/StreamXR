import { useCallback, useEffect, useState } from 'react';
import { invoke } from '@tauri-apps/api/core';
import { readKnowledge } from './readKnowledge.js';
import LessonJournal from './LessonJournal';
import LearningDynamics from './LearningDynamics';
import LiveLearningFlow from './LiveLearningFlow';
import LearningPanel from './LearningPanel';
import { summarizeFigmaCourse } from './figmaCourseArsenal.js';
import './LearningPanel.css';

async function reportData() {
  const [courseRead, registry, theory] = await Promise.allSettled([
    readKnowledge('learning/figma-course-input.json', null),
    readKnowledge('learning/arsenal-assessments.json', []),
    invoke('study_control_status'),
  ]);
  if ([courseRead,registry,theory].every(result => result.status === 'rejected')) throw new Error('Журналы обучения недоступны');
  const raw = courseRead.status === 'fulfilled' ? courseRead.value : null;
  const records = registry.status === 'fulfilled' && Array.isArray(registry.value) ? registry.value : [];
  const analytics = {activity:raw?.learningActivity ?? null, records, control:theory.status === 'fulfilled' ? theory.value : null,
    partial:[courseRead,registry,theory].some(result=>result.status === 'rejected')};
  if (!raw) {
    const previous = await readKnowledge('learning/figma-course.json', null).catch(()=>null);
    return {...previous,analytics};
  }
  const report = summarizeFigmaCourse(raw.topics, records);
  report.abilities.forEach(item => { item.research = raw.assignments?.[item.id] ?? null; });
  return { ...report, analytics, course:raw.course, lessons:raw.lessons ?? [], reviewCounts:raw.reviewCounts ?? {}, practice:raw.practice, verification:raw.verification, totalTopics:raw.totalTopics };
}

function displayTime(value) {
  const date = new Date(value);
  return value && Number.isFinite(date.getTime()) ? date.toLocaleString('ru-RU') : '—';
}

export default function FigmaCourseProgress({ openAbility, agents = [] }) {
  const [report, setReport] = useState(null);
  const [runtime, setRuntime] = useState(null);
  const [sources, setSources] = useState(null);
  const [lessonData, setLessonData] = useState(null);
  const [trace, setTrace] = useState(null);
  const [context, setContext] = useState(null);
  const [arch, setArch] = useState(null);
  const [plans, setPlans] = useState(null);
  const [briefs, setBriefs] = useState(null);
  const [placeOptions, setPlaceOptions] = useState(null);
  const [warning, setWarning] = useState('');
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  const [file, setFile] = useState('');
  const [consent, setConsent] = useState('');
  const [revision, setRevision] = useState(0);
  const reload = useCallback(() => setRevision(value => value + 1), []);

  useEffect(() => {
    let closed = false, timer;
    async function refresh() {
      const [data, running] = await Promise.allSettled([reportData(), invoke('figma_course_runtime')]);
      if (closed) return;
      if (data.status === 'fulfilled') setReport(data.value);
      setWarning(data.status === 'rejected' ? 'Не удалось обновить учебный журнал.' : '');
      if (running.status === 'fulfilled') setRuntime(running.value);
      /* Учебные процессы выключены. */
      invoke('study_sources_report').then(v => { if (!closed) setSources(v); }).catch(() => {});
      invoke('lesson_report').then(v => { if (!closed) setLessonData(v); }).catch(() => {});
      invoke('learning_trace').then(v => { if (!closed) setTrace(v); }).catch(() => {});
      invoke('learning_context').then(v => { if (!closed) setContext(v); }).catch(() => {});
      invoke('study_plan_list').then(v => { if (!closed) setPlans(v); }).catch(() => {});
      invoke('study_brief_list').then(v => { if (!closed) setBriefs(v); }).catch(() => {});
      invoke('core_architecture').then(v => { if (!closed) setArch(v); }).catch(() => {});
      timer = window.setTimeout(refresh, 5000);
    }
    void refresh();
    return () => { closed = true; window.clearTimeout(timer); };
  }, [revision]);

  async function act(command, args = {}) {
    setBusy(true); setError('');
    try {
      await invoke(command, command === 'figma_course_start' && file.trim() ? { fileUrl:file.trim() } : args);
      setFile(''); reload();
    } catch (reason) { setError(String(reason)); }
    finally { setBusy(false); }
  }

  async function openLink(url) {
    if (!url) return;
    setBusy(true); setError(''); setConsent(''); setWarning('');
    try {
      const r = await invoke('learning_open', { url });
      if (r.needsConsent) setConsent(url);
      else if (r.opened === 'plugin') setWarning('Открыто через плагин' + (r.node ? ' · слой ' + r.node : ''));
      else if (r.opened === 'desktop') setWarning('Figma Desktop запущен' + (r.node ? ' · слой ' + r.node : '') + '. Мост не был подключён: ' + (r.pluginError || ''));
    } catch (reason) { setError(String(reason)); }
    finally { setBusy(false); }
  }

  const running = Boolean(runtime?.enabled);
  const hasWork = Boolean(runtime?.activity);
  const course = report?.course;
  const overall = report?.overall;

  return <section className="arsenal arsenal-detail sx-learn" aria-label="Обучение">
    <div className="sx-head">
      <h4>Обучение редакторам</h4>
      <span className={'sx-state ' + (running ? 'is-run' : 'is-idle')}>
        <i />{running ? (hasWork ? 'Идёт обучение' : 'Курс включён') : 'Ожидает запуска'}
      </span>
      <div className="sx-spacer" />
      {course?.file && <button className="sx-btn" disabled={busy} onClick={() => act('figma_course_show')}>Показать в Figma</button>}
      <button className={'sx-btn' + (running ? '' : ' is-primary')} disabled={busy || (!running && !file.trim() && !course?.file)}
        onClick={() => act(running ? 'figma_course_pause' : 'figma_course_start')}>
        {running ? 'Приостановить' : 'Изучай'}
      </button>
    </div>

    <div className="sx-field">
      <label htmlFor="sx-file">Учебный файл Figma · где проходит практика</label>
      <input id="sx-file" className="sx-input" type="url" value={file}
        placeholder="https://www.figma.com/design/…" onChange={e => setFile(e.target.value)} />
    </div>

    {error && <div className="sx-err" role="alert">{error}</div>}
    {warning && <div className="sx-note" role="status" style={{color:'#2fe0cd'}}>{warning}</div>}
    {consent && <div className="sx-consent">
      <span>Figma Desktop не обнаружен. Открыть эту ссылку в браузере?</span>
      <button className="sx-btn is-sm" disabled={busy} onClick={async () => {
        const u = consent; setConsent(''); setBusy(true);
        try { await invoke('learning_open_browser', { url: u }); } catch (e) { setError(String(e)); }
        finally { setBusy(false); }
      }}>Открыть в браузере</button>
      <button className="sx-btn is-ghost is-sm" onClick={() => setConsent('')}>Отмена</button>
    </div>}

    <LiveLearningFlow flow={runtime?.activity} enabled={runtime?.enabled} />

    <LearningPanel lessons={lessonData} sources={sources} trace={trace} context={context} arch={arch} plans={plans} busy={busy} briefs={briefs} placeOptions={placeOptions} onBriefCreate={(title, url, material) => act('study_brief_create', { title, url, material })} onBriefPlace={(briefId, fileKey, pageId, pageName, dsKey, dsName) => act('study_brief_place', { briefId, fileKey, pageId, pageName, dsKey, dsName })} onBriefStart={briefId => act('study_brief_start', { briefId })} onLoadPlaces={async fileKey => { setBusy(true); try { setPlaceOptions(await invoke('study_place_options', { fileKey })); } catch (e) { setError(String(e)); } finally { setBusy(false); } }} onKickstart={() => act('learning_kickstart')} onPromote={() => act('learning_promote_targets')} onRoute={() => act('learning_route_passages')}
      onOpen={openLink}
      onShow={id => act('figma_course_show', { attemptId: id })}
      onReview={(source, skill, decision) => act('lesson_review', { source, skill, decision, note: 'решение оператора' })}
      onAddSource={url => act('study_plan_create', { url })}
      onPlanStart={id => act('study_plan_start', { planId: id })}
      onSubscribe={url => act('study_subscribe', { url })}
      onCheckUpdates={() => act('study_check_updates')} />

    {report?.analytics && <LearningDynamics {...report.analytics} agents={agents} lessons={report.lessons || []}
      openAbility={openAbility} onShow={attemptId => act('figma_course_show', {attemptId})} />}

    {report?.lessons?.length > 0 && <LessonJournal lessons={report.lessons} current={report?.practice?.attemptId} busy={busy}
      onShow={attemptId => act('figma_course_show', { attemptId })}
      onRetry={(attemptId,revision) => act('figma_course_retry_review', { attemptId, revision })}
      onOpenSource={openLink} />}

    {overall && <div className="sx-card">
      <div className="sx-card-title">{overall.label} · подтверждено {overall.confirmed} из {overall.total}</div>
      <div className="sx-card-sub">{course?.current?.title || course?.lastEvent} · {displayTime(course?.updatedAt)}</div>
      <ul className="arsenal-course-abilities">{report.abilities.map(item =>
        <li key={item.id}><button type="button" className="arsenal-link" onClick={() => openAbility(item.id)}>{item.id} · {item.title}</button>
          <span>{item.confirmed ? item.level : 'Ожидает практики'}{item.research != null && ' · материалов ' + item.research}</span></li>)}</ul>
    </div>}
  </section>;
}