import assert from 'node:assert/strict';
import test from 'node:test';
import { readFileSync } from 'node:fs';
import { chatBlocks, revealMessage } from './src/chatActivity.js';

test('command groups preserve transcript anchors, old chats and turn boundaries', () => {
  const user = { role: 'user' };
  const old = { role: 'tool', content: 'legacy' };
  const first = { ...old, turnId: 't1' };
  const failed = { ...first, failed: true };
  const second = { ...old, turnId: 't2' };
  const rows = [user, old, old, first, failed, second, user, second];
  const blocks = chatBlocks(rows);
  assert.deepEqual(blocks.map(b => b.index), [0, 1, 3, 5, 6, 7]);
  assert.deepEqual(blocks[2].commands, [first, failed]);
  assert.equal(blocks[4].message, user);
});

test('search opens a folded command before scrolling', () => {
  const group = { open: false };
  revealMessage({ closest: () => group, scrollIntoView: () => assert.equal(group.open, true) });
  revealMessage(null);
});

test('every core view belongs to one navigable area', () => {
  const topology = JSON.parse(readFileSync(new URL('../core/ui_topology.json', import.meta.url)));
  const ids = topology.coreAreas.flatMap(area => area.views);
  assert.deepEqual([...ids].sort(), topology.coreTabs.map(tab => tab.id).sort());
  assert.equal(new Set(ids).size, ids.length);
});
