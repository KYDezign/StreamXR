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
test('HTTP profiles export only an environment reference and accept legacy endpoint-only imports',()=>{
  const old=JSON.stringify({mcpServers:{streamxr:{url:endpoint}}});
  assert.equal(transportFromJson(old),'streamableHttp');
  const profile=JSON.parse(configFor('sse')).mcpServers.streamxr;
  assert.equal(profile.headers.Authorization,'Bearer ${STREAMXR_MCP_BEARER}');
  profile.headers.Authorization='Bearer do-not-store';
  assert.throws(()=>transportFromJson(JSON.stringify({mcpServers:{streamxr:profile}})));
  assert.ok(!configFor('stdio',script).includes('Bearer'));
});
