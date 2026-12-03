import test from 'node:test';
import assert from 'node:assert/strict';
import { sessionRows, withMessageIds, readChatFiles, attachmentPrompt } from './src/chatSessions.js';
import { enqueueTask, normDb } from './src/backlogOps.js';
import { openChatArchive } from './src/chatArchive.js';
import { acceptVerdict, openAnswerReview, checkWithModel } from './src/answerReview.js';
import { newDevice, deviceFingerprint, packSkill, unpackSkill } from './src/skillExchange.js';

test('legacy, project and additional chat sessions retain independent identities',()=>{
  const items=withMessageIds({'none:dev':[{role:'user',content:'Старый вопрос'}], 'p:dev':[{role:'user',content:'Проект'}],'none:dev:a':[]});
  assert.deepEqual(withMessageIds(items),items);
  assert.equal(items['none:dev'][0].content,'Старый вопрос');
  assert.deepEqual(sessionRows(items,'none:dev').map(s=>s.key),['none:dev','none:dev:a']);
});
test('chat storage migrates once and serializes updates, preserving native records',async()=>{
  const db=new Map(),calls=[];
  const invoke=async(cmd,args)=>{if(cmd==='sx_chat_sessions')return [...db.values()];
    assert.equal(args.expected,db.get(args.session)?.revision ?? null);
    const revision=String(calls.length+1);calls.push(args.session);
    db.set(args.session,{...args,revision});return revision;};
  const legacy={'none:dev':[{role:'user',content:'первый вопрос'}]};
  const a=await openChatArchive(legacy,invoke);const id=a.initial['none:dev'][0].id;
  await Promise.all([a.persist(a.initial),a.persist({...a.initial,'p:dev':[{id:'1',role:'ask'}]})]);
  assert.deepEqual(db.get('p:dev').rows,[]);assert.equal(calls.length,2);
  const b=await openChatArchive(legacy,invoke);await b.persist(b.initial);
  assert.equal(b.initial['none:dev'][0].id,id);assert.equal(calls.length,2);
  await b.persist({...b.initial,'none:dev':[]});
  assert.deepEqual((await openChatArchive(legacy,invoke)).initial['none:dev'],[]);
});
test('a delivered message is idempotent after completion, equal titles can originate in other sessions',()=>{
  const db=normDb({}),origin={session:'none:dev',message:'x'},args={title:'Проверить макет',origin};
  const first=enqueueTask(db,args,'test');db.tasks[0].status='done';
  assert.equal(enqueueTask(db,args,'test').id,first.id);
  assert.equal(enqueueTask(db,{...args,origin:{session:'p:dev',message:'x'}},'test').created,true);
  assert.equal(db.tasks.length,2);
});
test('attachments keep their original text and reject binary or excessive content',async()=>{
  const f=new File(['план,срок\nдизайн,завтра'],'план.csv');
  const inputs=await readChatFiles([f]);assert.match(attachmentPrompt('Проверь',inputs),/дизайн,завтра/);
  await assert.rejects(()=>readChatFiles([new File([new Uint8Array([0,5])],'x.txt')]),/двоичные/);
  await assert.rejects(()=>readChatFiles([new File([new Uint8Array(256*1024+1)],'x.txt')]),/256/);
});
const ticket=()=>openAnswerReview({question:'2+2?',answer:'5',target:'Учитель',model:'teacher',via:'api',workerModel:'worker'});
const reply=(verdict,note,answer)=>JSON.stringify({verdict,note,answer});
test('only a second positive mentor verdict can replace a disputed answer',async()=>{
  const calls=[];
  const done=await checkWithModel(ticket(),async t=>t.round===1?reply('revise','Пересчитать','4'):reply('correct','Сумма равна четырём'),t=>calls.push(t));
  assert.deepEqual(calls.map(t=>t.status),['pending','accepted']);
  assert.equal(done.original,'5');assert.equal(done.candidate,'4');assert.notEqual(done.id,ticket().id);
});
test('unknown, expired, circular and malformed reviews cannot certify an answer',()=>{
  const t=ticket();assert.throws(()=>acceptVerdict(t,reply('correct','ok'),'worker'),/другая/);
  assert.throws(()=>acceptVerdict(t,'yes','teacher'),/вердикт/);
  assert.throws(()=>acceptVerdict(t,reply('correct','ok'),'teacher',t.expires),/истёк/);
  assert.equal(acceptVerdict(t,reply('unknown','нет данных'),'teacher').status,'unverified');
  const retry=acceptVerdict(t,reply('revise','пересчитать','4'),'teacher');
  assert.equal(acceptVerdict(retry,reply('revise','снова','6'),'teacher').status,'unverified');
});
test('isolated devices recover signed rules, stable revision, and reject tampered ciphertext',async()=>{
  const a=await newDevice(),b=await newDevice(),phrase='локальная проверочная фраза';
  const rule={id:'example',name:'Проверка',method:'Сверить текст и размеры на втором примере.',triggers:['макет'],privateChat:'never export'};
  const pkt=await packSkill(rule,a,phrase), item=await unpackSkill(pkt,phrase);
  assert.equal(item.fingerprint,await deviceFingerprint(a.publicKey));assert.notEqual(item.fingerprint,await deviceFingerprint(b.publicKey));
  assert.equal(item.rule.privateChat,undefined);assert.equal(item.rule.method,rule.method);
  assert.equal(item.revision,(await unpackSkill(await packSkill(rule,a,phrase),phrase)).revision);
  assert.notEqual(item.revision,(await unpackSkill(await packSkill({...rule,method:'Вторая редакция.'},a,phrase),phrase)).revision);
  assert.equal(JSON.stringify(pkt).includes('Сверить'),false);
  await assert.rejects(()=>unpackSkill(pkt,phrase+'x'),/фраза/);
  const changed={...pkt,data:(pkt.data.startsWith('A')?'B':'A')+pkt.data.slice(1)};
  await assert.rejects(()=>unpackSkill(changed,phrase),/повреждён/);
});