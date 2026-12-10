import test from 'node:test';
import assert from 'node:assert/strict';
import { advanceMentorCascade, autoMentorAction, closeUnboundMentorTrial, mentorCandidate, mentorState, mentorTrialOrigin, recordMentorTrial, runMentorTrial, saveMentor, startMentorCascade, verifiedMentorStep } from './src/mentorFlow.js';

test('mentor work stays with its originating project, folder, session and message', async () => {
  const store = new Map();
  globalThis.localStorage = { getItem: key => store.get(key), setItem: (key, value) => store.set(key, value) };
  globalThis.window = new EventTarget();
  let decision;
  let revision = 'issued';
  window.__TAURI_INTERNALS__ = { invoke: async (command, args) => {
    if (command === 'sx_decision_log') { decision = args.entry; return; }
    if (command === 'core_policy_revision') return revision;
    assert.equal(command, 'sx_ollama_chat');
    return { text: JSON.stringify({useful:true, reason:'Есть проверка.'}) };
  } };
  saveMentor({mode: 'auto'});
  const origin = {channel:'mcp', reference:'job-1', session:'project-1:dev', message:'message-1'};
  const source = {projectId:'project-1', projectPath:'D:/project-a', origin, policyRevision:revision};
  assert.ok(startMentorCascade({turnId:'turn-1',reason:'tool_format',workKey:'plan',stepId:'B01'}, 'local-model', source));
  const state = mentorState();
  assert.equal(JSON.parse(state.cascade.signature)[0], source.projectId);
  const attempt = {id:'attempt-1', via:'mcp', target:'Codex', status:'waiting', deadline:Date.now()+60000};
  saveMentor({...state, cascade:{...state.cascade, index:2, attempts:[{...attempt, deadline:Date.now()-1}]}});
  assert.throws(() => autoMentorAction('mentor_reply', {client:'Codex', id:attempt.id, model:'review-model', reply:'Поздний ответ'}));
  saveMentor({...state, cascade:{...state.cascade, index:2, attempts:[attempt]}});
  const outgoing = autoMentorAction('mentor_request', {client:'Codex'});
  assert.deepEqual(Object.keys(outgoing).sort(), ['createdAt','id','question','target']);
  autoMentorAction('mentor_reply', {client:'Codex', id:attempt.id, reply:'Проверь сохранённое состояние.', model:'review-model'});
  await advanceMentorCascade({connected:true});
  const candidate = mentorCandidate();
  const active = {projectId:source.projectId, projectPath:source.projectPath, session:origin.session, model:'local-model'};
  assert.deepEqual(mentorTrialOrigin(candidate, active), {...origin, delegation:{
    parentTurnId:'turn-1', attemptId:'attempt-1', planId:'plan', stepId:'B01', mentor:'Codex', mentorModel:'review-model', executorModel:'local-model',
    policyRevision:revision, responseDeadline:attempt.deadline, answeredAt:candidate.answeredAt,
  }});
  for (const change of [{projectId:'project-2'}, {projectPath:'D:/other'}, {session:'project-1:dev:other'}]) {
    assert.equal(mentorTrialOrigin(candidate, {...active, ...change}), null);
  }
  assert.equal(mentorTrialOrigin({...candidate, source:undefined}, active), null);
  const accepted = mentorState();
  const trial = mentorTrialOrigin(candidate, active);
  assert.ok(candidate.answeredAt <= attempt.deadline);
  const success = await runMentorTrial(trial, async () => ({status:'answered', mentorVerified:true, mentorStepId:'B01', turnId:'turn-2'}));
  assert.ok(await recordMentorTrial('turn-1', 'attempt-1', success));
  assert.deepEqual([decision.turnId, decision.attemptId, decision.evidenceTurnId], ['turn-1','attempt-1','turn-2']);
  assert.deepEqual(decision.origin, origin);
  assert.deepEqual([decision.projectId, decision.mentor, decision.model, decision.executorModel],
    ['project-1','Codex','review-model','local-model']);
  saveMentor(accepted);
  revision = 'changed';
  const stopped = await runMentorTrial(trial, () => assert.fail('stale advice ran'));
  assert.equal(stopped.status, 'interrupted');
  await recordMentorTrial('turn-1', 'attempt-1', stopped);
  assert.equal(mentorState().cascade.status,'interrupted');
  assert.deepEqual([decision.policyRevision, decision.checkedPolicyRevision], ['issued','changed']);
  assert.equal(Object.hasOwn(decision,'verified'), false);
  saveMentor(accepted);
  await closeUnboundMentorTrial(candidate, candidate.turnId);
  assert.equal(mentorState().cascade.status, 'candidate');
  await closeUnboundMentorTrial(candidate, null);
  assert.equal(mentorState().cascade.status, 'interrupted');
  assert.equal(mentorState().cascade.attempts.at(-1).reply, candidate.reply);
  assert.deepEqual([decision.turnId, decision.attemptId, decision.evidenceTurnId], ['turn-1','attempt-1',null]);
  assert.ok(startMentorCascade({turnId:'new', reason:'tool_format'}, 'local-model', source));
  await closeUnboundMentorTrial(candidate, null);
  assert.equal(mentorState().cascade.status, 'waiting');
});

test('mentor practice requires a saved receipt for this step, plan and execution', () => {
  const trial = {key:'plan',stepId:'B01'};
  const receipt = {id:'B01',turn:'retry',key:'plan',evidence:'file reread'};
  const row = {id:'B01',status:'done',evidence:receipt.evidence,verification:receipt};
  assert.deepEqual(verifiedMentorStep([row],trial,'retry'),receipt);
  for (const change of [{id:'B02'},{key:'different plan'},{turn:'original'},{evidence:'other file'}]) {
    assert.equal(verifiedMentorStep([{...row,verification:{...receipt,...change}}], trial, 'retry'),null);
  }
  assert.equal(verifiedMentorStep([{...row,status:'doing'}],trial,'retry'),null);
  assert.equal(verifiedMentorStep([{...row,verification:null}],trial,'retry'),null);
});
