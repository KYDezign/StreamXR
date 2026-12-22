import test from 'node:test';
import assert from 'node:assert/strict';
import { operationStatus, callPreview, rowTarget, runRows } from './src/workObservation.js';
import { STREAM_INTERFACE_TOOLS, toolArgumentsError, toolChangedState } from './src/pipeline.js';

test('execution history accepts the optional chat context before dispatch', () => {
  const { inputSchema } = STREAM_INTERFACE_TOOLS.find(tool => tool.name === 'execution_trace');
  assert.equal(toolArgumentsError(inputSchema, {}, true), '');
  assert.equal(toolArgumentsError(inputSchema, { diagnostics: false, excludeTurn: 't-current' }, true), '');
  assert.ok(toolArgumentsError(inputSchema, { diagnostics: 'false' }, true));
});

test('shows the affected range or layer IDs for a batch and keeps personal input out of the target', () => {
  const target=callPreview({arguments:{workbook:'Итоги',sheet:'Сверка',range:'B2:C9',content:'private'}});
  assert.equal(rowTarget({target}), 'Итоги / Сверка / B2:C9');
  assert.equal(target.content,undefined);
  assert.equal(rowTarget({target:callPreview({arguments:{node_ids:['1:2','1:3','1:4']}})}),'1:2, 1:3 · +1');
});
test('an acknowledged write or click becomes verified only with evidence', () => {
  const report={ok:true,text:'{"dispatched":true}'};
  assert.equal(operationStatus({connector:'excel',tool:'update_cells'},report),'acknowledged');
  assert.equal(operationStatus({connector:'ui',tool:'use_widget'},report),'acknowledged');
  assert.equal(operationStatus({connector:'ui',tool:'use_widget'},{ok:true,text:'{"valueAccepted":true}'}),'verified');
  assert.equal(operationStatus({connector:'files',tool:'fs_edit'},{ok:false}),'error');
  const rows=runRows(['work_call_start','work_call_finish','verification'].map((type,i)=>({
    type,taskId:'run',callId:'write',status:['running','acknowledged','unverified'][i],result:i===2?'Слой изменился':'',t:i,
  })),'run');
  assert.equal(rows.length,1); assert.equal(rows[0].status,'unverified'); assert.equal(rows[0].verification,'Слой изменился');
  const cmd={connector:'figma_bridge',tool:'figma_ds_text'};
  assert.equal(toolChangedState(cmd,{ok:true,text:'{"rows":[{"changed":false}]}'}),false);
  assert.equal(toolChangedState(cmd,{ok:true,text:'{"rows":[{"changed":true}]}'}),true);
});
test('a rejected step has no call and repeated attempts retain distinct evidence after reload', () => {
  const step = { taskId: 'turn', projectId: 'project', planId: 'approved-plan', workTask: 'B01' };
  const events = [
    { ...step, workTask: 'B02', type: 'preflight_reject', status: 'error' },
    { ...step, type: 'work_call_start', callId: 'first' },
    { ...step, type: 'work_call_finish', callId: 'first', status: 'error' },
    { ...step, type: 'work_call_start', callId: 'second' },
    { ...step, type: 'work_call_finish', callId: 'second', status: 'ok' },
    { ...step, type: 'verification', observationId: 'second', status: 'verified', label: 'Unreal confirmed' },
    { taskId: 'turn', type: 'exec', status: 'ok' },
  ];
  const rows = runRows(JSON.parse(JSON.stringify(events)), 'turn', false);
  assert.deepEqual(rows.map(row => row.callId), [undefined, 'first', 'second', undefined]);
  assert.deepEqual(rows.slice(0, 3).map(row => [row.planId, row.workTask, row.status]),
    [['approved-plan', 'B02', 'error'], ['approved-plan', 'B01', 'error'], ['approved-plan', 'B01', 'verified']]);
  assert.equal(rows[2].verification, 'Unreal confirmed');
  assert.equal(rows[3].workTask, undefined);
});

test('Blender measurement completes its own attempt once and keeps the observed scene', () => {
  const base = { taskId: 'drawing', callId: 'measure', tool: 'blender_object_info', methodStep: 'blender_object_info' };
  const rows = runRows([
    { ...base, type: 'work_call_start', status: 'running', t: 100 },
    { ...base, type: 'practice_verified', status: 'ok', t: 200, artifact: 'Block.blend', actualMm: [80, 40, 20] },
    { ...base, type: 'exec', status: 'ok', t: 201 },
  ], 'drawing', false);
  assert.equal(rows.length, 1);
  assert.equal(rows[0].status, 'ok');
  assert.equal(rows[0].artifact, 'Block.blend');
  assert.deepEqual(rows[0].actualMm, [80, 40, 20]);
});
