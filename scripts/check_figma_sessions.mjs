// Isolated packaged-frontend acceptance. Only editor responses are fixtures.
// The actual native router has its own Rust tests; this check never contacts Figma.
import assert from 'node:assert/strict';
import { randomUUID } from 'node:crypto';
import { mkdir, readFile, rename, writeFile } from 'node:fs/promises';
import { basename, dirname, join } from 'node:path';

function installEditorFixture() {
  const names = { 'Stream DS': 'qa-original', 'Обучение': 'qa-course' };
  const editors = {
    'qa-original': {file:'Stream DS', page:'qa-original-page'},
    'qa-course': {file:'Обучение', page:'qa-course-page'},
  };
  const route = window.__TAURI_INTERNALS__.convertFileSrc('figma_call', 'ipc');
  const fetchNative = window.fetch;
  const fixture = { trace: [], replace: false };
  window.__streamQaEditors = fixture;
  window.fetch = function(input, options) {
    if (String(input) !== route) return fetchNative.call(this, input, options);
    const {tool, targetFile, arguments: args} = JSON.parse(options.body);
    const client = targetFile?.startsWith('session:') ? targetFile.slice(8) : names[targetFile];
    const document = editors[client];
    fixture.trace.push({tool, target:targetFile ?? null, client:document ? client : null, args});
    const answer = (ok, data) => Promise.resolve(new Response(ok ? JSON.stringify(data) : data, {
      headers: {'content-type':'text/plain', 'tauri-response':ok ? 'ok' : 'error'},
    }));
    if (!document) return answer(false, 'Учебный сеанс QA завершён.');
    if (tool === 'figma_session') {
      if (fixture.replace && client === 'qa-original') {
        fixture.replace = false;
        delete editors[client];
        editors['qa-reconnected'] = {...document, page:'qa-reconnected-page'};
        names[document.file] = 'qa-reconnected';
      }
      return answer(true, {file:document.file, session:client, page:document.page});
    }
    if (tool === 'figma_tree' && args.depth === 0) {
      return answer(true, {file:document.file, session:client, pages:[{id:document.page, name:document.file}]});
    }
    return answer(false, 'Unexpected fixture tool');
  };
}

export async function checkFigmaSessions({evaluate, native, until, output}, version, queue) {
  // check_workspace_package supplies this disposable profile. Refuse another path.
  assert.equal(basename(queue), 'mcp');
  assert.equal(basename(dirname(queue)), 'stream-core');
  assert.match(basename(dirname(dirname(dirname(queue)))), /^streamxr-builder-/);
  assert.equal((await native('figma_autostart_status')).available, false);
  const dirs = ['inbox', 'active', 'results'];
  await Promise.all(dirs.map(dir => mkdir(join(queue,dir), {recursive:true})));
  await until('isolated MCP polling', async () => {
    try { return JSON.parse(await readFile(join(queue,'desktop.json'),'utf8')).actionsReady; }
    catch (e) { if (e.code === 'ENOENT') return false; throw e; }
  });
  await evaluate('(' + installEditorFixture.toString() + ')()');
  const receipts = [];
  async function read(file) {
    const id = randomUUID().replaceAll('-', '');
    const path = join(queue, 'inbox', id + '.json');
    const args = {file, tool:'figma_tree', arguments:{depth:0}};
    const job = {id, action:'figma_read', arguments:args, submittedAt:Date.now()/1000};
    await writeFile(path + '.tmp', JSON.stringify(job), {flag:'wx'});
    await rename(path + '.tmp', path);
    const receipt = await until('MCP response ' + file, async () => {
      try { return JSON.parse(await readFile(join(queue,'results',id + '.json'),'utf8')); }
      catch (e) { if (e.code === 'ENOENT') return false; throw e; }
    });
    assert.equal(receipt.id, id);
    assert.equal(receipt.action,'figma_read');
    receipts.push(receipt);
    return receipt;
  }
  for (const [file, client] of [['Stream DS','qa-original'], ['Обучение','qa-course']]) {
    const {status, data, summary} = await read(file);
    assert.equal(status, 'answered', summary);
    assert.equal(data.file, file);
    assert.equal(data.session, client);
    assert.equal(data.pages[0].id, client + '-page');
  }
  await evaluate('window.__streamQaEditors.replace = true');
  const switched = await read('Stream DS');
  assert.equal(switched.status, 'error', 'a lost session must invalidate the pending operation');
  assert.match(switched.summary, /сеанс QA завершён/);
  const retry = await read('Stream DS');
  assert.equal(retry.status, 'answered', retry.summary);
  assert.equal(retry.data.session, 'qa-reconnected');
  assert.equal(retry.data.pages[0].id, 'qa-reconnected-page');
  const trace = await evaluate('window.__streamQaEditors.trace');
  assert.deepEqual(trace.map(x => [x.tool, x.target, x.client]), [
    ['figma_session','Stream DS','qa-original'], ['figma_tree','session:qa-original','qa-original'],
    ['figma_session','Обучение','qa-course'], ['figma_tree','session:qa-course','qa-course'],
    ['figma_session','Stream DS','qa-original'], ['figma_tree','session:qa-original',null],
    ['figma_session','Stream DS','qa-reconnected'], ['figma_tree','session:qa-reconnected','qa-reconnected'],
  ]);
  await writeFile(join(output,'figma-session-routing.json'), JSON.stringify({
    version, scope:'packaged WebView and native MCP queue', editorTransport:'fixture',
    liveEditorObserved:false, receipts, trace,
  }, null, 2) + '\n');
}
