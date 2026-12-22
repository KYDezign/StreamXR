import { useEffect, useMemo, useState } from 'react';

const labels = {draft:'Черновик', confirmed:'Связь подтверждена', rejected:'Связь отклонена',
  checked:'По данным СТРИМа', unresolved:'Требует сверки'};
const choices = {confirmed:'Подтвердить связь', rejected:'Отклонить связь', draft:'Вернуть в черновики'};
const totals = {concepts:'Понятия', links:'Связи', unresolved:'Без соответствия', metrics:'Показатели'};
const count = n => Number.isSafeInteger(n) && n>=0;

function validCard(c) {
  return c && typeof c.id==='string' && c.id && Object.hasOwn(labels,c.state) &&
    ['title','kind','detail','source','revision'].every(k=>typeof c[k]==='string') &&
    Array.isArray(c.examples) && c.examples.every(t=>typeof t==='string') &&
    (!c.reviewable || (c.revision && Object.hasOwn(choices,c.state)));
}

// A reader belongs to one open order. Invalidating it also invalidates pending writes' replies.
export function semanticReader(call,project,goal,publish) {
  let seq=0, latest;
  return {
    cancel() { seq++; latest=null; },
    async read(query,change) {
      const current=++seq;
      const previous=latest;
      latest=null;
      publish({loading:true,saving:Boolean(change)});
      try {
        const request={action:'semantic',project,goal,query};
        if (change) {
          const {card,decision}=change;
          if (previous?.query!==query || !previous?.data.canReview || !previous.data.cards.includes(card) ||
              card.reviewable!==true || !card.revision || !Object.hasOwn(choices,decision)) throw Error();
          Object.assign(request,{action:'semantic_review',id:card.id,revision:card.revision,decision,confirm:true});
        }
        const data=await call(request);
        if (current!==seq) return;
        if (data?.project!==project || data.goal!==goal || !data.revision || data.error ||
            typeof data.canReview!=='boolean' || !count(data.more) ||
            !Object.keys(totals).every(k=>count(data.totals?.[k])) ||
            !Array.isArray(data.cards) || !data.cards.every(validCard)) throw Error();
        if (data.experience?.objects && !['objects','advised','partial','compared','recurring','withdrawn']
            .every(k=>count(data.experience[k]))) throw Error();
        latest={data,query};
        publish(latest);
      } catch {
        if (current===seq) publish({error:change ? 'Решение не подтверждено. Обновите данные.' :
          'Данные недоступны. Проверьте доступ к проекту или повторите поиск.'});
      }
    },
  };
}

function Decision({card,review}) {
  const [pending,setPending] = useState(null);
  return pending ? <div className="rpf-decision">
    <div>{choices[pending]}? Решение касается только связи полей в текущей версии данных.</div>
    <div className="rpf-line">
      <button type="button" onClick={()=>review({card,decision:pending})}>{choices[pending]}</button>
      <button type="button" onClick={()=>setPending(null)}>Отмена</button>
    </div>
  </div> : <div className="rpf-line">
    {Object.keys(choices).filter(state=>card.state!==state).map(state=>
      <button type="button" key={state} onClick={()=>setPending(state)}>{choices[state]}</button>)}
  </div>;
}

export function Knowledge({data,review,search}) {
  const [limit,show] = useState(4);
  const x = data.experience;
  return <>
    <dl className="rpf-counts">{Object.entries(totals).map(([k,label])=>
      <div key={k}><dt>{label}</dt><dd>{data.totals[k]}</dd></div>)}</dl>
    {count(x?.objects) && x.objects>0 && <div className="rpf-experience">
      <button type="button" className="rpf-toggle" onClick={()=>search('обучение')}>Опыт проверок ↗</button>
      {' · объектов '+x.objects+' · повторно '+x.compared}
      <div>Повторяющихся проблем {x.recurring} · отозвано подсказок {x.withdrawn}</div>
      <div>Подсказки по объектам · всем ролям {x.advised} · части ролей {x.partial}</div>
    </div>}
    <div className="rpf-meta">Готовность к проверке и сверка полей не означают приёмку объекта.</div>
    {data.cards.slice(0,limit).map(card=><details key={card.id} className="rpf-source">
      <summary><span>{card.title}</span><small>{card.kind} · {labels[card.state]}</small></summary>
      <div>{card.detail}</div>
      {card.examples.length>0 && <ul>{card.examples.map((t,i)=><li key={i}>{t}</li>)}</ul>}
      <div className="rpf-meta">Источник · {card.source}</div>
      {review && data.canReview===true && card.reviewable===true && <Decision card={card} review={review}/>}
    </details>)}
    {!data.cards.length && <div role="status">Совпадений нет.</div>}
    {limit<data.cards.length && <button className="rpf-toggle" type="button" onClick={()=>show(limit+4)}>
      Показать ещё · осталось {data.cards.length-limit}</button>}
    {data.more>0 && <div className="rpf-meta">Ещё {data.more} за пределами выборки. Уточните запрос.</div>}
  </>;
}

function Reader({project,goal,call}) {
  const [text,setText] = useState('');
  const [result,setResult] = useState({loading:true});
  const reader = useMemo(()=>semanticReader(call,project,goal,setResult),[call,project,goal]);
  useEffect(()=>{
    let open=true;
    queueMicrotask(()=>{ if(open) reader.read(''); });
    return ()=>{ open=false; reader.cancel(); };
  },[reader]);
  function search(query) {
    setText(query);
    reader.read(query.trim());
  }
  return <div className="rpf-knowledge">
    <form className="rpf-line" onSubmit={e=>{ e.preventDefault(); e.stopPropagation(); if(!result.saving) search(text); }}>
      <input type="search" aria-label="Поиск по знаниям" maxLength={160} placeholder="Объект, роль, показатель…"
        value={text} onChange={e=>setText(e.target.value)}/>
      <button type="submit" disabled={result.saving}>{result.data && result.query===text.trim() ? 'Обновить' : 'Найти'}</button>
    </form>
    <div className="rpf-line">{['Связь','Роль','Показатель'].map(t=>
      <button type="button" className="rpf-toggle" key={t} disabled={result.saving} onClick={()=>search(t)}>{t}</button>)}</div>
    {result.loading && <div role="status">{result.saving ? 'Сохраняю решение…' : 'Сверяю источники…'}</div>}
    {result.error && <div role="alert">{result.error}</div>}
    {result.data && <Knowledge data={result.data} search={search}
      review={result.query===text.trim() ? change=>reader.read(result.query,change) : null}/>}
  </div>;
}

export default function RoySemantic(props) {
  const [open,toggle]=useState(false);
  return <div>
    <button className="rpf-toggle" type="button" aria-expanded={open} onClick={()=>toggle(!open)}>
      Знания и источники {open?'↑':'↓'}</button>
    {open && <Reader key={props.project+':'+props.goal} {...props}/>}
  </div>;
}
