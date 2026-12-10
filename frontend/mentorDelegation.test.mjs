import test from 'node:test';
import assert from 'node:assert/strict';
import { advanceMentorCascade, autoMentorAction, mentorCandidate, mentorState, mentorTrialOrigin, recordMentorTrial, saveMentor, startMentorCascade } from './src/mentorFlow.js';

test('mentor work stays with its originating project, folder, session and message', async () => {
  const store = new Map();
  globalThis.localStorage = { getItem: key => store.get(key), setItem: (key, value) => store.set(key, value) };
  globalThis.window = new EventTarget();
  let decision;
  window.__TAURI_INTERNALS__ = { invoke: async (command, args) => {
    if (command === 'sx_decision_log') { decision = args.entry; return; }
    assert.equal(command, 'sx_ollama_chat');
    return { text: JSON.stringify({useful:true, reason:'Есть проверка.'}) };
  } };
  saveMentor({mode: 'auto'});
  const origin = {channel:'mcp', reference:'job-1', session:'project-1:dev', message:'message-1'};
  const source = {projectId:'project-1', projectPath:'D:/project-a', origin};
  assert.ok(startMentorCascade({turnId:'turn-1',reason:'tool_format'}, 'local-model', source));
  const state = mentorState();
  const attempt = {id:'attempt-1', via:'mcp', target:'Codex', status:'waiting', deadline:Date.now()+60000};
  saveMentor({...state, cascade:{...state.cascade, index:2, attempts:[attempt]}});
  const outgoing = autoMentorAction('mentor_request', {client:'Codex'});
  assert.deepEqual(Object.keys(outgoing).sort(), ['createdAt','id','question','target']);
  autoMentorAction('mentor_reply', {client:'Codex', id:attempt.id, reply:'Проверь сохранённое состояние.', model:'review-model'});
  await advanceMentorCascade({connected:true});
  const candidate = mentorCandidate();
  const active = {projectId:source.projectId, projectPath:source.projectPath, session:origin.session, model:'local-model'};
  assert.deepEqual(mentorTrialOrigin(candidate, active), {...origin, delegation:{
    parentTurnId:'turn-1', attemptId:'attempt-1', mentor:'Codex', mentorModel:'review-model', executorModel:'local-model',
  }});
  for (const change of [{projectId:'project-2'}, {projectPath:'D:/other'}, {session:'project-1:dev:other'}]) {
    assert.equal(mentorTrialOrigin(candidate, {...active, ...change}), null);
  }
  assert.equal(mentorTrialOrigin({...candidate, source:undefined}, active), null);
  assert.ok(await recordMentorTrial('turn-1', 'attempt-1', {status:'answered', mentorVerified:true, turnId:'turn-2'}));
  assert.deepEqual([decision.turnId, decision.attemptId, decision.evidenceTurnId], ['turn-1','attempt-1','turn-2']);
  assert.deepEqual(decision.origin, origin);
  assert.deepEqual([decision.projectId, decision.mentor, decision.model, decision.executorModel],
    ['project-1','Codex','review-model','local-model']);
});
