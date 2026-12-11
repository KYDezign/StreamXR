import {useEffect, useState} from 'react';
import {invoke} from '@tauri-apps/api/core';
import {recommendedModels,transferPrompt} from './mcpChat.js';

export function ChatRoute({route,change,linked,disabled}) {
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
  const models=recommendedModels(route?.client);
  return <div className="chat-route">
    <select aria-label="Канал общения" disabled={disabled} value={route?'mcp':'stream'}
      onChange={e=>change(e.target.value==='mcp'?{client:'Qwen',model:'Qwen3.8-Max'}:null)}>
      <option value="stream">СТРИМ</option><option value="mcp">MCP</option>
    </select>
    {route && <>
      <select aria-label="Клиент MCP" value={route.client} disabled={disabled}
        onChange={e=>change({client:e.target.value,model:recommendedModels(e.target.value)[0]||''})}>
        {!found && <option value={route.client}>{route.client} · недоступен</option>}
        {profiles.map(p=><option key={p.name}>{p.name}</option>)}
      </select>
      <select aria-label="Модель MCP" disabled={disabled} value={models.includes(route.model)?route.model:''}
        onChange={e=>change({...route,model:e.target.value})}>
        {models.map(m=><option key={m}>{m}</option>)}
        <option value="">Своя модель…</option>
      </select>
      {!models.includes(route.model) && <input aria-label="Название модели MCP" value={route.model} disabled={disabled}
        maxLength={120} placeholder="Название модели" onChange={e=>change({...route,model:e.target.value})}/>}
      <small>{error || (!linked ? 'Включите приём MCP в разделе «Связь с ИИ».' : !found ?
        'Проверьте профиль в разделе «Связь с ИИ».' :
        'Выберите ту же модель в клиенте. Для работы напрямую используйте sx_editor. Для вопроса из СТРИМа скопируйте команду после отправки.')}</small>
    </>}
  </div>;
}

export function ChatDelivery({message,copy,cancel}) {
  const [now,setNow]=useState(Date.now);
  const t=message.mcpChat;
  const pending=t.status==='pending' && now<t.expires;
  useEffect(()=>{
    if(!pending)return;
    const timer=setTimeout(()=>setNow(Date.now()),Math.max(0,t.expires-Date.now()+50));
    return ()=>clearTimeout(timer);
  },[pending,t.expires]);
  return <div className="chat-route">
    <small>MCP · {t.client} · {t.model} · {pending?'Ждём ответ до '+new Date(t.expires).toLocaleTimeString():
      t.status==='answered'?'Получен ответ':t.status==='cancelled'?'Отменено':'Время вышло'}</small>
    {pending && <>
      <button type="button" onClick={()=>copy(transferPrompt(message))}>Копировать команду для {t.client}</button>
      <button type="button" onClick={cancel}>Отменить</button>
    </>}
  </div>;
}

