import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { registerHooks } from 'node:module';
import { transformSync } from 'rolldown/utils';
import { createElement as h } from 'react';
import { renderToStaticMarkup as render } from 'react-dom/server';

const file = new URL('./src/RoySemantic.jsx',import.meta.url);
const hooks = registerHooks({load(url,ctx,next) {
  if (url!==file.href) return next(url,ctx);
  const out=transformSync(file.pathname,readFileSync(file,'utf8'),{jsx:{runtime:'automatic'}});
  assert.deepEqual(out.errors,[]);
  return {format:'module',shortCircuit:true,source:out.code};
}});
const {default:Panel,Knowledge,semanticReader}=await import(file);
hooks.deregister();

const card={id:'link:abc',title:'Поле',detail:'Подробности',source:'<img>',kind:'Связь',
  revision:'r7',state:'draft',examples:['Пример'],reviewable:true};
const view={project:'p',goal:1,revision:'snapshot',canReview:true,cards:[card],more:0,
  totals:{links:1,metrics:0,concepts:2,unresolved:0},experience:{}};

test('Knowledge is lazy, compact, escaped and scoped to reviewable fields',()=>{
  let reads=0;
  const closed=render(h(Panel,{project:'p',goal:1,call:()=>{reads++}}));
  assert.equal(reads,0);
  assert.match(closed,/aria-expanded="false"/);
  assert.doesNotMatch(closed,/type="search"/);
  const draw=data=>render(h(Knowledge,{data,review:()=>{}}));
  const html=draw({...view,cards:Array.from({length:6},(_,i)=>({...card,id:String(i)})),
    experience:{objects:7,compared:1,advised:2,partial:1,recurring:3,withdrawn:1}});
  assert.equal((html.match(/<details/g)||[]).length,4);
  assert.match(html,/&lt;img&gt;/);
  assert.match(html,/Повторяющихся проблем 3/);
  assert.match(html,/не означают приёмку/);
  assert.match(html,/Подтвердить связь/);
  assert.doesNotMatch(draw({...view,canReview:false}),/Подтвердить связь/);
  assert.doesNotMatch(draw({...view,cards:[{...card,reviewable:false}]}),/Подтвердить связь/);
  assert.match(draw({...view,cards:[{...card,state:'confirmed'}]}),/Вернуть в черновики/);
});

test('Latest query wins and closing the panel discards late answers',async()=>{
  const pending=[],published=[];
  const reader=semanticReader(()=>new Promise(r=>pending.push(r)),'p',1,r=>published.push(r));
  const first=reader.read(''), second=reader.read('Роль');
  pending[1](view);
  await second;
  pending[0](view);
  await first;
  assert.equal(published.at(-1).query,'Роль');
  const stale=reader.read('Показатель');
  reader.cancel();
  pending[2](view);
  await stale;
  assert.equal(published.filter(r=>r.data).length,1);
});

test('Denied, malformed and cross-scope results remove all content',async()=>{
  for (const bad of [{goal:2},{project:'other'},{cards:[{}]},{error:'denied'},null]) {
    let last,reads=0;
    const reader=semanticReader(async()=>{
      if (!reads++) return view;
      if (!bad) throw Error('private');
      return {...view,...bad};
    },'p',1,r=>{ last=r; });
    await reader.read('');
    assert.ok(last.data);
    await reader.read('');
    assert.ok(last.error);
    assert.ok(!last.data);
    assert.doesNotMatch(last.error,/private/);
  }
});

test('Explicit decisions use the exact displayed card and its revision',async()=>{
  const calls=[];
  const reader=semanticReader(async q=>{calls.push(q); return view;},'p',1,()=>{});
  await reader.read('связь');
  assert.deepEqual(calls[0],{action:'semantic',project:'p',goal:1,query:'связь'});
  for (const decision of ['confirmed','rejected','draft']) {
    await reader.read('связь',{card,decision});
    assert.deepEqual(calls.at(-1),{action:'semantic_review',project:'p',goal:1,query:'связь',
      revision:'r7',id:'link:abc',decision,confirm:true});
  }
  await reader.read('связь',{card:{...card,revision:'other'},decision:'confirmed'});
  assert.equal(calls.length,4);
  reader.cancel();
  await reader.read('связь',{card,decision:'confirmed'});
  assert.equal(calls.length,4);
});
