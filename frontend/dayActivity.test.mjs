import test from 'node:test';
import assert from 'node:assert/strict';
import { localDay, dayActivity } from './src/dayActivity.js';

test('local midnight boundaries and distinct activity measures', () => {
  const at = new Date(2026,11,10,14).getTime();
  const {start,end} = localDay(at);
  assert.equal(new Date(start).getHours(),0);
  assert.equal(new Date(end).getDate(),11);
  const kinds=['request','request','work_call_start','work_call_finish','verification','practice_verified','checkpoint'];
  const rows=kinds.map(kind=>({at,task:'one',kind,status:'verified'}));
  rows.push({at:end,kind:'work_call_finish'},{at:start-1,kind:'practice_verified'});
  const d=dayActivity(rows,start,end);
  assert.deepEqual([d.tasks,d.actions,d.verified,d.practices],[1,1,1,1]);
  assert.equal(d.buckets.find(b=>b.at===at).count,1);
});
