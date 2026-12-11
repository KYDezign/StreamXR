import test from 'node:test';
import assert from 'node:assert/strict';
import {configFor,transportFromJson,endpoint} from './src/mcpProfile.js';
const script='D:/App/resources/mcp/streamxr_mcp_server.js';
for(const type of ['sse','streamableHttp','stdio']) test(type,()=>{
  assert.equal(transportFromJson(configFor(type,script),script),type);
});
test('reject invalid or unrelated config',()=>{
  for(const bad of ['{','null','{}',configFor('sse').replace('/mcp','/msp'),configFor('stdio',script+'x'),
    JSON.stringify({mcpServers:{streamxr:{url:endpoint,headers:{}}}}),
    JSON.stringify({mcpServers:{streamxr:{url:endpoint},other:{}}})])
    assert.throws(()=>transportFromJson(bad,script));
  assert.throws(()=>configFor('stdio'));
});
