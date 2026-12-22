import test from 'node:test';
import assert from 'node:assert/strict';
import directory from '../ontology/roy_team.json' with { type: 'json' };
import { selectTeam, teamCatalog, workTypes } from './src/royTeam.js';

const idOf = role => role === 'roy' ? role : 'roy-' + role;
const agent = (role, enabled = true) => ({ id: idOf(role), name: 'Профиль ' + role, enabled });
const roster = Object.keys(directory.roles).map(role => agent(role));

test('The local planner sees every work type without registry text', () => {
  const names = workTypes();
  assert.equal(names.length, 24);
  assert.deepEqual(names, Object.keys(directory.work_types));
  assert.ok(teamCatalog().length <= 1900);
  assert.deepEqual(teamCatalog().split('\n').map(line => line.split(' ')[0]), names);
  names.pop();
  assert.equal(workTypes().length, 24);
});

test('All enabled profiles cover the catalog with a separate reviewer and the registered competency', () => {
  const executors = new Set();
  for (const workType of workTypes()) {
    const work = directory.work_types[workType];
    const chosen = selectTeam(workType, roster);
    assert.deepEqual(chosen, selectTeam(workType, [...roster].reverse()));
    assert.equal(chosen.workType, workType);
    assert.equal(chosen.skill, work.skill);
    assert.equal(chosen.executor, idOf(work.roles[0]));
    assert.notEqual(chosen.executor, chosen.reviewer);
    assert.ok(roster.some(item => item.id === chosen.reviewer));
    executors.add(chosen.executor);
  }
  assert.equal(executors.size, 18);
  assert.deepEqual(executors, new Set(roster.map(profile => profile.id)));
});

test('Names and unrelated entries cannot reassign work or alter the selected skill', () => {
  const profiles = [
    { ...agent('unreal'), name: 'Blender' }, { ...agent('blender'), name: 'Unreal' },
    agent('verifier'), { id: 'unreal', name: 'Unreal', enabled: true },
  ];
  assert.deepEqual(selectTeam('unreal_blueprint', profiles), {
    executor: 'roy-unreal', reviewer: 'roy-verifier', workType: 'unreal_blueprint', skill: 'ue-dsl',
  });
  assert.equal(selectTeam('unreal_map', profiles).skill, 'ue-map-backup');
  assert.equal(selectTeam('unreal_scene', profiles).skill, 'ue-scene');
  assert.equal(selectTeam('blender_model', profiles).executor, 'roy-blender');
  assert.equal(selectTeam('figma_tokens', roster).skill, 'figma-tokens');
  assert.equal(selectTeam('install_review', roster).skill, 'install-gate');
  assert.equal(selectTeam('planning', roster).executor, 'roy');
});

test('Disabled profiles are skipped only in favour of a declared alternative', () => {
  const backup = [agent('unreal'), agent('verifier', false), agent('reviewer')];
  assert.equal(selectTeam('unreal_scene', backup).reviewer, 'roy-reviewer');
  const analysts = [agent('office', false), agent('architect'), agent('reviewer')];
  assert.equal(selectTeam('calculation', analysts).executor, 'roy-architect');
  assert.throws(() => selectTeam('figma_layout', [agent('ux-ui'), agent('verifier')]));
  assert.throws(() => selectTeam('unreal_scene', [agent('unreal'), agent('blender')]));
  assert.throws(() => selectTeam('unreal_scene', [agent('unreal', 'true'), agent('verifier')]));
  assert.throws(() => selectTeam('unreal_scene', [agent('unreal'), agent('unreal', false), agent('verifier')]));
});

test('Unknown ids, missing agents and natural language do not become assignments', () => {
  for (const key of [null, {}, [], '__proto__', 'constructor', 'unreal', 'Проверь открытую сцену Unreal']) {
    assert.throws(() => selectTeam(key, roster));
  }
  for (const value of [undefined, null, {}, [], [agent('verifier')]]) {
    assert.throws(() => selectTeam('acceptance', value));
  }
});
