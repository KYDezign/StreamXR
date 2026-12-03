import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import test from 'node:test';
import vm from 'node:vm';

const code = readFileSync(new URL('./code.js', import.meta.url), 'utf8');

function bridge(overrides = {}) {
  const page = { id: 'page', type: 'PAGE', selection: [] };
  const button = { id: 'button', name: 'Button', type: 'COMPONENT', parent: page, layoutMode: 'HORIZONTAL',
    layoutSizingHorizontal: 'HUG', paddingLeft: 8, componentPropertyDefinitions: { Label: { type: 'TEXT' } } };
  const instance = {
    id: 'instance', name: 'Example', type: 'INSTANCE', parent: button, layoutSizingHorizontal: 'FILL',
    componentProperties: { Label: { type: 'TEXT', value: 'Demo' } },
    getMainComponentAsync: async () => ({ id: 'c', name: 'Original', remote: false }),
  };
  button.children = [instance, { id: 'extra', type: 'RECTANGLE' }];
  page.selection = [button];
  const collections = [{ id: 'c', name: 'Palette', defaultModeId: 'm', modes: [{ modeId: 'm', name: 'Default' }] }];
  const variables = [
    { id: 'base', name: 'Base', variableCollectionId: 'c', resolvedType: 'COLOR', valuesByMode: { m: { r: 0, g: 0, b: 0, a: 1 } } },
    { id: 'status', name: 'Status', variableCollectionId: 'c', resolvedType: 'COLOR', valuesByMode: { m: { type: 'VARIABLE_ALIAS', id: 'base' } } },
  ];
  const context = vm.createContext({ __html__: '', figma: {
    showUI() {}, ui: {}, root: { name: 'Fixture' }, currentPage: page, editorType: 'figma',
    getNodeByIdAsync: async id => id === button.id ? button : null,
    ...overrides,
    variables: { getLocalVariableCollectionsAsync: async () => collections, getLocalVariablesAsync: async () => variables },
  } });
  vm.runInContext(code, context);
  return vm.runInContext('(tool, args) => run(tool, args)', context);
}

test('design context uses real IDs and bounds the scan', async () => {
  const call = bridge();
  const report = await call('figma_design_context', { node_id: 'button', depth: 2, limit: 2 });
  assert.equal(report.pageId, 'page');
  assert.equal(report.truncated, true);
  assert.equal(report.nodes.length, 2);
  assert.equal(report.nodes[0].layout.layoutSizingHorizontal, 'HUG');
  assert.equal(report.nodes[1].component.main.id, 'c');
  assert.equal(report.nodes[1].component.componentProperties.Label.value, 'Demo');
  await assert.rejects(call('figma_design_context', { node_id: 'missing' }));
});

test('batch reads each requested layer once, preserving order and the total budget', async () => {
  const reads = [];
  const call = bridge({ getNodeByIdAsync: async id => {
    reads.push(id);
    return { id, name: id, type: 'FRAME', getPluginData: () => '', children: [{ id: id + '-child', type: 'RECTANGLE' }] };
  } });
  const { reports } = await call('figma_design_context', { node_ids: ['b', 'a'], limit: 3 });
  assert.equal(reports.map(r => r.rootId).join(','), 'b,a');
  assert.equal(reports.map(r => r.nodes.length).join(','), '2,1');
  for (const args of [{ node_ids: [] }, { node_ids: ['a', 'a'] }, { node_ids: ['a', 'b'], limit: 1 },
    { node_ids: ['a'], node_id: 'b' }]) await assert.rejects(call('figma_design_context', args));
  assert.equal(reads.join(','), 'b,a');
});

test('token snapshot preserves mode and alias IDs when paginating', async () => {
  const call = bridge();
  const first = await call('figma_token_snapshot', { collection_id: 'c', limit: 1 });
  assert.equal(first.next_offset, 1);
  assert.equal(first.collections[0].modes[0].id, 'm');
  const next = await call('figma_token_snapshot', { offset: first.next_offset, limit: 1 });
  assert.equal(next.variables[0].valuesByMode.m.aliasId, 'base');
  assert.equal(next.variables[0].valuesByMode.m.inLocalCatalog, true);
  assert.equal(next.next_offset, undefined);
  await assert.rejects(call('figma_token_snapshot', { collection_id: 'missing' }));
});

test('capability handshake advertises the implemented reads', async () => {
  const report = await bridge()('figma_capabilities', {});
  assert(report.read.includes('figma_design_context'));
  assert(report.read.includes('figma_token_snapshot'));
  assert.equal(report.documentAccess, 'dynamic-page');
});


test('Stream DS checks file identity, session, page and concurrent edits', async () => {
  const fileKey = 'V64z9Zu1WugTBDLAkgxilK';
  const page = { id: '3:71', type: 'PAGE' };
  const layer = { type: 'TEXT', id: 'text', parent: page, characters: 'До', fontName: { family: 'Inter', style: 'Regular' },
    getStyledTextSegments: () => [{}], getRangeAllFontNames() { return [this.fontName]; } };
  let whileLoading = () => {};
  const call = bridge({ root: { name: 'Stream DS' }, fileKey,
    getNodeByIdAsync: async id => id === layer.id ? layer : null, loadFontAsync: async () => whileLoading() });
  const session = await call('figma_session', {});
  assert.equal(session.canonicalStreamDS, true);
  const edit = { file_key: fileKey, session: session.session, node_id: 'text', page_id: page.id, before: 'До', after: 'После' };
  await assert.rejects(call('figma_ds_text', { ...edit, session: 'stale' }));
  await assert.rejects(call('figma_ds_text', { ...edit, page_id: 'other' }));
  assert.equal((await call('figma_ds_text', edit)).changed, true);
  assert.equal((await call('figma_ds_text', edit)).changed, false);
  whileLoading = () => { layer.characters = 'Изменено коллегой'; };
  await assert.rejects(call('figma_ds_text', { ...edit, before: 'После', after: 'Новое' }));
  assert.equal(layer.characters, 'Изменено коллегой');
  const clone = bridge({ fileKey: 'copiedFile', root: { name: 'Stream DS' } });
  assert.equal((await clone('figma_session', {})).canonicalStreamDS, false);
  await assert.rejects(clone('figma_create', {}), /копия/u);
});

test('batch text edits validate all layers and load each font once before changing the document', async () => {
  const key='V64z9Zu1WugTBDLAkgxilK', page={id:'p',type:'PAGE'};
  const nodes=Object.fromEntries(['a','b','c'].map(id=>[id,{id,type:'TEXT',parent:page,characters:id,
    fontName:{family:'Inter',style:'Regular'},getRangeAllFontNames(){return [this.fontName]},getStyledTextSegments:()=>[{}]}]));
  let loads=0, duringLoad=()=>{};
  const call=bridge({fileKey:key,getNodeByIdAsync:async id=>nodes[id],loadFontAsync:async()=>{loads++;duringLoad()}});
  const {session}=await call('figma_session',{});
  const edit={file_key:key,session,page_id:'p',edits:[{node_id:'a',before:'a',after:'A'},{node_id:'b',before:'b',after:'B'}]};
  await assert.rejects(call('figma_ds_text',{...edit,edits:[edit.edits[0],edit.edits[0]]}));
  duringLoad=()=>{nodes.b.characters='коллега';};
  await assert.rejects(call('figma_ds_text',edit));assert.equal(nodes.a.characters,'a');
  nodes.b.characters='b';duringLoad=()=>{};loads=0;
  const out=await call('figma_ds_text',edit);assert.equal(loads,1);
  assert.equal(out.rows.map(r=>r.characters).join(''),'AB');
  assert.equal((await call('figma_ds_text',edit)).rows.some(r=>r.changed),false);assert.equal(loads,1);
  nodes.b.characters = 'Правка после записи';
  const args = {file_key:key, session, page_id:page.id, node_ids:['a','b']};
  const checked = await call('figma_read_text',args);
  assert.equal(checked.rows[0].characters,'A');
  assert.equal(checked.rows[1].characters,'Правка после записи');
  assert.equal(checked.session,session);
  await assert.rejects(call('figma_read_text',{...args,page_id:'wrong'}));
  await assert.rejects(call('figma_read_text',{...args,session:'stale'}));
  await assert.rejects(call('figma_read_text',{...args,node_ids:['a','a']}));
});

test('local main component identifies the original when fileKey is unavailable', async () => {
  const mark = { type: 'COMPONENT', key: 'cbd3b982abfa3403aab90a248d91e38c5b5dba07', remote: false };
  const call = bridge({ getNodeByIdAsync: async id => id === '4:87' ? mark : null });
  assert.equal((await call('figma_session', {})).canonicalStreamDS, true);
  mark.remote = true;
  assert.equal((await call('figma_session', {})).canonicalStreamDS, false);
});
