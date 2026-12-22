import test from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {registerHooks} from 'node:module';
import {transformSync} from 'rolldown/utils';
import {createElement as h} from 'react';
import {renderToStaticMarkup as render} from 'react-dom/server';
import {createPreviewReader,selectedView,selectVersion,versionId,versions,versionTitle,watchPreview} from './src/royPreview.js';

const main={version:2,phase:0,revision:'b'.repeat(64),label:'Готовая форма',reviewed:true,rework:true};
const earlier={...main,version:1,revision:'a'.repeat(64)};
const other={...main,version:3,phase:1,revision:'c'.repeat(64),label:'Монтаж'};
const image='data:image/jpeg;base64,/9j/2Q==';
const request={action:'preview',project:'p',goal:7,version:2,revision:main.revision,view:'iso'};

test('Latest main assembly follows changes unless a specific version was selected',()=>{
  const items=versions([earlier,main,other,null,{...main,revision:'bad'},{...main,phase:-1}]);
  assert.deepEqual(items,[other,main,earlier]);
  assert.equal(selectVersion(items),main);
  assert.equal(selectVersion(items,versionId(earlier)),earlier);
  assert.equal(selectVersion(items,versionId({...earlier,revision:'f'.repeat(64)})),main);
  assert.equal(selectVersion([other]),other);
  assert.equal(versionTitle({...main,label:'Основная сцена'}),'№2 · Основная сцена');
  assert.equal(versionTitle({...other,label:'Этап 2'}),'№3 · Этап 2');
  assert.equal(selectedView(main,'beauty'),'iso');
  assert.equal(selectedView({...main,hasBeauty:true},'top'),'top');
});

test('Only the visible JPEG with a matching scope, version and view can be displayed',async()=>{
  let count=0;
  const read=createPreviewReader(async q=>{count++;assert.deepEqual(q,request);return {...q,image};},'p');
  const args=[7,2,main.revision,'iso'];
  assert.deepEqual(await Promise.all([read(...args),read(...args)]),[image,image]);
  await assert.rejects(read(7,2,main.revision,'unknown'));
  assert.equal(count,1);
  for (const bad of [{goal:8},{project:'other'},{version:1},{view:'top'},{revision:earlier.revision},
    {image:'https://example.org'},{image:'data:image/svg+xml;base64,YQ=='},{error:'denied'}]) {
    const invalid=createPreviewReader(async q=>({...q,image,...bad}),'p');
    await assert.rejects(invalid(...args));
  }
});

test('Hidden or folded previews wait, repeated notifications coalesce, stale replies are discarded',async()=>{
  const page=new EventTarget(), results=[];
  let show,finish,reads=0;
  class Observer {
    constructor(update) { show=()=>update([{isIntersecting:true}]); }
    observe() {}
    disconnect() {}
  }
  const start=(read)=>watchPreview({},read,x=>results.push(x),page,Observer);
  const stop=start(()=>{reads++;return new Promise(resolve=>{finish=resolve;});});
  page.dispatchEvent(new Event('visibilitychange'));
  page.hidden=true;
  show();
  assert.equal(reads,0);
  page.hidden=false;
  page.dispatchEvent(new Event('visibilitychange'));
  show();
  assert.equal(reads,1);
  stop();
  const close=start(async()=>image);
  show();
  finish('stale');
  await Promise.resolve();
  close();
  assert.deepEqual(results,[image]);
});

test('Panel starts with the latest primary image, four views and labelled alternatives',async()=>{
  const file=new URL('./src/RoyProgress.jsx',import.meta.url);
  const hooks=registerHooks({
    resolve(name,ctx,next) {
      if (ctx.parentURL===file.href && ['./RoyAvatar','./RoySemantic','./RoyProgress.css'].includes(name))
        return {url:'data:text/javascript,export default null',shortCircuit:true};
      return next(name,ctx);
    },
    load(url,ctx,next) {
      if (url!==file.href) return next(url,ctx);
      const out=transformSync(file.pathname,readFileSync(file,'utf8'),{jsx:{runtime:'automatic'}});
      assert.deepEqual(out.errors,[]);
      return {format:'module',shortCircuit:true,source:out.code};
    },
  });
  try {
    const {BuildPreview,StepStatus,WorkshopLessons,ReviewActions,Counters}=await import(file);
    const pausedGoal={state:'paused',decision:{choices:['m02','replan','research'],receipt:'c'.repeat(64)},
      workshopLessons:[],catalog:59,buildCount:8,accepted:0,review:0,returned:1};
    const actions=render(h(ReviewActions,{g:pausedGoal}));
    for (const text of ['Исправить m02','Отклонить и переделать','Найти новые ракурсы','Приёмка закрыта']) assert.ok(actions.includes(text));
    assert.doesNotMatch(actions,/Принять/);
    assert.doesNotMatch(render(h(ReviewActions,{g:pausedGoal,archived:true})),/Исправить m02/);
    assert.doesNotMatch(render(h(ReviewActions,{g:{...pausedGoal,state:'active'}})),/Исправить m02/);
    assert.match(render(h(Counters,{g:pausedGoal})),/Объектов в каталоге/);
    assert.match(render(h(Counters,{g:pausedGoal})),/Принято объектов/);
    assert.equal(selectVersion([{...main,archived:true},other]),other);
    const html=render(h(BuildPreview,{items:[other,main,earlier],title:'Панель',goal:7,read:()=>assert.fail()}));
    assert.match(html,/selected="">№2 · Основная/);
    assert.match(html,/№3 · Этап 2 · Монтаж/);
    assert.match(html,/На доработке/);
    assert.match(html,/aria-pressed="true">Общий вид/);
    assert.doesNotMatch(html,/Рендер/);
    const color=render(h(BuildPreview,{items:[{...main,hasBeauty:true}],title:'Объект',goal:7}));
    assert.match(color,/aria-pressed="true">Рендер/);
    for (const label of ['Спереди','Справа','Сверху']) assert.ok(html.includes(label));
    assert.match(html,/<dialog/);
    assert.doesNotMatch(html,/<img/);
    const g={state:'active',stage:'fabricate',stageLabel:'Разрабатываю модуль',provider:'qwen',
      model:'qwen4-max',effort:'xhigh',role:'coder'};
    const step=render(h(StepStatus,{g,status:{running:true}}));
    for (const text of ['Разрабатываю модуль','Модель шага','qwen4-max','Глубина','xhigh','MCP · Qwen Code'])
      assert.ok(step.includes(text));
    assert.doesNotMatch(step,/Модель отвечает/);
    const paused=render(h(StepStatus,{g:{...g,state:'paused'},status:{label:'Пауза'}}));
    assert.doesNotMatch(paused,/Разрабатываю модуль/);
    assert.equal(render(h(WorkshopLessons,{})),'');
    assert.match(render(h(WorkshopLessons,{items:[]})),/Подтверждённых уроков пока нет/);
    const lessons=render(h(WorkshopLessons,{items:['Проверить опору',' ',null,'Проверить опору','<svg>']}));
    assert.match(lessons,/Подтверждённые уроки · 2/);
    assert.match(lessons,/&lt;svg&gt;/);
    assert.doesNotMatch(lessons,/<svg>/);
  } finally { hooks.deregister(); }
});
