import {useEffect,useState} from 'react';
import RoyAvatar from './RoyAvatar';
import './RoyTimeline.css';

const date=t=>new Date(t*1000).toLocaleString('ru-RU',{dateStyle:'short',timeStyle:'medium'});
const duration=t=>[Math.floor(t/3600),Math.floor(t/60)%60,t%60].map(n=>String(n).padStart(2,'0')).join(':');

export function useProjectStream(call,project,session,channel,model) {
  const key=JSON.stringify([project,session,channel,model]);
  const [snapshot,set]=useState(null);
  useEffect(()=>{
    if(!project || !session) return;
    let closed=false,busy=false,timer;
    async function read(){
      if(closed || busy || document.hidden)return;
      clearTimeout(timer);
      busy=true;
      try{
        const data=await call({action:'project_stream',project:String(project),session,channel,model});
        if(!closed && data?.session===session && data.project===String(project))set({...data,key});
      }catch{if(!closed)set({key,offline:true});}
      finally{busy=false;if(!closed)timer=setTimeout(read,2500);}
    }
    read();
    document.addEventListener('visibilitychange',read);
    return ()=>{closed=true;clearTimeout(timer);document.removeEventListener('visibilitychange',read);};
  },[key,call]);
  return snapshot?.key===key?snapshot:null;
}

// Presentation only. Telegram content never enters chat history sent to a provider.
export function withActivity(blocks,rows,messages){
  if(!rows?.length)return blocks;
  const merged=[];
  let i=0;
  for(const block of blocks){
    const t=new Date(messages[block.index]?.time).getTime();
    while(i<rows.length && rows[i].stamp*1000<t)merged.push({event:rows[i++]});
    merged.push(block);
  }
  while(i<rows.length)merged.push({event:rows[i++]});
  return merged;
}

export function ActivityMessage({event,avatar}){
  const peer=event.author==='peer', owner=event.author==='owner';
  const [expand,set]=useState(false);
  return <article className="sx-roy-line" data-author={event.author}>
    {owner ? <b className="sx-peer-icon">Я</b> : peer ? avatar ? <img src={avatar} alt="" width="34" height="34"/> : <b className="sx-peer-icon">Н</b> : <RoyAvatar id="roy" size={34}/>}
    <div><header><strong>{owner?'Ян':peer?'Нолик':'Рой'}</strong><span>{event.source}</span>{!event.undated && <time>{date(event.stamp)}</time>}</header>
      <div className="sx-line-body">{expand?event.text:event.text.slice(0,420)}{!expand && event.text.length>420?'…':''}</div>
      {event.text.length>420 && <button onClick={()=>set(x=>!x)}>{expand?'Свернуть':'Показать полностью'}</button>}
    </div>
  </article>;
}

export function RoyNow({phase,executing,feed,pending,route}) {
  const [now,set]=useState(()=>Math.floor(Date.now()/1000));
  useEffect(()=>{const t=setInterval(()=>set(Math.floor(Date.now()/1000)),1000);return()=>clearInterval(t);},[]);
  const work=feed?.work;
  const live=phase?.label || executing;
  const stale=feed?.offline || (feed && now-feed.now>=15);
  const local=pending && pending.expires>Date.now();
  const running=!!live || local || (!stale && work?.state==='running' && now<work.until);
  const start=live?phase?.started:local?pending.started:work?.started || work?.stamp;
  if(!running)return null;
  const label=live || (local?'Жду ответ · '+pending.client+' · '+pending.model:work?.label);
  return <div className="sx-now" data-running={!!running}>
    <RoyAvatar id="roy" size={30}/>
    <div><strong>Рой</strong>
      {phase?.done?.map((step,i)=><small key={i}>✓ {step}</small>)}
      <div className="sx-now-top"><b role="status">{label || 'Рой'}</b>
      {running && <span className="sx-dots" aria-hidden="true"><i/><i/><i/></span>}
      {(live || !stale) && start>0 && <time role="timer">{duration(Math.max(0,now-start))}</time>}</div>
      {live && phase?.model && <small>{phase.model}</small>}
      {!live && !stale && work?.detail && <small>{work.detail}</small>}

    </div>
  </div>;
}
