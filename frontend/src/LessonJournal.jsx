import './LessonJournal.css';
import { useState } from 'react';

const labels = {
  passed:'Принято наставником', review_ready:'Работа готова к отправке наставнику', awaiting_mentor:'Проверка наставника', needs_attention:'Проверка приостановлена',
  locally_verified:'Свойства проверены в Figma', waiting_for_model:'Ожидание модели', model_pending:'Подготовка задания',
  waiting_for_bridge:'Ожидание Figma', apply_queued:'Создание в Figma', observe_queued:'Измерение макета',
  contradicted:'Измерения расходятся', unverified:'Недостаточно измерений',
};
const names = {auto_layout:'Направление макета', padding:'Внутренние отступы', spacing:'Расстояние и размер',
  text_identity:'Тот же текстовый слой', text_bounds:'Границы подписи', text_reflow:'Перенос текста',
  explanation:'Объяснение ученика', native_grid:'Сетка Figma', variable:'Общая переменная', bindings:'Связи со слоями', propagation:'Обновление цвета', span:'Размещение по колонкам', responsive:'Изменение ширины'};

const sourceStates = {
  pending:'Исходный материал ожидает проверки.',
  not_listed:'Отдельное задание автора в проверенном материале не найдено.',
  file_not_inspected:'Проверено описание Community. Задания внутри файла ещё не прочитаны.',
  unavailable:'Содержимое исходного материала сейчас недоступно.',
};

function LessonSource({ lesson, onOpen }) {
  const author = lesson.authorAssignment || {status:'pending'};
  return <section className="lesson-source">
    <div className="lesson-result-head"><h5>Исходный материал</h5>
      <button type="button" onClick={() => onOpen(author.locator || lesson.source)}>{lesson.sourceTitle || 'Открыть источник'} ↗</button></div>
    {lesson.sourceQuote && <blockquote lang="en">{lesson.sourceQuote}</blockquote>}
    {author.status === 'found' ? <div><b>{author.title || 'Задание автора'}</b>
      <ol>{author.steps?.map((step,index) => <li key={index}>{step.text}{step.excerpted && '…'}</li>)}</ol></div>
      : <p>{sourceStates[author.status] || 'Авторское задание пока не проверено.'}</p>}
  </section>;
}

const formatNumber = new Intl.NumberFormat('ru-RU', { maximumFractionDigits:2 });
function size(value) { return Number.isFinite(value) ? formatNumber.format(value) : '—'; }

function LayerComparison({ frame }) {
  const planned = frame.plannedLayers || [];
  if (!planned.length) return null;
  const measured = new Map(frame.children.map(layer => [layer.name,layer]));
  return <details className="lesson-comparison"><summary>План и измерения слоёв · {frame.width} px</summary>
    <div className="lesson-table-wrap"><table><caption>Ширина × высота, px</caption>
      <thead><tr><th>Слой</th><th>План</th><th>Figma</th><th>Разница</th></tr></thead>
      <tbody>{planned.map(layer => {
        const actual = measured.get(layer.name);
        const dw = actual ? actual.width-layer.width : null;
        const dh = actual ? actual.height-layer.height : null;
        const same = Number.isFinite(dw) && Number.isFinite(dh) && Math.abs(dw)<=0.08 && Math.abs(dh)<=0.08;
        return <tr key={layer.name}><th scope="row">{layer.name}</th><td>{size(layer.width)} × {size(layer.height)}</td>
          <td>{actual ? size(actual.width)+' × '+size(actual.height) : 'Нет замера'}</td>
          <td>{actual ? (same ? 'Совпало' : size(dw)+' × '+size(dh)) : '—'}</td></tr>;
      })}</tbody></table></div></details>;
}

function ReflowObservation({ frame }) {
  const label = frame.children[0];
  return <div className="lesson-measure"><h5>Карточка {size(frame.width)} × {size(frame.height)} px</h5>
    {label && <p>Подпись {size(label.width)} × {size(label.height)} px · высота строки {size(label.lineHeight)} px</p>}
    {label?.characters && <details><summary>Текст из Figma</summary><p>{label.characters}</p></details>}
  </div>;
}

function VariableObservation({ frame, spec }) {
  const expected = frame.stage === 'changed' ? spec.secondColor : spec.initialColor;
  return <div className="lesson-measure"><h5>{frame.stage === 'changed' ? 'После смены значения' : 'Исходное значение'}</h5>
    <p>План {expected} · Figma {frame.value}</p>
    <ul>{frame.children.map(c => <li key={c.name}>
      <span className="lesson-swatch" style={{backgroundColor:/^#[0-9a-f]{6}$/i.test(c.resolvedColor) ? c.resolvedColor : 'transparent'}} />
      {c.name} · {c.resolvedColor || 'Цвет ожидает проверки'} · {c.aliasId && c.aliasId === frame.variableId ? 'Привязка подтверждена' : 'Привязка не подтверждена'}
    </li>)}</ul></div>;
}

function Dimensions({ frame }) {
  const {width, height, children = []} = frame;
  if (![width,height].every(v => Number.isFinite(v) && v > 0)) return null;
  const valid = children.filter(c => [c.x,c.y,c.width,c.height].every(Number.isFinite));
  const padding = Array.isArray(frame.padding) && frame.padding.length === 4 ? frame.padding.join(' / ') : null;
  const spacing = frame.spacing ?? frame.gridColumnGap;
  return <figure className="lesson-measure">
    <svg viewBox={'0 0 '+width+' '+height} role="img" aria-label={'Измеренный макет '+width+' на '+height+' пикселей'}>
      <rect className="lesson-outline" width={width} height={height} />
      {valid.map((child, index) => <rect key={index} className="lesson-block" x={child.x} y={child.y}
        width={child.width} height={child.height}><title>{child.name} · {child.width} × {child.height} px</title></rect>)}
    </svg>
    <figcaption>{width} × {height} px · слоёв {children.length}
      {spacing != null && ' · интервал '+spacing+' px'}{padding && ' · отступы '+padding+' px'}</figcaption>
    <LayerComparison frame={frame} />
  </figure>;
}

export default function LessonJournal({ lessons, current, busy, onShow, onOpenSource, onRetry }) {
  const [selected,setSelected] = useState('');
  const active = lessons.find(l => l.id === current) || lessons[0];
  const lesson = lessons.find(l => l.id === selected) || active;
  const spec = lesson.spec || {};
  const grid = spec.kind === 'grid_resize';
  const variable = spec.kind === 'shared_variable';
  const reflow = spec.kind === 'text_reflow';
  const content = grid ? spec.tiles : spec.children;
  const complete = lesson.state === 'passed' && lesson.review?.status === 'passed';
  let memory = 'В журнале пока нет подтверждения этого приёма.';
  if (lesson.known) memory = 'Приём уже подтверждён. Этот урок проверяет его применение ещё раз.';
  else if (complete) memory = 'Приём впервые подтверждён практикой и добавлен в опыт.';
  const review = lesson.review;
  return <article className="lesson-journal" aria-label="Задание и работа ученика">
    <header className="arsenal-section-head"><div><span className="lesson-caption">Практический урок · попытка {lesson.revision}</span>
      <h4>{lesson.title}</h4></div>
      {lessons.length > 1 && <label className="lesson-switch">Урок
        <select className="sc-input" value={selected} onChange={e => setSelected(e.target.value)}>
          <option value="">{active.state==='passed' ? 'Последний принятый урок' : 'Текущий урок'}</option>
          {lessons.map(l => <option key={l.id} value={l.id}>{l.title}</option>)}
        </select></label>}
    </header>
    <LessonSource lesson={lesson} onOpen={onOpenSource} />
    <div className="lesson-columns">
      <section><h5>Проверяемое упражнение СТРИМа</h5><p>{lesson.task || 'Ученик формулирует задание по материалу.'}</p>
        {lesson.originalExercise && <details><summary>Первоначальная формулировка ученика</summary><p>{lesson.originalExercise}</p><p>Проверка этого макета охватывает переменную цвета и заливки.</p></details>}
        <h5>Ожидаемый результат упражнения</h5>
        {reflow && <><p>{spec.width} → {spec.secondWidth} px · отступ {spec.padding} px</p><p>{spec.characters}</p></>}
        {variable && <p>Связать слоёв: {spec.items.length} · переменная {spec.variableName} · {spec.initialColor} → {spec.secondColor}</p>}
        {content?.length > 0 && <p>{grid
          ? 'Сетка в '+spec.columns+' кол. · ширина '+spec.width+' → '+spec.secondWidth+' px · плиток '+content.length
          : (spec.direction === 'VERTICAL' ? 'Вертикальный' : 'Горизонтальный')+' Auto Layout · слоёв '+content.length+
            ' · отступ '+spec.padding+' px · интервал '+spec.spacing+' px'}</p>}
        {lesson.criterion && !lesson.correction && <p>{lesson.criterion}</p>}
        {lesson.correction && <p>{lesson.correction}</p>}
      </section>
      <section><div className="lesson-result-head"><h5>Работа СТРИМа</h5>
        {lesson.verifiedNode && <button type="button" disabled={busy} onClick={() => onShow(lesson.id)}>К слою в Figma ↗</button>}</div>
        <p className="lesson-status" role="status">{labels[lesson.state] || lesson.statusText || 'В работе'}</p>
        {lesson.frames.map((frame,index) => reflow ? <ReflowObservation key={index} frame={frame} /> : variable ? <VariableObservation key={index} frame={frame} spec={spec} /> : <Dimensions key={index} frame={frame} />)}
        {lesson.steps.length > 0 && <ol className="lesson-events">{lesson.steps.map(step => <li key={step}>{step}</li>)}</ol>}
      </section>
    </div>
    <div className="lesson-skill"><div><h5>Навык и опыт</h5><p>{lesson.title}</p><p>{memory}</p></div>
      <div><h5>Инструменты урока</h5><p>{[lesson.model,lesson.steps.some(s=>s.startsWith('Figma')) && 'Figma Desktop · StreamXR Bridge',
        review?.checks?.length > 0 && 'Codex · проверка через MCP'].filter(Boolean).join(' / ')}</p></div></div>
    {lesson.explanation && <details><summary>Как СТРИМ объяснил результат</summary><p>{lesson.explanation}</p></details>}
    {lesson.history?.length > 0 && <details><summary>Предыдущие ответы и замечания</summary>
      {lesson.history.map(entry => <div key={entry.revision}><h5>Попытка {entry.revision}</h5>
        <p>{entry.explanation}</p><p><b>Наставник</b> · {entry.feedback}</p></div>)}</details>}
    {(review || lesson.feedback) && <details open={review?.status === 'needs_attention' || review?.status === 'revise'}>
      <summary>Проверка упражнения наставником{review?.checks?.length ? ' · '+review.checks.filter(c => c.passed).length+' из '+review.checks.length : ''}</summary>
      {(review?.feedback || lesson.feedback) && <p>{review?.feedback || lesson.feedback}</p>}
      {review?.status === 'needs_attention' && <button type="button" disabled={busy} onClick={() => onRetry(lesson.id,lesson.revision)}>Повторить проверку</button>}
      {review?.checks?.length > 0 && <ul>{review.checks.map(c => <li key={c.id}><b>{c.passed ? '✓' : '↻'} {names[c.id] || c.id}</b> · {c.reason}</li>)}</ul>}
    </details>}
  </article>;
}
