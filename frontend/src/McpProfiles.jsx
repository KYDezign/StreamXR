import { useEffect, useState } from 'react';
import { invoke } from '@tauri-apps/api/core';
import ObjectForm from './ObjectForm';
import { configFor, transportFromJson } from './mcpProfile.js';

export default function McpProfiles({copy}) {
  const [data,setData] = useState(null);
  const [draft,setDraft] = useState(null);
  const [error,setError] = useState('');
  const [notice,setNotice] = useState('');
  const [example,setExample] = useState('');
  const [busy,setBusy] = useState(false);
  async function sync(profiles) {
    setBusy(true);
    setError('');
    try {
      const result = await invoke('sx_mcp_profiles', profiles ? {expected:data.profiles,profiles} : {});
      setData(result);
    } finally {setBusy(false);}
  }
  const refresh = () => sync().catch(e => setError(String(e)));
  useEffect(()=>{refresh();},[]);
  function edit(index) {
    setExample('');
    setNotice('');
    setDraft({index, value:data.profiles[index] || {name:'',description:'',transport:'streamableHttp'}});
  }
  async function save(value,mode) {
    const transport = value.json ? transportFromJson(value.json,data.script) : value.transport;
    const config = configFor(transport,data.script);
    const row = {name:value.name,description:value.description,transport,enabled:mode === 'activate' || !!draft.value.enabled};
    const next = data.profiles.slice();
    next[draft.index] = row;
    await sync(next);
    if (mode === 'activate') {
      await copy(config,'Конфигурация скопирована');
      setNotice('Примените JSON в настройках MCP клиента. Для Codex используйте команду из профиля.');
    }
  }
  return <section className="conn" style={{gridColumn:'1 / -1'}}>
    <div className="conn-head"><strong>Внешние ИИ · MCP</strong>
      <button disabled={busy || !data} onClick={()=>edit(data.profiles.length)}>Добавить клиента</button>
    </div>
    <p className="hint">Профиль хранит настройки подключения. Включение профиля позволяет скопировать конфигурацию. Вход и доступ к инструментам управляются в самом клиенте.</p>
    {error && <p role="alert">{error} <button onClick={refresh}>Перечитать</button></p>}
    {notice && <p role="status">{notice}</p>}
    {data?.profiles.map((row,i)=>{
      let config;
      try {config=configFor(row.transport,data.script);} catch {config='';}
      return <details key={row.name} style={{paddingBlock:6}}>
        <summary>{row.name} · {row.transport} · {row.enabled ? 'Профиль включён' : 'Черновик'}</summary>
        <p className="hint">{row.description}</p>
        {row.enabled && <pre className="sx-pre">{config || 'Скрипт STDIO отсутствует'}</pre>}
        {row.name === 'Codex' && row.transport === 'streamableHttp' && row.enabled && <code>codex mcp add streamxr --url http://127.0.0.1:8766/mcp</code>}
        <div className="conn-row" style={{flexWrap:'wrap'}}>
          <button disabled={busy} onClick={()=>edit(i)}>Изменить</button>
          {row.enabled && <button disabled={!config} onClick={()=>copy(config,'JSON скопирован')}>Скопировать JSON</button>}
          <button disabled={busy} onClick={()=>sync(data.profiles.map((r,j)=>j===i?{...r,enabled:!r.enabled}:r)).catch(e=>setError(String(e)))}>
            {row.enabled ? 'В черновики' : 'Включить профиль'}</button>
          <button disabled={busy} onClick={()=>{if(window.confirm('Удалить профиль «'+row.name+'» из СТРИМа?'))sync(data.profiles.filter((_,j)=>i!==j)).catch(e=>setError(String(e)));}}>Удалить</button>
        </div>
      </details>;
    })}
    {draft && <ObjectForm object="Session" editing={draft.index<data.profiles.length} initial={draft.value} onSave={save} onClose={()=>setDraft(null)}>
      <details><summary>Примеры JSON</summary>
        {['streamableHttp','sse','stdio'].map(type=><button type="button" key={type} disabled={type==='stdio'&&!data.script} onClick={()=>setExample(configFor(type,data.script))}>{type}</button>)}
        {example && <pre className="sx-pre">{example}</pre>}
      </details>
      <button type="submit" value="activate">Сохранить и включить профиль</button>
    </ObjectForm>}
  </section>;
}

