import test from 'node:test';
import assert from 'node:assert/strict';
import directory from '../ontology/roy_team.json' with { type: 'json' };
import { classificationGuide, executionPlan, executionSchema } from './src/royExecution.js';
import { selectTeam, teamCatalog, workTypes } from './src/royTeam.js';

const fullId = role => role === 'roy' ? role : 'roy-' + role;
const agents = Object.keys(directory.roles).map(key => ({
  id: fullId(key), enabled: true, name: 'UNTRUSTED_NAME', instruction: 'UNTRUSTED_INSTRUCTION',
}));

test('Each work type preserves its assignment, limits, and independent evidence contract', () => {
  for (const workType of workTypes()) {
    const work = directory.work_types[workType];
    const expected = selectTeam(workType, agents);
    const plan = executionPlan(workType, agents, []);
    assert.deepEqual(Object.keys(plan).sort(), [
      'evidence', 'executor', 'instruction', 'label', 'reviewLabel', 'reviewer', 'skill', 'workType',
    ]);
    for (const [key, value] of Object.entries(expected)) assert.equal(plan[key], value);
    assert.notEqual(plan.executor, plan.reviewer);
    for (const part of [work.subject, work.subject_type, ...work.operations, work.result_type,
      work.deliverable, work.restriction, plan.skill, plan.evidence, plan.label, plan.reviewLabel,
      plan.executor, plan.reviewer]) {
      assert.ok(plan.instruction.includes(part), workType + ' · ' + part);
    }
    assert.ok(plan.instruction.includes('не выдаёт прав'));
    assert.ok(!plan.instruction.includes('UNTRUSTED'));
  }
});

test('The selected specialty controls skill, evidence and available read sources', () => {
  const cases = [
    ['unreal_blueprint', 'ue-dsl', 'ue_dependencies'],
    ['unreal_map', 'ue-map-backup', 'ue_play_state'],
    ['figma_tokens', 'figma-tokens', 'figma_token_snapshot'],
    ['install_review', 'install-gate', 'sx_state'],
    ['project_status', 'stream-queue', 'sx_desktop'],
  ];
  for (const [workType, skill, tool] of cases) {
    const plan = executionPlan(workType, agents);
    assert.equal(plan.skill, skill);
    assert.ok(plan.instruction.includes(tool));
  }
  const status = executionPlan('project_status', agents);
  assert.equal(status.evidence, directory.work_types.project_status.evidence);
  assert.ok(!status.instruction.includes('sx_jobs'));
  const calc = executionPlan('calculation', agents);
  assert.ok(calc.instruction.includes(directory.work_types.calculation.instruction));
  assert.equal(calc.evidence, directory.work_types.calculation.evidence);
});

test('Only an explicit veto on the selected skill blocks its execution', () => {
  const disabled = { id: 'ue-dsl', enabled: false };
  for (const rows of [[disabled], [{ id: 'ue-dsl', enabled: true }, disabled]]) {
    assert.throws(() => executionPlan('unreal_blueprint', agents, rows), /отключён/u);
  }
  const expected = executionPlan('unreal_scene', agents, []);
  assert.deepEqual(executionPlan('unreal_scene', agents, [
    disabled, { id: 'ue-scene', name: 'UNTRUSTED_NAME', instruction: 'UNTRUSTED_TEXT' },
  ]), expected);
  assert.throws(() => executionPlan('unreal_scene', agents, {}));
});

test('Availability may change the reviewer but cannot assign the executor to inspect itself', () => {
  const available = agents.filter(row => row.id !== 'roy-verifier');
  const plan = executionPlan('unreal_scene', available);
  assert.equal(plan.reviewer, 'roy-reviewer');
  assert.equal(plan.reviewLabel, directory.roles.reviewer.title);
  assert.throws(() => executionPlan('unreal_scene', available.filter(row => row.id !== plan.reviewer)));
  assert.throws(() => executionPlan('unreal_scene', agents.filter(row => row.id !== 'roy-unreal')));
  assert.throws(() => executionPlan('constructor', agents));
  assert.throws(() => executionPlan('Покажи список акторов', agents));
});

test('Classification may only return a decision and ordered catalog types with dependencies', () => {
  const shape = executionSchema();
  assert.equal(shape.type, 'object');
  assert.equal(shape.additionalProperties, false);
  assert.deepEqual(shape.required, ['decision', 'steps']);
  assert.deepEqual(Object.keys(shape.properties), shape.required);
  assert.deepEqual(shape.properties.decision.enum, ['cancel', 'unclear', 'previous', 'current']);
  const steps = shape.properties.steps;
  assert.equal(steps.type, 'array');
  assert.equal(steps.maxItems, 8);
  assert.equal(steps.items.additionalProperties, false);
  assert.deepEqual(steps.items.required, ['work_type', 'depends_on']);
  assert.deepEqual(Object.keys(steps.items.properties), steps.items.required);
  assert.deepEqual(steps.items.properties.work_type.enum, workTypes());
  steps.items.properties.work_type.enum.pop();
  assert.deepEqual(executionSchema().properties.steps.items.properties.work_type.enum, workTypes());
  const guide = classificationGuide();
  assert.ok(guide.includes(teamCatalog()));
  for (const value of shape.properties.decision.enum) assert.ok(guide.includes(value));
});
