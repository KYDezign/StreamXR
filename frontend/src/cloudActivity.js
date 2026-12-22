import {invoke} from '@tauri-apps/api/core';

export async function qwenRequest(url,options) {
  const taskId=crypto.randomUUID(), start=Date.now();
  const name=JSON.parse(options.body).model;
  const model=typeof name==='string' && /^(?!sk-)[a-z0-9_./:-]{1,100}$/i.test(name)?name:'unknown';
  const event=phase=>invoke('journal_append',{event:{eventId:crypto.randomUUID(),taskId,
    type:'cloud_api',channel:'api',provider:'qwen',model,phase,t:Date.now(),ms:Date.now()-start}});
  await event('start');
  let response;
  try { response=await fetch(url,options); }
  catch(error){ await event('error'); throw error; }
  await event(response.ok?'http_response':'error');
  return response;
}
