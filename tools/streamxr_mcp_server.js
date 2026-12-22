#!/usr/bin/env node
// StreamXR MCP server v2: чтение проекта + поручения через очередь mcp (core_store.rs).
const fs = require('fs');
const path = require('path');
const crypto = require('crypto');
const readline = require('readline');

const installedProfile = process.env.LOCALAPPDATA && path.join(process.env.LOCALAPPDATA, 'Programs', 'StreamXR', 'data', 'profile');
const PROFILE = process.env.STREAMXR_DATA_DIR
  || (installedProfile && fs.existsSync(path.join(installedProfile, 'stream-core')) ? installedProfile : path.join(process.env.APPDATA || '', 'com.streamxr.desktop'));
const BRIDGE = path.join(PROFILE, 'stream-core', 'mcp');
function repositoryRoot() {
 const note = path.resolve(__dirname, '../../data/repo-root.txt');
 let configured = '';
 try { configured = fs.readFileSync(note, 'utf8').trim(); } catch {}
 for (const dir of [process.env.STREAMXR_REPO, configured, path.resolve(__dirname, '..')]) {
   if (dir && path.isAbsolute(dir) && fs.existsSync(path.join(dir, 'frontend/src-tauri/tauri.conf.json'))) return dir;
 }
 return null;
}
const ROOT = repositoryRoot();
const SKIP = new Set(['node_modules', 'target', '.git', '.venv', '__pycache__', 'dist', '.quarantine']);
const SIGNS = ['Статус из: todo', "reading 'map'", "reading 'name'",
 'Критерий приёмки не подтверждён', 'вне поручения', 'Нет подтверждённой области Figma',
 'сначала проверьте зависимости', 'некорректный формат вызова'];

function ensureDirs() {
 for (const sub of ['', 'inbox', 'active', 'results']) {
 const p = path.join(BRIDGE, sub);
 if (!fs.existsSync(p)) fs.mkdirSync(p, { recursive: true });
 }
}
function readJson(p, fallback) {
 try { return JSON.parse(fs.readFileSync(p, 'utf8')); } catch (e) { return fallback; }
}
function safe(rel) {
 if (!ROOT) throw new Error('Репозиторий разработки СТРИМа не подключён.');
 const full = path.resolve(ROOT, String(rel || ''));
 const actual = fs.existsSync(full) ? fs.realpathSync(full) : full;
 const root = fs.existsSync(ROOT) ? fs.realpathSync(ROOT) : path.resolve(ROOT);
 const relative = path.relative(root, actual);
 if (relative === '..' || relative.startsWith('..' + path.sep) || path.isAbsolute(relative)) throw new Error('путь вне проекта');
 return full;
}
function text(full, limit) {
 const rows = fs.readFileSync(full, 'utf8').split(/\r?\n/);
 const max = Number(limit) || 400;
 return rows.length <= max ? rows.join('\n')
 : rows.slice(0, max).join('\n') + '\n… строк всего: ' + rows.length;
}
function walk(folder, out, depth) {
 if (depth > 6 || out.length > 4000) return;
 let items = [];
 try { items = fs.readdirSync(folder, { withFileTypes: true }); } catch (e) { return; }
 for (const item of items) {
 if (SKIP.has(item.name) || item.isSymbolicLink()) continue;
 const full = path.join(folder, item.name);
 if (item.isDirectory()) walk(full, out, depth + 1); else out.push(full);
 }
}
function hex32() { return crypto.randomBytes(16).toString('hex'); }
function heartbeat() { return readJson(path.join(BRIDGE, 'desktop.json'), null); }
function writeJob(job) {
 ensureDirs();
 const final = path.join(BRIDGE, 'inbox', job.id + '.json');
 const tmp = final + '.tmp';
 fs.writeFileSync(tmp, JSON.stringify(job, null, 2), 'utf8');
 fs.renameSync(tmp, final);
 return final;
}
// A key belongs to one project and operation. The immutable decision file is
// the common commit point with Core.cancel_submission, also across processes.
// Only the already staged file can enter inbox. An atomic move consumes it once.
function fingerprint(value) {
 return crypto.createHash('sha256').update(value, 'utf8').digest('hex');
}
function bindingError() { return Error('Не удалось подтвердить принадлежность или состояние операции.'); }
function submissionRoot(create) {
 const dir = path.join(BRIDGE, 'submissions');
 if (create) fs.mkdirSync(dir, {recursive:true, mode:0o700});
 if (path.resolve(fs.realpathSync(BRIDGE)) !== path.resolve(BRIDGE)) throw bindingError();
 if (fs.existsSync(dir) && !fs.lstatSync(dir).isDirectory()) throw bindingError();
 return dir;
}
function readRecord(file) {
 try {
   const info = fs.lstatSync(file);
   if (!info.isFile() || info.size > 131072) throw bindingError();
   return JSON.parse(fs.readFileSync(file, 'utf8'));
 } catch (error) {
   if (error.code === 'ENOENT') return undefined;
   throw bindingError();
 }
}
function stageRecord(file, value) {
 const fd = fs.openSync(file, 'wx', 0o600);
 try {
   fs.writeFileSync(fd, JSON.stringify(value), 'utf8');
   fs.fsyncSync(fd);
 } finally { fs.closeSync(fd); }
}
function linkRecord(file, value) {
 const tmp = path.join(path.dirname(file), hex32()+'.tmp');
 stageRecord(tmp, value);
 try {
   fs.linkSync(tmp, file);
   return value;
 } catch (error) {
   if (error.code !== 'EEXIST') throw bindingError();
   return readRecord(file);
 } finally { fs.unlinkSync(tmp); }
}
function binding(id, key, projectId) {
 if (typeof id !== 'string' || !/^[0-9a-f]{32}$/.test(id) || typeof key !== 'string' ||
     !/^[0-9a-f]{64}$/.test(key) || typeof projectId !== 'string' ||
     !/^[\p{L}\p{N}_.-]{1,128}$/u.test(projectId) || ['.', '..'].includes(projectId)) throw bindingError();
 return {id, projectId, keyHash:fingerprint(key)};
}
function assertOwner(entry, owner) {
 if (entry?.id !== owner.id || entry.projectId !== owner.projectId || entry.keyHash !== owner.keyHash)
   throw bindingError();
}
function existingJob(id) {
 return ['inbox','active','results'].some(dir => fs.existsSync(path.join(BRIDGE,dir,id+'.json')));
}
function admitSubmission(job, owner) {
 const root = submissionRoot(true);
 const decision = path.join(root, owner.id+'.json');
 const keyFile = path.join(root, 'key-'+owner.keyHash+'.json');
 const submissionHash = fingerprint(JSON.stringify([owner.id, owner.projectId, owner.keyHash, job.request]));
 let record = readRecord(decision);
 if (record === undefined && existingJob(owner.id)) {
   record = readRecord(decision);
   if (record === undefined) throw bindingError();
 }
 if (record === undefined) {
   assertOwner(linkRecord(keyFile, owner), owner);
   const nonce = hex32();
   const staged = path.join(root, nonce+'.ready');
   stageRecord(staged, {...job, submissionHash});
   // Never unlink the winner's stage on an ambiguous I/O failure.
   record = linkRecord(decision, {...owner, status:'accepted', submissionHash, nonce});
   if (record?.nonce !== nonce) fs.unlinkSync(staged);
 }
 assertOwner(record, owner);
 assertOwner(readRecord(keyFile), owner);
 if (record.status !== 'accepted' || record.submissionHash !== submissionHash ||
     !/^[a-f0-9]{32}$/.test(record.nonce)) throw bindingError();
 const source = path.join(root, record.nonce+'.ready');
 const staged = readRecord(source);
 if (staged !== undefined) {
   if (staged?.id !== owner.id || staged.projectId !== owner.projectId || staged.request !== job.request ||
       staged.submissionHash !== submissionHash || 'action' in staged) throw bindingError();
   try {
     fs.renameSync(source, path.join(BRIDGE, 'inbox', owner.id+'.json'));
   } catch (error) {
     if (error.code !== 'ENOENT') throw bindingError();
   }
 }
 // Missing source after the decision is never an invitation to manufacture a new job.
}
function readbackBinding(hb, projectId, model, input) {
 const {operationId,idempotencyKey,challenge}=input||{};
 const owner=binding(operationId,idempotencyKey,projectId);
 const proof=operationResult(owner,readRecord(path.join(BRIDGE,'results',owner.id+'.json')));
 const view=hb?.interface;
 const age=Date.now()/1000-Number(hb?.seen);
 if(!hb?.ready || !hb.actionsReady || !(age>=0 && age<15) || view?.view!=='workspace' ||
    !view.chatSession || String(view.projectId)!==projectId || !model || model!==view.model ||
    !['local','ollama'].includes(view.providerId) || /(?:^|[\/.:_-])cloud(?:[\/.:_-]|$)/i.test(view.model) ||
    typeof challenge!=='string' || !/^[a-f0-9]{32}$/.test(challenge) || proof.status!=='answered' ||
    typeof proof.turnId!=='string' || !/^t[a-z0-9-]{1,80}$/.test(proof.turnId)) throw bindingError();
 // Do not enqueue the key or arbitrary arguments from the client.
 return {operationId,turnId:proof.turnId,challenge};
}
function operationResult(owner, receipt) {
 const root = submissionRoot(false);
 const key = readRecord(path.join(root,'key-'+owner.keyHash+'.json'));
 const record = readRecord(path.join(root, owner.id+'.json'));
 if (key !== undefined) assertOwner(key, owner);
 if (record === undefined) {
   if (receipt !== undefined || existingJob(owner.id)) throw bindingError();
   return {id:owner.id, projectId:'', keyHash:owner.keyHash, status:'pending', state:'missing'};
 }
 assertOwner(record, owner);
 assertOwner(key, owner);
 if (record.status === 'cancelled') {
   if (receipt !== undefined || existingJob(owner.id)) throw bindingError();
   return {...owner, status:'cancelled', summary:'Поручение отменено до передачи.'};
 }
 if (record.status !== 'accepted' || !/^[a-f0-9]{64}$/.test(record.submissionHash)) throw bindingError();
 if (receipt === undefined) {
   const pending = {...owner, status:'pending', state:'accepted'};
   const active = readRecord(path.join(BRIDGE, 'active', owner.id+'.json'));
   if (active !== undefined) {
     if (active?.id !== owner.id || active.projectId !== owner.projectId || active.submissionHash !== record.submissionHash)
       throw bindingError();
     // A heartbeat refresh is not a new event. The caller latches this phase once per operation.
     if (jobRunning(owner.id, heartbeat())) pending.progress = 'active';
   }
   return pending;
 }
 if (receipt?.id !== owner.id || receipt.projectId !== owner.projectId || 'action' in receipt ||
     receipt.submissionHash !== record.submissionHash) throw bindingError();
 return {...receipt, keyHash:owner.keyHash};
}
function jobRunning(id,hb,now=Date.now()/1000) {
 const age=now-Number(hb?.seen);
 const ids=hb?.interface?.activeJobIds;
 return age>=0 && age<20 && Array.isArray(ids) && ids.includes(id);
}
function listDir(sub) {
 try {
 return fs.readdirSync(path.join(BRIDGE, sub)).filter((n) => /^[0-9a-f]{32}\.json$/.test(n));
 } catch (e) { return []; }
}
function sleep(ms) { return new Promise((r) => setTimeout(r, ms)); }

const watchOptions = {
  idle_seconds: { type: 'integer', minimum: 1, maximum: 86400 },
  deadline_seconds: { type: 'integer', minimum: 1, maximum: 86400 },
};
function watchSettings(args) {
  const values = [args.idle_seconds ?? 180, args.deadline_seconds ?? 900];
  if (values.some(n => !Number.isInteger(n) || n < 1 || n > 86400))
    throw new Error('Интервал наблюдения должен быть от 1 до 86400 секунд');
  const bundled = path.join(__dirname, 'streamxr-watch.exe');
  const exe = fs.existsSync(bundled) || !ROOT ? bundled : path.join(ROOT, 'tools/streamxr-watch/target/release/streamxr-watch.exe');
  if (!fs.existsSync(exe)) throw new Error('Не собран локальный фиксатор streamxr-watch.exe');
  return { exe, values };
}
function watchJob(id, settings) {
  if (!/^[0-9a-f]{32}$/.test(id)) throw new Error('Неверный ID поручения');
  return new Promise((resolve, reject) => {
    require('child_process').execFile(settings.exe, [PROFILE, id, ...settings.values.map(String)],
      { windowsHide: true, encoding: 'utf8' }, (error, stdout, stderr) => {
        if (error) reject(new Error(stderr.trim() || error.message));
        else resolve(stdout.trim());
      });
  });
}
const ENTRY_INSTRUCTIONS = 'Если карточка уже дана, сразу выполняй её в рамках разрешений. Для обзора проекта используй sx_strategy. Подтверждай результат по квитанции.';

async function strategySnapshot() {
 const core = path.join(PROFILE, 'stream-core');
 const agents = readJson(path.join(core, 'agents.json'), []);
 const skills = readJson(path.join(core, 'skills.json'), []);
 const leader = agents.find(a => a.id === 'stream');
 if (!leader?.instruction) throw new Error('Стратегия ядра недоступна. Проверь профиль установленного StreamXR.');
 const hb = heartbeat();
 const fresh = hb && Date.now() / 1000 - Number(hb.seen) < 20;
 const ui = fresh ? hb.interface || {} : {};
 const out = { strategy: leader.instruction, rules: leader.rules || [],
   agents: agents.filter(a => a.enabled).map(a => a.id),
   skills: skills.filter(s => s.enabled).map(s => s.id),
   tools: TOOLS.map(t => t.name), desktop: fresh ? 'online' : 'offline',
   project: null, tasks: [], projectContext: 'unavailable' };
 if (!fresh || !ui.projectId || !hb.actionsReady) return JSON.stringify(out);
 const fetchAction = async (action, args) => {
   const id = hex32();
   writeJob({id, action, arguments: args, submittedAt: Date.now() / 1000});
   const raw = await dispatch('sx_result', {id, wait_seconds: 6});
   try {
     const receipt = JSON.parse(raw);
     return receipt.status === 'answered' ? receipt.data : null;
   } catch { return null; }
 };
 const project = await fetchAction('read_project', {id: String(ui.projectId)});
 if (!project || String(project.id) !== String(ui.projectId)) return JSON.stringify(out);
 out.project = project;
 out.projectContext = 'partial';
 let list = await fetchAction('list_tasks', {});
 while (list?.nextOffset!=null && String(list.project)===String(ui.projectId)) {
   const offset=list.nextOffset;
   const page=await fetchAction('list_tasks',{offset});
   if(!page || page.project!==list.project || page.total!==list.total || !Array.isArray(page.tasks)
      || (page.nextOffset!=null && page.nextOffset<=offset))return JSON.stringify(out);
   list.tasks.push(...page.tasks);
   list.nextOffset=page.nextOffset;
 }
 if (String(list?.project) === String(project.id) && Array.isArray(list.tasks)) {
   out.tasks = list.tasks.filter(t => t.status !== 'done').map(({id, title, status, priority}) => ({id, title, status, priority}));
   out.projectContext = 'ready';
 }
 return JSON.stringify(out);
}

const TOOLS = [
 { name: 'sx_strategy', description: 'Начать задачу: актуальная стратегия ядра, паспорт выбранного проекта, открытые задачи и каталог средств. Локальное чтение без вызова модели.', inputSchema: {type:'object', properties:{}, additionalProperties:false} },
  { name: 'sx_watch', description: 'Дождаться результата существующего поручения либо вернуть сигнал о простое, потере связи или сроке. Локальное ожидание без модели.',
    inputSchema: { type: 'object', properties: { id: { type: 'string' }, ...watchOptions }, required: ['id'] } },
 { name: 'sx_brief', description: 'Бриф и правила проекта StreamXR (читать первым)',
 inputSchema: { type: 'object', properties: {} } },
 { name: 'sx_atlas', description: 'Карта репозитория PROJECT_ATLAS.md, можно фильтр',
 inputSchema: { type: 'object', properties: { filter: { type: 'string' } } } },
 { name: 'sx_read', description: 'Прочитать файл проекта по относительному пути',
 inputSchema: { type: 'object', properties: { path: { type: 'string' }, max_lines: { type: 'number' } }, required: ['path'] } },
 { name: 'sx_backlog', description: 'Задачи: live=профиль приложения, repo=репозиторий',
 inputSchema: { type: 'object', properties: { source: { type: 'string' }, status: { type: 'string' } } } },
 { name: 'sx_journal', description: 'Журнал агента: счётчики ошибок и последние записи',
 inputSchema: { type: 'object', properties: { minutes: { type: 'number' }, limit: { type: 'number' } } } },
 { name: 'sx_grep', description: 'Поиск по исходникам регулярным выражением',
 inputSchema: { type: 'object', properties: { pattern: { type: 'string' }, folder: { type: 'string' } }, required: ['pattern'] } },
 { name: 'sx_state', description: 'Версия, установщики, пути профиля и очереди',
 inputSchema: { type: 'object', properties: {} } },
 { name: 'sx_desktop', description: 'Heartbeat приложения: проект, готовность, версия, интерфейс',
 inputSchema: { type: 'object', properties: {} } },
 { name:'sx_message', description:'Написать от своего имени в открытый проект без вызова модели. Используй уникальный UUID для сообщения, при повторе тот же UUID. Только обычный текст.',
 inputSchema:{type:'object',additionalProperties:false,properties:{id:{type:'string'},projectId:{type:'string'},client:{type:'string'},text:{type:'string',maxLength:4000}},required:['id','projectId','client','text']} },
 { name:'sx_editor',description:'Прямое действие в текущем проекте через СТРИМ без локальной модели. projectId из sx_desktop. Blender: editor_connect, blender_session, blender_assembly {name,parts:[{kind,name,location,dimensions,rotation}]}, blender_tree, blender_save_copy. Если ответ ожидается, используй sx_result, не повторяй запись.',
 inputSchema:{type:'object',additionalProperties:false,properties:{client:{type:'string'},model:{type:'string'},projectId:{type:'string'},editor:{type:'string',enum:['blender','unreal']},tool:{type:'string'},arguments:{type:'object'}},required:['client','model','projectId','editor','tool']} },
 { name:'sx_chat', description:'Вопрос из активного чата СТРИМа по ID. Без reply получить вопрос, с reply вернуть текст ответа той же модели.',
 inputSchema:{type:'object',additionalProperties:false,properties:{id:{type:'string'},client:{type:'string'},model:{type:'string'},reply:{type:'string',maxLength:16000}},required:['id','client','model']} },
 { name: 'sx_jobs', description: 'Состояние очереди поручений: inbox, active, results',
 inputSchema: { type: 'object', properties: {} } },
 { name: 'sx_submit', description: 'Дать СТРИМу поручение текстом (выполнит агент приложения)',
 inputSchema: { type: 'object', properties: { request: { type: 'string' }, project: { type: 'string' }, projectId: { type: 'string', description: 'ID проекта СТРИМа' },
   operationId: { type: 'string', pattern: '^[0-9a-f]{32}$' }, idempotencyKey: { type: 'string', pattern: '^[0-9a-f]{64}$' },
   operationRequest: { type: 'string', maxLength: 12000 } },
   oneOf: [{required:['request']}, {required:['operationRequest','projectId','operationId','idempotencyKey']}] } },
 { name: 'sx_action', description: 'Действия StreamXR. figma_status {file?} проверяет подключение конкретного документа, figma_read {file,tool,arguments}. Для figma_inspect передай arguments {operation, node_id?, query?}. Операции catalog, pages, variables, styles, get_libraries, get_motion_context, get_interaction_context, search_design_system, get_code_connect_suggestions. figma_page_approved {file,page,task} для согласованной рабочей страницы, figma_update {file,page,task,links:[{node_id,destination_id}]} для согласованных переходов, figma_create_approved для согласованных фреймов. Git: shell.shell_run {command:"git status --short --branch"}. Версия и параметры сборки: read_build {}. Чтение контрольной точки: files.fs_read {path:"SESSION.md",requestId:"UUID из поручения"}. Очередь: read_queue {project:"StreamXR"}. Задачи: list_tasks {ids:["B123"]}. Версия Python: shell.shell_run {command:"python -V"}. Для этих действий результат возвращается сразу либо по id через sx_result. Для inspect аргументы пустые.',
 inputSchema: { type: 'object', properties: { action: { type: 'string' }, arguments: { type: 'object' } }, required: ['action'] } },
 { name: 'sx_result', description: 'Получить результат поручения по id (можно ждать)',
 inputSchema: { type: 'object', properties: { id: { type: 'string' }, wait_seconds: { type: 'number' },
   projectId: { type:'string' }, idempotencyKey: { type:'string', pattern:'^[0-9a-f]{64}$' } }, required: ['id'] } }
];

async function dispatch(name, args) {
 if (name === 'sx_message') {
   const h=heartbeat();
   if(!h?.actionsReady || !h.interface?.chatSession || h.interface.view!=='workspace' || Date.now()/1000-h.seen>12 || String(h.interface.projectId)!==args.projectId)
     throw Error('Откройте нужный проект и проверьте ID.');
   if(!/^[0-9a-f]{8}-(?:[0-9a-f]{4}-){3}[0-9a-f]{12}$/i.test(args.id)||typeof args.text!=='string'||!args.text.trim()||args.text.length>4000||typeof args.client!=='string')throw Error('Проверьте UUID, клиента и текст.');
   const id=hex32(), start=Date.now();
   writeJob({id,action:'chat_notice',arguments:{client:args.client,text:args.text,id:args.id,projectId:args.projectId,session:h.interface.chatSession,started:start},submittedAt:start/1000});
   for(let i=0;i<100;i++){
     await sleep(80);
     const receipt=readJson(path.join(BRIDGE,'results',id+'.json'),null);
     if(!receipt)continue;
     if(receipt.id!==id||receipt.status!=='answered')throw Error(receipt.summary||'Нет подтверждения');
     return JSON.stringify({id,status:receipt.status,data:receipt.data,totalMs:Date.now()-start});
   }
   return JSON.stringify({id,status:'pending',next:'sx_result'});
 }
 if (name === 'sx_editor') {
   const hb=heartbeat();
   if (!hb?.actionsReady || Date.now()/1000-hb.seen>15 || !args.projectId || String(hb.interface?.projectId)!==args.projectId)
     throw Error('Не совпадает проект или СТРИМ недоступен.');
   if (!args.client || !args.model) throw Error('Укажите client и model выбранного профиля MCP.');
   if (!['blender','unreal'].includes(args.editor) || !args.tool || JSON.stringify(args).length>24000)
     throw Error('Проверьте редактор, операцию и размер запроса.');
   let payload=args;
   if(args.client==='roy-readback'){
     // A client name is never a credential. Consume only a completed, keyed operation.
     if(args.tool!==(args.editor==='unreal'?'ue_session':'blender_stats')) throw bindingError();
     payload={client:args.client,editor:args.editor,tool:args.tool,model:args.model,projectId:args.projectId,
       arguments:readbackBinding(hb,args.projectId,args.model,args.arguments)};
   }
   const id=hex32();
   writeJob({id,action:'editor_operation',arguments:payload,submittedAt:Date.now()/1000});
   for(let i=0;i<32;i++){
     await sleep(300);
     const receipt=readJson(path.join(BRIDGE,'results',id+'.json'),null);
     if(!receipt)continue;
     if(receipt.id!==id || receipt.status!=='answered')throw Error(receipt.summary || 'Операция не подтверждена.');
     return JSON.stringify({id,status:receipt.status,data:receipt.data});
   }
   return JSON.stringify({id,status:'pending',next:'sx_result'});
 }
 if (name === 'sx_chat') {
   if (!/^[a-f0-9-]{36}$/i.test(args.id) || !args.client || !args.model ||
       (args.reply !== undefined && (typeof args.reply !== 'string' || args.reply.length > 16000)))
     throw Error('Проверьте ID, клиента, модель и текст.');
   const state=heartbeat();
   if (!state?.actionsReady || Date.now()/1000-state.seen > 15) throw Error('Откройте СТРИМ и включите приём MCP.');
   const id=hex32();
   writeJob({id,action:'chat_exchange',arguments:args,submittedAt:Date.now()/1000});
   for(let i=0;i<50;i++){
     await sleep(300);
     const receipt=readJson(path.join(BRIDGE,'results',id+'.json'),null);
     if(!receipt) continue;
     if(receipt.id!==id || receipt.status!=='answered') throw Error(receipt.summary || 'Вопрос недоступен.');
     return JSON.stringify(receipt.data);
   }
   throw Error('СТРИМ не подтвердил обмен. Проверьте чат перед повтором.');
 }
 if (name === 'sx_strategy') return strategySnapshot();
 if (name === 'sx_watch') return watchJob(String(args.id || ''), watchSettings(args));
 if (name === 'sx_brief') {
 const parts = [];
 for (const rel of ['AI_BRIEF.md', 'REPO_RULES.md', 'REPO_STATE.md']) {
 const full = safe(rel);
 if (fs.existsSync(full)) parts.push('=== ' + rel + ' ===\n' + text(full, 200));
 }
 return parts.join('\n\n') || 'бриф не найден';
 }
 if (name === 'sx_atlas') {
 const full = safe('PROJECT_ATLAS.md');
 if (!fs.existsSync(full)) return 'PROJECT_ATLAS.md нет — запусти repo_warden.py';
 const rows = fs.readFileSync(full, 'utf8').split(/\r?\n/);
 const needle = String(args.filter || '').toLowerCase();
 if (!needle) return rows.slice(0, 400).join('\n') + '\n… всего строк: ' + rows.length;
 return rows.filter((r) => r.toLowerCase().includes(needle)).slice(0, 200).join('\n') || 'совпадений нет';
 }
 if (name === 'sx_read') {
 const full = safe(args.path);
 if (!fs.existsSync(full)) return 'файл не найден: ' + args.path;
 return text(full, args.max_lines);
 }
 if (name === 'sx_backlog') {
 const live = path.join(PROFILE, 'stream-core', 'projects', 'streamxr', 'backlog.json');
 const useLive = String(args.source || 'live') !== 'repo';
 const full = useLive ? live : safe('backlog.json');
 if (!fs.existsSync(full)) return 'бэклог не найден: ' + full;
 const data = readJson(full, {});
 const list = Array.isArray(data.tasks) ? data.tasks : [];
 const want = String(args.status || '').toLowerCase();
 const rows = list.filter((t) => !want || String(t.status || 'todo').toLowerCase() === want);
 const head = 'источник: ' + full + '\nвсего ' + list.length + ', показано ' + rows.length;
 return head + '\n' + rows.slice(0, 120).map((t) =>
 [t.id, t.pri || '-', t.status || 'todo', String(t.title || '').slice(0, 110)].join(' · ')).join('\n');
 }
 if (name === 'sx_journal') {
 const full = path.join(PROFILE, 'journal.jsonl');
 if (!fs.existsSync(full)) return 'журнал не найден: ' + full;
 const minutes = Number(args.minutes) || 30;
 const since = Date.now() - minutes * 60000;
 const counts = {};
 for (const s of SIGNS) counts[s] = 0;
 const tail = [];
 let total = 0;
 for (const line of fs.readFileSync(full, 'utf8').split(/\r?\n/)) {
 if (!line.trim()) continue;
 let row;
 try { row = JSON.parse(line); } catch (e) { continue; }
 const stamp = Number.isFinite(row.t) ? row.t : Date.parse(String(row.ts || row.time || '').replace(' ', 'T'));
 if (!Number.isFinite(stamp) || stamp < since || stamp > Date.now()) continue;
 total += 1;
 const blob = JSON.stringify(row);
 for (const s of SIGNS) if (blob.includes(s)) counts[s] += 1;
 tail.push(row);
 }
 const marks = SIGNS.map((s) => (counts[s] ? '!! ' : 'ok ') + s + ' = ' + counts[s]).join('\n');
 const last = tail.slice(-(Number(args.limit) || 25)).map((r) =>
 [r.ts, r.type, r.connector, r.tool, r.status].filter(Boolean).join(' ')).join('\n');
 return 'записей за ' + minutes + ' мин: ' + total + '\n' + marks + '\n\n--- последние ---\n' + last;
 }
 if (name === 'sx_grep') {
 const folder = safe(args.folder || 'frontend/src');
 const rx = new RegExp(String(args.pattern), 'i');
 const files = [];
 walk(folder, files, 0);
 const hits = [];
 for (const full of files) {
 if (!/\.(js|jsx|rs|py|json|md|css|toml)$/i.test(full)) continue;
 let rows;
 try { rows = fs.readFileSync(full, 'utf8').split(/\r?\n/); } catch (e) { continue; }
 for (let i = 0; i < rows.length; i += 1) {
 if (rx.test(rows[i])) {
 hits.push(path.relative(ROOT, full).replace(/\\/g, '/') + ':' + (i + 1) + ': ' + rows[i].trim().slice(0, 160));
 if (hits.length >= 80) return hits.join('\n');
 }
 }
 }
 return hits.join('\n') || 'совпадений нет';
 }
 if (name === 'sx_state') {
 const out = [];
 const conf = ROOT && safe('frontend/src-tauri/tauri.conf.json');
 if (conf && fs.existsSync(conf)) out.push('версия исходников: ' + (readJson(conf, {}).version || '?'));
 const rel = ROOT && path.join(ROOT, 'release');
 if (rel && fs.existsSync(rel)) {
 const list = fs.readdirSync(rel).filter((n) => n.endsWith('-setup.exe')).sort();
 out.push('установщиков: ' + list.length + ', последний: ' + (list[list.length - 1] || 'нет'));
 }
 out.push('профиль: ' + PROFILE);
 out.push('очередь: ' + BRIDGE);
 const hb = heartbeat();
 out.push('версия приложения: ' + (hb ? hb.version : 'heartbeat нет'));
 return out.join('\n');
 }
 if (name === 'sx_desktop') {
 const hb = heartbeat();
 if (!hb) return 'desktop.json нет. Открой StreamXR и выбери проект — приложение пишет heartbeat каждые 2 с.';
 const age = Math.round(Date.now() / 1000 - Number(hb.seen || 0));
 const iface = hb.interface || {};
 return ['проект: ' + hb.project, 'готов: ' + hb.ready, 'действия: ' + hb.actionsReady,
 'версия: ' + hb.version, 'heartbeat: ' + age + ' с назад',
 'вид: ' + (iface.view || '?'), 'модель: ' + (iface.model || '?'),
 'провайдер: ' + (iface.provider || '?')].join('\n');
 }
 if (name === 'sx_jobs') {
 ensureDirs();
 const inbox = listDir('inbox');
 const active = listDir('active');
 const results = listDir('results');
 const hb=heartbeat(), receipts=new Set(results);
 const pending=active.filter(n=>!receipts.has(n)).map(n=>n.slice(0,-5));
 const running=pending.filter(id=>jobRunning(id,hb));
 return ['inbox: ' + inbox.length, 'active: ' + active.length, 'results: ' + results.length,
 'выполняется: '+running.length+', без подтверждения: '+(pending.length-running.length),
 ...pending.slice(0,30).map(id=>id+' · '+(running.includes(id)?'выполняется':'нет подтверждения выполнения')),
 'последние результаты: ' + results.slice(-8).join(', ')].join('\n');
 }
 if (name === 'sx_submit') {
 // A pre-upgrade server rejects operationRequest as an empty legacy request.
 if ('operation_id' in args || 'idempotency_key' in args) throw bindingError();
 const keyed = 'operationId' in args || 'idempotencyKey' in args || 'operationRequest' in args;
 const owner = keyed ? binding(args.operationId,args.idempotencyKey,args.projectId) : null;
 if ('operationRequest' in args && 'request' in args) throw bindingError();
 const message = 'operationRequest' in args ? args.operationRequest : args.request;
 if (keyed && typeof message !== 'string') throw bindingError();
 const request = String(message || '').trim();
 if (!request) throw new Error('пустое поручение');
 if (request.length > 12000) throw new Error('поручение длиннее 12000 символов');
 const hb = heartbeat();
 const view = hb?.interface || {};
 const projects = Array.isArray(view.projects) ? view.projects : [];
 let projectId = args.projectId == null ? null : String(args.projectId).trim();
 let project = String(args.project || '').trim();
 if (projectId === '') throw new Error('пустой projectId');
 if (projectId != null) {
   const target = projects.find(row => String(row.id) === projectId);
   if (!target && projects.length) throw Error('Неизвестный projectId. Передайте точный ID из sx_desktop или название в поле project.');
   if (target && project && target.name.toLowerCase() !== project.toLowerCase()) throw new Error('ID и имя указывают на разные проекты');
   project = target?.name || project || projectId;
 } else if (project) {
   const matches = projects.filter(row => row.name.toLowerCase() === project.toLowerCase());
   if (matches.length > 1) throw new Error('несколько проектов с этим именем: укажите projectId');
   if (!matches.length && projects.length) throw Error('Проект не найден. Сверьте имя и ID через sx_desktop.');
   if (matches.length === 1) projectId = String(matches[0].id);
 } else {
   project = String(hb?.project || '').trim();
   if (view.projectId != null) projectId = String(view.projectId);
 }
 if (!project) throw new Error('неизвестен проект: откройте проект в СТРИМе или передайте projectId');
 const id = owner ? owner.id : hex32();
 const job = { id, project, request, submittedAt: Date.now() / 1000 };
 if (projectId != null) job.projectId = projectId;
 if (owner) {
   const age = Date.now()/1000 - Number(hb?.seen);
   if (!(age >= 0 && age < 15) || hb?.ready !== true || hb.actionsReady !== true ||
       view.view !== 'workspace' || String(view.projectId) !== owner.projectId || hb.project !== project ||
       projects.filter(p=>String(p.id)===owner.projectId && p.name===project).length !== 1 ||
       !['local','ollama'].includes(view.providerId) || !view.model ||
       /(?:^|[\/.:_-])cloud(?:[\/.:_-]|$)/i.test(view.model)) throw bindingError();
   admitSubmission(job, owner);
 } else writeJob(job);
 return 'поручение поставлено: ' + id + '\nпроект: ' + project +
 '\nготовность приложения: ' + (hb ? hb.ready : 'нет heartbeat') +
 '\nожидание без опросов: sx_watch {"id":"' + id + '"}';
 }
 if (name === 'sx_action') {
 const action = String(args.action || '').trim();
 if (!action || action.length > 60) throw new Error('недопустимое имя действия');
 let payload = args.arguments && typeof args.arguments === 'object' ? args.arguments : {};
 const checkFigma=action==='figma_read' && payload.arguments?.royReadback;
 if (checkFigma) {
   const {projectId,model}=checkFigma;
   const {file,tool}=payload;
   if(!['figma_tree','figma_token_snapshot'].includes(tool) || typeof file!=='string' ||
      !/^[a-zA-Z0-9_-]{8,100}$/.test(file)) throw bindingError();
   const binding=readbackBinding(heartbeat(),projectId,model,checkFigma);
   payload={file,tool,arguments:{royReadback:{...binding,projectId,model}}};
 }
 if (action==='editor_operation' && payload.client==='roy-readback') throw bindingError();
 if (JSON.stringify(payload).length > 120000) throw new Error('аргументы слишком большие');
 const id = hex32();
 writeJob({ id, action, arguments: payload, submittedAt: Date.now() / 1000 });
 if (['figma_status','figma_read','files.fs_read','read_build','read_queue','list_tasks','shell.shell_run','shell_run','backlog.list_tasks','ui.inspect'].includes(action)) {
   const file=path.join(BRIDGE,'results',id+'.json');
   for(let i=0;i<60;i++){
     await sleep(80);
     const receipt=readJson(file,null);
     if(receipt) return JSON.stringify({id,status:receipt.status,data:receipt.data,summary:receipt.summary});
   }
 }
 if (checkFigma) return JSON.stringify({id,status:'pending',next:'sx_result'});
 return 'действие поставлено: ' + id + ' (' + action + ')';
 }
 if (name === 'sx_result') {
 const id = String(args.id || '').trim();
 if (!/^[0-9a-f]{32}$/.test(id)) throw new Error('id должен быть 32 hex-символа');
 const wait = Math.min(Math.max(Number(args.wait_seconds) || 0, 0), 300);
 const deadline = Date.now() + wait * 1000;
 const resultPath = path.join(BRIDGE, 'results', id + '.json');
 if ('idempotency_key' in args) throw bindingError();
 const owner = 'idempotencyKey' in args ? binding(args.id,args.idempotencyKey,args.projectId) : null;
 while (true) {
 if (owner) {
   const result = operationResult(owner, readRecord(resultPath));
   if (result.status === 'answered') { result.editorReadbackVersion=1; result.figmaReadbackVersion=1; }
   if (result.status !== 'pending' || Date.now() >= deadline) return JSON.stringify(result);
 } else if (fs.existsSync(resultPath)) {
   const result = readJson(resultPath, {});
   if (result?.submissionHash || ('projectId' in args && args.projectId !== String(result?.projectId)))
     throw bindingError();
   return JSON.stringify(result, null, 2);
 }
 if (Date.now() >= deadline) break;
 await sleep(150);
 }
 const inInbox = fs.existsSync(path.join(BRIDGE, 'inbox', id + '.json'));
 const inActive = fs.existsSync(path.join(BRIDGE, 'active', id + '.json'));
 const state = inActive ? (jobRunning(id,heartbeat()) ? 'принято приложением, выполняется' : 'выполнение не подтверждено, перед повтором проверьте результат')
 : inInbox ? 'в очереди, приложение ещё не забрало' : 'не найдено ни в очереди, ни в результатах';
 const hb = heartbeat();
 return 'результата пока нет: ' + state +
 (hb ? '\nпроект: ' + hb.project + ', готов: ' + hb.ready : '\nheartbeat нет — открой StreamXR');
 }
 throw new Error('неизвестный инструмент: ' + name);
}

function send(obj) { process.stdout.write(JSON.stringify(obj) + '\n'); }

function auditMcp(taskId,tool,phase,ms=0,jobId=null) {
 const row={eventId:crypto.randomUUID(),taskId,t:Date.now(),channel:'mcp',type:'cloud_mcp',
   tool:TOOLS.some(t=>t.name===tool)||['initialize','tools/list'].includes(tool)?tool:'unknown',phase,ms,jobId};
 fs.mkdirSync(PROFILE,{recursive:true});
 fs.appendFileSync(path.join(PROFILE,'journal.jsonl'),JSON.stringify(row)+'\n','utf8');
}

async function handle(msg) {
 const method = msg.method;
 if (method==='initialize'||method==='tools/list') auditMcp(crypto.randomUUID(),method,'request');
 if (method === 'initialize') {
 send({ jsonrpc: '2.0', id: msg.id, result: {
 protocolVersion: '2024-11-05', capabilities: { tools: {} },
 instructions: ENTRY_INSTRUCTIONS, serverInfo: { name: 'streamxr', version: '2.0.0' } } });
 return;
 }
 if (method === 'notifications/initialized' || method === 'initialized') return;
 if (method === 'ping') { send({ jsonrpc: '2.0', id: msg.id, result: {} }); return; }
 if (method === 'tools/list') { send({ jsonrpc: '2.0', id: msg.id, result: { tools: TOOLS } }); return; }
 if (method === 'tools/call') {
 const params = msg.params || {};
 let body;
 const task=crypto.randomUUID(), start=Date.now();
 try {
   auditMcp(task,params.name,'start');
   body = await dispatch(params.name, params.arguments || {});
   const match=String(body).match(/^(?:действие|поручение) поставлено: ([a-f0-9]{32})/u);
   let receipt;
   try { receipt=JSON.parse(body); } catch {}
   const job=match?.[1]||(/^[a-f0-9]{32}$/.test(receipt?.id)?receipt.id:null);
   const phase=match?'queued':['blocked','pending','failed','answered','error'].includes(receipt?.status)?receipt.status:'reply';
   auditMcp(task,params.name,phase,Date.now()-start,job);
 }
 catch (e) {
   try { auditMcp(task,params.name,'error',Date.now()-start); } catch {}
   body = 'Ошибка: ' + String((e && e.message) || e);
   if(['sx_chat','sx_editor','sx_message'].includes(params.name)){send({jsonrpc:'2.0',id:msg.id,result:{isError:true,content:[{type:'text',text:body}]}});return;}
 }
 send({ jsonrpc: '2.0', id: msg.id, result: { content: [{ type: 'text', text: String(body) }] } });
 return;
 }
 if (msg.id !== undefined) {
 send({ jsonrpc: '2.0', id: msg.id, error: { code: -32601, message: 'unknown method: ' + method } });
 }
}

ensureDirs();
const rl = readline.createInterface({ input: process.stdin });
rl.on('line', (line) => {
 const raw = line.trim();
 if (!raw) return;
 let msg;
 try { msg = JSON.parse(raw); } catch (e) { return; }
 handle(msg);
});
