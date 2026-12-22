import test from 'node:test';
import assert from 'node:assert/strict';
import { STREAM_INTERFACE_TOOLS, toolArgumentsError } from './src/pipeline.js';

const {inputSchema} = STREAM_INTERFACE_TOOLS.find(row => row.name === 'editor_operation');
const check = args => toolArgumentsError(inputSchema, args, true);
const request = {projectId:'project',client:'Codex',model:'model-id',editor:'unreal',
  tool:'ue_session',arguments:{},reference:'d8af25324dae4be78aff332ae32e68f0'};

test('editor accepts MCP identity and forwards the nested tool arguments', () => {
  assert.equal(check(request), '');
  assert.equal(check({...request,client:'Qwen Code',editor:'blender',tool:'blender_tree',arguments:{depth:1}}), '');
});
test('editor requires the client, model and job reference and rejects extra envelope fields', () => {
  for(const key of ['client','model','reference','projectId','editor','tool']){
    const copy = {...request};
    delete copy[key];
    assert.ok(check(copy),key);
  }
  for(const patch of [{model:''},{client:''},{admin:true},{editor:'invalid'},{arguments:'{}'}]){
    assert.ok(check({...request,...patch}));
  }
});
