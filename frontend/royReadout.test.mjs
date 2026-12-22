import test from 'node:test';
import assert from 'node:assert/strict';
import {readout} from './src/royReadout.js';

const active={state:'active',stage:'fabricate',started:30,lease:180,events:[]};

test('Only a fresh, leased step has an elapsed timer. A start event alone cannot establish activity',()=>{
  assert.deepEqual(readout(active,100,100),{running:true,label:'Шаг выполняется',timer:'00:01:10'});
  assert.equal(readout(active,100,101).timer,'00:01:11');
  assert.equal(readout({...active,lease:9000},3700,3702).timer,'01:01:12');
  const start={stage:'fabricate',status:'start'};
  for (const g of [{...active,lease:0,events:[start]},{...active,started:0},{...active,started:110}]) {
    const status=readout(g,100,100);
    assert.ok(!status.running && !status.timer);
  }
});

test('A stalled refresh or expired lease suppresses the timer. A paused order stays paused',()=>{
  assert.deepEqual(readout(active,100,115),{stale:true,label:'Данные устарели'});
  assert.deepEqual(readout(active,179,180),{stale:true,label:'Нет подтверждения от исполнителя'});
  assert.deepEqual(readout({...active,state:'paused',due:300},100,170),{label:'Пауза'});
  assert.equal(readout(active,116,117).timer,'00:01:27');
});

test('Retry countdown explains the failure of this step only',()=>{
  const error={stage:'fabricate',status:'error',detail:'MCP provider · stream interrupted'};
  const waiting={...active,started:0,lease:0,due:161,events:[error]};
  assert.deepEqual(readout(waiting,100,100),
    {label:'Повтор через',timer:'00:01:01',reason:'Ответ модели прервался.'});
  assert.equal(readout(waiting,100,102).timer,'00:00:59');
  assert.deepEqual(readout(waiting,161,162),{label:'Ожидание повтора',reason:'Ответ модели прервался.'});
  assert.equal(readout({...waiting,stage:'store'},100,100).reason,'');
  assert.equal(readout({...waiting,events:[{status:'ok'},error]},100,100).reason,'');
});
