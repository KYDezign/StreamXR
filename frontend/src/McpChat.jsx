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
        codex?'Облачные модели Codex. Выберите ту же модель в клиенте. Сообщения от Codex приходят прямо в чат.':'Для ответа клиент должен получить вопрос через MCP.')}</small>
    </>}
  </div>;
}

export function ChatDelivery({project,message,copy,cancel}) {
  const [now,setNow]=useState(Date.now);
  const t=message.mcpChat;
  const pending=t.status==='pending' && now<t.expires;
  useEffect(()=>{
    if(!pending)return;
    const timer=setTimeout(()=>setNow(Date.now()),Math.max(0,t.expires-Date.now()+50));
    return ()=>clearTimeout(timer);
  },[pending,t.expires]);
  return <div className="chat-route">
    <small>MCP · {t.client} · {t.model} · {pending?'Передайте команду клиенту до '+new Date(t.expires).toLocaleTimeString():
      t.status==='answered'?'Получен ответ':t.status==='cancelled'?'Отменено':'Время вышло'}</small>
    {pending && <>
      <button type="button" onClick={()=>copy(transferPrompt(message))}>Копировать команду для {t.client}</button>
      {project?.path && project.id!=null && <button type="button" onClick={()=>copy(transferPrompt(message,project))}>Поручить в редакторе · копировать</button>}
      <button type="button" onClick={cancel}>Отменить</button>
    </>}
  </div>;
}

