// Run explicitly against the installed StreamXR. Only read the queue counters.
import assert from 'node:assert/strict';
import {endpoint} from '../frontend/src/mcpProfile.js';

const bearer = process.env.STREAMXR_MCP_BEARER;
delete process.env.STREAMXR_MCP_BEARER;
if (!/^[a-f0-9]{64}$/i.test(bearer || '')) throw Error('Run python -B scripts/check_installed_mcp.py under the desktop account.');
const Authorization = 'Bearer ' + bearer;
async function probe(sse) {
  const signal = AbortSignal.timeout(12000);
  let reader, url = endpoint, buffer = '';
  async function event(type) {
    while (!signal.aborted) {
      const pos = buffer.indexOf('\n\n');
      if (pos < 0) {
        const {done,value} = await reader.read();
        if (done) throw Error('SSE closed');
        buffer += value;
        continue;
      }
      const frame = buffer.slice(0,pos);
      buffer = buffer.slice(pos+2);
      if (frame.startsWith('event: '+type+'\n')) return frame.split('data: ')[1];
    }
    throw Error('SSE timeout');
  }
  async function rpc(id,method,params) {
    const res = await fetch(url,{method:'POST',signal,redirect:'error',
      headers:{Authorization,'Content-Type':'application/json',Accept:'application/json'},
      body:JSON.stringify({jsonrpc:'2.0',id,method,params})});
    if (sse || !id) assert.equal(res.status,202);
    if (!id) return;
    const msg = sse ? JSON.parse(await event('message')) : await res.json();
    assert.equal(msg.id,id);
    assert.ok(msg.result && !msg.result.isError,method);
    return msg.result;
  }
  try {
    if (sse) {
      const res = await fetch(url,{signal,redirect:'error',headers:{Authorization,Accept:'text/event-stream'}});
      reader = res.body.pipeThrough(new TextDecoderStream()).getReader();
      url = await event('endpoint');
      assert.equal(new URL(url).origin,new URL(endpoint).origin);
      assert.equal(new URL(url).pathname,'/messages');
    }
    const info = await rpc(1,'initialize',{protocolVersion:'2024-11-05',capabilities:{},clientInfo:{name:'streamxr-probe',version:'1'}});
    assert.ok(info.serverInfo);
    await rpc(undefined,'notifications/initialized',{});
    const {tools} = await rpc(2,'tools/list',{});
    for (const name of ['sx_jobs','sx_action','sx_result','sx_chat','sx_editor','sx_message']) assert.ok(tools.some(t=>t.name===name));
    const result = await rpc(3,'tools/call',{name:'sx_jobs',arguments:{}});
    const counters = result.content[0].text.match(/^inbox: \d+\nactive: \d+\nresults: \d+/);
    assert.ok(counters);
    console.log(sse?'SSE':'HTTP',tools.length,counters[0].replaceAll('\n',' '));
  } finally {await reader?.cancel();}
}
await probe(false);
await probe(true);
