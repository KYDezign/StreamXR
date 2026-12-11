import {useEffect, useState} from 'react';
import {invoke} from '@tauri-apps/api/core';
import {recommendedModels,transferPrompt} from './mcpChat.js';

export function ChatRoute({route,change,linked,disabled,provider,onProvider}) {
  const [profiles,setProfiles]=useState([]);
  const [error,setError]=useState('');
  useEffect(()=>{
    if (!route) return;
    let current=true;
    invoke('sx_mcp_profiles').then(data=>{
      if(current){setProfiles(data.profiles.filter(p=>p.enabled));setError('');}
    }).catch(e=>{if(current)setError(String(e));});
    return ()=>{current=false;};
  },[!!route]);
  const found=profiles.some(p=>p.name===route?.client);
  const [catalog,setCatalog]=useState([]);
  const codex=route?.client==='Codex';
  useEffect(()=>{
    if(!codex)return;
    let current=true;
    invoke('sx_codex_models').then(list=>{if(current)setCatalog(list);})
      .catch(()=>{if(current)setError('Откройте Codex для обновления списка облачных моделей.');});
    return ()=>{current=false;};
  },[codex]);
  const models=codex?catalog:recommendedModels(route?.client);
  const local=['local','ollama'].includes(provider);
  function selectChannel(channel) {
    if(channel==='mcp') return change({client:'Qwen',model:'Qwen3.8-Max'});
    if(channel==='api' && local) onProvider('gigachat');
    if(channel==='stream' && !local) onProvider('ollama');
    change(null);
  }
  return <div className="chat-route">
    <select aria-label="Канал общения" disabled={disabled} value={route?'mcp':local?'stream':'api'}
      onChange={e=>selectChannel(e.target.value)}>
      <option value="stream">СТРИМ</option><option value="api">API</option><option value="mcp">MCP</option>
    </select>
    {route && <>
      <select aria-label="Клиент MCP" value={route.client} disabled={disabled}
        onChange={e=>change({client:e.target.value,model:e.target.value==='Codex'?null:recommendedModels(e.target.value)[0]||''})}>
        {!found && <option value={route.client}>{route.client} · недоступен</option>}
        {profiles.map(p=><option key={p.name}>{p.name}</option>)}
      </select>
      <select aria-label="Модель MCP" disabled={disabled} value={codex && route.model==null?'__empty':models.includes(route.model)?route.model:''}
        onChange={e=>change({...route,model:e.target.value})}>
        {codex && !route.model && <option value="__empty" disabled>Облачная модель Codex</option>}
        {models.map(m=><option key={m}>{m}</option>)}
        <option value="">Своя модель…</option>
      </select>
      {route.model!=null && !models.includes(route.model) && <input aria-label="Название модели MCP" value={route.model} disabled={disabled}
        maxLength={120} placeholder="Название модели" onChange={e=>change({...route,model:e.target.value})}/>}
      <small>{error || (!linked ? 'Включите приём MCP в разделе «Связь с ИИ».' : !found ?
        'Проверьте профиль в разделе «Связь с ИИ».' :
        codex?'Модели из списка отвечают автоматически через Codex. В облако уходят вопрос и до четырёх прошлых обменов этой модели в сессии. Только диалог.':'Для ответа клиент должен получить вопрос через MCP.')}</small>
    </>}
  </div>;
}

export function ChatActions({project,message,copy,cancel}){
  const t=message.mcpChat;
  if(t.status!=='pending'||Date.now()>=t.expires)return null;
  return <>
    {!t.auto && <button type="button" className="ds-copy-msg" onClick={()=>copy(transferPrompt(message))}>Копировать команду для {t.client}</button>}
    {!t.auto && project?.path && project.id!=null && <button type="button" className="ds-copy-msg" onClick={()=>copy(transferPrompt(message,project))}>Копировать поручение для редактора</button>}
    <button type="button" className="ds-copy-msg" onClick={cancel}>{t.auto?'Остановить':'Отменить'}</button>
  </>;
}

export function ChatDelivery({message}){
  const [now,setNow]=useState(Date.now);
  const t=message.mcpChat;
  const active=t.status==='pending' && now<t.expires;
  useEffect(()=>{
    if(!active)return;
    const timer=setInterval(()=>setNow(Date.now()),1000);
    return ()=>clearInterval(timer);
  },[active]);
  const status=t.status==='answered'?'Ответ получен':t.status==='cancelled'?'Отменено':t.status==='failed'?'Ошибка':
    !active?'Время вышло':!t.auto?'Ожидает клиента':t.responded?'Доставка ответа':t.received?'Модель отвечает…':'Передача через MCP…';
  const end=t.ended || (t.status==='pending'?Math.min(t.expires,now):null);
  return <div className="chat-route"><small><span role="status">{status}</span>
    {end && message.time?' · '+(Math.max(0,end-message.time)/1000).toFixed(1)+' с':''} · {t.model}
    {t.error && ' · '+t.error}</small></div>;
}
