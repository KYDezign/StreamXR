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
  const [srcLimit, setSrcLimit] = useState(6);
  const [lessonData, setLessonData] = useState(null);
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
      invoke('lesson_report').then(setLessonData).catch(() => {});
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
    <div style={{display:'flex',gap:8,alignItems:'center',flexWrap:'wrap',margin:'10px 0'}}>
      <input type="url" className="sc-input" style={{flex:'1 1 340px',minWidth:240}} value={srcUrl}
        placeholder="https://… документация любого редактора"
        onChange={event => setSrcUrl(event.target.value)} />
      <button type="button" disabled={busy || !srcUrl.trim()} onClick={async () => {
        setBusy(true); setError('');
        try { await invoke('study_source_add', { url: srcUrl.trim() }); setSrcUrl(''); reload(); }
        catch (reason) { setError(String(reason)); } finally { setBusy(false); }
      }}>Добавить источник</button>
      <button type="button" onClick={() => setSrcLimit(value => value + 6)}>Показать больше</button>
    </div>
            {lessonData && (lessonData.requests ?? []).length > 0 && <section style={{border:'1px solid rgba(255,255,255,.16)',borderRadius:10,padding:10,marginBottom:12}}>
      <strong>Требует твоей проверки</strong>
      <span style={{fontSize:12,opacity:.75}}> · механического экзамена для этих приёмов нет, вердикт выносишь ты или внешнее ИИ</span>
      <div style={{display:'grid',gap:8,marginTop:8}}>
        {(lessonData.requests ?? []).filter(r => !(lessonData.reviews ?? []).some(v => v.source === r.source)).slice(0,10).map(r => <article key={r.source} style={{borderTop:'1px solid rgba(255,255,255,.08)',paddingTop:6,fontSize:12}}>
          <div style={{fontWeight:600}}>{r.skill}</div>
          {r.exercise && <div style={{opacity:.8}}>{r.exercise}</div>}
          {r.source && <button type="button" className="arsenal-link" style={{fontSize:12,padding:0,textAlign:'left'}} onClick={() => act('figma_course_open_source', { url: r.source })}>{r.source}</button>}
          <div style={{display:'flex',gap:8,marginTop:4}}>
            <button type="button" disabled={busy} onClick={() => act('lesson_review', { source: r.source, skill: r.skill, decision: 'approved', note: 'подтверждено человеком' })}>Подтверждаю</button>
            <button type="button" disabled={busy} onClick={() => act('lesson_review', { source: r.source, skill: r.skill, decision: 'rejected', note: 'не подтверждено человеком' })}>Не подтверждено</button>
          </div>
        </article>)}
      </div>
      {(lessonData.reviews ?? []).length > 0 && <div style={{fontSize:12,marginTop:8,opacity:.8}}><b>Твои решения:</b> {lessonData.reviews.map(v => v.skill + ' · ' + (v.decision === 'approved' ? 'подтверждено' : 'отклонено')).join('; ')}</div>}
    </section>}
{lessonData && <section style={{border:'1px solid rgba(255,255,255,.16)',borderRadius:10,padding:10,marginBottom:12}}>
      <strong>Урок · изучение и результат</strong>
      <span style={{fontSize:12,opacity:.75}}> · принято при 100%: {lessonData.accepted} из {lessonData.total}</span>
      {(lessonData.lessons ?? []).slice(0,6).map(item => <article key={item.id} style={{borderTop:'1px solid rgba(255,255,255,.08)',marginTop:8,paddingTop:6,fontSize:12}}>
        <div><b>{item.technique}</b> · {item.score?.percent ?? 0}% ({item.score?.passed ?? 0}/{item.score?.total ?? 0}) · {item.id}</div>
          {item.score?.complete && item.state !== 'passed' && <button type="button" disabled={busy} onClick={() => act('lesson_accept', { attemptId: item.id })}>Принять при 100%</button>}
        {item.source && <button type="button" className="arsenal-link" style={{fontSize:12,padding:0}} onClick={() => act('figma_course_open_source',{url:item.source})}>{item.source}</button>}
        {(item.score?.todo ?? []).length > 0 && <div><b>Что нужно сделать:</b> {item.score.todo.map(r => r.title + ': нужно ' + r.expected + ', сейчас ' + r.actual).join('; ')}</div>}
        {(item.score?.criteria ?? []).length > 0 && <details><summary style={{cursor:'pointer'}}>Критерии урока</summary><ul style={{margin:'4px 0 0 16px',padding:0}}>{item.score.criteria.map(r => <li key={r.id}>{r.ok ? '✓' : '✗'} {r.title}: {r.expected} → {r.actual}</li>)}</ul></details>}
      </article>)}
      {(lessonData.experience ?? []).length > 0 && <div style={{fontSize:12,marginTop:8}}><b>Что узнано:</b> {lessonData.experience.map(r => r.technique + ' · ' + r.finding + ' (' + r.confirmations + ')').join('; ')}</div>}
    </section>}
{sources && (() => {
      const list = sources.sources ?? [];
      const notes = sources.notes ?? [];
      const attempts = sources.attempts ?? [];
      const editorOf = value => {
        const host = String(value).replace(/^https?:\/\//, '').split('/')[0].toLowerCase();
        if (host.endsWith('figma.com')) return 'Figma';
        if (host.endsWith('blender.org')) return 'Blender';
        if (host.endsWith('epicgames.com')) return 'Unreal Engine';
        if (host.endsWith('microsoft.com')) return 'Office';
        return host || 'Прочее';
      };
      const groups = {};
      list.forEach(item => { const key = editorOf(item.url); if (!groups[key]) groups[key] = []; groups[key].push(item); });
      return <div style={{display:'grid',gap:14}}>
        {Object.keys(groups).sort().map(name => {
          const rows = groups[name];
          const learned = rows.filter(row => notes.some(note => note.source === row.url)).length;
          const failed = rows.filter(row => row.state === 'unavailable').length;
          return <section key={name} style={{border:'1px solid rgba(255,255,255,.14)',borderRadius:10,padding:'10px 12px'}}>
            <header style={{display:'flex',justifyContent:'space-between',alignItems:'baseline',gap:12,flexWrap:'wrap'}}>
              <strong style={{fontSize:15}}>{name}</strong>
              <span style={{fontSize:12,opacity:.7}}>источников {rows.length} · изучено {learned} · недоступно {failed}</span>
            </header>
            <div style={{display:'grid',gap:10,marginTop:10}}>
              {rows.slice(0, srcLimit).map(item => {
                const itemNotes = notes.filter(note => note.source === item.url);
                const itemAttempts = attempts.filter(row => row.source === item.url);
                return <article key={item.url} style={{borderTop:'1px solid rgba(255,255,255,.08)',paddingTop:8}}>
                  <div style={{display:'flex',justifyContent:'space-between',gap:10,flexWrap:'wrap'}}>
                    <span style={{fontWeight:600}}>{item.title || item.url}</span>
                    <span style={{fontSize:12,opacity:.75}}>{item.state}</span>
                  </div>
                  <button type="button" className="arsenal-link" style={{fontSize:12,padding:0,textAlign:'left'}}
                    onClick={() => act('figma_course_open_source', { url: item.url })}>{item.url}</button>
                  {item.diagnostic && <div style={{fontSize:12,opacity:.7}}>Причина: {item.diagnostic}</div>}
                  <div style={{fontSize:12,marginTop:5}}><b>Темы к изучению:</b> {itemNotes.length ? itemNotes.map(note => note.skill).join(' · ') : 'не выделены'}</div>
                  {itemNotes.map(note => <div key={note.source + note.skill} style={{fontSize:12,opacity:.8}}>
                    {note.skill} · {note.level}{note.criterion ? ' · проверка: ' + note.criterion : ''}</div>)}
                  <div style={{fontSize:12,marginTop:5}}><b>Практика:</b> {itemAttempts.length ? '' : 'попыток нет'}</div>
                  {itemAttempts.map(row => <div key={row.id} style={{display:'flex',gap:8,alignItems:'center',flexWrap:'wrap',fontSize:12}}>
                    <span>{row.technique} · {row.state}{row.verdict ? ' · ' + row.verdict : ''}</span>
                    <button type="button" className="arsenal-link" disabled={busy}
                      onClick={() => act('figma_course_show', { attemptId: row.id })}>Показать в Figma</button>
                  </div>)}
                </article>;
              })}
            </div>
            {rows.length > srcLimit && <div style={{fontSize:12,opacity:.65,marginTop:8}}>показано {srcLimit} из {rows.length}</div>}
          </section>;
        })}
      </div>;
    })()}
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
