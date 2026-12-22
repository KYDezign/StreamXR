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
  const context = vm.createContext({ setTimeout, clearTimeout, __html__: '', figma: {
    showUI() {}, ui: {}, root: { name: 'Fixture' }, currentPage: page, editorType: 'figma',
    getNodeByIdAsync: async id => id === button.id ? button : null,
    ...overrides,
    variables: { getLocalVariableCollectionsAsync: async () => collections, getLocalVariablesAsync: async () => variables, ...overrides.variables },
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
  assert(report.training.kinds.includes('grid_resize'));
  assert.equal(report.training.resize,'figma_exam_resize');
  assert.equal(report.training.updateVariable,'figma_exam_update_variable');
  assert.match(report.bridgeVersion,/^\d+\.\d+\.\d+$/);
  assert.equal(report.liveActivity,1);
  assert.equal(report.renderReceipt,1);
});

test('passive activity distinguishes live, delayed, paused and offline Figma panels', () => {
  const html = readFileSync(new URL('./ui.html',import.meta.url),'utf8');
  const model = html.slice(html.indexOf('let lastSnapshot ='),html.indexOf('function show(ready'));
  const element = () => ({children:[],getBoundingClientRect:()=>({height:38}),append(...children){this.children.push(...children);},
    replaceChildren(...children){this.children=children;}});
  const fields = {freshness:element(),lanes:element(),laneNotes:element()};
  const frames=[];
  const context = vm.createContext({document:{visibilityState:'visible',createElement:element},el:id=>fields[id],
    requestAnimationFrame:callback=>frames.push(callback), UI_RELEASE:'test-ui'});
  const draw=vm.runInContext(model+'\nrenderBackground',context);
  const receipt=vm.runInContext('receiptQuery',context);
  const source={available:true,paused:false,observedAt:new Date().toISOString(),lanes:[
    {id:'research',phase:'search',title:'Исследователь',label:'Поиск',detail:'Ищет урок'},
    {id:'practice',phase:'analysis',title:'Ученик',label:'Анализ'},
    {id:'mentor',phase:'idle',title:'Наставник',label:'Ожидание'},
  ]};
  draw(source,true);
  assert.match(fields.freshness.textContent,/В эфире/);
  assert.equal(fields.lanes.children.length,3);
  assert.equal(fields.lanes.children[0].className,'working');
  assert.match(receipt(),/ui=test-ui/);
  assert.doesNotMatch(receipt(),/applied=/);
  frames.shift()(); frames.shift()();
  assert.match(decodeURIComponent(receipt()),new RegExp('applied='+source.observedAt.replace(/[.+]/g,'\\$&')));
  context.document.visibilityState='hidden';
  assert.doesNotMatch(receipt(),/applied=/);
  context.document.visibilityState='visible';
  draw({...source,observedAt:new Date(Date.now()-95000).toISOString()},true);
  assert.match(fields.freshness.textContent,/Данные устарели/);
  assert.equal(fields.lanes.children[0].className,undefined);
  draw({...source,paused:true},true);
  assert.match(fields.freshness.textContent,/Пауза/);
  draw(null,false);
  assert.match(fields.freshness.textContent,/Нет связи/);
});


test('exam attempts stay in the bound training file, retry once and read live geometry', async () => {
  const file_key = 'z9bAMml3g1czzOJMVXsZNp';
  const nodes = new Map();
  function make(type, id) {
    const data = new Map();
    const n = {type, id, children:[], visible:true, y:0, height:32, x:0, width:48,
      getPluginData:k=>data.get(k) || '', setPluginData:(k,v)=>data.set(k,v),
      resize(w,h){this.width=w;this.height=h;},
      appendChild(child){this.children.push(child);child.parent=this;}};
    nodes.set(id,n);
    return n;
  }
  const page = make('PAGE','3:69');
  page.loadAsync = async () => {};
  const anchor = make('COMPONENT','9:2');
  anchor.key = 'fda5f276278ddb04e91192fbe6966cf0338e1fea';
  anchor.visible = false;
  page.appendChild(anchor);
  const ops = {fileKey:'',getNodeByIdAsync:async id=>nodes.get(id),setCurrentPageAsync:async()=>{},
    viewport:{scrollAndZoomIntoView(){}},createFrame:()=>make('FRAME','frame'),
    createRectangle:()=>make('RECTANGLE','rect'+nodes.size)};
  const input = {file_key,attempt_id:'attempt1',spec:{direction:'HORIZONTAL',padding:8,spacing:12,
    children:[{name:'Раздел',width:64,height:32},{name:'Деталь',width:32,height:32}]}};
  const call = bridge(ops);
  const capability = await call('figma_exam_capabilities',{file_key,attempt_id:'attempt1'});
  assert.equal(capability.attempt_id,'attempt1');
  assert.equal(capability.page_id,'3:69');
  assert.ok(capability.training.kinds.includes('text_reflow'));
  await assert.rejects(call('figma_exam_capabilities',{file_key:'other',attempt_id:'attempt1'}));
  const receipt = await call('figma_exam_apply',input);
  assert.equal(receipt.reused,false);
  assert.equal((await call('figma_exam_apply',input)).node_id,receipt.node_id);
  assert.equal(page.children.length,2);
  assert.equal(page.selection[0].id,receipt.node_id);
  await assert.rejects(call('figma_exam_apply',{...input,spec:{...input.spec,padding:20}}));
  const frame=nodes.get(receipt.node_id);
  frame.paddingLeft=23;
  frame.children[0].x=17;
  const check=await call('figma_exam_observe',receipt);
  assert.equal(check.padding[3],23);
  assert.equal(check.children[0].x,17);
  assert.equal(check.width,frame.width);
  let moved = 0;
  const muted = bridge({...ops,
    clientStorage:{getAsync:async()=>false},
    setCurrentPageAsync:async()=>{moved++;},viewport:{scrollAndZoomIntoView(){moved++;}},
  });
  const quiet = await muted('figma_exam_apply',{...input,attempt_id:'quiet'});
  assert.equal(moved,0);
  assert.equal((await muted('figma_exam_observe',quiet)).direction,'HORIZONTAL');
  await assert.rejects(call('figma_exam_observe',{...receipt,attempt_id:'other'}));
  const gridInput = {file_key,attempt_id:'grid-1',spec:{kind:'grid_resize',width:600,secondWidth:420,columns:3,
    margin:16,gutter:12,rowHeight:40,tiles:[{name:'Overview',row:0,col:0,span:2},{name:'Details',row:1,col:2,span:1}]}};
  const gridCall = bridge({...ops, createFrame:() => {
    const grid = make('FRAME','grid');
    grid.gridColumnSizes = Array.from({length:3},()=>({type:'FLEX',value:1}));
    grid.gridRowSizes = Array.from({length:2},()=>({type:'FLEX',value:1}));
    grid.appendChildAt = function(child,row,col) {
      this.appendChild(child); child.gridRowAnchorIndex=row; child.gridColumnAnchorIndex=col;
    };
    return grid;
  }});
  const gridReceipt = await gridCall('figma_exam_apply',gridInput);
  const gridNode = nodes.get(gridReceipt.node_id);
  assert.equal(gridNode.layoutMode,'GRID');
  assert.equal(gridNode.children[0].layoutSizingHorizontal,'FILL');
  const initial = await gridCall('figma_exam_observe',gridReceipt);
  assert.equal(initial.stage,'initial');
  assert.equal(initial.gridRowSizes[0].value,40);
  assert.equal(initial.children[0].span,2);
  // Only Figma's layout engine is allowed to change child geometry on resize.
  gridNode.children[0].resize = () => { throw new Error('Child resized by bridge'); };
  gridNode.children[0].x = 27;
  assert.equal((await gridCall('figma_exam_resize',gridReceipt)).width,420);
  assert.equal((await gridCall('figma_exam_resize',gridReceipt)).width,420);
  const resized = await gridCall('figma_exam_observe',gridReceipt);
  assert.equal(resized.stage,'resized');
  assert.equal(resized.children[0].x,27);
  assert.equal(resized.children[1].col,2);
  await assert.rejects(gridCall('figma_exam_resize',{...gridReceipt,attempt_id:'other'}));
  await assert.rejects(gridCall('figma_exam_resize',receipt));
  await assert.rejects(gridCall('figma_exam_apply',{...gridInput,attempt_id:'invalid',spec:{
    ...gridInput.spec,tiles:gridInput.spec.tiles.map(t=>({...t,col:0,row:0}))}}));
  const reflowSpec={kind:'text_reflow',width:320,secondWidth:1024,padding:20,
    characters:'После проверки задания можно открыть его в редакторе и сравнить размеры карточки с фактическим результатом измерений.'};
  const textCall=bridge({...ops,loadFontAsync:async()=>{},createFrame:()=>make('FRAME','reflow-frame'),
    createText:()=>Object.assign(make('TEXT','live-label'),{opacity:1,hasMissingFont:false})});
  const reflowArgs={file_key,attempt_id:'wrap-1',spec:reflowSpec};
  const reflow=await textCall('figma_exam_apply',reflowArgs);
  assert.equal((await textCall('figma_exam_apply',reflowArgs)).reused,true);
  const label=nodes.get('live-label');
  assert.equal(label.layoutSizingHorizontal,'FILL');
  assert.equal(label.textAutoResize,'HEIGHT');
  const reading=await textCall('figma_exam_observe',reflow);
  assert.equal(reading.children[0].characters,reflowSpec.characters);
  assert.equal(reading.stage,'initial');
  await textCall('figma_exam_resize',reflow);
  label.characters+=' Внешняя правка';
  label.textTruncation='ENDING';
  const reread=await textCall('figma_exam_observe',reflow);
  assert.equal(reread.stage,'resized');
  assert.equal(reread.width,1024);
  assert.equal(reread.children[0].id,reading.children[0].id);
  assert.equal(reread.children[0].textTruncation,'ENDING');
  assert.equal(reread.children[0].characters,label.characters);
  await assert.rejects(textCall('figma_exam_apply',{...reflowArgs,spec:{...reflowSpec,characters:'Коротко'}}));

  const collection=make('VARIABLE_COLLECTION','collection'); collection.defaultModeId='mode';
  const variable=make('VARIABLE','variable');
  Object.assign(variable,{variableCollectionId:collection.id,resolvedType:'COLOR',valuesByMode:{},
    setValueForMode(mode,color){this.valuesByMode[mode]=color;},
    resolveForConsumer(){return {value:this.valuesByMode.mode,resolvedType:'COLOR'};}});
  const variables={
    createVariableCollection:()=>collection,
    createVariable:name=>{variable.name=name;return variable;},
    getVariableByIdAsync:async id=>id===variable.id?variable:null,
    getVariableCollectionByIdAsync:async id=>id===collection.id?collection:null,
    setBoundVariableForPaint:(fill,key,v)=>({...fill,boundVariables:{[key]:{type:'VARIABLE_ALIAS',id:v.id}}}),
  };
  const varCall=bridge({...ops,variables,createFrame:()=>make('FRAME','variableFrame')});
  const varInput={file_key,attempt_id:'variable-proof',spec:{kind:'shared_variable',variableName:'Palette',initialColor:'#a8b8c8',
    secondColor:'#123456',items:[{name:'Chart'},{name:'Legend'}]}};
  const varResult=await varCall('figma_exam_apply',varInput);
  const firstState=await varCall('figma_exam_observe',varResult);
  assert.equal(firstState.stage,'initial');
  assert.equal(firstState.children[1].resolvedColor,'#A8B8C8');
  const consumer=nodes.get('variableFrame').children[0];
  const paint=consumer.fills;
  await varCall('figma_exam_update_variable',varResult);
  assert.equal(consumer.fills,paint);
  const afterState=await varCall('figma_exam_observe',varResult);
  assert.equal(afterState.stage,'changed');
  assert(afterState.children.every(child=>child.aliasId===variable.id && child.resolvedColor==='#123456'));
  consumer.fills=[{type:'SOLID',color:{r:1,g:1,b:1}}];
  const unbound=await varCall('figma_exam_observe',varResult);
  assert.equal(unbound.children[0].aliasId,null);
  assert.equal(unbound.children[0].resolvedColor,'#FFFFFF');
  variable.setPluginData('streamxr.autolayout.attempt.v1','another-attempt');
  await assert.rejects(varCall('figma_exam_update_variable',varResult));
  await assert.rejects(bridge({...ops,fileKey:'V64z9Zu1WugTBDLAkgxilK'})('figma_exam_apply',input));
  anchor.key='differentLocalComponent';
  await assert.rejects(call('figma_exam_apply',input));
});

test('following starts enabled and keeps both saved choices across plugin sessions', async () => {
  const settings=new Map();
  const clientStorage={getAsync:async key=>settings.get(key),setAsync:async (key,value)=>settings.set(key,value)};
  async function open(){
    const received=[];
    const ui={postMessage:msg=>received.push(msg)};
    bridge({ui,clientStorage});
    await ui.onmessage({statusRequest:'ready'});
    return {ui,ready:received.at(-1)};
  }
  const first=await open();
  assert.equal(first.ready.follow,true);
  await first.ui.onmessage({session:first.ready.session,follow:false});
  const second=await open();
  assert.equal(second.ready.follow,false);
  await second.ui.onmessage({session:second.ready.session,follow:true});
  assert.equal((await open()).ready.follow,true);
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

test('offline identity lookup leaves the document readable without granting Stream DS identity', {timeout: 4000}, async () => {
  const call = bridge({ getNodeByIdAsync: () => new Promise(() => {}) });
  const session = await call('figma_session', {});
  assert.equal(session.file, 'Fixture');
  assert.equal(session.canonicalStreamDS, false);
  assert.equal(session.fileKey, '');
});

test('inspection distinguishes remote services from local operations and refuses unknown writes', async () => {
  const call = bridge();
  const {tools} = await call('figma_inspect', {operation:'catalog'});
  assert.equal(new Set(tools.map(t => t.name)).size, 57);
  assert.equal(tools.find(t => t.name === 'get_metadata').route, 'figma_tree');
  assert.equal(tools.find(t => t.name === 'create_branch').route, null);
  await assert.rejects(call('figma_inspect', {operation:'create_branch'}));
});

test('page search, variable libraries and interactions use document IDs', async () => {
  const frame = {id:'frame', type:'FRAME', children:[
    {id:'link', name:'Next', reactions:[{trigger:{type:'ON_CLICK'}}]}
  ]};
  const page = {id:'p',name:'Design',type:'PAGE',loadAsync:async () => {},
    findAllWithCriteria:() => [{name:'Button',id:'b',type:'COMPONENT',key:'k'}]};
  const call = bridge({currentPage:page, root:{name:'Fixture',children:[page]},
    teamLibrary:{getAvailableLibraryVariableCollectionsAsync:async () => [{name:'Palette',key:'colors',libraryName:'DS'}]},
    getNodeByIdAsync:async id => id === 'frame' ? frame : null});
  const inspect = (operation,args={}) => call('figma_inspect',{operation,...args});
  assert.equal((await inspect('pages')).pages[0].id,'p');
  assert.equal((await inspect('variables')).collections[0].id,'c');
  assert.equal((await inspect('get_libraries')).variableCollections[0].key,'colors');
  assert.equal((await inspect('search_design_system',{query:'BUT'})).components[0].id,'b');
  assert.equal((await inspect('get_interaction_context',{node_id:'frame'})).layers[0].id,'link');
  await assert.rejects(inspect('get_motion_context',{node_id:'bad'}));
});
