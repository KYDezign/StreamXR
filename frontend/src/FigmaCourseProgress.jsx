import { useCallback, useEffect, useState } from 'react';
import { invoke } from '@tauri-apps/api/core';
import { readKnowledge } from './readKnowledge.js';
import LessonJournal from './LessonJournal';
import LearningDynamics from './LearningDynamics';
import LiveLearningFlow from './LiveLearningFlow';
import { summarizeFigmaCourse } from './figmaCourseArsenal.js';

const evidenceLabels = { verified: 'Проверено в редакторе', source_only: 'Подтверждена цитата источника',
  conflicting: 'Наблюдения расходятся', contradicted: 'Опровергнуто проверкой',
  outdated: 'Нужна проверка новой версии', unverified: 'Недостаточно данных' };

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
  const [warning, setWarning] = useState('');
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  const [file, setFile] = useState('');
  const [sources, setSources] = useState(null);
  const [srcUrl, setSrcUrl] = useState('');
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
      invoke('study_sources_report').then(setSources).catch(() => {});
      timer = window.setTimeout(refresh, 4500);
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

  const course = report?.course;
  const overall = report?.overall;
  const practice = report?.practice;
  const fileKnown = Boolean(runtime?.fileUrl || course?.file);
  return <section className="arsenal arsenal-detail" aria-label="Обучение Figma">
    <div className="arsenal-section-head"><div><h4>Обучение Figma</h4>
      {!runtime?.activity && <p>{runtime?.message || course?.lastEvent || 'Ожидание данных курса'}</p>}</div>
      <div className="arsenal-chips">
        {fileKnown && <button type="button" disabled={busy} onClick={() => act('figma_course_show')}>Показать в Figma</button>}
        {runtime && <button type="button" disabled={busy} onClick={() => act(runtime.enabled ? 'figma_course_pause' : 'figma_course_start')}>
          {runtime.enabled ? 'Приостановить' : 'Изучай'}</button>}
      </div></div>
    {runtime && <label>Учебный файл Figma<input type="url" className="sc-input" value={file}
      placeholder="https://www.figma.com/design/…" onChange={event => setFile(event.target.value)} /></label>}
    <div className="arsenal-chips">
      <input type="url" className="sc-input" value={srcUrl} placeholder="https://… любой сайт для изучения"
        onChange={event => setSrcUrl(event.target.value)} />
      <button type="button" disabled={busy || !srcUrl.trim()} onClick={async () => {
        setBusy(true); setError('');
        try { await invoke('study_source_add', { url: srcUrl.trim() }); setSrcUrl(''); reload(); }
        catch (reason) { setError(String(reason)); } finally { setBusy(false); }
      }}>Добавить источник</button>
    </div>
    {sources && <details className="arsenal-scenarios" open>
      <summary>Источники знаний · ссылок {sources.counts?.sources ?? 0} · конспектов {sources.counts?.notes ?? 0}</summary>
      <dl>{(sources.sources ?? []).slice(0,80).map(item => <div key={item.url}>
        <dt>{item.title || item.url}</dt>
        <dd>{item.state}{item.diagnostic ? ' · ' + item.diagnostic : ''} · попыток {item.attempts} · {item.kind}</dd>
        <dd>{(sources.notes ?? []).filter(n => n.source === item.url).map(n => n.skill).join(' · ') || 'ещё не изучено'}</dd>
      </div>)}</dl>
    </details>}
    {sources?.attempts?.length > 0 && <details className="arsenal-scenarios" open>
      <summary>Практика в редакторе · попыток {sources.counts?.practice_attempts ?? 0}</summary>
      <dl>{sources.attempts.slice(0,20).map(item => <div key={item.id}>
        <dt>{item.technique} · {item.id}</dt>
        <dd>{item.state}{item.verdict ? ' · ' + item.verdict : ''}{item.diagnostic ? ' · ' + item.diagnostic : ''}</dd>
        <dd>{displayTime(item.updated_at)} · ревизия {item.revision}</dd>
      </div>)}</dl>
    </details>}
    {error && <p role="alert">{error}</p>}{warning && <p role="status">{warning}</p>}
    <LiveLearningFlow flow={runtime?.activity} enabled={runtime?.enabled} />
    {report?.analytics && <LearningDynamics {...report.analytics} agents={agents} lessons={report.lessons || []}
      openAbility={openAbility} onShow={attemptId => act('figma_course_show', {attemptId})} />}
    {Object.values(report?.reviewCounts ?? {}).some(count => count > 0) && <div className="course-metrics" aria-label="Очередь проверки">
      {(report.reviewCounts.ready ?? 0) > 0 && <span>Готовы к отправке <b>{report.reviewCounts.ready}</b></span>}
      <span>В очереди <b>{report.reviewCounts.queued ?? 0}</b></span>
      <span>У наставника <b>{report.reviewCounts.reviewing ?? 0}</b></span>
      {(report.reviewCounts.revise ?? 0) > 0 && <span>Получены замечания <b>{report.reviewCounts.revise}</b></span>}
      {(report.reviewCounts.needs_attention ?? 0) > 0 && <span>Проверка прервалась <b>{report.reviewCounts.needs_attention}</b></span>}
    </div>}
    {report?.lessons?.length > 0 && <LessonJournal lessons={report.lessons} current={practice?.attemptId} busy={busy}
      onShow={attemptId => act('figma_course_show', { attemptId })}
      onRetry={(attemptId,revision) => act('figma_course_retry_review', { attemptId, revision })}
      onOpenSource={url => act('figma_course_open_source', { url })} />}
    {overall && <>
      <p><strong>{overall.label}</strong> · подтверждено {overall.confirmed} из {overall.total} компетенций профиля Middle</p>
      <p>{course.current?.title || course.lastEvent} · {displayTime(course.updatedAt)}</p>
      <div className="course-metrics">
        <span><b>{course.discovered}</b> файлов Community</span>
        <span><b>{report.totalTopics}</b> конспектов</span>
        <span><b>{course.mastered}</b> принято практических работ</span>
      </div>
      {practice?.detail && <p><strong>Практика в редакторе</strong> · {practice.detail}
        {evidenceLabels[practice.verdict?.status || practice.verdict] && ' · ' + evidenceLabels[practice.verdict?.status || practice.verdict]}</p>}
      <ul className="arsenal-course-abilities">{report.abilities.map(item =>
        <li key={item.id}><button type="button" className="arsenal-link" onClick={() => openAbility(item.id)}>{item.id} · {item.title}</button>
          <span>{item.confirmed ? item.level : 'Ожидает практики'}{item.research != null && ' · материалов ' + item.research}</span></li>)}</ul>
      {report.topics.length > 0 && <details className="arsenal-scenarios">
        <summary>Последние темы и критерии проверки</summary>
        <dl>{report.topics.map(note => <div key={note.source}><dt>{note.skill}</dt><dd>{note.criterion}</dd>
          <dd>{evidenceLabels[note.verification || 'source_only']} · {note.abilityIds.join(' · ') || 'Требует классификации'}</dd></div>)}</dl>
      </details>}
    </>}
  </section>;
}
