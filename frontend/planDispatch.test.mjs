import test from 'node:test';
import assert from 'node:assert/strict';
import { batchIssue, parseToolCalls, resolveConnector } from './src/pipeline.js';

const tool = { name: 'edit', inputSchema: {type:'object', required:['name'], properties:{name:{type:'string'}}} };
const catalog = {editor:[tool]};
const edit = {connector:'editor', tool:'edit', arguments:{name:'sample'}};
function issue(calls, available = catalog) {
  const parsed = parseToolCalls(JSON.stringify({calls}));
  return batchIssue(parsed.calls.map(call => resolveConnector(call, available)), available);
}

test('validate the whole parsed batch before dispatch', () => {
  assert.equal(issue([edit, edit]), '');
  assert.match(issue([]), /не содержит вызовов/);
  for (const last of [null, {}, {...edit, arguments:[]}, {...edit, arguments:{}}, {...edit, tool:'missing'}]) {
    assert.match(issue([edit, last]), /Шаг 2/);
  }
  assert.match(issue([...Array(5).fill(edit), {...edit, tool:'missing'}]), /Шаг 6/);
  assert.match(issue(Array(9).fill(edit)), /восьми/);
});

test('respect the declared connector and reject ambiguous ownership', () => {
  assert.equal(issue([{...edit, connector:''}]), '');
  assert.match(issue([{...edit, connector:''}], {editor:[tool],other:[tool]}), /Шаг 1/);
  for (const connector of ['other','constructor','__proto__']) {
    assert.match(issue([{...edit, connector}]), /Шаг 1/);
  }
});

test('XML preserves mixed tag order and catches an incomplete or invalid last call', () => {
  const first = '<tool_call>{"name":"editor.edit","arguments":{"name":"first"}}</tool_call>';
  const second = '<invoke name="editor.edit"><parameter name="name">second</parameter></invoke>';
  const read = xml => parseToolCalls('<tool_calls>' + xml + '</tool_calls>').calls;
  assert.deepEqual(read(first + second).map(c => c.arguments.name), ['first', 'second']);
  for (const broken of ['<tool_call>null</tool_call>', '<invoke name="editor.edit">', '<invoke name="editor.edit">garbage</invoke>']) {
    assert.match(batchIssue(read(first + broken), catalog), /Шаг 2/);
  }
  assert.equal(read('<tool_invoke name="editor.edit" name2="ok">{"name":"json"}</tool_invoke>')[0].arguments.name, 'json');
});
