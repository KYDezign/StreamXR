import { useEffect, useState } from 'react';
import { invoke } from '@tauri-apps/api/core';
import ObjectForm from './ObjectForm';
import { configFor, transportFromJson } from './mcpProfile.js';

function QwenLogin() {
  const [status,setStatus]=useState(null);
  const [pending,setPending]=useState(false);
  async function check(launch){
    setPending(true);
    try {setStatus(await invoke('sx_qwen_login',{launch}));}
    catch(error){setStatus({error:String(error)});}
    finally{setPending(false);}
  }
  return <div>
    <strong>Вход по подписке Qwen</strong>
    <p className="hint">На новом компьютере откройте Qwen Code и выберите Qwen Account with Subscription. Если видите строку чата, введите /auth. Подтвердите вход в браузере. Доступные модели можно проверить через /model.</p>
    <p className="hint">Для чата выберите MCP → Qwen Code → модель. Вход сохраняет Qwen Code на этом компьютере.</p>
    <div className="conn-row">
      <button disabled={pending} onClick={()=>check(false)}>Проверить установку</button>
      <button disabled={pending} onClick={()=>check(true)}>Открыть Qwen Code для входа</button>
    </div>
    {status?.error ? <p role="alert">{status.error}</p> : status && <p role="status">{status.launched?'Запущен Qwen Code. Завершите вход в его окне.':'Node.js и Qwen Code найдены. Для проверки входа отправьте вопрос в чате.'}</p>}
  </div>;
}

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
      setNotice('Примените JSON в клиенте. Для подключения без настройки ключа выберите STDIO.');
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
        {row.enabled && row.name==='Qwen Code' && <QwenLogin/>}
        {row.enabled && <pre className="sx-pre">{config || 'Скрипт STDIO отсутствует'}</pre>}
        {row.enabled && row.transport !== 'stdio' && <p className="hint">
          HTTP и SSE требуют ключ из хранилища Windows. В JSON указана только переменная STREAMXR_MCP_BEARER.
          Если клиент не поддерживает подстановку переменных, используйте STDIO.
        </p>}
        {row.enabled && row.name === 'Codex' && data.script && <code>codex mcp add streamxr -- node "{data.script}"</code>}
        {row.enabled && row.transport !== 'stdio' && data.script &&
          <button className="ghost" onClick={() => copy(configFor('stdio',data.script),'Скопирована конфигурация STDIO')}>Скопировать STDIO</button>}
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

