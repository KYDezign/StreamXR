import assert from 'node:assert/strict';
import { mkdir, readFile, writeFile } from 'node:fs/promises';
import { join } from 'node:path';

export const editorProject = {id:'access-editor-test', name:'Роль редактора', path:''};
export const viewerProject = {id:'access-viewer-test', name:'Роль просмотра', path:''};
const memberA = 'win-' + 'a'.repeat(64), memberB = 'win-' + 'b'.repeat(64);
const rootOf = p => 'project:' + p.name;
const read = (d,p) => d.native('sx_project_read',{projectRoot:rootOf(p), name:'workspace.json'});
const revisions = (d,p) => d.native('sx_workspace_history',{projectRoot:rootOf(p)});
const ACL = (d,p,editors,expectedContent) => d.native('sx_workspace_set_editors',{projectRoot:rootOf(p),editors,expectedContent});
const write = (d,p,doc,raw) => d.native('sx_project_write',{projectRoot:rootOf(p),name:'workspace.json',
  content:JSON.stringify(doc),expectedContent:raw});
const roleOf = d => d.evaluate('document.querySelector("[data-workspace-role]")?.getAttribute("data-workspace-role")');
const role = (d,expected) => d.until('native project role ' + expected, async () => await roleOf(d) === expected);
const directory = d => join(d.downloads,'access');

async function openAccess(d) {
  const section = 'document.querySelector(\'section[aria-label="Доступ к конструктору"]\')';
  if (!await d.evaluate('Boolean(' + section + ')')) await d.click('Доступ');
  await d.until('access panel', () => d.evaluate('Boolean(' + section + ')'));
}

async function changeMember(d,p,id,action,expected) {
  if (action === 'add') {
    const selector = 'input[aria-label="Код участника"]';
    await d.evaluate('(()=>{const el=document.querySelector(' + JSON.stringify(selector)
      + ');Object.getOwnPropertyDescriptor(HTMLInputElement.prototype,"value").set.call(el,' + JSON.stringify(id)
      + ');el.dispatchEvent(new Event("input",{bubbles:true}));})()');
    await d.click('Добавить редактора');
  } else {
    // This fixture has only one member when the remove operation is tested.
    const remove = '[...document.querySelectorAll("button")].find(b => b.textContent.trim() === "Убрать редактора" || b.getAttribute("aria-label") === "Убрать редактора")';
    await d.until('remove named editor', () => d.evaluate('Boolean(' + remove + ' && !' + remove + '.disabled)'));
    await d.evaluate(remove + '.click()');
  }
  await d.until('read saved membership after ' + action, async () =>
    JSON.stringify(JSON.parse(await read(d,p)).access.editors) === JSON.stringify(expected));
}

async function importFresh(d,p,file) {
  await d.select('Проект конструктора',p.id);
  await d.until('empty destination ' + p.name, () => d.evaluate('!!document.querySelector(".wb-start")'));
  await d.loadFile('.wb-file input[type=file]',file);
  await d.click('Применить схему');
  await d.linkedCount(3);
  return JSON.parse(await read(d,p));
}

async function accessScreenshot(d,name) {
  await d.command('Emulation.setDeviceMetricsOverride',{width:1320,height:840,deviceScaleFactor:1,mobile:false});
  const {data} = await d.command('Page.captureScreenshot',{format:'png',fromSurface:true});
  await writeFile(join(d.output,name + '.png'),Buffer.from(data,'base64'));
}

async function restoreFromUI(d,p,id) {
  if (await d.evaluate(d.button('История') + '?.getAttribute("aria-expanded")') !== 'true') await d.click('История');
  await d.select('Сохранённая версия',id);
  await d.until('changed layout in history preview', () => d.evaluate('document.querySelector(".wb-diff")?.textContent.includes("Раскладка")'));
  await d.click('Восстановить версию');
  await d.until('applied earlier layout',async () => JSON.parse(await read(d,p)).layout === 'columns');
}

async function denial(d,p,attempt) {
  const raw = await read(d,p), previous = await revisions(d,p);
  await assert.rejects(attempt,/только просмотр|только владелец|права меняются владельцем/i);
  assert.equal(await read(d,p),raw,'denied operation changed workspace bytes');
  assert.deepEqual(await revisions(d,p),previous,'denied operation added a historical revision');
}

export async function prepareAccess(d) {
  const me = await d.native('sx_workspace_identity');
  assert.match(me,/^win-[a-f0-9]{64}$/);
  assert.ok(me !== memberA && me !== memberB);
  const p = d.actionsProject;
  if (await d.evaluate('Boolean(' + d.button('Сбросить выбор') + ')')) await d.click('Сбросить выбор');
  await d.linkedCount(3);
  const legacy = JSON.parse(await read(d,p));
  assert.ok(legacy.schemaVersion < 4 && legacy.access === undefined);
  await d.select('Раскладка','rows');
  await d.until('legacy layout saved',async () => JSON.parse(await read(d,p)).layout === 'rows');
  await openAccess(d);
  await d.click('Включить права');
  await role(d,'owner');
  await d.until('owner and empty member list',async () => {
    const current = JSON.parse(await read(d,p));
    return current.schemaVersion === 4 && current.access.owner === me && !current.access.editors.length;
  });
  await changeMember(d,p,memberA,'add',[memberA]);
  await changeMember(d,p,memberA,'remove',[]);
  await changeMember(d,p,memberB,'add',[memberB]);

  // The rollback target predates ACL activation. A content rollback must keep today's ACL.
  let target;
  for (const item of await revisions(d,p)) {
    const v = await d.native('sx_workspace_version',{projectRoot:rootOf(p),id:item.id});
    if (v.layout === 'columns' && v.widgets.length === legacy.widgets.length) { target = item; break; }
  }
  assert.ok(target,'earlier unmanaged layout');
  await restoreFromUI(d,p,target.id);
  const owner = JSON.parse(await read(d,p));
  assert.deepEqual(owner.access,{owner:me,editors:[memberB]});
  assert.deepEqual(owner.widgets,legacy.widgets);
  const path = directory(d);
  await mkdir(path,{recursive:true});
  await d.command('Browser.setDownloadBehavior',{behavior:'allow',downloadPath:path});
  if (!await d.evaluate('document.querySelector(".wb-file").open')) await d.evaluate('document.querySelector(".wb-file summary").click()');
  await d.click('Экспорт JSON с данными CSV');
  const exported = await d.until('exported owner and membership',async () => {
    try { return JSON.parse(await readFile(join(path,'stream-workspace.json'),'utf8')); } catch { return null; }
  });
  assert.deepEqual(exported,owner);
  for (const [p,access,expected] of [
    [editorProject,{owner:memberA,editors:[me]},'editor'],
    [viewerProject,{owner:memberA,editors:[memberB]},'viewer'],
  ]) {
    const fixture = {...exported,access};
    const file = join(path,expected + '.json');
    await writeFile(file,JSON.stringify(fixture),'utf8');
    assert.deepEqual(await importFresh(d,p,file),fixture);
    await role(d,expected);
  }
}

export async function verifyAccess(d) {
  const me = await d.native('sx_workspace_identity');
  assert.match(me,/^win-[a-f0-9]{64}$/);
  await d.openBuilder(d.actionsProject.id);
  await role(d,'owner');
  const owned = JSON.parse(await read(d,d.actionsProject));
  assert.deepEqual(owned.access,{owner:me,editors:[memberB]});
  assert.deepEqual(owned,JSON.parse(await readFile(join(directory(d),'stream-workspace.json'),'utf8')));

  await d.select('Проект конструктора',editorProject.id);
  await role(d,'editor');
  await openAccess(d);
  assert.equal(await d.evaluate('Boolean(document.querySelector(\'input[aria-label="Код участника"]\'))'),false);
  const original = JSON.parse(await read(d,editorProject));
  const rawBefore = await read(d,editorProject);
  await d.select('Раскладка','rows');
  await d.until('editor saved layout',async () => JSON.parse(await read(d,editorProject)).layout === 'rows');
  const changed = await read(d,editorProject);
  assert.notEqual(rawBefore,changed);
  assert.deepEqual(JSON.parse(changed).access,original.access);
  await denial(d,editorProject,() => ACL(d,editorProject,[memberB],changed));
  const forged = {...JSON.parse(changed),access:{owner:me,editors:[]}};
  await denial(d,editorProject,() => write(d,editorProject,forged,changed));
  const [previous] = await revisions(d,editorProject);
  await restoreFromUI(d,editorProject,previous.id);
  assert.deepEqual(JSON.parse(await read(d,editorProject)),original);
  await d.linkedCount(3);

  await d.select('Проект конструктора',viewerProject.id);
  await role(d,'viewer');
  await openAccess(d);
  assert.equal(await d.evaluate('Boolean(document.querySelector(\'input[aria-label="Код участника"]\'))'),false);
  await d.click('Доступ');
  const raw = await read(d,viewerProject), doc = JSON.parse(raw);
  await d.linkedCount(3);
  for (const label of ['Добавить таблицу','Добавить график','Импорт CSV','Добавить KPI','Импорт схемы']) {
    const enabled = await d.evaluate('Boolean(' + d.button(label) + ' && !' + d.button(label) + '.disabled)');
    assert.equal(enabled,false,label + ' is editable in viewer mode');
  }
  const layoutEnabled = await d.evaluate('Boolean(document.querySelector(\'select[aria-label="Раскладка"]\') && !document.querySelector(\'select[aria-label="Раскладка"]\').disabled)');
  assert.equal(layoutEnabled,false);
  const oldHistory = await revisions(d,viewerProject);
  if (await d.evaluate('Boolean(document.querySelector(".wb-file input[type=file]"))')) {
    await d.loadFile('.wb-file input[type=file]',join(directory(d),'stream-workspace.json'));
    assert.equal(await d.evaluate('Boolean(' + d.button('Применить схему') + ')'),false);
  }
  assert.equal(await read(d,viewerProject),raw);
  assert.deepEqual(await revisions(d,viewerProject),oldHistory);
  await d.pickCategory('UX',2);
  assert.equal(await read(d,viewerProject),raw);
  assert.deepEqual(await revisions(d,viewerProject),oldHistory);
  // Presentation state cannot grant authority to the isolated test user.
  await d.evaluate('document.querySelector("[data-workspace-role]").setAttribute("data-workspace-role","owner")');
  try {
    await denial(d,viewerProject,() => write(d,viewerProject,{...doc,layout:'rows'},raw));
    await denial(d,viewerProject,() => write(d,viewerProject,{...doc,access:{owner:me,editors:[]}},raw));
    await denial(d,viewerProject,() => ACL(d,viewerProject,[me],raw));
  } finally {
    await d.evaluate('document.querySelector("[data-workspace-role]").setAttribute("data-workspace-role","viewer")');
  }
  await accessScreenshot(d,'workspace-viewer');
  const reportPath = join(d.output,'workspace-report.json');
  const report = JSON.parse(await readFile(reportPath,'utf8'));
  report.access = {owner:{add:true,remove:true,portable:true,retainedAfterOldVersionRestore:true,reopened:true},
    editor:{contentWrite:true,aclWriteDenied:true,ownerChangeDenied:true,restoreKeepsCurrentAcl:true},
    viewer:{transientFilter:true,contentWriteDenied:true,aclWriteDenied:true,renderedRoleGrantsNothing:true,historyUnchanged:true},
    identity:'Windows-derived current user and two synthetic fixture members'};
  await writeFile(reportPath,JSON.stringify(report,null,2) + '\n');
  console.log('Passed owner, editor, and viewer in separate disposable projects after a full app restart.');
}
