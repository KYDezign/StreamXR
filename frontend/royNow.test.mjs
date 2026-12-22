import test from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {registerHooks} from 'node:module';
import {transformSync} from 'rolldown/utils';
import {createElement as h} from 'react';
import {renderToStaticMarkup as render} from 'react-dom/server';

const file=new URL('./src/RoyTimeline.jsx',import.meta.url);
const hooks=registerHooks({
  resolve(name,ctx,next) {
    if(name==='./RoyAvatar')return {url:'data:text/javascript,export default function Avatar(){return null}',shortCircuit:true};
    if (name==='./RoyTimeline.css') return {url:'data:text/javascript,export default null',shortCircuit:true};
    return next(name,ctx);
  },
  load(url,ctx,next) {
    if (url!==file.href) return next(url,ctx);
    const out=transformSync(file.pathname,readFileSync(file,'utf8'),{jsx:{runtime:'automatic'}});
    assert.deepEqual(out.errors,[]);
    return {format:'module',shortCircuit:true,source:out.code};
  },
});
const {RoyNow}=await import(file);
hooks.deregister();

test('Roy only shows an inline process while actually running',()=>{
  const now=Math.floor(Date.now()/1000);
  const panel=(state,until=now+10)=>render(h(RoyNow,{feed:{now,work:{state,label:'step',until,started:now}}}));
  for(const s of ['waiting','blocked','done','paused'])assert.equal(panel(s),'');
  assert.equal(panel('running',now-1),'');
  assert.match(panel('running'),/step/);
  assert.match(render(h(RoyNow,{phase:{label:'check',done:[],started:now}})),/check/);
});
