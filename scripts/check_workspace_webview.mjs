// Companion to check_workspace_package.py. The port belongs to its disposable WebView2.
import assert from 'node:assert/strict';
import { isDeepStrictEqual } from 'node:util';
import { mkdir, readFile, writeFile } from 'node:fs/promises';
import { join } from 'node:path';
import { setTimeout as delay } from 'node:timers/promises';

import { prepareAccess, verifyAccess, editorProject, viewerProject } from './check_workspace_access.mjs';

const [port, expectedVersion, output, csvFixture, downloads, phase, accessFlag] = process.argv.slice(2);
const csvProject = {id:'csv-test', name:'Приёмка CSV', path:''};
const importedProject = {id:'restored-test', name:'Восстановленный CSV', path:''};
const actionsProject = {id:'actions-test', name:'Перенос правила', path:''};
const project = { id: 'builder-test', name: 'Тестовая поставка', path: '' };
const projectRoot = 'project:' + project.name;

async function until(description, check) {
  for (let attempt = 0; attempt < 100; attempt++) {
    const value = await check();
    if (value) return value;
    await delay(250);
  }
  throw new Error('Timed out: ' + description);
}

const target = await until('isolated WebView2', async () => {
  try {
    const pages = await (await fetch('http://127.0.0.1:' + port + '/json/list')).json();
    return pages.find(page => page.type === 'page' && new URL(page.url).hostname === 'tauri.localhost');
  } catch {
    return null;
  }
});
const socket = new WebSocket(target.webSocketDebuggerUrl);
await new Promise((resolve, reject) => { socket.onopen = resolve; socket.onerror = reject; });
let sequence = 0;
const pending = new Map();
socket.onmessage = event => {
  const message = JSON.parse(event.data);
  const receive = pending.get(message.id);
  if (receive) {
    pending.delete(message.id);
    receive(message);
  }
};

async function command(method, params = {}) {
  const id = ++sequence;
  const response = new Promise(resolve => pending.set(id, resolve));
  socket.send(JSON.stringify({id, method, params}));
  const {result, error} = await response;
  if (error) throw Error(error.message);
  return result;
}

async function evaluate(expression) {
  const reply = await command('Runtime.evaluate', {expression, awaitPromise:true, returnByValue:true});
  if (reply.exceptionDetails) {
    const {exception, text} = reply.exceptionDetails;
    // Native commands can reject with a string, which CDP exposes as value.
    throw Error(exception?.description || exception?.value || text);
  }
  return reply.result.value;
}

function native(name, args = {}) {
  return evaluate('window.__TAURI_INTERNALS__.invoke(' + JSON.stringify(name) + ',' + JSON.stringify(args) + ')');
}

function button(label) {
  return '[...document.querySelectorAll("button")].find(b => b.textContent.trim() === ' + JSON.stringify(label) + ')';
}

async function click(label) {
  const selector = button(label);
  await until(label, () => evaluate('Boolean(' + selector + ' && !' + selector + '.disabled)'));
  await evaluate('(' + selector + ').click()');
}

async function select(label, value) {
  const selector = 'document.querySelector(' + JSON.stringify('select[aria-label="' + label + '"]') + ')';
  await until(label, () => evaluate('Boolean(' + selector + ' && !' + selector + '.disabled)'));
  await evaluate('(()=>{const field=' + selector + ';field.value=' + JSON.stringify(value)
    + ';field.dispatchEvent(new Event("change", {bubbles:true}));})()');
}

async function openBuilder(projectId = project.id) {
  const menu = '[...document.querySelectorAll(".ds-nav-group")].find(group => group.querySelector("summary").textContent.trim() === "Процессы")';
  await until('application navigation', () => evaluate('Boolean(' + menu + ')'));
  if (!await evaluate(menu + '.open')) await evaluate(menu + '.querySelector("summary").click()');
  await click('Конструктор');
  await select('Проект конструктора', projectId);
  await until('workspace loaded', () => evaluate('!!document.querySelector(".wb-toolbar")'));
}

function chartTotal(count) {
  return until('chart total ' + count, () => evaluate(
    'document.querySelector(".wb-chart figcaption")?.textContent.endsWith(' + JSON.stringify(' ' + count) + ')'));
}

async function chartSeries(expected) {
  const series = await until('chart series ' + JSON.stringify(expected), async () => {
    const actual = await evaluate('[...document.querySelectorAll(".wb-bar")].map(row => [row.querySelector("span").textContent, Number(row.querySelector("b").textContent)])');
    return JSON.stringify(actual) === JSON.stringify(expected) && actual;
  });
  return series;
}

const stored = () => native('sx_project_read', {projectRoot, name:'workspace.json'});
const rowCount = () => evaluate('document.querySelectorAll(".wb-widget tbody tr").length');

async function captureViewport(width, height, prefix = 'workspace', expectedWidgets = 2) {
  await command('Emulation.setDeviceMetricsOverride', {width,height,deviceScaleFactor:1,mobile:false});
  await delay(200);
  const bounds = await evaluate(`(() => {
    const shell = document.querySelector(".wb-shell");
    const rect = shell.getBoundingClientRect();
    const widgets = [...shell.querySelectorAll(".wb-widget")].map(widget => {
      const {left,right,top,width} = widget.getBoundingClientRect();
      return {left,right,top,width};
    });
    return {left: rect.left, right: rect.right, overflow: shell.scrollWidth - shell.clientWidth, widgets};
  })()`);
  assert.ok(bounds.overflow <= 2 && bounds.widgets.length === expectedWidgets, JSON.stringify(bounds));
  assert.ok(bounds.widgets.every(widget => widget.left >= bounds.left - 2 && widget.right <= bounds.right + 2));
  const {data} = await command('Page.captureScreenshot', {format:'png', fromSurface:true});
  await writeFile(join(output, prefix + '-' + width + '.png'), Buffer.from(data, 'base64'));
  return {width,height,...bounds};
}

async function loadFile(selector, file) {
  const {root} = await command('DOM.getDocument');
  const {nodeId} = await command('DOM.querySelector', {nodeId:root.nodeId, selector});
  assert.ok(nodeId, selector);
  await command('DOM.setFileInputFiles', {nodeId, files:[file]});
}

async function checkCsv() {
  await select('Проект конструктора', csvProject.id);
  await until('empty CSV project', () => evaluate('!!document.querySelector(".wb-start")'));
  await click('Импорт CSV');
  await loadFile('.wb-import input[type=file]', csvFixture);
  await until('CSV preview', () => evaluate('document.querySelectorAll(".wb-import tbody tr").length === 3'));
  assert.deepEqual(await evaluate('[...document.querySelectorAll(".wb-import th")].map(e => e.textContent)'), ['Отдел','Статус']);
  await click('Добавить в проект');
  await until('persisted CSV table', () => evaluate('document.querySelectorAll(".wb-widget tbody tr").length === 3'));
  await click('Добавить график');
  await chartTotal(3);
  await click('Добавить KPI');
  await until('three KPI records', () => evaluate('document.querySelector(".wb-kpi strong")?.textContent === "3"'));
  await select('Поле фильтра','1');
  await until('status choices', () => evaluate('document.querySelector(\'select[aria-label="Значение фильтра"]\')?.textContent.includes("Готово")'));
  await select('Значение фильтра', JSON.stringify('Готово'));
  await chartTotal(2);
  await until('two KPI records', () => evaluate('document.querySelector(".wb-kpi strong")?.textContent === "2"'));
  await select('Группировка графика','col:0');
  const series = await chartSeries([['UX',2]]);
  assert.equal(await rowCount(), 2);
  const saved = JSON.parse(await native('sx_project_read', {projectRoot:'project:' + csvProject.name, name:'workspace.json'}));
  assert.equal(saved.schemaVersion, 2);
  const table = saved.widgets.find(w => w.type === 'table');
  assert.deepEqual(table.dataset, {columns:['Отдел','Статус'], rows:[['UX','Готово'],['Данные','В работе'],['UX','Готово']]});
  assert.deepEqual(table.filter, {column:1, value:'Готово'});
  assert.ok(saved.widgets.filter(w => w.type !== 'table').every(w => w.tableId === table.id));

  await mkdir(downloads, {recursive:true});
  await command('Browser.setDownloadBehavior', {behavior:'allow', downloadPath:downloads});
  await evaluate('document.querySelector(".wb-file summary").click()');
  await click('Экспорт JSON с данными CSV');
  const exportPath = join(downloads,'stream-workspace.json');
  const downloaded = await until('JSON file download', async () => {
    try { return JSON.parse(await readFile(exportPath, 'utf8')); } catch { return null; }
  });
  assert.deepEqual(downloaded, saved);
  await select('Проект конструктора', importedProject.id);
  await until('empty destination', () => evaluate('!!document.querySelector(".wb-start")'));
  await loadFile('.wb-file input[type=file]',exportPath);
  await click('Применить схему');
  await chartTotal(2);
  await command('Page.reload');
  await delay(450);
  await openBuilder(importedProject.id);
  await chartTotal(2);
  const imported = JSON.parse(await native('sx_project_read', {projectRoot:'project:' + importedProject.name, name:'workspace.json'}));
  assert.deepEqual(imported, saved);
  assert.equal(await evaluate('document.querySelector(".wb-kpi strong").textContent'), '2');
  const restored = await native('sx_verify_restore');
  assert.ok(restored.isolated && restored.allMatched, JSON.stringify(restored.sections));
  if (await evaluate('Boolean(' + button('Скрыть до следующего запуска') + ')')) await click('Скрыть до следующего запуска');
  const viewports = [await captureViewport(1320,840,'workspace-csv',3), await captureViewport(820,680,'workspace-csv',3)];
  return {inputRows:3, filtered:2, series, kpi:2, exported:true, imported:true, restored:true, viewports};
}

const importedRaw = () => native('sx_project_read', {projectRoot:'project:' + importedProject.name, name:'workspace.json'});

async function prepareHistory() {
  const filtered = JSON.parse(await importedRaw());
  await select('Значение фильтра','null');
  await chartTotal(3);
  await chartSeries([['UX',2],['Данные',1]]);
  const all = JSON.parse(await importedRaw());
  assert.equal(all.widgets.find(w => w.type === 'table').filter.value, null);
  assert.equal(filtered.widgets.find(w => w.type === 'table').filter.value, 'Готово');
  await writeFile(join(output,'history-expectations.json'), JSON.stringify({filtered,all},null,2));
}

async function restoreThroughScreen(expected, basename) {
  const key = 'project:' + importedProject.name;
  const revisions = await native('sx_workspace_history', {projectRoot:key});
  let match;
  for (const revision of revisions) {
    const data = await native('sx_workspace_version', {projectRoot:key, id:revision.id});
    if (isDeepStrictEqual(data, expected)) {
      match = revision;
      break;
    }
  }
  assert.ok(match, 'expected complete revision exists on disk');
  const picker = 'document.querySelector(\'select[aria-label="Сохранённая версия"]\')';
  if (await evaluate(button('История') + '.getAttribute("aria-expanded")') !== 'true') await click('История');
  await until('retained revision in visible menu', () => evaluate(
    'Boolean(' + picker + '?.querySelector(' + JSON.stringify('option[value="' + match.id + '"]') + '))'));
  await select('Сохранённая версия', match.id);
  const count = expected.widgets.find(w => w.type === 'table').filter.value === null ? 3 : 2;
  const expectedLabels = count === 2 ? ['Статус · Все значения', 'Статус · «Готово»']
    : ['Статус · «Готово»', 'Статус · Все значения'];
  const diff = await until('filter difference in UI', async () => {
    const values = await evaluate(`(() => {
      const row = [...document.querySelectorAll(".wb-diff tbody tr")].find(r => /фильтр/i.test(r.querySelector("th")?.innerText));
      return row && [...row.querySelectorAll("td")].map(cell => cell.innerText.trim());
    })()`);
    return isDeepStrictEqual(values,expectedLabels) && values;
  });
  await evaluate('document.querySelector(".wb-diff").scrollIntoView({block:"center"})');
  const image = await command('Page.captureScreenshot', {format:'png', fromSurface:true});
  await writeFile(join(output, basename + '.png'), Buffer.from(image.data,'base64'));
  await click('Восстановить версию');
  await chartTotal(count);
  const series = await chartSeries(count === 2 ? [['UX',2]] : [['UX',2],['Данные',1]]);
  await until('restored KPI', () => evaluate('document.querySelector(".wb-kpi strong")?.textContent === ' + JSON.stringify(String(count))));
  assert.equal(await rowCount(),count);
  assert.deepEqual(JSON.parse(await importedRaw()),expected);
  return {id:match.id,preview:diff,count,series,kpi:count};
}

async function checkHistory() {
  const previous = JSON.parse(await readFile(join(output,'history-expectations.json'),'utf8'));
  await openBuilder(importedProject.id);
  await chartTotal(3);
  assert.deepEqual(JSON.parse(await importedRaw()),previous.all);
  if (await evaluate('Boolean(' + button('Скрыть до следующего запуска') + ')')) await click('Скрыть до следующего запуска');
  await command('Emulation.setDeviceMetricsOverride',{width:1320,height:840,deviceScaleFactor:1,mobile:false});
  const restored = await restoreThroughScreen(previous.filtered,'history-restore');
  const returned = await restoreThroughScreen(previous.all,'history-return');
  const reportPath = join(output,'workspace-report.json');
  const report = JSON.parse(await readFile(reportPath,'utf8'));
  report.history = {reopened:true,restored,returned};
  await writeFile(reportPath,JSON.stringify(report,null,2) + '\n');
  console.log('Passed history in a new process: saved filter and CSV restored in both directions; chart and KPI agree.');
}

const categoryButton = value => 'document.querySelector('
  + JSON.stringify('button[aria-label="Фильтровать по категории ' + value + '"]') + ')';
const thresholdField = 'input[aria-label="Минимум записей"]';
const actionField = 'select[aria-label="Действие при выборе категории"]';
const historyForImported = () => native('sx_workspace_history',{projectRoot:'project:' + importedProject.name});

async function openChartEditor() {
  const editor = 'document.querySelector(".wb-widget:has(.wb-chart) .wb-edit")';
  await until('chart editor', () => evaluate('Boolean(' + editor + ')'));
  if (!await evaluate(editor + '.open')) await evaluate(editor + '.querySelector("summary").click()');
}

async function linkedCount(count) {
  await until('linked table and KPI ' + count, async () =>
    await rowCount() === count && await evaluate('document.querySelector(".wb-kpi strong")?.textContent') === String(count));
  await chartTotal(3);
}

async function pickCategory(category, count) {
  const selector = categoryButton(category);
  await until('enabled chart category ' + category, () => evaluate('Boolean(' + selector + ' && !' + selector + '.disabled)'));
  await evaluate(selector + '.click()');
  await linkedCount(count);
  assert.equal(await evaluate(selector + '.getAttribute("aria-pressed")'),'true');
  assert.deepEqual(await evaluate('[...document.querySelectorAll(".wb-widget tbody tr")].map(row => row.cells[0].textContent)'), Array(count).fill(category));
}

async function checkChartInteractions() {
  if (await evaluate(button('История') + '.getAttribute("aria-expanded")') === 'true') await click('История');
  await linkedCount(3);
  await openChartEditor();
  const mode = 'document.querySelector(' + JSON.stringify(actionField) + ')';
  const threshold = 'document.querySelector(' + JSON.stringify(thresholdField) + ')';
  assert.equal(await evaluate(mode + '.value'),'none');
  await select('Действие при выборе категории','filter');
  await until('enabled rule', () => evaluate(categoryButton('Данные') + ' && !' + categoryButton('Данные') + '.disabled'));
  assert.equal(await evaluate(threshold + '.value'),'1');
  const ruleRaw = await importedRaw();
  const ruleVersions = await historyForImported();
  await pickCategory('UX',2);
  assert.equal(await importedRaw(),ruleRaw);
  await pickCategory('Данные',1);
  await click('Сбросить выбор');
  await linkedCount(3);
  assert.equal(await importedRaw(),ruleRaw);
  assert.deepEqual(await historyForImported(),ruleVersions);
  await evaluate('(()=>{const el=' + threshold + ';Object.getOwnPropertyDescriptor(HTMLInputElement.prototype,"value").set.call(el,"2");el.dispatchEvent(new Event("input",{bubbles:true}));})()');
  await click('Сохранить порог');
  await until('threshold rejects one-record category', () => evaluate(categoryButton('Данные') + '?.disabled'));
  assert.equal(await evaluate(categoryButton('UX') + '.disabled'),false);
  const raw = await importedRaw();
  const before = JSON.parse(ruleRaw), after = JSON.parse(raw);
  assert.equal(before.widgets.find(w => w.type === 'chart').interaction.minCount,1);
  assert.equal(after.widgets.find(w => w.type === 'chart').interaction.minCount,2);
  assert.deepEqual(before.widgets.find(w => w.type === 'table'),after.widgets.find(w => w.type === 'table'));
  assert.notDeepEqual(before,after,'the accepted threshold is part of the project document');
  const versions = await historyForImported();
  await pickCategory('UX',2);
  assert.equal(await importedRaw(),raw);
  assert.deepEqual(await historyForImported(),versions);

  const actionDownloads = join(downloads,'category-rule');
  await mkdir(actionDownloads,{recursive:true});
  await command('Browser.setDownloadBehavior',{behavior:'allow',downloadPath:actionDownloads});
  if (!await evaluate('document.querySelector(".wb-file").open')) await evaluate('document.querySelector(".wb-file summary").click()');
  await click('Экспорт JSON с данными CSV');
  const file = join(actionDownloads,'stream-workspace.json');
  const exported = await until('portable category rule', async () => {
    try { return JSON.parse(await readFile(file,'utf8')); } catch { return null; }
  });
  assert.deepEqual(exported,after);
  await writeFile(join(output,'interaction-expectations.json'), JSON.stringify({raw,versions},null,2));
  // Leave UX selected. The next full process must display all three records.
}

async function checkInteractionsAfterRestart() {
  const expected = JSON.parse(await readFile(join(output,'interaction-expectations.json'),'utf8'));
  await openBuilder(importedProject.id);
  await linkedCount(3);
  assert.equal(await evaluate('Boolean(' + button('Сбросить выбор') + ')'),false);
  assert.equal(await evaluate(categoryButton('UX') + '.getAttribute("aria-pressed")'),'false');
  assert.equal(await importedRaw(),expected.raw);
  assert.deepEqual(await historyForImported(),expected.versions);
  await openChartEditor();
  assert.equal(await evaluate('document.querySelector(' + JSON.stringify(actionField) + ').value'),'filter');
  assert.equal(await evaluate('document.querySelector(' + JSON.stringify(thresholdField) + ').value'),'2');
  assert.equal(await evaluate(categoryButton('Данные') + '.disabled'),true);
  assert.equal(await evaluate(categoryButton('UX') + '.disabled'),false);
  await select('Проект конструктора',actionsProject.id);
  await until('empty imported rule project', () => evaluate('!!document.querySelector(".wb-start")'));
  await loadFile('.wb-file input[type=file]',join(downloads,'category-rule','stream-workspace.json'));
  await click('Применить схему');
  await linkedCount(3);
  const imported = await native('sx_project_read',{projectRoot:'project:' + actionsProject.name,name:'workspace.json'});
  assert.deepEqual(JSON.parse(imported),JSON.parse(expected.raw));
  assert.equal(await evaluate(categoryButton('Данные') + '.disabled'),true);
  await pickCategory('UX',2);
  if (await evaluate('Boolean(' + button('Скрыть до следующего запуска') + ')')) await click('Скрыть до следующего запуска');
  const viewports = [await captureViewport(1320,840,'chart-action',3),await captureViewport(820,680,'chart-action',3)];
  const reportPath=join(output,'workspace-report.json');
  const report=JSON.parse(await readFile(reportPath,'utf8'));
  report.interactions={initialRows:3, choices:[{category:'UX',rows:2,kpi:2},{category:'Данные',rows:1,kpi:1}],
    resetRows:3, chartTotal:3, disabledAtThreshold2:['Данные'], portableRule:true, savedAfterRestart:true,
    selectionClearedAfterRestart:true, unchangedHistory:true, viewports};
  await writeFile(reportPath,JSON.stringify(report,null,2) + '\n');
  console.log('Passed transient linked filters, saved threshold, JSON import and recovery after a complete restart.');
}

async function checkBuilder(version) {
  const labels = ['Уточнить подпись фильтра', 'Проверить восстановление проекта', 'Сверить итог по направлениям',
    'Обновить легенду графика', 'Подготовить макет таблицы', 'Описать состояние'];
  const tasks = Array.from({length:18}, (_, i) => ({
    id:'Q' + (i + 101), title:labels[i % labels.length] + ' · ' + (i + 1),
    status:i < 15 ? 'doing' : 'done', pri:i < 9 ? 'P1' : 'P2', zone:i % 3 ? 'Интерфейс' : 'Данные',
  }));
  await native('sx_project_write', {projectRoot, name:'backlog.json', content:JSON.stringify({tasks}), expectedContent:null});
  const projects = csvFixture ? [project, csvProject, importedProject, actionsProject] : [project];
  if (accessFlag === '--access') projects.push(editorProject, viewerProject);
  await evaluate('localStorage.setItem("streamxr.projects",' + JSON.stringify(JSON.stringify(projects)) + ')');
  await command('Page.reload');
  await delay(450);
  await openBuilder();
  assert.equal(await evaluate(button('Добавить график') + '.disabled'), true);
  await click('Добавить таблицу');
  await until('initial twelve rows', async () => await rowCount() === 12);
  await click('Добавить график');
  await chartTotal(18);
  await select('Фильтр статуса','doing');
  await chartTotal(15);
  await select('Группировка графика','area');
  const areas = await chartSeries([['Интерфейс',10],['Данные',5]]);
  assert.equal(await rowCount(), 12);
  await click('Показать ещё · 3');
  assert.equal(await rowCount(), 15);
  await select('Группировка графика','priority');
  const priorities = await chartSeries([['P1',9],['P2',6]]);
  await select('Группировка графика','area');
  await chartSeries(areas);
  await select('Раскладка','rows');
  await until('vertical layout', () => evaluate('!!document.querySelector(".wb-rows")'));
  const raw = await stored();
  const layout = JSON.parse(raw);
  assert.equal(layout.widgets[0].filter.status, 'doing');
  assert.equal(layout.widgets[0].id, layout.widgets[1].tableId);
  assert.equal(layout.layout, 'rows');

  await command('Page.reload');
  await delay(450);
  await openBuilder();
  await chartTotal(15);
  assert.equal(await stored(), raw);
  assert.ok(await evaluate('!!document.querySelector(".wb-rows")'));
  const {snapshot} = await native('sx_knowledge_export', {includeSnapshot:true});
  const saved = Object.values(snapshot.projects).find(p => p.workspace?.widgets[0]?.id === layout.widgets[0].id);
  assert.deepEqual(saved.workspace, layout);
  const restored = await native('sx_verify_restore');
  assert.equal(restored.isolated, true);
  assert.equal(restored.allMatched, true, JSON.stringify(restored.sections));
  await select('Раскладка','columns');
  await until('column layout', () => evaluate('!!document.querySelector(".wb-columns")'));
  if (await evaluate('Boolean(' + button('Скрыть до следующего запуска') + ')')) await click('Скрыть до следующего запуска');
  const viewports = [await captureViewport(1320,840), await captureViewport(820,680)];
  const report = {version, total:18, filtered:15, initialRows:12, areas, priorities, persisted: true,
    restore:restored.sections.map(({section,matches}) => ({section,matches})), viewports};
  if (csvFixture) report.csv = await checkCsv();
  if (phase === 'prepare-history') await prepareHistory();
  await writeFile(join(output,'workspace-report.json'), JSON.stringify(report, null, 2) + '\n');
  console.log('Passed workspace save, reload, backup restore, linked series and two window sizes.');
}

try {
  await until('own native IPC', () => evaluate('!!window.__TAURI_INTERNALS__ && !!document.querySelector(".workspace")'));
  const version = await native('app_version');
  assert.equal(version, expectedVersion);
  assert.equal((await native('figma_autostart_status')).available, false, 'must run with isolated profile');
  const driver = {evaluate, native, command, click, select, openBuilder, until, loadFile, output, downloads,
    actionsProject, pickCategory, linkedCount, button, rowCount};
  if (phase === 'verify-access') {
    await verifyAccess(driver);
  } else if (phase === 'verify-interactions' || phase === 'prepare-access') {
    await checkInteractionsAfterRestart();
    if (phase === 'prepare-access') await prepareAccess(driver);
  } else if (phase === 'verify-history' || phase === 'prepare-interactions') {
    await checkHistory();
    if (phase === 'prepare-interactions') await checkChartInteractions();
  } else {
    await checkBuilder(version);
  }
  const closeButton = 'document.querySelector(\'button[aria-label="Закрыть окно"]\')';
  assert.ok(await evaluate('Boolean(' + closeButton + ')'), 'packaged window close control');
  await evaluate('setTimeout(() => ' + closeButton + '.click(), 100); true');
} finally {
  socket.close();
}
