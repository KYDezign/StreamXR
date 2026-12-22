import { useState } from 'react';
import { invoke } from '@tauri-apps/api/core';
import { deviceFingerprint, localDevice, packSkill, unpackSkill } from './skillExchange.js';
import { sxInvalidate } from './streamOrchestrator';

export default function SkillExchange({ onImported }) {
  const [skills,setSkills]=useState([]), [source,setSource]=useState(''), [method,setMethod]=useState('');
  const [phrase,setPhrase]=useState(''), [identity,setIdentity]=useState('');
  const [incoming,setIncoming]=useState(null), [confirmed,setConfirmed]=useState(false);
  const [notice,setNotice]=useState(''), [busy,setBusy]=useState(false);
  async function run(fn) {
    setBusy(true); setNotice('');
    try {await fn();} catch(e) {setNotice(String(e.message || e));} finally {setBusy(false);}
  }
  async function open() {
    setIdentity(await deviceFingerprint((await localDevice()).publicKey));
    const list=await invoke('sx_skills'); setSkills(list.filter(s => s.enabled && s.source==='experience'));
  }
  async function send() {
    const skill=skills.find(s=>s.id===source);
    if(!skill) throw Error('Выберите проверенный навык.');
    const rule={id:skill.id,name:skill.name,method,triggers:skill.triggers};
    const packet=await packSkill(rule,await localDevice(),phrase);
    const url=URL.createObjectURL(new Blob([JSON.stringify(packet)],{type:'application/json'}));
    const link=document.createElement('a'); link.href=url; link.download='stream-skill-'+skill.id+'.sxskill'; link.click();
    setTimeout(()=>URL.revokeObjectURL(url),10000); setPhrase(''); setNotice('Пакет подготовлен. На другом компьютере сверьте отпечаток отправителя.');
  }
  async function receive(file) {
    setIncoming(null); setConfirmed(false);
    if(file.size>200000) throw Error('Слишком большой пакет навыка.');
    const item=await unpackSkill(JSON.parse(await file.text()),phrase);
    setIncoming(item); setPhrase('');
  }
  async function accept() {
    if(!confirmed || !incoming) return;
    const {rule,revision,fingerprint}=incoming;
    const id='shared-'+revision;
    const existing=(await invoke('sx_skills')).find(s=>s.id===id);
    if(existing) {setNotice('Эта ревизия уже есть в ядре.');return;}
    await invoke('sx_skill_save',{createOnly:true,skill:{id,name:rule.name,triggers:rule.triggers,enabled:false,source:'shared-candidate'},
      body:rule.method+'\n\nИсходный навык: '+rule.id+'\nРевизия: '+revision+'\nПодпись устройства: '+fingerprint});
    sxInvalidate(); await onImported?.(); setIncoming(null); setNotice('Навык принят. Для включения откройте его в ядре и укажите результат практической проверки.');
  }
  return <details className="skill-exchange" onToggle={e=>{if(e.currentTarget.open && !identity) void run(open);}}>
    <summary>Обмен проверенными навыками</summary>
    {identity && <p>Отпечаток этого компьютера <code>{identity.match(/.{1,8}/g).join(' ')}</code></p>}
    <label>Общая секретная фраза<input className="sc-input" type="password" autoComplete="off" maxLength={256} value={phrase} onChange={e=>setPhrase(e.target.value)} /></label>
    <label>Навык для передачи<select className="sc-input" value={source} onChange={e=>{setSource(e.target.value);setMethod('');}}>
      <option value="">Выберите проверенный навык</option>{skills.map(s=><option key={s.id} value={s.id}>{s.name}</option>)}</select></label>
    {source && <label>Правило для другого компьютера<textarea className="sc-input" maxLength={16000} rows={3} value={method} onChange={e=>setMethod(e.target.value)} placeholder="Как выполнить и проверить приём на новом примере" /></label>}
    <div className="sc-modal-actions">
      <button className="sc-btn" disabled={busy || !source || !method.trim() || phrase.length<12} onClick={()=>run(send)}>Сохранить зашифрованный пакет</button>
      <label className="sc-btn">Открыть пакет<input type="file" accept=".sxskill" hidden disabled={busy || phrase.length<12} onChange={e=>{
        const file=e.target.files[0]; e.target.value=''; if(file) void run(()=>receive(file)); }}/></label>
    </div>
    {incoming && <fieldset><legend>{incoming.rule.name}</legend><p>{incoming.rule.method}</p>
      <p>Отправитель <code>{incoming.fingerprint.match(/.{1,8}/g).join(' ')}</code></p>
      <label><input type="checkbox" checked={confirmed} onChange={e=>setConfirmed(e.target.checked)} />Отпечаток совпадает с отпечатком на компьютере отправителя</label>
      <button className="sc-btn" disabled={busy || !confirmed} onClick={()=>run(accept)}>Принять для проверки</button></fieldset>}
    {notice && <p role="status">{notice}</p>}
  </details>;
}