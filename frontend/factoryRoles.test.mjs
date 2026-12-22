import assert from 'node:assert/strict';
import test from 'node:test';
import { abilities } from './src/arsenalCatalog.js';
import { primeOwnRoles, roleTextById, roleTextFor } from './src/pipeline.js';

test('Общие задачи двойника не получают проектную роль из старого профиля', async t => {
  const previous = globalThis.window;
  t.after(() => {
    if (previous === undefined) delete globalThis.window;
    else globalThis.window = previous;
  });
  const roles = [{id: 'legacydigitaltwin', enabled: true, instruction: 'private'}];
  globalThis.window = { __TAURI_INTERNALS__: { invoke(cmd) {
    if (cmd === 'sx_agents') return roles;
    if (cmd === 'sx_knowledge_info' || cmd === 'sx_knowledge_read') return {};
    throw new Error(cmd);
  } } };
  const {role} = abilities.find(row => row.id === 'F1');
  assert.equal(role, 'digital-twin');
  await primeOwnRoles();
  assert.equal(roleTextById(role), '');
  assert.equal(roleTextFor('Проверь цифровой двойник'), '');
  assert.equal(roleTextById('legacydigitaltwin'), '');
  roles.push({id: role, enabled: true, instruction: 'neutral'});
  await primeOwnRoles();
  assert.equal(roleTextById('legacydigitaltwin'), 'neutral');
  assert.equal(roleTextFor('Статус цифрового двойника'), 'neutral');
  roles.shift();
  await primeOwnRoles();
  assert.equal(roleTextFor('legacydigitaltwin'), 'neutral');
  assert.equal(roleTextById(role), 'neutral');
});
